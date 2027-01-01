"""Model-based sketch checks for SMK rectangular R+1/R+2 houses.

Coordinates and setbacks are whole mm from the SW corner. Party walls describe
the building faces. No drainage, structure or statutory approval is inferred.
"""
from collections import Counter
from itertools import combinations, product

from shapely import Polygon, box, union_all

from levels_brief import Invalid
from levels_layout import WET
from revision_geometry import _move_symbols, _translate


def _side(p, op):
    x, y, r, t = op["box"]
    if t == round(p["depth"] * 1000):
        return "north"
    if y == 0:
        return "south"
    if x == 0:
        return "west"
    if r == round(p["width"] * 1000):
        return "east"


def assess(floors, site, lang):
    """Check user requirements against the actual placement, without guessing missing values."""
    fr = lang == "fr"
    errors, notes = [], []
    def tr(a, b):
        return a if fr else b

    def reject(code, a, b):
        errors.append(Invalid("SITE_"+code.upper(), tr("Terrain et usages", "Plot and use"),
                              a, b, "Revoir le programme ou les données du terrain.",
                              "Check the brief and plot inputs.").issue(lang))

    base = floors[0]
    width, depth = (round(base[k]*1000) for k in ("width", "depth"))
    for dim, used, lo, hi in (("width", width, "west", "east"), ("depth", depth, "south", "north")):
        if dim not in site:
            continue
        required = used + site.get(lo, 0) + site.get(hi, 0)
        if required > site[dim]:
            gap = required - site[dim]
            axis = tr("Largeur", "Width") if dim == "width" else tr("Profondeur", "Depth")
            reject(dim, f"{axis} de parcelle insuffisante de {gap} mm, retraits saisis inclus.",
                   f"{axis} of plot is short by {gap} mm including specified setbacks.")
    missing = [k for k in ("width", "depth", "north", "south", "east", "west", "street", "party", "parking")
               if k not in site]
    if missing:
        words = dict(width="largeur", depth="profondeur", north="retrait nord", south="retrait sud",
                     east="retrait est", west="retrait ouest", street="accès rue", party="mitoyenneté",
                     parking="stationnement")
        notes.append(tr("Terrain à préciser — ", "Missing plot inputs — ") +
                     ", ".join(words[k] if fr else k.replace("party","party walls") for k in missing)+".")
    elif not errors:
        notes.append(tr("L’enveloppe tient dans le rectangle disponible après les retraits saisis.",
                        "The envelope fits within the rectangle after the specified setbacks."))
    faces = Counter(_side(p, op) for p in floors for op in p["openings"]
                    if op["kind"] in ("door", "window") and not op["b"])
    if "street" in site:
        entry = next(_side(base, o) for o in base["openings"] if o["kind"] == "door" and not o["b"])
        if entry != site["street"]:
            reject("street","L’entrée dessinée ne donne pas sur la rue d’accès demandée.",
                   "The drawn entrance does not face the requested street.")
    for face in site.get("party", []):
        name = dict(north="nord", south="sud", east="est", west="ouest")[face]
        if faces[face] or site.get(face):
            reject(face, f"Façade mitoyenne {name} incompatible avec les baies ou le retrait demandé.",
                   f"The {face} party wall conflicts with openings or a required setback.")
    # The roof study uses two scuppers on the west parapet. Do not treat
    # their indicative position as a solution on a shared property line.
    if "west" in site.get("party", []) or site.get("west") == 0:
        notes.append(tr("Toiture à reprendre si la limite ouest est bâtie. Les deux sorties d’eaux pluviales "
                        "esquissées à l’ouest nécessitent une collecte sur la parcelle ou un déplacement.",
                        "Review roof drainage at the west boundary. The two proposed west scuppers "
                        "require on-site collection or relocation."))
    if site.get("parking"):
        count = site["parking"]
        notes.append(tr(f"Stationnement à implanter séparément. Besoin déclaré de {count} place(s). "
                        "Aucune place ni manœuvre vérifiée.",
                        f"Plan parking separately for {count} space(s). No parking or turning envelope checked."))
    rooms = [c for p in floors for c in p["cells"]]
    tally = Counter(c["role"] for c in rooms)
    tally["dressing"] = sum(c["role"] == "storage" and any(term in c["name"].casefold()
                             for term in ("dressing","walk-in","walk in")) for c in rooms)
    naming = {"office":tr("Bureaux","Offices"), "living":tr("Salons et séjours","Living rooms"),
              "bedroom":tr("Chambres","Bedrooms"), "dressing":tr("Dressings","Dressing rooms"),
              "wc":tr("WC séparés", "Separate toilets")}
    for role, name in naming.items():
        if role in site and site[role] != tally[role]:
            reject(role, f"{name} · {tally[role]} dans le programme, {site[role]} demandé(s).",
                   f"{name} · {tally[role]} in the brief, {site[role]} requested.")
    unspecified = [f"{name} ({tally[role]})" for role, name in naming.items() if role not in site]
    if unspecified:
        notes.append(tr("Usages à confirmer — ", "Confirm these uses — ")+", ".join(unspecified)+".")
    kitchens = {c["number"] for c in base["cells"] if c["role"] == "kitchen"}
    opened = any(o["kind"] == "open" and kitchens.intersection((o["a"],o["b"])) for o in base["openings"])
    if "kitchen" in site and (not kitchens or opened != (site["kitchen"] == "open")):
        reject("kitchen","La cuisine du RDC ne correspond pas au cloisonnement demandé.",
               "The ground floor kitchen does not match the requested enclosure.")
    elif opened:
        notes.append(tr("Cuisine ouverte. Étudier une séparation partielle pour limiter les vues depuis le séjour.",
                        "Open kitchen. Consider a partial divider to screen views from the living room."))
    return errors, notes


def _bays(p):
    """Long side spaces in rectangular bedrooms, between walls and parallel fitted storage."""
    rooms = {c["number"]: Polygon(c["polygon"]) for c in p["cells"]}
    for bed in p["objects"]:
        if bed["kind"] != "bed":
            continue
        n = bed["cell"]
        room = rooms[n]
        if not room.equals(room.envelope):
            continue
        x,y,r,t = Polygon(bed["polygon"]).bounds
        if r-x <= t-y:
            continue
        low, high = room.bounds[1], room.bounds[3]
        closet = None
        for other in p["objects"]:
            if other["cell"] != n or other is bed:
                continue
            a,b,c,d = Polygon(other["polygon"]).bounds
            if min(c,r) <= max(a,x):
                continue
            if d <= y and d >= low:
                low = d
                if other["kind"] == "wardrobe":
                    closet = "south"
            if b >= t and b <= high:
                high = b
                if other["kind"] == "wardrobe":
                    closet = "north"
        yield bed, round(y-low), round(high-t), closet


def centre_beds(p):
    """Trial only. Caller revalidates the full stack and discards any failed trial."""
    for bed, low, high, closet in _bays(p):
        if not closet:
            continue
        toward = 1 if closet == "north" else -1
        outer, inner = (low,high) if toward == 1 else (high,low)
        # Study target, oriented to the long sides. Preserve 800 at wardrobe.
        delta = min(600-outer, inner-800, (inner-outer)//2)
        if delta < 1:
            continue
        shape = Polygon(bed["polygon"])
        path = _translate(bed["polygon"], 1, toward*delta)
        if any(o["swing"] and Polygon(o["swing"]).intersects(Polygon(path)) for o in p["openings"]):
            continue
        _move_symbols(p["geometry"]["fixtures"], shape, 1, toward*delta)
        bed["polygon"] = path


def furniture(floors):
    """Metrics for all three variants. No coordinates disclosed before approval."""
    swings = 0
    sides, fronts = [], []
    for p in floors:
        arcs = [Polygon(op["swing"]) for op in p["openings"] if op["swing"]]
        objects = [Polygon(o["polygon"]) for o in p["objects"]]
        swings += sum(a.intersection(b).area > 0 for a,b in combinations(arcs,2) if a.intersects(b))
        swings += sum(a.intersection(b).area > 0 for a,b in product(arcs,objects) if a.intersects(b))
        for _, low, high, closet in _bays(p):
            sides.append(min(low,high))
            if closet:
                fronts.append(low if closet=="south" else high)
    base = floors[0]
    roles = {c["number"]: c["role"] for c in base["cells"]}
    xs = {roles[o["a"]]:(o["box"][0]+o["box"][2])/2 for o in base["openings"]
          if o["kind"] == "door" and o["b"]==base["level"]["landing_cell"]}
    guest = round(abs(xs["entry"]-xs["living"])/1000,3) if {"entry","living"} <= xs.keys() else None
    return dict(swing_conflicts=swings, bed_side_mm=min(sides,default=None),
                beds_measured=len(sides), closet_gap_mm=min(fronts,default=None), guest_offset_m=guest)


def _potential(common, obstacles):
    """Bounded 300 mm square trials against a wall at corners and edge quarters."""
    size = 300
    for part in getattr(common, "geoms", [common]):
        if part.is_empty or part.area < size*size:
            continue
        x,y,r,t = map(round,part.bounds)
        for i,j in product((0,4,2,1,3), repeat=2):
            if i not in (0,4) and j not in (0,4):
                continue
            a,b = x+round((r-x-size)*i/4), y+round((t-y-size)*j/4)
            test = box(a,b,a+size,b+size)
            if part.covers(test) and not test.intersects(obstacles):
                return test


def services(floors):
    """Candidate shafts are review overlays. They never claim actual drilled slabs or free roof exits."""
    rooms = [[c for c in p["cells"] if c["role"] in WET] for p in floors]
    entries, protected = {}, []
    for i, (p, group) in enumerate(zip(floors,rooms)):
        for c in group:
            number = c["number"]
            window = any(o["kind"]=="window" and number in (o["a"],o["b"]) and not o["b"]
                         for o in p["openings"])
            entries[i,number] = dict(level=i, room=number, name=c["name"], window=window,
                                     strategy="window" if window else "unresolved", shaft=None)
        for o in p["openings"]:
            if o["swing"]:
                protected.append(Polygon(o["swing"]).buffer(50))
            if o["kind"] in ("door", "window"):
                protected.append(box(*o["box"]).buffer(50))
        protected.extend(Polygon(o["polygon"]).buffer(50) for o in p["objects"])
        protected.extend(Polygon(o["approach"]) for o in p["objects"] if o.get("approach"))
        protected.extend(Polygon(v).buffer(-.1) for key in ("walls","partitions") for v in p["geometry"][key])
        protected.append(box(*p["level"]["stairs"]["box"]))
    # Touching the inside of a wall is intended. Keep a strict margin at fittings and reveals.
    obstacles = union_all(protected)
    shafts = []
    for group in product(*rooms):
        keys = [(i,c["number"]) for i,c in enumerate(group)]
        if all(entries[key]["strategy"] != "unresolved" for key in keys):
            continue
        common = Polygon(group[0]["polygon"])
        for c in group[1:]:
            common = common.intersection(Polygon(c["polygon"]))
        candidate = _potential(common, obstacles)
        if candidate is None:
            continue
        tag = "G"+str(len(shafts)+1)
        shafts.append(dict(id=tag, box=list(map(round,candidate.bounds)), rooms=[k[1] for k in keys]))
        obstacles = obstacles.union(candidate.buffer(50))
        for key in keys:
            if entries[key]["strategy"]=="unresolved":
                entries[key].update(strategy="extract", shaft=tag)
    from use_study56 import branches, divider
    links = branches(floors,entries,shafts)
    return dict(rooms=list(entries.values()), shafts=shafts, branches=links,
                divider=divider(floors[0]) if floors else None,
                unresolved=sum(v["strategy"]=="unresolved" for v in entries.values()))


def coordination_pdf(floors, lang="fr"):
    """Overlay for the private CAD handoff. No new rooms, cuts or deductions in the model."""
    from io import BytesIO
    from reportlab.lib.units import mm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from architecture_files import _Vector, BOLD, REG, TITLE, _clean
    from architecture_engine import digest
    from audit_openings import require
    from studio_sheets import rectangle, metres
    from studio_cartouche import TEAL, INK, SOFT, RULE
    fr = lang == "fr"
    tr = lambda a,b: a if fr else b
    buf = BytesIO()
    out = _Vector(buf)
    heading = tr("Accès, mobilier et gaines", "Access, furniture and ducts")
    out.page.setTitle("SMK / "+heading)
    terra = "#98462F"
    mint, sand = "#CEE5DA", "#F5F2EB"

    def label(x,y,s,sz=10,face=REG,col=INK,align="left",limit=None):
        s = _clean(s)
        if limit and stringWidth(s,face,sz)>limit*mm:
            while s and stringWidth(s+"…",face,sz)>limit*mm:
                s=s[:-1]
            s+="…"
        out.label(x,y,s,sz,face,col,align,False)

    def rule(x,y,r):
        out.path([(x,y),(r,y)],RULE,.22)

    ac, ventilation, use = require(floors), services(floors), furniture(floors)
    width,depth = [round(floors[0][key]*1000) for key in ("width","depth")]
    count=len(floors)
    col_w=(392-10*(count-1))/count
    scale=next(k for k in (75,100,125,150,200,250,500) if width/k<=col_w-4 and depth/k<=108)
    label(14,279,"SMK   /   STUDIO MADAJI KHAOULA",9.2,BOLD,TEAL)
    label(14,265,heading,24,TITLE)
    label(406,279,f"CO   /   01    ·    A3    ·    1/{scale}",10,BOLD,INK,"right")
    label(406,265,tr("Coordination en esquisse   /   Hors exécution","Sketch review   /   Not for construction"),10,BOLD,TEAL,"right")
    rule(14,255,406)
    for i,p in enumerate(floors):
        l=14+(col_w+10)*i
        r=l+col_w
        level=p["level"]
        label(l,245,level["label"],13,BOLD)
        label(r,245,"+ "+metres(level["elevation_mm"],fr)+" m",10,BOLD,TEAL,"right")
        label(l,235,str(ac["doors"][i])+tr(" portes   ·   "," doors   ·   ")+str(ac["windows"][i])+tr(" fenêtres"," windows"),9.5,REG,SOFT)
        label(r,235,tr("Nord en haut","North up"),9.5,REG,SOFT,"right")
        x=(l+r-width/scale)/2
        y=172-depth/(2*scale)

        def xy(a,b):
            return x+a/scale,y+b/scale

        def draw(path,col,weight=.15,fill=None):
            out.path([xy(a,b) for a,b in path],col,weight,fill)

        for c in p["cells"]:
            fill=mint if c["role"] in WET else sand if c["role"] in ("entry","corridor","stairs") else "#FFFFFF"
            draw(c["polygon"],None,0,fill)
        for k in ("walls","partitions"):
            for path in p["geometry"][k]:
                draw(path,INK,.12,INK)
        for k in ("stair_treads","fixtures","sanitary","windows","doors"):
            for path in p["geometry"].get(k,[]):
                draw(path, INK if k=="doors" else TEAL,.24 if k=="doors" else .15)
        for link in ventilation["branches"]:
            if link["level"] == i:
                draw(link["path"],terra,.66)
        for shaft in ventilation["shafts"]:
            a,b,u,v=shaft["box"]
            px,py=xy(a,b)
            out.path(rectangle(px,py,(u-a)/scale,(v-b)/scale),terra,.4,terra)
        for c in p["cells"]:
            label(*xy(*c["label"]),f'{c["number"]:02d}',8.5 if scale<=125 else 7,BOLD,INK,"center")
        rule(l,111,r)
        wet=[v for v in ventilation["rooms"] if v["level"]==i]
        for j,room in enumerate(wet):
            yy=102-10*j
            mode=room["strategy"]
            desc = tr("Extraction","Extract")+" "+room["shaft"] if mode=="extract" else (
                    tr("Baie à vérifier","Check window") if mode=="window" else tr("Sans solution","Unresolved"))
            if mode=="branch":
                desc = tr("Branche","Branch")+" "+room["shaft"]
            label(l,yy,f'{room["room"]:02d}   '+room["name"],9.3,BOLD,limit=col_w-43)
            label(r,yy,desc,9.3,BOLD,terra if mode!="window" else TEAL,"right")
        y_label=82
        hall=sum(c["area_mm2"] for c in p["cells"] if c["role"]=="corridor")/1e6
        label(l,y_label,tr("Dégagement","Hall")+"   ·   "+(f"{hall:.2f}".replace(".",",") if fr else f"{hall:.2f}")+" m²",9.5)
        label(r,y_label,tr("Palier","Landing")+"   ·   "+str(level["landing_depth_mm"])+" mm",9.5,REG,INK,"right")
    out.path(rectangle(14,29,392,43),None,0,sand)
    label(20,64,tr("ACCÈS ET USAGES","ACCESS AND USE"),9.5,BOLD,TEAL)
    label(20,55,f'{ac["reachable"]}/{ac["spaces"]} '+tr("espaces reliés à l’entrée.","spaces connected to the entry."),10,BOLD)
    label(20,47,tr("Conflits de débattement","Door swing clashes")+"   ·   "+str(use["swing_conflicts"]),9.3)
    if use["beds_measured"]:
        bed=str(use["bed_side_mm"])+" mm"
        gap=str(use["closet_gap_mm"])+" mm" if use["closet_gap_mm"] is not None else "—"
        label(20,39,tr("Lit, côté min. ","Bed side min. ")+bed+tr("   /   Placard min. ","   /   Wardrobe min. ")+gap,9.3)
    label(142,64,tr("GAINES PROPOSÉES   /   300 × 300 mm","PROPOSED SHAFTS   /   300 × 300 mm"),9.5,BOLD,terra)
    if not ventilation["shafts"]:
        label(142,55,tr("Aucune réservation proposée.","No shaft proposed."),9.5,BOLD)
    for j,s in enumerate(ventilation["shafts"]):
        label(142,55-7*j,f'{s["id"]}     X {s["box"][0]}   /   Y {s["box"][1]} mm',10,BOLD,terra)
    label(142,34,tr("Coordonnées des angles sud-ouest depuis le bâti.","SW corners relative to building SW."),8.8)
    label(273,64,tr("À VÉRIFIER PAR L’ÉQUIPE TECHNIQUE","FOR ENGINEERING REVIEW"),9.5,BOLD,TEAL)
    for j,msg in enumerate(tr(("Les carrés terre cuite évitent les obstacles dessinés.",
                                "Valider les débits, les entrées d’air et les sorties.",
                                "Contrôler les poutres et les percements de dalle.",
                                "Les gaines restent hors métrés et hors maquette IFC."),
                               ("Terracotta squares avoid the drawn obstacles.",
                                "Check flow rates, replacement air and roof outlets.",
                                "Check beams and slab penetrations.",
                                "Shafts are outside the takeoff and IFC model."))):
        label(273,55-7*j,msg,9.2)
    label(14,17,tr("Pièces d’eau en vert. Les accès indiquent les liaisons logiques du plan. Imprimer à 100 %.",
                   "Wet rooms in green. Access denotes logical paths in plan. Print at 100%."),9.3,REG,SOFT)
    label(406,17,tr("Indice de géométrie   /   ","Geometry ID   /   ")+digest(floors)[:12],9.3,BOLD,TEAL,"right")
    out.page.showPage()
    out.page.save()
    return buf.getvalue()
