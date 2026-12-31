"""Non-accessible roof study for the validated, rectangular R+1/R+2 family.

The IFC and the local scene contain the slab, parapets and two true scuppers.
Pitch, drainage and stairs are reviewed as section hypotheses on the A3 sheet.
"""
from io import BytesIO

from shapely import box

from architecture_files import _Vector, BOLD, REG, TITLE
from bim_geometry import Host, Opening, Solid, SLAB, _stair

THICK, RISE, WIDTH, HEAD = 150, 450, 220, 150
SLOPE = .015


def outlets(depth):
    return [round(depth * r) for r in (.25, .75)]


def roof_hosts(outer, top):
    x, y, w, d = outer.bounds
    if x or y or not outer.equals(box(0, 0, w, d)) or min(w, d) < 2000:
        raise ValueError("Roof requires a rectangular adjusted footprint")
    yield Host("roof", Solid(outer, top-SLAB, SLAB), ())
    t = THICK
    slots = tuple(Opening("drain", Solid(box(0, a-WIDTH/2, t, a+WIDTH/2), top, HEAD))
                  for a in outlets(d))
    for poly, cuts in ((box(0, 0, t, d), slots), (box(w-t, 0, w, d), ()),
                       (box(t, 0, w-t, t), ()), (box(t, d-t, w-t, d), ())):
        yield Host("parapet", Solid(poly, top, RISE), cuts)


def stair_clearance(floors):
    """Minimum vertical gap over projected treads, with the actual slab voids.

    Upper landings and finish layers beyond these solids are outside this metric.
    The roof slab closes the top. Do not treat an unmodelled beam as checked.
    """
    treads, ceilings = [], []
    for p in floors:
        level = p["level"]
        z = level["elevation_mm"]
        shaft, stair = _stair(p, z)
        ceilings.append((z-SLAB, shaft))
        if stair:
            treads.extend([step for flight in stair["flights"] for step in flight]+[stair["landing"]])
    top = floors[-1]["level"]
    roof = top["elevation_mm"] + top["stairs"]["floor_height_mm"] - SLAB
    results = []
    for step in treads:
        elevation = step.z + step.height
        above = [roof]
        for slab, hole in ceilings:
            if slab > elevation and not hole.covers(step.shape):
                above.append(slab)
        for part in treads:
            if part.z > elevation and step.shape.intersection(part.shape).area > 0:
                above.append(part.z)
        results.append(min(above)-elevation)
    return dict(vertical_mm=round(min(results), 3), checked_surfaces=len(results))


def roof_pdf(floors, lang="fr"):
    from studio_sheets import rectangle, metres
    from studio_cartouche import TEAL, INK, SOFT, RULE
    fr = lang == "fr"
    def tr(a, b):
        return a if fr else b
    def m(mm):
        return metres(mm, fr)
    data = BytesIO()
    out = _Vector(data)
    out.page.setTitle(tr("SMK / Toiture et escalier", "SMK / Roof and stair"))
    def text(x, y, s, sz=10, face=REG, col=INK, align="left"):
        out.label(x, y, s, sz, face, col, align, False)
    def line(x, y, u, v, col=RULE, wt=.2):
        out.path([(x, y), (u, v)], col, wt)
    w, d = (round(floors[-1]["envelope"][k]*1000) for k in ("width", "depth"))
    s = floors[-1]["level"]["stairs"]
    ht = s["floor_height_mm"]
    z = floors[-1]["level"]["elevation_mm"] + ht
    k = next(k for k in (50, 75, 100, 125, 150, 200, 250, 500) if w/k < 221 and d/k < 185)
    x, y = 145-w/(2*k), 151-d/(2*k)
    u, v = x+w/k, y+d/k
    t = THICK/k
    terra = "#98462F"
    text(14, 279, "SMK   /   STUDIO MADAJI KHAOULA", 9.2, BOLD, TEAL)
    text(14, 265, tr("Toiture non accessible", "Non-accessible roof"), 24, TITLE)
    text(272, 279, "T   /   01    ·    A3    ·    1/"+str(k), 10, BOLD, INK, "right")
    text(272, 265, tr("Hypothèses de drainage", "Proposed drainage"), 10, BOLD, TEAL, "right")
    line(14, 255, 272, 255)
    out.path(rectangle(x, y, w/k, d/k), INK, .28, INK)
    out.path(rectangle(x+t, y+t, (w-2*THICK)/k, (d-2*THICK)/k), INK, .16, "#F7F2E9")
    for j, a in enumerate(outlets(d), 1):
        cy = y+a/k
        out.path(rectangle(x-.1, cy-WIDTH/(2*k), t+.3, WIDTH/k), TEAL, .21, "#D2EEEE")
        line(x-4, cy, x+t, cy, TEAL, .4)
        text(x-6, cy, f"EP {j:02}", 8.6, BOLD, TEAL, "right")
        p, q = x+w/k*.2, x+w/k*.8
        line(p, cy, q, cy, TEAL, .27)
        out.path([(p, cy), (p+3, cy-1.1), (p+3, cy+1.1)], TEAL, .14, TEAL)
        text((p+q)/2, cy+5, tr("Pente 1,5 %", "Fall 1.5%"), 9, BOLD, TEAL, "center")
    line(x+t, (y+v)/2, u-t, (y+v)/2, RULE, .28)
    text((x+u)/2, (y+v)/2+5, tr("Dalle brute  +", "Roof slab  +")+m(z)+" m", 10, BOLD, INK, "center")
    for a in (x, u):
        line(a, y-2, a, y-12)
        line(a-1, y-11, a+1, y-9, INK)
    line(x-2, y-10, u+2, y-10, TEAL)
    text((x+u)/2, y-7, m(w)+" m", 9.5, BOLD, INK, "center")
    for b in (y, v):
        line(u+2, b, u+12, b)
        line(u+9, b-1, u+11, b+1, INK)
    line(u+10, y-2, u+10, v+2, TEAL)
    out.label(u+7, (y+v)/2, m(d)+" m", 9.5, BOLD, INK, "center", True)
    text(269, 251, "N", 9, BOLD, TEAL, "center")
    out.path([(269,248),(267,241),(269,243),(271,241)], TEAL,.18, TEAL)
    line(14, 32, 272, 32)
    text(14, 24, tr("EP   /   Deux sorties en acrotère ouest. Collecte et descentes à confirmer selon la parcelle.",
                    "RW   /   Two west scuppers. Confirm collection and downpipes with site constraints."), 9.5, BOLD, TEAL)
    text(14, 16, tr("Coupe de principe à droite. Pentes, étanchéité, trop-plein et dimensionnement hydraulique à étudier.",
                    "Diagram at right. Verify falls, waterproofing, overflow and hydraulic sizing."), 9.4)
    out.path(rectangle(283, 10, 126, 277), None, 0, "#F6F4EF")
    line(283, 287, 409, 287, terra, .8)
    text(294, 273, tr("01    COUPE DE PRINCIPE   /   OUEST - EST", "01    DIAGRAM   /   WEST - EAST"), 10, BOLD, terra)
    text(294, 263, tr("Hors échelle   ·   hauteurs amplifiées", "Not to scale   ·   exaggerated heights"), 9, REG, SOFT)
    out.path(rectangle(295, 226, 101, 5), INK, .16, INK)
    out.path(rectangle(295, 235, 3, 7), INK, .16, INK)
    out.path(rectangle(393, 231, 3, 11), INK, .16, INK)
    out.path([(298,231),(393,231),(393,237)], terra, .17, "#E4C6AD")
    text(305, 241, tr("Pente vers EP", "Fall to outlet"), 8.6, BOLD, terra)
    text(390, 246, "+"+m(z+RISE)+" m", 9, BOLD, TEAL, "right")
    text(294, 216, tr("Dalle 200 mm   ·   acrotère 150 × 450 mm", "Slab 200 mm   ·   parapet 150 × 450 mm"))
    text(294, 208, tr("Réservations EP   ·   2 × 220 × 150 mm", "Drain openings   ·   2 × 220 × 150 mm"))
    drop = m(round((w-2*THICK)*SLOPE))
    text(294, 200, tr("Dénivelé transversal proposé   ·   ", "Proposed cross fall   ·   ")+drop+" m")
    line(294, 190, 397, 190)
    text(294, 180, tr("02    ESCALIER   /   PAR NIVEAU", "02    STAIR   /   EACH FLOOR"), 10, BOLD, terra)
    rows = [
        (tr("Hauteur d’étage", "Floor to floor"), m(ht)+" m"),
        (tr("Sous dalle brute", "Below slab"), m(ht-SLAB)+" m"),
        (tr("Hauteurs de marche", "Risers"), str(s["risers"])+" × "+m(round(ht/s["risers"]))+" m"),
        (tr("Giron", "Going"), m(s["going_mm"])+" m"),
        (tr("Palier intermédiaire", "Mid-landing"), m(s["landing_mm"])+" m"),
        (tr("Emmarchement", "Flight width"), m(s["flight_width_mm"])+" m"),
    ]
    for j, (name, value) in enumerate(rows):
        text(294, 166-10*j, name)
        text(396, 166-10*j, value, 10, BOLD, INK, "right")
        line(294,161-10*j,397,161-10*j)
    text(294, 99, tr("ÉCHAPPÉE ET PROTECTIONS", "HEADROOM AND GUARDS"), 9, BOLD, TEAL)
    check = stair_clearance(floors)
    text(294, 89, tr("Jeu vertical minimal sur marches et paliers", "Minimum vertical gap over treads and landings"))
    text(294, 81, m(round(check["vertical_mm"]))+" m   /   "+str(check["checked_surfaces"])+
         tr(" surfaces vérifiées à l’état brut.", " rough surfaces checked."), 10, BOLD, TEAL)
    text(294, 71, tr("Trémie ouverte. Confirmer l’échappée finie,", "Open well. Verify finished headroom,"))
    text(294, 63, tr("les poutres, les rampes et les garde-corps.", "beams, handrails and guarding."))
    text(294, 52, tr("Les hauteurs de marche sont arrondies au mm.", "Riser dimensions rounded to the nearest mm."), 9, REG, SOFT)
    line(294, 42, 397, 42)
    text(294, 27, tr("ESQUISSE    /    HORS EXÉCUTION", "CONCEPT    /    NOT FOR CONSTRUCTION"), 9, BOLD, TEAL)
    out.page.showPage()
    out.page.save()
    return data.getvalue()
