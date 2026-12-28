"""Guided briefs reuse the dimensioned A3 sheet and checked CAD writers.

Only the selected, recomputed floor is supplied here. The uploaded document,
its excerpts and the dialogue are never part of a drawing.
"""
from xml.etree import ElementTree as ET

from reportlab.lib.units import mm
from shapely import Polygon, box

import architecture_files as files
from architecture_cad import denominator
from sheet_annotations import presentation


def _model(plan, lang):
    """Prepare annotations without changing the confirmed model or its digest."""
    files._check(plan, lang)
    fr = lang == "fr"
    notes = ["Étude provisoire. Vérifier le plan d’impact." if fr
             else "Provisional study. Check the approved site layout."]
    if plan.get("height_check"):
        import section_height
        notes.extend([section_height.caption(plan,lang),section_height.datum(plan,lang)])
    guide = {"notes": notes}
    if plan.get("level", {}).get("section"):
        section = plan["level"]["section"]
        if (section["base_mm"] != plan["elevation_mm"] or
                section["top_mm"]-section["base_mm"] != plan["height_mm"]):
            raise ValueError("Inconsistent vertical levels")
        base, top = (files._area(section[k]/1000,lang) for k in ("base_mm","top_mm"))
        notes.append((f"Sol +{base} m / haut +{top} m · indicatif" if fr else
                      f"Floor +{base} m / top +{top} m · indicative"))
    if "court_mm" in plan:
        direction = plan.get("quality", {}).get("frontage")
        if direction:
            fr_direction = {"north":"nord","south":"sud","east":"est","west":"ouest"}[direction]
            guide["street"] = (f"RUE   /   {fr_direction.upper()} déclaré" if fr else
                               f"STREET   /   {direction.upper()} as stated")
        else:
            guide["street"] = "RUE   /   Nord à préciser" if fr else "STREET   /   North unknown"
        if plan.get("covered_area") is not None:
            name = "Emprise couverte" if fr else "Covered footprint"
            notes.append(f'{name} · {files._area(plan["covered_area"], lang)} m²')
        unit = plan.get("quality", {}).get("unit_id")
        if unit:
            notes.append(("Logement " if fr else "Dwelling ")+unit)
        if any(o.get("vehicle_access") for o in plan["openings"]):
            notes.append("Garage · virage depuis la rue à vérifier." if fr else "Garage · check turn from street.")
        if plan.get("outdoor") and not (plan.get("parcel") and plan["level"]["stairs"]["up"]):
            notes.append(("Terrasse non couverte" if fr else "Open terrace")
                         + f' · {files._area(plan["outdoor"], lang)} m²')
            notes.append("Périmètre de terrasse · acrotère indicatif." if fr
                         else "Terrace perimeter · indicative parapet.")
            guide["total_label"] = "Avec escalier et terrasse" if fr else "With stairs and terrace"
    if plan.get("court_mm"):
        width, depth = (round(plan[k]*1000) for k in ("width", "depth"))
        x, y, right, top = plan["court_mm"]
        court = box(x, y, right, top)
        profile = plan.get("footprint") or {}
        patio = profile.get("shape") == "O"
        valid = (profile.get("rect") == plan["court_mm"] and 0 < x < width/2 < right < width
                 and 0 < y < depth/2 < top < depth) if patio else (
                    0 <= x < right <= width and 0 <= y < top == depth and (x == 0 or right == width))
        mask_area = width*depth-court.area
        if plan.get("parcel"):
            from parcel_geometry import shell, Parcel
            from plan_quality import audit
            s = Parcel(**plan["parcel"])
            mask_area = shell(plan)[0].area
            if any(item["severity"]=="critical" for item in audit(plan,lang)):
                raise ValueError("Unverified parcel")
            if s.shoulder:
                valid = (top == depth and (x == s.inset if s.left else right == s.core))
            notes.append(("Terrain calculé" if fr else "Plot outline")+f" · {s.plot.area/1e6:g} m²")
        if (not valid
                or abs(mask_area/1e6-plan["footprint_area"]) > .000001
                or any(court.intersection(Polygon(c["polygon"])).area for c in plan["cells"])):
            raise ValueError("Invalid open courtyard")
        # Keep the label away from the two native notch dimensions. The
        # courtyard is a distinct external boundary, never a net room area.
        scale = denominator(width, depth)
        mid_x = x + (right-x)*(.36 if x == 0 else .64)
        mid_y = (y+top)/2
        access = any(o.get("court_access") for o in plan["openings"])
        name = ("Cour" if fr else "Courtyard") if access else ("Vide sur cour" if fr else "Courtyard void")
        if patio:
            name = "Patio" if access else ("Vide sur patio" if fr else "Patio void")
        guide["court"] = {
            "outline": [(x, y), (right, y), (right, top), (x, top)],
            "width": (right-x)*.61,
            "lines": [(mid_x, mid_y+2*scale, name),
                      (mid_x, mid_y-2*scale, files._area(court.area/1e6, lang)+" m²")],
        }
    return dict(plan, _guide=guide)


def pdf(plan, lang="fr"):
    return files.pdf(_model(plan, lang), lang)


def dxf(plan, lang="fr"):
    return files.dxf(_model(plan, lang), lang)


class _Svg:
    """Render the same vector sheet as the PDF, without scripts or external links."""

    def __init__(self, title):
        self.root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 420 297",
                               width="1260", height="891", role="img")
        ET.SubElement(self.root, "title").text = title
        ET.SubElement(self.root, "rect", width="420", height="297", fill="white")

    def path(self, points, stroke=None, weight=.2, fill=None):
        coords = " ".join(f"{x:.5f},{297-y:.5f}" for x, y in points)
        ET.SubElement(self.root, "polygon" if fill else "polyline", points=coords, fill=fill or "none",
                      stroke=stroke or "none", **{"stroke-width": str(weight), "stroke-linejoin": "round"})

    def label(self, x, y, value, size, font, color, align, vertical):
        node = ET.SubElement(self.root, "text", transform=f"translate({x:.5f} {297-y:.5f})"
                             + (" rotate(-90)" if vertical else ""), fill=color, **{
                                 "font-size": f"{size/mm:.4f}",
                                 "font-family": "serif" if font == files.TITLE else "Arial, sans-serif",
                                 "font-weight": "bold" if font == files.BOLD else "normal",
                                 "text-anchor": {"left":"start", "right":"end", "center":"middle"}[align],
                                 "dominant-baseline": "central",
                             })
        node.text = value


def svg(plan, lang="fr"):
    sheet = _Svg("SMK · " + files.cad.title(plan, lang))
    files._sheet(sheet, presentation(_model(plan, lang), lang), lang)
    return ET.tostring(sheet.root, encoding="unicode")


def section_svg(stack, lang="fr"):
    """A level/elevation diagram, not a simulated building section.

    Geometry is drawn in millimetres under a uniform scale; the void marker
    indicates the courtyard start only. No construction height or clear
    headroom that is absent from the model is implied.
    """
    fr = lang == "fr"
    if len(stack) not in (4, 5) or not all(p.get("level", {}).get("section") for p in stack):
        raise ValueError("Missing section levels")
    levels = [p["level"]["section"] for p in stack]
    if (levels[0]["base_mm"] != 0 or any(
            p["level"]["index"] != i or bool(s["risers"]) != (i+1 < len(stack))
            for i, (p, s) in enumerate(zip(stack, levels))) or any(
            q["base_mm"] != p["top_mm"] for p,q in zip(levels,levels[1:])) or any(
            s["top_mm"]-s["base_mm"] != s["height_mm"] or s["height_mm"] <= 0 or
            s["base_mm"] != p["elevation_mm"] or s["height_mm"] != p["height_mm"] or
            s["court_open"] != bool(p["court_mm"]) for p,s in zip(stack,levels))):
        raise ValueError("Inconsistent section levels")
    # A3 height diagram using a single vertical scale for all levels.
    sh = _Svg("SMK · Diagramme des niveaux" if fr else "SMK · Elevation diagram")
    sh.label(24,275,"Diagramme des niveaux" if fr else "Elevation diagram",
             21,files.TITLE,files.WINE,"left",False)
    sh.label(24,263,"Sol à sol · principe, pas une coupe constructive" if fr else
             "Floor-to-floor · indicative, not a construction section",
             10,files.REG,files.INK,"left",False)
    scale = 215/levels[-1]["top_mm"]
    origin = 31
    for p,s in zip(stack,levels):
        low, high = (origin+s[k]*scale for k in ("base_mm","top_mm"))
        color = files.GOLD if s["court_open"] else files.INK
        sh.path([(35,low),(167,low),(167,high),(35,high),(35,low)],files.INK,.35)
        sh.label(41,(low+high)/2,p["label"],12,files.BOLD,files.INK,"left",False)
        sh.label(172,low,"+"+files._area(s["base_mm"]/1000,lang)+" m",
                 10,files.REG,files.INK,"left",False)
        sh.label(118,(low+high)/2,files._area(s["height_mm"]/1000,lang)+" m",
                 10,files.REG,files.INK,"center",False)
        if s["court_open"]:
            sh.path([(230,low),(260,low),(260,high),(230,high),(230,low)],color,.35)
            patio = (p.get("footprint") or {}).get("shape") == "O"
            label = ("Vide sur patio" if fr else "Patio void") if patio else ("Vide sur cour" if fr else "Court void")
            sh.label(245,(low+high)/2,label,
                     9,files.REG,color,"center",False)
    sh.label(172,origin+levels[-1]["top_mm"]*scale,
             "+"+files._area(levels[-1]["top_mm"]/1000,lang)+" m",
             10,files.REG,files.INK,"left",False)
    sh.label(24,17,"Dalle, acrotère et échappée d’escalier à vérifier." if fr else
             "Slabs, parapets and stair headroom to be verified.",
             10,files.REG,files.INK,"left",False)
    return ET.tostring(sh.root, encoding="unicode")
