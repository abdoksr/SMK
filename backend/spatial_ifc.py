"""IFC4 conceptual building exchange with physical quantities, voids and infills."""
from datetime import datetime, timezone
from math import isfinite
from uuid import uuid4

from shapely.geometry.polygon import orient
from shapely import box

from bim_geometry import Solid, assumptions, components, scene

__all__ = ["export", "scene"]


def _id():
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
    value = uuid4().int
    return "'"+"".join(alphabet[(value >> shift) & 63] for shift in range(126, -1, -6))+"'"


def _number(value):
    if not isfinite(value):
        raise ValueError("Invalid IFC coordinate")
    return f"{value:.6f}".rstrip("0")


def _string(value):
    # ISO 10303-21 hexadecimal encoding for all non-ASCII or escaped text.
    return "'\\X2\\"+value.encode("utf-16-be").hex().upper()+"\\X0\\'"


class _SpatialModel:
    def __init__(self):
        self.rows = []
        self.axis = self.axis_at(0)
        self.z = self.add("IFCDIRECTION", "(0.,0.,1.)")

    def add(self, entity, *values):
        key = "#"+str(len(self.rows)+1)
        self.rows.append(key+"="+entity+"("+",".join(values)+");")
        return key

    def axis_at(self, z):
        point = self.add("IFCCARTESIANPOINT", "(0.,0.,"+_number(z)+")")
        return self.add("IFCAXIS2PLACEMENT3D",point,"$","$")

    def relative(self, parent, z=0):
        return self.add("IFCLOCALPLACEMENT",parent,self.axis_at(z) if z else self.axis)

    def contains(self, parent, children):
        if not children:
            raise ValueError("Empty spatial decomposition")
        self.add("IFCRELAGGREGATES",_id(),"$","$","$",parent,"("+",".join(children)+")")

    def solid(self, piece, base):
        points = [self.add("IFCCARTESIANPOINT", "("+_number(x)+","+_number(y)+")")
                  for x, y in list(orient(piece.shape, sign=1).exterior.coords)[:-1]]
        ring = self.add("IFCPOLYLINE", "("+",".join(points+[points[0]])+")")
        profile = self.add("IFCARBITRARYCLOSEDPROFILEDEF", ".AREA.", "$", ring)
        axis = self.axis_at(piece.z-base) if piece.z != base else self.axis
        return self.add("IFCEXTRUDEDAREASOLID", profile, axis, self.z, _number(piece.height))

    def body(self, pieces):
        ids = [self.solid(p, self.base) for p in pieces]
        body = self.add("IFCSHAPEREPRESENTATION", self.context, "'Body'", "'SweptSolid'", "("+",".join(ids)+")")
        return self.add("IFCPRODUCTDEFINITIONSHAPE", "$", "$", "("+body+")")

    def measure(self, product, group, *values):
        rows = [self.add("IFCQUANTITY"+kind, _string(key), "$", "$", _number(v), "$") for kind, key, v in values]
        quantities = self.add("IFCELEMENTQUANTITY", _id(), "$", _string(group), "$", "$", "("+",".join(rows)+")")
        self.add("IFCRELDEFINESBYPROPERTIES", _id(), "$", "$", "$", "("+product+")", quantities)

    def space(self, name, room):
        space = self.add("IFCSPACE", _id(), "$", _string(name), "$", "$", self.relative(self.origin),
                         self.body([room]), "$", ".ELEMENT.", ".SPACE.", "$")
        self.measure(space, "Qto_SpaceBaseQuantities", ("AREA", "NetFloorArea", room.shape.area/1e6),
                     ("VOLUME", "NetVolume", room.volume))
        return space

    def title(self, kind):
        names = {
            "door": ("Porte", "Door"), "window": ("Fenêtre", "Window"),
            "wall": ("Mur extérieur", "Exterior wall"), "partition": ("Cloison", "Partition"),
            "slab": ("Dalle", "Slab"), "stair": ("Escalier", "Stair"),
            "flight": ("Volée", "Flight"), "landing": ("Palier", "Landing"),
            "shaft": ("Trémie", "Stair opening"), "patio": ("Patio", "Patio"),
            "roof": ("Toiture", "Roof"), "parapet": ("Acrotère", "Parapet"),
            "drain": ("Sortie EP", "Rainwater outlet"), "opening": ("Baie", "Opening")
        }
        counter = self.counts.get(kind, 0)+1
        self.counts[kind] = counter
        return _string(f"{names[kind][self.english]} {counter}")

    def panel_body(self, parent, panel, axis_y):
        """IFC4 local +Y is the opening direction. Keep the closed solid in place."""
        if axis_y is None:
            return self.relative(parent), self.body([panel])
        dx, dy = axis_y
        x, y, r, t = panel.shape.bounds
        # The local +X vector is (dy, -dx); map local (0,0) to its world corner.
        x0 = x if dx+dy > 0 else r
        y0 = y if dy-dx > 0 else t
        origin = self.add("IFCCARTESIANPOINT", f"({_number(x0)},{_number(y0)},0.)")
        ref_x = self.add("IFCDIRECTION", f"({_number(dy)},{_number(-dx)},0.)")
        axis = self.add("IFCAXIS2PLACEMENT3D", origin, self.z, ref_x)
        pos = self.add("IFCLOCALPLACEMENT", parent, axis)
        w, d = (r-x, t-y) if dy else (t-y, r-x)
        return pos, self.body([Solid(box(0,0,w,d), panel.z, panel.height)])

    def structure(self, host):
        slab = host.kind == "slab"
        roof = host.kind == "roof"
        typ = {"wall": ".STANDARD.", "partition": ".PARTITIONING.", "slab": ".FLOOR.",
               "roof": ".FLAT_ROOF.", "parapet": ".PARAPET."}[host.kind]
        pos = self.relative(self.origin)
        product = self.add("IFCROOF" if roof else "IFCSLAB" if slab else "IFCWALL", _id(), "$", self.title(host.kind), "$", "$",
                           pos, self.body([host.gross]), "$", typ)
        group = "SMK_Roof" if roof else "Qto_SlabBaseQuantities" if slab else "Qto_WallBaseQuantities"
        measures = [("VOLUME", "NetVolume", host.net)]
        if slab or roof:
            measures.append(("AREA", "NetArea", host.net*1000/host.gross.height))
        self.measure(product, group, *measures)
        products = [product]
        for cut in host.cuts:
            label = cut.kind if cut.kind in ("shaft", "patio", "drain") else "opening"
            opening_pos = self.relative(pos)
            opening = self.add("IFCOPENINGELEMENT", _id(), "$", self.title(label), "$", "$", opening_pos,
                               self.body([cut.hole]), "$", ".OPENING.")
            self.add("IFCRELVOIDSELEMENT", _id(), "$", "$", "$", product, opening)
            panel = cut.panel()
            if not panel:
                continue
            k = cut.kind.upper()
            x, y, r, t = cut.hole.shape.bounds
            width = max(r-x, t-y)
            pos_panel, body = self.panel_body(opening_pos, panel, cut.axis_y)
            tag = "'"+cut.tag+"'" if cut.tag else "$"
            infill = self.add("IFC"+k, _id(), "$", self.title(cut.kind), "$", "$", pos_panel,
                              body, tag, _number(panel.height), _number(width),
                              "."+k+".", "."+cut.operation+".", "$")
            self.add("IFCRELFILLSELEMENT", _id(), "$", "$", "$", opening, infill)
            self.measure(infill, "Qto_"+cut.kind.capitalize()+"BaseQuantities",
                         ("AREA", "Area", panel.height*width/1e6),
                         ("LENGTH", "Width", width), ("LENGTH", "Height", panel.height))
            if k == "DOOR":
                self.measure(infill, "SMK_Opening", ("LENGTH", "ClearWidth", cut.clear))
            products.append(infill)
        return products

    def stairs(self, stair):
        pos = self.relative(self.origin)
        kind = ".QUARTER_TURN_STAIR." if stair.get("kind") == "l" else ".HALF_TURN_STAIR."
        group = self.add("IFCSTAIR", _id(), "$", self.title("stair"), "$", "$",
                         pos, "$", "$", kind)
        parts = []
        for steps in stair["flights"]:
            flight = self.add("IFCSTAIRFLIGHT", _id(), "$", self.title("flight"), "$", "$", self.relative(pos),
                              self.body(steps), "$", str(len(steps)+1), str(len(steps)), _number(stair["rise"]),
                              _number(stair["going"]), ".STRAIGHT.")
            parts.append(flight)
        landing = self.add("IFCSLAB", _id(), "$", self.title("landing"), "$", "$", self.relative(pos),
                           self.body([stair["landing"]]), "$", ".LANDING.")
        self.measure(landing, "Qto_SlabBaseQuantities", ("VOLUME", "NetVolume", stair["landing"].volume),
                     ("AREA", "NetArea", stair["landing"].shape.area/1e6))
        self.contains(group, parts+[landing])
        return group


def export(floors, lang="fr"):
    return _write(components(floors, lang), assumptions(floors, lang), lang)


def _write(storey_components, notes, lang):
    """Both study paths use the same placement, units and decomposition."""
    model = _SpatialModel()
    model.english = lang != "fr"
    model.counts = {}
    add = model.add
    length = add("IFCSIUNIT","*",".LENGTHUNIT.",".MILLI.",".METRE.")
    area = add("IFCSIUNIT","*",".AREAUNIT.","$",".SQUARE_METRE.")
    volume = add("IFCSIUNIT","*",".VOLUMEUNIT.","$",".CUBIC_METRE.")
    units = add("IFCUNITASSIGNMENT",f"({length},{area},{volume})")
    model.context = add("IFCGEOMETRICREPRESENTATIONCONTEXT","$","'Model'","3","0.00001",model.axis,"$")
    detail = " ".join(notes)
    project = add("IFCPROJECT",_id(),"$","'SMK'",_string(detail),"$","$","$",f"({model.context})",units)
    place = model.relative("$")
    building = add("IFCBUILDING",_id(),"$","'SMK'","$","$",place,"$","$",".ELEMENT.","$","$","$")
    model.contains(project, [building])
    storeys = []
    for _, name, z, rooms, hosts, stair in storey_components:
        model.base = z
        model.origin = model.relative(place, z)
        storey = add("IFCBUILDINGSTOREY",_id(),"$",_string(name),"$","$",model.origin,"$","$",".ELEMENT.",_number(z))
        storeys.append(storey)
        model.contains(storey, [model.space(key, room) for key, room in rooms])
        products = [p for host in hosts for p in model.structure(host)]
        if stair:
            products.append(model.stairs(stair))
        add("IFCRELCONTAINEDINSPATIALSTRUCTURE", _id(), "$", "$", "$", "("+",".join(products)+")", storey)
    model.contains(building, storeys)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    header = ["ISO-10303-21;", "HEADER;", "FILE_DESCRIPTION(('SMK architectural concepts'),'2;1');",
              f"FILE_NAME('SMK-ETUDE.ifc','{stamp}',('SMK'),('SMK'),'SMK 2.11','SMK','');",
              "FILE_SCHEMA(('IFC4'));", "ENDSEC;", "DATA;"]
    return ("\n".join(header + model.rows + ["ENDSEC;","END-ISO-10303-21;",""])).encode("ascii")
