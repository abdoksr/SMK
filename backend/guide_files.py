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
    guide = {"notes": notes}
    if "court_mm" in plan:
        guide["street"] = "RUE   /   Nord à préciser" if fr else "STREET   /   North unknown"
        if plan.get("covered_area") is not None:
            name = "Emprise couverte" if fr else "Covered footprint"
            notes.append(f'{name} · {files._area(plan["covered_area"], lang)} m²')
        if plan.get("outdoor"):
            notes.append(("Terrasse non couverte" if fr else "Open terrace")
                         + f' · {files._area(plan["outdoor"], lang)} m²')
            notes.append("Périmètre de terrasse · acrotère indicatif." if fr
                         else "Terrace perimeter · indicative parapet.")
            guide["total_label"] = "Avec escalier et terrasse" if fr else "With stairs and terrace"
    if plan.get("court_mm"):
        width, depth = (round(plan[k]*1000) for k in ("width", "depth"))
        x, y, right, top = plan["court_mm"]
        court = box(x, y, right, top)
        if (not (0 <= x < right <= width and 0 <= y < top == depth and (x == 0 or right == width))
                or abs((width*depth-court.area)/1e6-plan["footprint_area"]) > .000001
                or any(court.intersection(Polygon(c["polygon"])).area for c in plan["cells"])):
            raise ValueError("Invalid open courtyard")
        # Keep the label away from the two native notch dimensions. The
        # courtyard is a distinct external boundary, never a net room area.
        scale = denominator(width, depth)
        mid_x = x + (right-x)*(.36 if x == 0 else .64)
        mid_y = (y+top)/2
        access = any(o.get("court_access") for o in plan["openings"])
        name = ("Cour" if fr else "Courtyard") if access else ("Vide sur cour" if fr else "Courtyard void")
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
