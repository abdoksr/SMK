"""Offline acceptance tests for the Moroccan house guide.

Run this same file twice, with the same Python environment, e.g.
    python backend/verify_p13.py --backend ../p12/backend --output p12-ma.csv
    python backend/verify_p13.py --backend backend --output p13-ma.csv

No database, external API, private PDF or agent scoring. The corpus checks a
specific R+2 layout family, not regulatory or climate compliance. The only
interactive case asks for the preferences via the dialogue. The remaining
cases require the guide to retain the preferences typed into the brief.
"""
import argparse
import csv
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import re
import sys
from time import perf_counter

from shapely import LineString, Polygon, box, union_all


@dataclass(frozen=True)
class Case:
    name: str
    preferences: str
    width: int = 8
    depth: int = 10
    side: str = "right"
    rooms: int = 3
    reception: str = "modern"
    kitchen: str = "open"
    privacy: bool = False
    refusal: str = ""
    change: str = ""

    @property
    def text(self):
        side = "gauche" if self.side == "left" else "droite"
        extra = ", " + self.preferences if self.preferences else ""
        return (f"Maison marocaine R+2 sur terrain {self.width} x {self.depth} m, "
                f"cour 3 x 4 m au fond à {side}, {self.rooms} chambres{extra}.")


CASES = (
    Case("M01", "salon moderne, cuisine ouverte"),
    Case("M02", "salon marocain, cuisine ouverte", side="left", reception="moroccan"),
    Case("M03", "salon moderne, cuisine fermée", rooms=2, kitchen="closed"),
    Case("M04", "salon marocain et séjour familial, cuisine fermée",
         9, 11, "left", 3, "both", "closed"),
    Case("M05", "salon marocain, cuisine fermée avec accès direct à la cour",
         8, 10, "right", 2, "moroccan", "courtyard"),
    Case("M06", "salon marocain et séjour familial, cuisine fermée avec accès direct à la cour, "
         "entrée préservant l’intimité", 9, 11, "left", 3, "both", "courtyard", True),
    Case("M07", "salon moderne, cuisine ouverte, entrée préservant l’intimité",
         9, 11, "right", 3, privacy=True),
    Case("M08", "", 8, 10, "left", 3, "both", "courtyard", True),
    Case("M09", "salon marocain, cuisine ouverte", side="left", reception="moroccan",
         change="Je veux deux chambres et une cour de 3 × 4 m au fond à droite."),
    Case("M10", "garage", refusal="garage"),
    Case("M11", "un appartement indépendant par étage", refusal="indépendant|par étage"),
    Case("M12", "salon marocain et séjour familial", rooms=4, refusal="familial|réception"),
)


def study(guide, case, balanced):
    """Only supply missing choices. Never replace a misread brief in the test."""
    answers, edits = [], {}
    values = dict(street=str(case.width), side=case.side, use="home", section="yes",
                  reception=case.reception, kitchen=case.kitchen,
                  privacy="yes" if case.privacy else "no")

    def until_stop():
        for _ in range(17):
            report, plans = guide.Conversation(case.text, answers, None, "fr", balanced,
                                               adjustments=edits).run()
            question = report["question"]
            if not question:
                return report, plans
            key = question["key"]
            if ((key in ("kitchen", "reception") and case.preferences and not case.refusal)
                    or (key == "privacy" and case.privacy and case.preferences)):
                raise ValueError("Préférence déjà fournie : " + key)
            if key not in values or any(a["key"] == key for a in answers):
                raise ValueError("Question inattendue ou répétée : " + key)
            answers.append(dict(key=key, value=values[key]))
        raise ValueError("Dialogue sans fin")

    report, plans = until_stop()
    if case.change:
        if not report["ready"] or not plans:
            raise ValueError("Projet initial non résolu")
        edits, answers = guide.revision(case.text, answers, edits, case.change, None, "fr", balanced)
        if any(a["key"] == "section" for a in answers):
            raise ValueError("Validation périmée conservée")
        values["side"] = "right"
        report, plans = until_stop()
        if not any(a["key"] == "section" for a in answers):
            raise ValueError("Nouvelle validation absente")
    return report, plans, {a["key"] for a in answers}


def sedari(sofas):
    """Two real, adjacent perpendicular sofa runs within a single room."""
    def axis(s):
        x, y, r, u = s.bounds
        return (r-x) - (u-y)
    return any(axis(a)*axis(b) < 0 and a.distance(b) <= 50 and not a.intersection(b).area
               for a, b in combinations(sofas, 2))


def screened(ground, doorway, private):
    """Axial check only, ignoring doors assumed open and furnishings."""
    x, _, r, y = doorway["box"]
    walls = union_all([Polygon(p) for p in ground["geometry"]["partitions"]])
    for pos in (x+51, (x+r)/2, r-51):
        line = LineString([(pos, y), (pos, ground["depth"]*1000)])
        front = line.intersection(private)
        if front.is_empty:
            continue
        stop = line.intersection(walls)
        if stop.is_empty or stop.bounds[1] >= front.bounds[1]:
            return False
    return True


def check(case, floors):
    if len(floors) != 4:
        yield "niveaux"
        return
    w, d = case.width*1000, case.depth*1000
    left = 0 if case.side == "left" and not case.change else w-3000
    court = box(left, d-4000, left+3000, d)
    footprint = box(0, 0, w, d).difference(court)
    roles = Counter(c["role"] for floor in floors for c in floor["cells"])
    if roles["bedroom"] != (2 if case.change else case.rooms):
        yield "nombre de chambres"
    if case.reception == "both" and not roles["family"]:
        yield "séjour familial absent"
    for p in floors:
        pieces = [Polygon(c["polygon"]) for c in p["cells"]]
        pieces.extend(Polygon(q) for layer in ("walls", "partitions") for q in p["geometry"][layer])
        for op in p["openings"]:
            if op["kind"] == "door" and not 800 <= op["clear"] <= max(
                    op["box"][2]-op["box"][0], op["box"][3]-op["box"][1])-100:
                yield "largeur de porte"
            if op["kind"] != "open":
                pieces.append(box(*op["box"]))
        if not footprint.equals(union_all(pieces)) or sum(s.area for s in pieces) != footprint.area:
            yield "emprise, vide ou recouvrement"
    ground = floors[0]
    ids = {c["role"]: c["number"] for c in ground["cells"]}
    shapes = {c["number"]: Polygon(c["polygon"]) for c in ground["cells"]}
    kitchen, living, entry = ids["kitchen"], ids["living"], ids["entry"]
    sofas = [Polygon(o["polygon"]) for o in ground["objects"]
             if o["cell"] == living and o["kind"] == "sofa"]
    if not sofas or not all(shapes[living].covers(s) for s in sofas):
        yield "assises absentes ou hors séjour"
    if sedari(sofas) != (case.reception in ("both", "moroccan")):
        yield "disposition des assises"
    ops = ground["openings"]
    doors = [o for o in ops if o["kind"] == "door"]
    connections = [o for o in ops if kitchen in (o["a"], o["b"]) and o["b"]]
    if case.kitchen == "open":
        if not any(o["kind"] == "open" and living in (o["a"], o["b"]) and o["clear"] >= 800
                   for o in connections):
            yield "ouverture cuisine"
    else:
        walls = union_all([Polygon(p) for p in ground["geometry"]["partitions"]])
        if (any(o["kind"] == "open" for o in connections)
                or not any(o["kind"] == "door" and ids["corridor"] in (o["a"], o["b"])
                           for o in connections)
                or shapes[kitchen].distance(shapes[living]) < 100
                or walls.intersection(shapes[kitchen].boundary).length < 800):
            yield "cuisine non cloisonnée ou sans accès indépendant"
        if case.kitchen == "courtyard" and not any(
                o["a"] == kitchen and o["b"] == 0 and
                box(*o["box"]).intersection(court.boundary).length >= 800 and
                box(*o["box"]).intersection(shapes[kitchen].boundary).length >= 800 for o in doors):
            yield "porte cuisine-cour absente"
    if case.privacy:
        street = [o for o in doors if o["a"] == entry and o["b"] == 0 and o["box"][1] == 0]
        private = union_all([shapes[kitchen], shapes[living]])
        if (len(street) != 1 or not screened(ground, street[0], private)
                or any(entry in (o["a"], o["b"]) for o in connections)):
            yield "axe de rue ou liaison directe entrée-cuisine"


def assess(case, report, plans, keys):
    if case.refusal:
        if report["ready"] or plans:
            yield "demande ignorée"
        elif not re.search(case.refusal, " ".join(report["warnings"]), re.I):
            yield "refus non motivé sur la contrainte demandée"
        return
    if not report["ready"] or len(plans) != 3 or report["alternatives"] != len(plans):
        yield f"{len(plans)}/3 variantes · " + " ".join(report["warnings"][-1:])
    if not case.preferences and not {"reception", "kitchen", "privacy"} <= keys:
        yield "questions de profil absentes"
    signatures = {tuple((c["role"], tuple(map(tuple, c["polygon"])))
                        for floor in stack for c in floor["cells"]) for stack in plans}
    if len(signatures) != len(plans):
        yield "variantes de géométrie identique"
    for i, stack in enumerate(plans):
        for error in check(case, stack):
            yield f"{i+1} · {error}"


def run(guide, case, balanced):
    start = perf_counter()
    plans = []
    try:
        report, plans, keys = study(guide, case, balanced)
        reasons = sorted(set(assess(case, report, plans, keys)))
    except Exception as exc:  # crashes never count as a correct refusal
        reasons = [f"{type(exc).__name__} · {exc}"]
    return dict(mode="équilibré" if balanced else "standard", cas=case.name,
                attendu="refus" if case.refusal else "plan", statut="ECHEC" if reasons else "OK",
                variantes=len(plans), secondes=round(perf_counter()-start, 4),
                detail=" / ".join(reasons), texte=case.text, modification=case.change,
                corpus_sha256=sha256(repr(CASES).encode()).hexdigest())


def service_check(balanced):
    """Exercise the deployed review -> amendment -> validation -> SVG/PDF/DXF path."""
    import secrets
    from preview_check import _architecture_dxf, _architecture_pdf
    import guide_service as svc

    key, scope = secrets.token_hex(32), {"project_id": "residential-synthetic"}
    data = dict(text="Maison marocaine R+2 sur terrain 8 × 10 m, cour 3 × 4 m au fond à gauche, 3 chambres.",
                answers=[dict(key=k, value=v) for k, v in (
                    ("street", "8"), ("use", "home"), ("reception", "moroccan"),
                    ("kitchen", "courtyard"), ("privacy", "yes"), ("section", "yes"))], balanced=balanced)
    first = svc.serve(svc.Review(**data), key, scope, "review")
    if not first["ready"] or first["alternatives"] != 3:
        raise ValueError("initial options")
    updated = svc.revise(svc.Revision(**data, change="Je veux deux chambres et une cour de 3 × 4 m au fond à droite."), key, scope)
    if (updated["report"]["token"] or (updated["report"]["question"] or {}).get("key") != "section"
            or updated["adjustments"].get("rooms") != "2" or updated["adjustments"].get("side") != "right"):
        raise ValueError("amendment")
    data.update(adjustments=updated["adjustments"], answers=updated["answers"]+[dict(key="section", value="yes")])
    revised, stacks = svc.evaluate(svc.Review(**data), key, scope)
    if not revised["ready"] or revised["alternatives"] != 3 or revised["token"] == first["token"]:
        raise ValueError("confirmation")
    choice = svc.Choice(**data, index=0, token=revised["token"], confirmed=True)
    view = svc.serve(choice, key, scope, "preview")
    if len(view["floors"]) != 4 or not all("<svg" in f["svg"] for f in view["floors"]):
        raise ValueError("preview")
    _architecture_pdf(svc.serve(choice, key, scope, "pdf"))
    _architecture_dxf(svc.serve(choice, key, scope, "dxf"), stacks[0][0])


def preview(log):
    """Only aggregate counts go to the staging log. No endpoint, credentials or saved state."""
    import guide
    for balanced in (False, True):
        mode = "balanced" if balanced else "standard"
        try:
            rows = [run(guide, case, balanced) for case in CASES]
            failed = ",".join(r["cas"] for r in rows if r["statut"] != "OK")
            log.info("SMK-P13 mode=%s passed=%d/%d plans=%d refusals=%d variants=%d failed=%s",
                     mode, sum(r["statut"] == "OK" for r in rows), len(rows),
                     sum(r["statut"] == "OK" and r["attendu"] == "plan" for r in rows),
                     sum(r["statut"] == "OK" and r["attendu"] == "refus" for r in rows),
                     sum(r["variantes"] for r in rows), failed or "none")
            service_check(balanced)
            log.info("SMK-P13 mode=%s revision=ok svg=4 pdf=ok dxf_mm_audit=ok write=none", mode)
        except Exception as error:
            log.error("SMK-P13 mode=%s failed=%s", mode, type(error).__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", type=Path, default=Path("backend"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not (args.backend/"guide.py").is_file():
        parser.error("Dossier backend avec guide.py requis")
    sys.path.insert(0, str(args.backend.resolve()))
    import guide
    failures = 0
    with args.output.open("x", encoding="utf-8-sig", newline="") as f:
        writer = None
        for balanced in (False, True):
            passed = 0
            for case in CASES:
                row = run(guide, case, balanced)
                if writer is None:
                    writer = csv.DictWriter(f, fieldnames=row)
                    writer.writeheader()
                writer.writerow(row)
                print(row["mode"], case.name, row["statut"], row["detail"], flush=True)
                passed += row["statut"] == "OK"
            print(f"{passed}/{len(CASES)}")
            failures += len(CASES) - passed
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
