"""Opt-in verification of an existing preview. No public route or business writes."""
from contextlib import asynccontextmanager
import asyncio
from base64 import b64decode
from io import BytesIO
from zipfile import ZipFile
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from pymongo import MongoClient

import backup
import maintenance

log = logging.getLogger("smk.check")


def selected():
    # Only run the checks for a pinned revision of the dedicated staging service.
    pin = os.getenv("SMK_PREVIEW_PROBE", "")
    return (len(pin) == 40 and pin == os.getenv("RENDER_GIT_COMMIT")
            and os.getenv("RENDER_EXTERNAL_HOSTNAME") == "smk-preprod-backend.onrender.com"
            and os.getenv("DB_NAME") == "smk_preprod_finance"
            and os.getenv("DB_NAME_ORG") == "smk_preprod_organisation")


@asynccontextmanager
async def session(api, org):
    prefix, account, field = ("org/", "FOUNDER", "token") if org else ("", "ADMIN", "access_token")
    base = prefix + "auth/"
    res = await api.post(base + "login", json={"email": os.environ[account + "_EMAIL"],
                                              "password": os.environ[account + "_PASSWORD"]})
    payload = res.raise_for_status().json()
    if payload.get("mfa_required"):
        # Never enroll, reset or bypass a real account during this check.
        raise RuntimeError("Interactive second factor required")
    auth = {"Authorization": "Bearer " + payload[field]}
    try:
        (await api.get(base + "me", headers=auth)).raise_for_status()
        yield auth
    finally:
        (await api.post(base + "logout", headers=auth)).raise_for_status()
        if (await api.get(base + "me", headers=auth)).status_code != 401:
            raise RuntimeError("Session not revoked")


def snapshot():
    # Exercise the archive format in place. Never persist this throwaway key or file.
    key = Fernet.generate_key()
    with TemporaryDirectory() as folder, MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=8000) as client:
        names = {"finance": os.environ["DB_NAME"], "org": os.environ["DB_NAME_ORG"]}
        path = Path(folder) / "probe.smkbackup"
        maintenance.capture(client, names, path, key)
        with path.open("rb") as stream:
            count = sum(record["kind"] == "document" for _, record in backup.read(stream, Fernet(key)))
        if count < 2:
            raise ValueError("Empty snapshot")


def sample_template():
    """Local in-memory DOCX with one merge tag and no contract wording."""
    word = BytesIO()
    with ZipFile(word, "w") as doc:
        doc.writestr("[Content_Types].xml", """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
          <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
          <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
        </Types>""")
        doc.writestr("_rels/.rels", """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
          <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
        </Relationships>""")
        doc.writestr("word/document.xml", """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
          <w:body><w:p><w:r><w:t>{{projet}}</w:t></w:r></w:p></w:body></w:document>""")
    return word.getvalue()


async def verify_studio(post, get, path, history):
    """Exercise the four-room brief on the existing staging fixture, without saving."""
    import ezdxf
    from io import StringIO

    source = Path(__file__).with_name("tests").joinpath("studio.txt").read_text(encoding="utf-8")
    parsed = (await post("/analyse", {"text": source})).json()
    if (not parsed.get("studio") or [c["area"] for c in parsed["rooms"]] != [3, 18, 5, 4]
            or parsed["envelope"] != dict(width=7, depth=5, wall=.2, partition=.1, min_door=.8)):
        raise RuntimeError("Studio brief")
    request = dict(text=source, rooms=parsed["rooms"], studio=True, width=parsed["envelope"]["width"])
    plan = (await post("/preview", request)).json()
    if ((plan["width"], plan["depth"], plan["area"]) != (7, 5, 29.95)
            or [c["area"] for c in plan["cells"]] != [3, 17.95, 5, 4]):
        raise RuntimeError("Studio dimensions")
    request["accepted_area"] = 29.95
    raw = (await post("/export/dxf", request)).content.decode("utf-8")
    doc = ezdxf.read(StringIO(raw))
    model = doc.modelspace()
    zones = list(model.query('LWPOLYLINE[layer=="SMK-SURFACES"]'))
    wall = model.query('LWPOLYLINE[layer=="SMK-MURS"]')
    vertices = [p for entity in wall for p in entity.get_points("xy")]
    extents = [(min(values), max(values)) for values in zip(*vertices)]
    audit = doc.audit()
    if (audit.errors or audit.fixes or doc.header.get("$INSUNITS") != 4 or len(zones) != 4
            or not all(p.closed for p in zones) or extents != [(0, 7000), (0, 5000)]
            or not {"SMK-PORTES", "SMK-FENETRES", "SMK-COTES"}.issubset(model.groupby("layer"))
            or "Séjour avec coin nuit" not in raw):
        raise RuntimeError("Studio DXF")
    pdf = (await post("/export/pdf", request)).content
    if not pdf.startswith(b"%PDF-") or history != await get(path + "/history"):
        raise RuntimeError("Studio PDF or history changed")
    log.info("SMK27 studio=4 area=29.95 walls=7000x5000 units=mm polygons=4 audit=ok pdf=ok write=none")


def _architecture_dxf(data, plan):
    """Re-open the returned file. Match labelled CAD polygons to the chosen preview."""
    from io import StringIO
    import ezdxf
    from shapely import Polygon, union_all

    doc = ezdxf.read(StringIO(data.decode("utf-8")))
    audit = doc.audit()
    model = doc.modelspace()
    layers = model.groupby("layer")
    width, depth = (round(plan[axis] * 1000) for axis in ("width", "depth"))
    needed = ("MURS", "CLOISONS", "FENETRES", "PORTES", "SANITAIRES", "MOBILIER", "TEXTES", "SURFACES")
    if (audit.errors or audit.fixes or doc.header.get("$INSUNITS") != 4
            or any(not layers.get("SMK-" + layer) for layer in needed)):
        raise RuntimeError("Architecture DXF structure")
    if ("SMK-A3" not in doc.layouts or not layers.get("SMK-AXES") or not layers.get("SMK-HACHURES")
            or not doc.layouts.get("SMK-A3").query('INSERT[layer=="SMK-CARTOUCHE"]')):
        raise RuntimeError("Architecture DXF layout")
    dimensions = [round(d.get_measurement(), 3) for d in model.query('DIMENSION[layer=="SMK-COTES"]')]
    if len(dimensions) < 3 or not {width, depth}.issubset(dimensions):
        raise RuntimeError("Architecture DXF dimensions")
    walls = union_all([Polygon(entity.get_points("xy")) for entity in layers["SMK-MURS"]])
    if walls.bounds != (0, 0, width, depth):
        raise RuntimeError("Architecture DXF envelope")
    expected = {cell["name"]: cell for cell in plan["cells"]}
    if len(expected) != len(plan["cells"]):
        raise RuntimeError("Architecture ambiguous room names")
    for contour in layers["SMK-SURFACES"]:
        if contour.dxftype() != "LWPOLYLINE" or not contour.closed or contour.has_arc:
            raise RuntimeError("Architecture DXF outline")
        name, area, unit = contour.get_xdata("SMK")
        cell = expected.pop(name.value, None)
        shape = Polygon(contour.get_points("xy"))
        if (not cell or not shape.is_valid or unit.value != "m²" or not shape.equals(Polygon(cell["polygon"]))
                or abs(area.value * 1_000_000 - shape.area) > .001
                or abs(shape.area - cell["requested"] * 1_000_000) > cell["requested"] * 50_000 + .001):
            raise RuntimeError("Architecture DXF mismatch")
    if expected:
        raise RuntimeError("Architecture DXF missing rooms")


def _architecture_pdf(data):
    """Check the A3 page size and ReportLab's cross-reference trailer in memory."""
    import re
    page = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", data)
    trailer = re.search(rb"startxref\s+(\d+)\s+%%EOF\s*\Z", data)
    if (not data.startswith(b"%PDF-") or not page or not trailer
            or not data.startswith(b"xref", int(trailer[1]))
            or any(abs(float(size)*25.4/72 - mm) > .01 for size, mm in zip(page.groups(), (420, 297)))):
        raise RuntimeError("Architecture PDF structure")


async def verify_dining(post):
    """Check the two capacities and both modes on the synthetic T2, without saving it."""
    from dining import dining_valid
    from plan_quality import private_route

    brief = """Enveloppe extérieure : 9 m x 7,2 m.
Murs extérieurs : 25 cm. Cloisons : 10 cm.
Programme (surfaces utiles) :
- Entrée : 4 m²
- Séjour : 22 m²
- Cuisine : 8 m²
- Chambre : 12 m²
- Salle de bain : 5 m²
- WC : 1,5 m²
- Dégagement : 3,5 m²
Contraintes :
- Entrée au nord.
- Séjour au sud.
- Table à manger de {seats} places obligatoire."""

    for mode in ("standard", "balanced"):
        for seats in (4, 6):
            text = brief.format(seats=seats)
            parsed = (await post("/analyse", {"text": text, "lang": "fr"})).json()
            capacities = [r["seats"] for r in parsed["program"]["requirements"] if r["kind"] == "dining"]
            if capacities != [seats] or len(parsed["rooms"]) != 7:
                raise RuntimeError("Dining brief")
            request = dict(parsed["envelope"], text=text, lang="fr", rooms=parsed["rooms"],
                           engine="2.8", balanced=mode == "balanced")
            result = (await post("/feasibility", request)).json()
            ids = [v["id"] for v in result["variants"]]
            if (not result["feasible"] or not result["token"] or result.get("via_living")
                    or len(ids) != 3 or len(set(ids)) != 3 or not all(ids)):
                raise RuntimeError("Dining alternatives")
            for index, variant in enumerate(ids, 1):
                choice = dict(request, variant=variant, token=result["token"], confirmed=True)
                plan = (await post("/preview", choice)).json()
                if (plan["id"] != variant or plan.get("via_living") or plan.get("dining_seats") != seats
                        or (plan["width"], plan["depth"]) != (9, 7.2)
                        or not await asyncio.to_thread(dining_valid, plan)
                        or not await asyncio.to_thread(private_route, plan)):
                    raise RuntimeError("Dining preview")
                if index == 3:
                    data = (await post("/export/dxf", choice)).content
                    await asyncio.to_thread(_architecture_dxf, data, plan)
                    _architecture_pdf((await post("/export/pdf", choice)).content)
            log.info("SMK213 mode=%s seats=%d variants=3 route=direct dxf=mm pdf=A3 write=none", mode, seats)


async def verify_partition_excess(post):
    """Check the two-band bound and two independent edits without approving a drawing."""
    from decimal import Decimal

    text = """Enveloppe extérieure : 13 m x 8 m.
Murs extérieurs : 25 cm. Cloisons : 10 cm.
Programme (surfaces utiles) :
- Entrée : 5 m²
- Séjour : 26 m²
- Cuisine : 10 m²
- Chambre 1 : 13 m²
- Chambre 2 : 12 m²
- Salle de bain : 6 m²
- WC : 2 m²
- Dégagement : 7 m²
- Salle d'eau : 4 m²
Contraintes :
- Entrée au nord.
- Séjour au sud.
"""
    expected = dict(inside=93_750_000, required=4_500_000, partition_max=3_034_600, closed_max=3_913_700)
    trials = [{"partition": 0.16}, {"depth": 7.8}]
    for mode in ("standard", "balanced"):
        parsed = (await post("/analyse", {"text": text, "lang": "fr"})).json()
        request = dict(parsed["envelope"], text=text, lang="fr", rooms=parsed["rooms"],
                       engine="2.8", balanced=mode == "balanced")
        targets = {r["name"]: Decimal(str(r["area"])) for r in parsed["rooms"]}
        if (len(targets) != 9 or sum(targets.values()) != 85 or
                (request["width"], request["depth"], request["wall"], request["partition"]) != (13, 8, .25, .1)):
            raise RuntimeError("Two-bathroom brief")
        from partition_bounds import two_band_excess, trial_changes
        from plan_solver import expand
        rows, size = expand(parsed["rooms"]), (13000, 8000, 250, 100, 800)
        proof = two_band_excess(rows, size)
        if not proof or list(trial_changes(rows, size, proof)) != trials:
            raise RuntimeError("Partition bound or alternatives")
        for change in [{}, *trials]:
            report = (await post("/feasibility", dict(request, **change))).json()
            if not change:
                result = report["coordination"]
                if (result.get("distribution") != "service_gallery" or
                        any(result["two_band_bound"].get(k) != v for k, v in expected.items())):
                    raise RuntimeError("Unsupported distribution or inconsistent bound")
            ids = [v["id"] for v in report["variants"]]
            if (not report["feasible"] or not report["token"] or report["via_living"] or report.get("living_consent")
                    or len(ids) != 3 or len(set(ids)) != 3 or not all(ids)):
                raise RuntimeError("Adjusted footprint")
            for option in report["variants"]:
                if (len(option["cells"]) != 9 or {c["name"] for c in option["cells"]} != set(targets)
                        or any(i["id"] in ("NIGHT_ROUTE", "COMFORT_UNAVAILABLE", "DINING_MISSING")
                               for i in option["usage"]) or any(i["severity"] == "critical" for i in option["issues"])):
                    raise RuntimeError("Adjusted floor access")
                for cell in option["cells"]:
                    target = targets[cell["name"]]
                    # Only the public schedule is available, rounded to the nearest 0.01 m².
                    if (Decimal(str(cell["requested"])) != target or
                            abs(Decimal(str(cell["area"])) - target) > target * Decimal(".05") + Decimal(".005")):
                        raise RuntimeError("Adjusted room area")
        log.info("SMK214 mode=%s excess=verified trials=2 variants=3+3 route=direct write=none", mode)


def _verify_wc_square(plan):
    """Measure an 800 mm square directly in front of the bowl, independently of usage flags."""
    from shapely import Polygon, box

    wc, = [c for c in plan["cells"] if c["role"] == "wc"]
    corridor, = [c for c in plan["cells"] if c["role"] == "corridor"]
    fixture, = [o for o in plan["objects"] if o["cell"] == wc["number"] and o["kind"] == "toilet"]
    room = Polygon(wc["polygon"])
    bowl = Polygon(fixture["polygon"])
    x, y, r, t = bowl.bounds
    if not bowl.is_valid or not room.covers(bowl) or sorted((r - x, t - y)) != [390, 655]:
        raise RuntimeError("WC fitting")
    # The cistern backs onto the wall. Use the opposite short edge, even
    # for reflected or rotated rooms. Never count space behind the bowl.
    if r - x < t - y:
        if y != room.bounds[1] and t != room.bounds[3]:
            raise RuntimeError("WC back wall")
        left = (x + r) / 2 - 400
        bottom = t if y == room.bounds[1] else y - 800
    else:
        if x != room.bounds[0] and r != room.bounds[2]:
            raise RuntimeError("WC back wall")
        left = r if x == room.bounds[0] else x - 800
        bottom = (y + t) / 2 - 400
    zone = box(left, bottom, left + 800, bottom + 800)
    if (not room.covers(zone) or any(zone.intersection(Polygon(o["polygon"])).area for o in plan["objects"])):
        raise RuntimeError("WC use zone")
    door, = [o for o in plan["openings"] if o["kind"] == "door"
             and {o["a"], o["b"]} == {wc["number"], corridor["number"]}]
    x, y, r, t = door["box"]
    if not 800 <= door["clear"] <= max(r - x, t - y) - 2 * 50:
        raise RuntimeError("WC clear passage")
    if not door["sliding"] and not door["swing"]:
        raise RuntimeError("WC door movement missing")
    for opening in plan["openings"]:
        if opening.get("swing"):
            sweep = Polygon(opening["swing"])
            if not sweep.is_valid or sweep.area <= 0 or zone.intersection(sweep).area:
                raise RuntimeError("WC door sweep")
            if opening is door and door.get("folding") and sweep.distance(zone) < 50:
                raise RuntimeError("WC folding clearance")


def _layout_footprint(plan):
    """Canonicalise actual room contours without relying on the solver or IDs."""
    from shapely import Polygon

    width, depth = (round(plan[key] * 1000) for key in ("width", "depth"))

    def contour(points, flip_x, flip_y):
        room = Polygon([(width - x if flip_x else x, depth - y if flip_y else y) for x, y in points])
        if not room.is_valid or room.area <= 0:
            raise RuntimeError("Invalid preview contour")
        # Start at a corner before dropping redundant vertices on straight edges.
        return tuple(room.normalize().simplify(0).exterior.coords)

    # Reflect the entire apartment together. Renaming two bedrooms, changing
    # the drawing order or moving furniture cannot create another footprint.
    return min(tuple(sorted((cell["role"], contour(cell["polygon"], fx, fy)) for cell in plan["cells"]))
               for fx in (False, True) for fy in (False, True))


def _circulation_network(plan):
    """Measure direct links from the preview itself, independently of the ranker.

    A link joins two uses, irrespective of door position, room numbering or
    reflection. Adjacent open segments count once and must individually
    provide 800 mm clear. Outside is the endpoint numbered zero.
    """
    roles = {c["number"]: c["role"] for c in plan["cells"]}
    roles[0] = "outside"
    return frozenset(
        (op["kind"], *sorted((roles[op["a"]], roles[op["b"]])))
        for op in plan["openings"]
        if op["kind"] in ("door", "open") and op["clear"] >= 800
    )


def _checked_passages(plan):
    """Ignore door style and require the actual 800 mm approach on both sides."""
    from plan_circulation import walkable
    expected = frozenset((a, b) for _, a, b in _circulation_network(plan) if "outside" not in (a, b))
    if walkable(plan) != expected:
        raise RuntimeError("Obstructed direct passage")
    return expected


def joint_obstacle(plan, role):
    """Synthetic single-bedroom T2. Place a pair so that neither move alone suffices."""
    from shapely import Polygon, box
    from repair_agents import translated_fixture

    room, = (c for c in plan["cells"] if c["role"] == role)
    floor = Polygon(room["polygon"])
    window, = (box(*o["box"]) for o in plan["openings"]
               if o["kind"] == "window" and o["a"] == room["number"])

    def shift(p, kind, delta):
        index, item = next((i, o) for i, o in enumerate(p["objects"], 1)
                           if o["kind"] == kind and o["cell"] == room["number"])
        dx, dy = delta(Polygon(item["polygon"]))
        return translated_fixture(p, index, round(dx), round(dy))

    if role == "bath":
        draft = shift(plan, "shower", lambda s: (window.centroid.x-s.centroid.x, 0))
        draft = shift(draft, "basin", lambda s: (floor.bounds[2]-s.bounds[2], floor.centroid.y-s.centroid.y))
    elif role == "bedroom":
        draft = shift(plan, "wardrobe", lambda s: (window.centroid.x-s.centroid.x, floor.bounds[3]-s.bounds[3]))
        draft = shift(draft, "bed", lambda s: (0, floor.bounds[1]-s.bounds[1]))
    else:
        raise ValueError("Unexpected fixture room")
    draft.pop("coordination", None)
    return draft


def replay_coordination(plan, rules):
    """Synthetic T2 fixture only. Not an API or a generator input.

    The cupboard crosses the window and the bed obstructs the doorway.
    Use the real CAD translation, conflict search and final validation.
    """
    from architectural_coordinator import coordinate
    from repair_agents import translated_fixture

    def move(p, kind, dx, dy):
        room = next(c["number"] for c in p["cells"] if c["role"] == "bedroom")
        index = next(i for i, o in enumerate(p["objects"], 1) if o["cell"] == room and o["kind"] == kind)
        return translated_fixture(p, index, dx, dy)

    first = move(plan, "wardrobe", -1900, 3135)
    draft = move(first, "bed", -1060, -1610)
    draft.pop("coordination", None)
    result = coordinate(draft, rules)
    journal = result.analysis
    dead = [e for e in journal["events"] if e.get("reason") == "DEAD_END"]
    if (not result.plan or not journal["checked"] or not dead
            or dead[0]["restored"] != journal["source_revision"]
            or sum(e["action"] == "COMMIT" for e in journal["events"]) < 2
            or any(t["severity"] == "CRITICAL" and t["status"] != "RESOLVED" for t in journal["tickets"])):
        raise RuntimeError("Incomplete coordination rollback")
    return draft, result


def verify_habitat(mode, plans_checked, adjusted):
    """Small synthetic exercises in addition to the existing 16-case preflight."""
    from architecture_brief import interpret
    from architecture_engine import evaluate
    from plan_quality import audit
    from plan_revision import revise
    from plan_circulation import links

    def proposals(file):
        text = (Path(__file__).parent / "tests" / file).read_text(encoding="utf-8")
        data = interpret(text)
        result, plans = evaluate(text, data["rooms"], data["envelope"], balanced=mode == "balanced")
        if not result["feasible"] or not plans:
            raise RuntimeError("Missing residential proposal")
        return text, plans

    _, villas = proposals("villa_p10.txt")
    if (len(villas) != 3 or len(set(map(links, villas))) != 3 or
            any(not p["courtyard"] or any(o["box"][0] == 0 or o["box"][2] == 12000
                                          for o in p["openings"] if o["kind"] != "open") for p in villas)):
        raise RuntimeError("Courtyard access or party wall")
    text, studios = proposals("studio.txt")
    source = studios[0]
    for i, instruction in enumerate(("Transfère 0,10 m² de la cuisine au séjour",
                                     "Agrandis-le encore de 0,05 m²"), 1):
        body = dict(lang="fr", instruction=instruction, lock_envelope=True, protect_initial=True,
                    protected_minima={}, locked_rooms=[4] if i == 1 else [])
        report, revised = revise(source, "a"*64, text, body)
        if (not report["token"] or not revised or revised[0]["revision"]["locked_rooms"] != [4]
                or revised[0]["revision"]["number"] != i or revised[0]["cells"][3] != studios[0]["cells"][3]
                or any(e["severity"] == "critical" for e in audit(revised[0]))):
            raise RuntimeError("Conversational revision or lock")
        source = revised[0]
    area_delta = source["cells"][1]["area_mm2"] - studios[0]["cells"][1]["area_mm2"]
    if abs(area_delta - 150000) > 5000 or not adjusted or plans_checked != 39:
        raise RuntimeError("Residential study verification")
    log.info("SMK220 mode=%s studied=%d privacy_moves=%d patio=3 routes=3 blind_sides=2 "
             "turns=2 protected=1 delta_mm2=%d write=none", mode, plans_checked, adjusted, area_delta)


def verify_circulation(*, coordination=False):
    """Synthetic cases only. Keep unavailable trios separate from deliberate refusals."""
    import json
    from itertools import combinations

    from architecture_engine import evaluate
    from brief_interpreter import analyse
    from dining import dining_valid
    from plan_diversity import Allocation
    from plan_quality import audit, private_route

    cases = json.loads(Path(__file__).with_name("tests").joinpath("circulation.json").read_text(encoding="utf-8"))
    for mode in ("standard", "balanced"):
        trios = distinct = refusals = missing = 0
        repaired = tested = limited = galleries = 0
        studied = adjusted = 0
        for expected, text, width, depth in cases:
            parsed = analyse(text, "fr")
            env = dict(width=width, depth=depth, wall=.25, partition=.1, min_door=.8)
            if expected == "plan" and any(parsed["envelope"][key] != env[key] for key in ("width", "depth")):
                raise RuntimeError("Envelope mismatch")
            report, plans = evaluate(text, parsed["rooms"], env, "fr", balanced=mode == "balanced")
            if not plans:
                if not report["issues"]:
                    raise RuntimeError("Unexplained refusal")
                if expected == "refus":
                    refusals += 1
                else:
                    missing += 1
                    if coordination and report["coordination"]["outcome"] == "MODEL_LIMIT":
                        limited += 1
                continue
            if expected != "plan" or len(plans) != 3 or report.get("via_living"):
                raise RuntimeError("Unexpected apartment series")
            if coordination and not trios:
                from architecture_brief import interpret
                # This fixture needs the bed to obstruct its original doorway.
                # A privacy move may have already freed it. Check the displaced
                # pair on those plans too, without requiring an artificial dead end.
                fixture = next(p for p in plans if not p["coordination"].get("privacy_adjustment"))
                rules = interpret(text)["program"]["requirements"]
                from architectural_coordinator import coordinate
                for option in plans:
                    if option["coordination"].get("privacy_adjustment"):
                        repaired_pair = coordinate(joint_obstacle(option, "bedroom"), rules)
                        if not repaired_pair.plan or not repaired_pair.analysis["checked"]:
                            raise RuntimeError("Unverified shifted bedroom")
                _, proof = replay_coordination(fixture, rules)
                log.info("SMK218 mode=%s fixture=rollback attempts=%d rollbacks=%d solutions=%d checked=yes write=none",
                         mode, proof.analysis["attempts"], proof.analysis["rollbacks"], proof.analysis["solutions"])
                for role in ("bath", "bedroom"):
                    result = coordinate(joint_obstacle(fixture, role), rules)
                    if not result.plan or not result.analysis["checked"] or not any(
                            e["action"] == "COMMIT" and e.get("method") == "JOINT"
                            and len(e["object_indices"]) == 2 for e in result.analysis["events"]):
                        raise RuntimeError("Missing simultaneous correction")
                log.info("SMK219 mode=%s joint=2 checked=yes write=none", mode)
            networks = set()
            for plan in plans:
                if audit(plan) or not private_route(plan) or not dining_valid(plan):
                    raise RuntimeError("Apartment quality")
                if not any(item["kind"] == "fridge" for item in plan["objects"]):
                    raise RuntimeError("Missing fridge")
                _verify_wc_square(plan)
                networks.add(_checked_passages(plan))
                if coordination:
                    journal = plan["coordination"]
                    if not journal["checked"] or any(t["severity"] == "CRITICAL" and t["status"] != "RESOLVED"
                                                    for t in journal["tickets"]):
                        raise RuntimeError("Unchecked repair")
                    study = plan["comfort_study"]
                    if not study["daylight"] or not study["through_air"] or study["version"] != 1:
                        raise RuntimeError("Comfort study incomplete")
                    studied += 1
                    if move := journal.get("privacy_adjustment"):
                        if (not move["checked"] or move["revision"] != journal["model_revision"]
                                or len(move["after"]) >= len(move["before"]) or move["after"] != study["exposed"]):
                            raise RuntimeError("Door not verified")
                        adjusted += 1
                    repaired += sum(t["status"] == "RESOLVED" for t in journal["tickets"])
                    # Exercise the first trio and every new gallery variant in both formats.
                    gallery = plan.get("distribution") == "service_gallery"
                    if not trios or gallery:
                        import architecture_files
                        _architecture_pdf(architecture_files.pdf(plan))
                        _architecture_dxf(architecture_files.dxf(plan), plan)
                        tested += 2
                    if gallery:
                        if (len(plan["cells"]) != len(parsed["rooms"]) or
                                sum(c["role"] == "bath" for c in plan["cells"]) != 2 or
                                sum(o["kind"] == "shower" for o in plan["objects"]) != 2 or
                                sum(o["kind"] == "basin" for o in plan["objects"]) != 2 or
                                any(plan["envelope"][k] != v for k, v in env.items())):
                            raise RuntimeError("Modified gallery programme")
                        galleries += 1
            if min(a.distance(b) for a, b in combinations(map(Allocation, plans), 2)) < .10:
                raise RuntimeError("Insufficient layout variation")
            trios += 1
            distinct += len(networks) == 3
        log.info("SMK217 mode=%s cases=%d trios=%d distinct=%d expected_refusals=%d missing=%d write=none",
                 mode, len(cases), trios, distinct, refusals, missing)
        if coordination:
            if missing or not repaired or galleries != 3 or tested != 12 or refusals != 3:
                raise RuntimeError("Missing diagnosis or trace")
            verify_habitat(mode, studied, adjusted)
            log.info("SMK219 mode=%s gallery=%d cases=%d trios=%d distinct=%d refusals=%d limited=%d resolved=%d exports=%d write=none",
                     mode, galleries, len(cases), trios, distinct, refusals, limited, repaired, tested)
        if not trios or distinct != trios or missing:
            raise RuntimeError("Circulation regression")


async def verify_wc(post):
    """Probe the two canonical briefs and all variants without saving a drawing."""
    from itertools import combinations
    from plan_diversity import Allocation
    from plan_quality import private_route

    briefs = [
        ("T2", 9, 7.2, [("Entrée", 4), ("Séjour", 22), ("Cuisine", 8), ("Chambre", 12),
                        ("Salle de bain", 5), ("WC", 1.5), ("Dégagement", 3.5)]),
        ("T3", 12, 7.8, [("Entrée", 5), ("Séjour", 26), ("Cuisine", 10), ("Chambre 1", 13),
                         ("Chambre 2", 12), ("Salle de bain", 6), ("WC", 2), ("Dégagement", 7)]),
    ]
    for name, width, depth, rooms in briefs:
        text = (f"Enveloppe extérieure : {width} m x {depth} m.\n"
                "Murs extérieurs : 25 cm. Cloisons : 10 cm.\nProgramme (surfaces utiles) :\n"
                + "".join(f"- {room} : {area} m²\n" for room, area in rooms)
                + "Contraintes :\n- Entrée au nord.\n- Séjour au sud.\n")
        parsed = (await post("/analyse", {"text": text, "lang": "fr"})).json()
        if [(r["name"], float(r["area"])) for r in parsed["rooms"]] != rooms:
            raise RuntimeError("WC brief")
        for mode in ("standard", "balanced"):
            request = dict(parsed["envelope"], text=text, lang="fr", rooms=parsed["rooms"],
                           engine="2.8", balanced=mode == "balanced")
            report = (await post("/feasibility", request)).json()
            ids = [v["id"] for v in report["variants"]]
            if (not report["feasible"] or not report["token"] or report.get("via_living")
                    or len(ids) != 3 or len(set(ids)) != 3 or not all(ids)):
                raise RuntimeError("WC alternatives")
            footprints = set()
            networks = set()
            allocations = []
            for variant in ids:
                choice = dict(request, variant=variant, token=report["token"], confirmed=True)
                plan = (await post("/preview", choice)).json()
                if (plan["id"] != variant or plan.get("via_living")
                        or (plan["width"], plan["depth"]) != (width, depth)
                        or not await asyncio.to_thread(private_route, plan)):
                    raise RuntimeError("WC preview")
                await asyncio.to_thread(_verify_wc_square, plan)
                footprints.add(await asyncio.to_thread(_layout_footprint, plan))
                networks.add(await asyncio.to_thread(_checked_passages, plan))
                allocations.append(await asyncio.to_thread(Allocation, plan))
                if variant == ids[0]:
                    await asyncio.to_thread(_architecture_dxf, (await post("/export/dxf", choice)).content, plan)
            log.info("SMK215 mode=%s brief=%s variants=3 zone=800x800 overlap=0 route=direct dxf=mm write=none",
                     mode, name)
            if len(footprints) != 3:
                raise RuntimeError("Duplicate or mirrored preview layouts")
            minimum = min(a.distance(b) for a, b in combinations(allocations, 2))
            if minimum < .10:
                raise RuntimeError("Closely spaced preview layouts")
            log.info("SMK216 mode=%s brief=%s variants=3 distinct=3 mirrors=0 write=none min_pct=%.2f",
                     mode, name, minimum * 100)
            if len(networks) != 3:
                raise RuntimeError("Repeated circulation")
            log.info("SMK217 mode=%s brief=%s variants=3 networks=%d write=none",
                     mode, name, len(networks))


async def verify_revisions(plan, text):
    """Use the revision service in memory. Run after authentication without saving a drawing."""
    from architecture_engine import digest
    from space_program import Revision, RevisionChoice, revision_candidates, chosen_revision, render_plan

    study = {"text": text}
    original = digest(plan)
    bedroom = next(c for c in plan["cells"] if c["role"] == "bedroom" and "2" in c["name"])
    others = [c["number"] for c in plan["cells"] if c["role"] == "bedroom" and c != bedroom]
    blocked = Revision(source_id=original, instruction="Ajoute une fenêtre dans la chambre 2.",
                       locked_rooms=others, lock_envelope=True)
    rejected, options = await asyncio.to_thread(revision_candidates, study, plan, blocked)
    if options or rejected["issues"][0]["id"] != "SHELL":
        raise RuntimeError("Architecture revision lock")

    async def first(parent, request, *, accept=False):
        report, _ = await asyncio.to_thread(revision_candidates, study, parent, request)
        if not report["feasible"]:
            raise RuntimeError("Architecture revision unavailable")
        choice = RevisionChoice(**request.model_dump(), variant=report["variants"][0]["id"],
                                token=report["token"], confirmed=True, accept_tradeoffs=accept)
        return await asyncio.to_thread(chosen_revision, study, parent, choice)

    window = await first(plan, blocked.model_copy(update={"lock_envelope": False}))
    count = lambda p: sum(o["kind"] == "window" and o["a"] == bedroom["number"] for o in p["openings"])
    if count(window) != count(plan)+1:
        raise RuntimeError("Architecture window")
    child = await first(window, Revision(source_id=digest(window), locked_rooms=others+[bedroom["number"]],
                        lock_envelope=True, instruction="Agrandis le salon de 2 m² sans modifier la surface totale."), accept=True)
    living = lambda p: next(c["area_mm2"] for c in p["cells"] if c["role"] == "living")
    if (digest(plan) != original or child["revision"]["number"] != 2 or child["area"] != plan["area"]
            or abs(living(child)-living(plan)-2000000) > 5000 or count(child) != count(window)
            or window["geometry"]["walls"] != child["geometry"]["walls"]):
        raise RuntimeError("Architecture revision mismatch")
    await asyncio.to_thread(_architecture_dxf, (await render_plan(child, {}, "dxf", "fr")).body, child)
    _architecture_pdf((await render_plan(child, {}, "pdf", "fr")).body)
    log.info("SMK28 revisions=ok lock=ok window=ok lounge=+2m2 original=intact layout=A3 dxf=mm pdf=A3 write=none")


async def verify_architecture(post, get, path, history):
    """Exercise the same approval sequence as the UI. Never save or log its token."""
    from math import isfinite
    from plan_quality import audit

    for filename, net, count, width, depth in (
            ("studio.txt", 30, 4, 7, 5),
            ("appartement_76.txt", 76, 8, 11, 8),
            ("appartement_b.txt", 100, 9, 13, 8.5),
            ("verification_a.txt", 32.7, 4, 7.3, 5.2),
            ("verification_b.txt", 80.5, 8, 11.4, 8.2)):
        text = Path(__file__).with_name("tests").joinpath(filename).read_text(encoding="utf-8")
        parsed = (await post("/analyse", {"text": text, "lang": "fr"})).json()
        rooms, envelope = parsed["rooms"], parsed["envelope"]
        if ((envelope["width"], envelope["depth"]) != (width, depth) or len(rooms) != count
                or round(sum(c["area"] * c["count"] for c in rooms), 2) != net):
            raise RuntimeError("Architecture analysis")
        request = dict(envelope, lang="fr", text=text, rooms=rooms,
                       min_door=envelope.get("min_door", .8), engine="2.8")
        result = (await post("/feasibility", request)).json()
        if (not result["feasible"] or not result["token"] or not result["variants"]
                or any(i["severity"] == "critical" for i in result["issues"])):
            raise RuntimeError("Architecture feasibility")
        variant = result["variants"][0]
        if not variant["id"] or not isfinite(variant["score"]) or len(variant["cells"]) != count:
            raise RuntimeError("Architecture variant")
        accepted = dict(request, token=result["token"], variant=variant["id"], confirmed=True)
        plan = (await post("/preview", accepted)).json()
        if (plan.get("kind") != "architecture" or plan["id"] != variant["id"]
                or not plan["requirements"] or any(r["status"] != "applied" for r in plan["requirements"])
                or (plan["width"], plan["depth"]) != (width, depth)
                or len(plan["cells"]) != count or plan["area"] != variant["area"]
                or {c["name"]: c["area"] for c in rooms} != {c["name"]: c["requested"] for c in plan["cells"]}
                or any(issue["severity"] == "critical" for issue in audit(plan))):
            raise RuntimeError("Architecture preview")
        workspace = plan.pop("workspace")
        if (not workspace["scene"] or not workspace["scene"]["elements"]
                or any(item["id"] == "FITTING_ACCESS" or item["severity"] == "critical"
                       for item in workspace["comfort"])):
            raise RuntimeError("Room use or 3D preview")
        if filename == "appartement_76.txt":
            from shapely import Polygon
            furniture = {o["kind"]:Polygon(o["polygon"]) for o in plan["objects"] if o["cell"]==5}
            if furniture["bed"].distance(furniture["wardrobe"]) < 800:
                raise RuntimeError("Wardrobe access")
            log.info("SMK211 bedroom=clear wardrobe=800mm preview=3D")
        dxf = (await post("/export/dxf", accepted)).content
        await asyncio.to_thread(_architecture_dxf, dxf, plan)
        _architecture_pdf((await post("/export/pdf", accepted)).content)
        from PIL import Image
        with Image.open(BytesIO((await post("/export/png", accepted)).content)) as raster:
            if raster.format != "PNG" or raster.width <= raster.height:
                raise RuntimeError("Architecture image")
            raster.verify()
        if history != await get(path + "/history"):
            raise RuntimeError("Architecture history changed")
        log.info("SMK28 brief=%gm2 rooms=%d analysis=ok feasibility=ok geometry=ok dxf=mm pdf=A3 write=none png=ok variants=%d",
                 net, count, len(result["variants"]))
        if filename == "appartement_b.txt":
            await verify_revisions(plan, text)
    for change, reason in (({"depth": 3}, "CAPACITY"), ({"wall": None}, "MISSING")):
        rejected = (await post("/feasibility", {**request, **change})).json()
        if (rejected["feasible"] or rejected["token"] or rejected["variants"]
                or reason not in {issue["id"] for issue in rejected["issues"]}):
            raise RuntimeError("Architecture guard")
    log.info("SMK28 impossible=blocked missing=blocked write=none")


async def verify_v29(post):
    """Fictional UI examples only. Read-only checks on the actual ASGI routes."""
    import json
    from fastapi import HTTPException
    from architecture_engine import digest
    from plan_quality import audit
    from space_program import Revision, RevisionChoice, revision_candidates, chosen_revision, render_plan

    files = Path(__file__).with_name("tests")
    examples = json.loads((files/"design29.json").read_text(encoding="utf-8"))
    missing = examples.pop("dialogue")
    initial = (await post("/analyse", dict(text=missing))).json()
    reply = (await post("/dialogue", dict(text=missing, reply="Cloisons 10 cm", lang="fr"))).json()
    levels = (await post("/analyse", dict(text=examples.pop("levels")))).json()
    if (not initial["dialogue"]["questions"] or reply["envelope"]["partition"] != .1
            or len(reply["rooms"]) != 4 or len(levels["dialogue"]["levels"]) != 2):
        raise RuntimeError("Incomplete dialogue")
    for name, text in [*examples.items(), ("flat", (files/"appartement_b.txt").read_text(encoding="utf-8"))]:
        parsed = (await post("/analyse", dict(text=text, lang="fr"))).json()
        request = dict(parsed["envelope"], rooms=parsed["rooms"], engine="2.8", lang="fr", text=text, balanced=True)
        report = (await post("/feasibility", request)).json()
        variants = report["variants"]
        if (not report["feasible"] or len({p["id"] for p in variants}) < (3 if name == "flat" else 2)
                or not all(len(p["metrics"]) == 5 for p in variants)):
            raise RuntimeError("V2.9 alternatives "+name)
        selected_id = variants[2 if name == "flat" else 0]["id"]
        plan = (await post("/preview", dict(request, variant=selected_id, token=report["token"], confirmed=True))).json()
        if (plan["id"] != selected_id or any(i["severity"] == "critical" for i in audit(plan))
                or (name != "flat" and not plan.get("extended"))):
            raise RuntimeError("V2.9 geometry "+name)
        await asyncio.to_thread(_architecture_dxf, (await render_plan(plan, {}, "dxf", "fr")).body, plan)
        _architecture_pdf((await render_plan(plan, {}, "pdf", "fr")).body)
        log.info("SMK29 example=%s variants=%d geometry=ok dxf=mm pdf=A3", name, len(variants))
        if name != "flat":
            continue
        study = {"text": text}
        plan.pop("workspace")
        change = Revision(source_id=digest(plan), locked_rooms=[], lock_envelope=True, protect_initial=True,
                          instruction="Déplace la cuisine près de l’entrée, agrandis la chambre parentale de 3 m², "
                                      "ajoute un dressing et conserve le salon ainsi que les murs extérieurs.")
        if (await asyncio.to_thread(revision_candidates, study, plan, change))[1]:
            raise RuntimeError("V2.9 initial limits")
        change = change.model_copy(update={"protect_initial": False})
        report, options = await asyncio.to_thread(revision_candidates, study, plan, change)
        choice = RevisionChoice(**change.model_dump(), variant=options[0]["id"], token=report["token"], confirmed=True)
        try:
            await asyncio.to_thread(chosen_revision, study, plan, choice)
        except HTTPException as exc:
            if exc.status_code != 422:
                raise
        else:
            raise RuntimeError("V2.9 consent")
        child = await asyncio.to_thread(chosen_revision, study, plan, choice.model_copy(update={"accept_tradeoffs": True}))
        if (digest(plan) != change.source_id or not child["revision"]["tradeoffs"]
                or child["geometry"]["walls"] != plan["geometry"]["walls"]):
            raise RuntimeError("V2.9 invalid changes")
        await asyncio.to_thread(_architecture_dxf, (await render_plan(child, {}, "dxf", "fr")).body, child)
    log.info("SMK29 dialogue=ok variants=3 revisions=ok consent=ok extended=6 levels=program write=none")


async def verify_direct(post, text, base):
    """Use a supplied fixture without creating a version on the live project."""
    from io import StringIO
    import ezdxf
    from base64 import b64encode
    from architecture_engine import digest
    from space_program import Revision, revision_candidates, render_plan

    command = Revision(source_id=digest(base), protect_initial=True, locked_rooms=[], lock_envelope=False,
                       instruction="Cloison 6/5 +20 mm, Porte 1 +100 mm, Fenêtre 2 -100 mm")
    args = {"text":text}, base
    report, options = await asyncio.to_thread(revision_candidates, *args, command)
    if not report["feasible"] or len(options)!=1:
        raise RuntimeError("Handle motion")
    child = options[0]
    before, after = base["geometry"], child["geometry"]
    # Façade segments change around the shifted openings. Check the actual offsets
    # and unchanged overall footprint, not equality of the old cut-outs.
    def openings(plan):
        return [o["box"] for o in plan["openings"] if o["kind"] != "open"]
    initial, moved = openings(base), openings(child)
    if (any(before[k] == after[k] for k in ("doors", "windows", "partitions", "walls"))
            or base["envelope"] != child["envelope"] or digest(base) != command.source_id
            or len(initial) != len(moved) or len(initial) < 2
            or any(moved[i] != [v + delta if j % 2 == 0 else v for j, v in enumerate(initial[i])]
                   for i, delta in enumerate((100, -100)))):
        raise RuntimeError("Unverified motion")
    if (await asyncio.to_thread(revision_candidates, *args, command.model_copy(update={"locked_rooms":[5]})))[1]:
        raise RuntimeError("Room lock")
    raw = (await render_plan(child, {}, "dxf", "fr")).body
    await asyncio.to_thread(_architecture_dxf, raw, child)
    transfer = dict(file_b64=b64encode(raw).decode("ascii"),changes=[dict(number=1,name="Hall")])
    report = (await post("/cad/review", transfer)).json()
    data = (await post("/cad/export",dict(transfer,token=report["token"],confirmed=True))).content

    def features(payload):
        drawing = ezdxf.read(StringIO(payload.decode("utf-8")))
        model = drawing.modelspace()
        return (sorted(round(d.get_measurement(), 3) for d in model.query("DIMENSION")),
                len(model.query('INSERT[layer=="SMK-MOBILIER"]')),
                len(model.query('INSERT[layer=="SMK-SANITAIRES"]')))
    old = await asyncio.to_thread(features, raw)
    if not all(old) or old!=await asyncio.to_thread(features, data):
        raise RuntimeError("CAD feature loss")
    log.info("SMK211 edit=3 lock=ok cad=verified dimensions=%d inserts=%d",len(old[0]),old[1]+old[2])


async def verify_v210(post):
    """Real preview routes on anonymous fixtures. No project or drawing writes."""
    from base64 import b64encode
    import cad_input
    import levels
    from architecture_engine import digest
    from space_program import Revision, revision_candidates, render_plan

    files = Path(__file__).with_name("tests")
    text = (files/"appartement_b.txt").read_text(encoding="utf8")
    parsed = (await post("/analyse", dict(text=text))).json()
    body = dict(parsed["envelope"], text=text, rooms=parsed["rooms"], balanced=True, engine="2.8")
    report = (await post("/feasibility", body)).json()
    accepted = dict(body, token=report["token"], variant=report["variants"][0]["id"], confirmed=True)
    base = (await post("/preview", accepted)).json()
    base.pop("workspace")
    items = [o["kind"] for o in base["objects"]]
    if (items.count("dining_chair") != 4 or "fridge" not in items or "dining_table" not in items
            or not any(o.get("folding") and o["clear"] >= 800 for o in base["openings"])):
        raise RuntimeError("T4 fittings")
    log.info("SMK212 furniture=verified wc=800mm")
    await verify_direct(post, text, base)
    request = Revision(source_id=digest(base), locked_rooms=[], lock_envelope=True,
                       instruction="Déplace la cuisine près du jardin au sud, agrandis le salon de 4 m², "
                                   "transforme la chambre 3 en bureau et conserve les murs extérieurs.")
    report, children = await asyncio.to_thread(revision_candidates, {"text":text}, base, request)
    child = children[0]
    if (not report["feasible"] or not child["revision"]["tradeoffs"] or digest(base) != request.source_id
            or not any(c["role"]=="office" for c in child["cells"])
            or child["geometry"]["walls"] != base["geometry"]["walls"]):
        raise RuntimeError("V2.10 revision")
    dxf = (await render_plan(child, {}, "dxf", "fr")).body
    await asyncio.to_thread(_architecture_dxf, dxf, child)
    if b"IFCSPACE(" not in (await post("/export/ifc", accepted)).content:
        raise RuntimeError("V2.10 spaces")
    log.info("SMK210 revision=ok kitchen=south office=ok shell=locked dxf=ok")

    for top in (1,2):
        request = dict(text=(files/f"levels{top}.txt").read_text(encoding="utf8"), compact=top == 2)
        check = (await post("/levels/review", request)).json()
        if not check["feasible"] or any("geometry" in level for level in check["floors"]):
            raise RuntimeError("V2.10 stack review")
        accepted = dict(request, token=check["token"], confirmed=True)
        preview = (await post("/levels/preview", accepted)).json()
        quantities = preview["scene"]["quantities"]
        if quantities["stairs"] != top or not quantities["wall_m3"] or not quantities["slab_m2"]:
            raise RuntimeError("Missing model quantities")
        plans = preview["floors"]
        if top == 2:
            if any(p["level"]["landing_depth_mm"] != 1000 for p in plans):
                raise RuntimeError("R+2 distribution")
            log.info("SMK212 compact=verified landing=1000mm")
        if len(plans) != top+1 or not await asyncio.to_thread(levels.aligned, plans):
            raise RuntimeError("V2.10 alignment")
        for n, plan in enumerate(plans):
            payload = dict(accepted,index=n)
            raw = (await post("/levels/export/dxf", payload)).content
            await asyncio.to_thread(_architecture_dxf, raw, plan)
            _architecture_pdf((await post("/levels/export/pdf", payload)).content)
        ifc = (await post("/levels/export/ifc", dict(accepted,index=0))).content
        if (ifc.count(b"=IFCBUILDINGSTOREY(") != top+1 or not ifc.endswith(b"END-ISO-10303-21;\n")
                or ifc.count(b"=IFCSPACE(") != sum(len(p["cells"])-1 for p in plans)):
            raise RuntimeError("V2.10 IFC stack")
        for kind, count in (("WINDOW", quantities["windows"]), ("DOOR", quantities["doors"]),
                            ("STAIRFLIGHT", 2*top), ("SLAB", 2*top+1), ("SPACE", quantities["spaces"])):
            if ifc.count(b"=IFC"+kind.encode()+b"(") != count:
                raise RuntimeError("Incorrect IFC totals")
        if not all(tag in ifc for tag in (b"=IFCWALL(", b"=IFCOPENINGELEMENT(", b"=IFCRELVOIDSELEMENT(")):
            raise RuntimeError("Missing openings")
        log.info("SMK211 bim=verified storeys=%d doors=%d windows=%d flights=%d",
                 top+1, quantities["doors"], quantities["windows"], 2*top)
        log.info("SMK210 storeys=%d align=ok stair=ok dxf=mm pdf=A3 ifc=ok", top+1)

    import cad_review
    raw = await asyncio.to_thread(cad_review.example, "fr")
    changes = [dict(number=1, name="Atelier modifié", edge="east", offset_mm=100)]
    edit = dict(file_b64=b64encode(raw).decode("ascii"), changes=changes, dimension_rooms=True)
    suggestion = (await post("/cad/review", edit)).json()
    revised = (await post("/cad/export", dict(edit, token=suggestion["token"], confirmed=True))).content
    inspected = cad_input.read(revised, "fr")
    if len(inspected["extras"]["dimensions"]) != 4:
        raise RuntimeError("Missing recalculated measurements")
    zones = inspected["cells"]
    if (zones[0]["name"] != "Atelier modifié" or [c["original_area"] for c in zones] != [16,15.2]
            or cad_input.read(raw, "fr")["cells"][0]["original_area"] != 15.6):
        raise RuntimeError("V2.10 DXF edit")
    log.info("SMK210 dxf=imported partition=100mm reimport=ok original=intact external=none write=none")


async def design(api, auth, other, get, project):
    """Staging data is read only. Editing variants is exercised on the isolated server."""
    root = "org/projects/" + project["id"]
    path = root + "/design"
    for route in (path + "/history", path + "/cad/example", root + "/archicad", root + "/archicad/kit",
                  "org/studio/readiness", "org/studio/archives", "org/studio/word-tags.docx"):
        for headers in ({}, other):
            if (await api.get(route, headers=headers)).status_code != 401:
                raise RuntimeError("Studio access")
    ready = await get("org/studio/readiness")
    if (ready["drive"]["linked"] or ready["mail"]["delivery"] or ready["site"]["total"] != 11
            or ready["word"]["tags"] != 10 or ready["mail"]["mode"] != "preview"):
        raise RuntimeError("Readiness")
    inventory = await get("org/studio/archives")
    if inventory["offsite"]["enabled"] or any(set(row) != {"day", "bytes", "verified_at"}
                                              for row in inventory["items"]):
        raise RuntimeError("Archive exposure")
    log.info("SMK26 readiness=ok finance-linked=%s address=%s ice=%s templates=%s archives=%d offsite=off",
             ready["finance"]["linked"], ready["finance"].get("address"), ready["finance"].get("ice"),
             ready["word"]["saved"], len(inventory["items"]))
    for url, entry, expected in [
            ("org/studio/word-tags.docx", "word/document.xml", b"{{honoraires}}"),
            (root + "/archicad/kit", "SMK-Archicad.py", b"127.0.0.1")]:
        downloaded = (await api.get(url, headers=auth)).raise_for_status().content
        with ZipFile(BytesIO(downloaded)) as data:
            if (data.testzip() or expected not in data.read(entry)
                    or entry.endswith(".py") and b"--check" not in data.read(entry)):
                raise RuntimeError("Invalid kit")
    history = await get(path + "/history")
    await get(root + "/archicad")

    async def post(route, body):
        return (await api.post(path + route, headers=auth, json=body)).raise_for_status()

    if os.getenv("SMK_PREVIEW_SUITE") == "circulation":
        await verify_wc(post)
        await asyncio.to_thread(verify_circulation)
        if history != await get(path + "/history"):
            raise RuntimeError("Architecture history changed")
        log.info("SMK217 history=unchanged")
        return

    await verify_studio(post, get, path, history)
    try:
        await verify_architecture(post, get, path, history)
        await verify_v29(post)
        await verify_v210(post)
        await verify_dining(post)
        await verify_partition_excess(post)
        await verify_wc(post)
        import plan_trials
        results = await asyncio.to_thread(plan_trials.run)
        totals = [sum(row["ok"] for key, row in results.items() if key.startswith(tag)) for tag in "ABP"]
        if totals != [15, 20, 30]:
            raise RuntimeError("SMK212 benchmark")
        log.info("SMK212 benchmark=verified audit=%d additional=%d clauses=%d write=none", *totals)
    except Exception as error:
        log.error("SMK210 architecture=failed kind=%s", type(error).__name__)
        raise
    apartment = Path(__file__).with_name("tests").joinpath("appartement_b.txt").read_text(encoding="utf-8")
    result = (await post("/analyse", {"text": apartment, "lang": "fr"})).json()
    rooms = result["rooms"]
    if (len(rooms) != 9 or any(row["count"] != 1 for row in rooms)
            or [row["area"] for row in rooms] != [5, 28, 12, 16, 12, 11, 6, 2, 8]
            or [rooms[4]["name"], rooms[5]["name"]] != ["Chambre 2", "Chambre 3"]
            or len(result.get("constraints", [])) != 4):
        raise RuntimeError("Numbered rooms or constraints")
    log.info("SMK261 apartment=9-rooms-100m2 constraints=4 analysis=ok write=none")
    text = ("Salon 24 m², cuisine 12 m², 2 chambres de 14 m² chacune, salle de bains 6 m². "
            "Prévoir un accès au jardin.")
    parsed = (await post("/analyse", {"text": text})).json()
    if not parsed["notes"] or len(parsed["rooms"]) != 4:
        raise RuntimeError("Brief")
    for axis in ("horizontal", "vertical"):
        draft = dict(rooms=parsed["rooms"], text=text, layout=axis, width="10")
        plan = (await post("/preview", draft)).json()
        if len(plan["cells"]) != 5 or plan["area"] != 70 or plan["depth"] != 7:
            raise RuntimeError("Zoning")
    dxf = (await post("/export/dxf", draft)).content
    pdf = (await post("/export/pdf", draft)).content
    if (not pdf.startswith(b"%PDF-") or b"SMK-ZONES" not in dxf or b"1 UNIT = 1 mm" not in dxf
            or not dxf.strip().endswith(b"EOF") or history != await get(path + "/history")):
        raise RuntimeError("Design exports")
    log.info("SMK26 design=5-rooms-70m2 variants=2 pdf=ok dxf=mm kit=ok write=none")


async def documents(api, auth, other, get, project):
    await design(api, auth, other, get, project)
    path = "org/projects/" + project["id"]
    for sub in ("/drive/files", "/drive/uploads", "/drive/plan", "/contracts"):
        for headers in ({}, other):
            if (await api.get(path + sub, headers=headers)).status_code != 401:
                raise RuntimeError("Project access")
    for headers in ({}, other):
        if (await api.post(path + "/contracts/layout", headers=headers)).status_code != 401:
            raise RuntimeError("Layout access")
    plan = await get(path + "/drive/plan")
    folders = plan["folders"]
    if (plan["configured"] is not False or plan["connected"] is not False or not plan["category"]
            or not all({"key", "parent", "name"} <= f.keys() for f in folders)
            or not any(f["key"] == "aps" and f["name"] == "02 – APS" for f in folders)
            or not any(e["extension"] == "pln" and e["folder"] == "02 – APS/" for e in plan["examples"])):
        raise RuntimeError("Unexpected folder plan")
    files = await get(path + "/drive/files")
    uploads = await get(path + "/drive/uploads")
    if files["state"] != "disabled" or uploads["state"] != "disabled":
        raise RuntimeError("Unexpected Drive configuration")
    pv = next((x for x in files["items"] if x["kind"] == "pv"), None)
    if pv:
        response = await api.post(path + "/drive/archive", headers=auth, json={"keys": [pv["id"]]})
        with ZipFile(BytesIO(response.raise_for_status().content)) as bundle:
            if (len(bundle.namelist()) != 1 or bundle.testzip() is not None
                    or not bundle.read(bundle.namelist()[0]).startswith(b"%PDF-")):
                raise RuntimeError("Invalid report archive")
    else:
        raise RuntimeError("Test report absent")
    before = await get(path + "/contracts")
    response = await api.post(path + "/contracts/layout", headers=auth)
    layout = response.raise_for_status().json()
    if (layout.get("ready") is not True or layout.get("sample") is not True or "ticket" in layout
            or not b64decode(layout["pdf"], validate=True).startswith(b"%PDF-")):
        raise RuntimeError("Unexpected sample layout")
    with ZipFile(BytesIO(b64decode(layout["docx"], validate=True))) as doc:
        text = doc.read("word/document.xml")
        if (doc.testzip() or b"[honoraires]" not in text or b"SANS VALEUR CONTRACTUELLE" not in text
                or project["name"].encode() in text):
            raise RuntimeError("Unexpected sample document")
    if before != await get(path + "/contracts"):
        raise RuntimeError("Layout changed contract state")
    response = await api.post(path + "/contracts/preview", headers=auth, content=sample_template())
    result = response.raise_for_status().json()
    if not result["ready"] or not b64decode(result["pdf"], validate=True).startswith(b"%PDF-"):
        raise RuntimeError("Preview unavailable")
    with ZipFile(BytesIO(b64decode(result["docx"], validate=True))) as doc:
        if project["name"].encode() not in doc.read("word/document.xml"):
            raise RuntimeError("Incorrect project")
    if before != await get(path + "/contracts"):
        raise RuntimeError("Preview changed contract state")
    log.info("SMK26 preview=docx-pdf layout=sample-only contract-write=none archive=verified drive=disabled folders=ok")


async def verify(app):
    # In-process ASGI runs the same authentication and authorization as web clients.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost/api/", trust_env=False) as api:
        async with session(api, True) as org, session(api, False) as fin:
            async def get(path):
                auth = org if path.startswith("org/") else fin
                return (await api.get(path, headers=auth)).raise_for_status().json()

            for path, wrong in (("org/assigned-tasks", fin), ("depense-series", org),
                                ("org/studio/status", fin), ("auth/security", org), ("org/auth/security", fin)):
                for headers in ({}, wrong):
                    if (await api.get(path, headers=headers)).status_code != 401:
                        raise RuntimeError("Portal isolation failed")
            for path in ("auth/security", "org/auth/security"):
                state = await get(path)
                counters = ("backup_codes_remaining", "recovery_codes_remaining")
                if (set(state) != {"mfa_available", "mfa_enabled", *counters}
                        or state["mfa_available"] is not True or not isinstance(state["mfa_enabled"], bool)
                        or not all(type(state[field]) is int and state[field] >= 0 for field in counters)):
                    raise RuntimeError("Unexpected security response")
            mail = (await get("org/studio/status"))["mail"]
            if mail["mode"] != "preview" or not isinstance(mail["counts"], dict):
                raise RuntimeError("Unexpected mail configuration")
            log.info("SMK26 security=both-portals isolation=ok studio=ok mail=preview")
            month = datetime.now(ZoneInfo("Africa/Casablanca")).strftime("%Y-%m")
            for path in ("org/agenda", "org/task-assignees", "org/assigned-tasks", "org/assigned-missions",
                         "org/documents", f"org/direction?month={month}", "depenses", "depense-series", "factures",
                         f"budget/{month[:4]}", "rapports"):
                await get(path)
            projects = await get("org/projects")
            fixture = next((p for p in projects if p.get("reference") == "SMK-REC-E17E73"
                            and p.get("name") == "Villa Atlas — Recette Khaoula"), None)
            if fixture:
                await documents(api, org, fin, get, fixture)
            else:
                log.warning("SMK26 preview=skipped no-fixture")
            for project in projects[:5]:
                await get("org/projects/" + project["id"] + "/site-reserves")
            for project in (await get("projects"))[:5]:
                await get("honoraires/" + project["id"])
            catalog = await get("org/site-templates")
            if not catalog["can_review"] or len(catalog["items"]) != 11:
                raise RuntimeError("Reviewer not configured")
            approved = sum("approved_at" in item for item in catalog["items"])
        log.info("SMK26 portals=ok roles=ok agenda=ok reserves=ok billing=ok reviewer=ok approved=%d", approved)
    await asyncio.to_thread(snapshot)
    log.info("SMK26 snapshot=verified")


async def run(app):
    if not selected():
        return
    if os.getenv("SMK_PREVIEW_SUITE", "").startswith("regulations:"):
        from regulation_probe import arm
        arm(app, os.environ["SMK_PREVIEW_SUITE"])
        return
    if os.getenv("SMK_PREVIEW_SUITE") == "habitat":
        from verify_p14 import preview
        app.state.habitat_check = asyncio.create_task(asyncio.to_thread(preview, log))
        return
    if os.getenv("SMK_PREVIEW_SUITE") == "residential":
        from verify_p13 import preview
        app.state.residential_check = asyncio.create_task(asyncio.to_thread(preview, log))
        return
    requests = logging.getLogger("httpx")
    level = requests.level
    requests.setLevel(logging.WARNING)
    try:
        if os.getenv("SMK_PREVIEW_SUITE", "").startswith("guide:"):
            from guide_check import arm
            arm(app, os.environ["SMK_PREVIEW_SUITE"])
            return
        if os.getenv("SMK_PREVIEW_SUITE") == "coordination":
            # Pure synthetic inputs. No accounts, project reads or writes.
            await asyncio.to_thread(verify_circulation, coordination=True)
            log.info("SMK219 complete=both write=none")
            log.info("SMK220 complete=both write=none")
            return
        await verify(app)
    except Exception as error:
        # An optional diagnostic must never cause a loop of repeated login attempts.
        log.error("SMK26 probe=failed kind=%s", type(error).__name__)
    finally:
        requests.setLevel(level)
