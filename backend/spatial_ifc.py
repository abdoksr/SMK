"""Small IFC4 space exchange. No design prose, client metadata or external calls.

Each IfcSpace is the extrusion of a measured interior outline, not a constructed
wall, slab or door. The shared stair well and open patio are left empty. Project
coordinates and elevations are in millimetres; area quantities are in m².
"""
from datetime import datetime, timezone
from math import isfinite
from uuid import uuid4

from shapely import Polygon
from shapely.geometry.polygon import orient

from plan_quality import audit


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

    def space(self, context, parent, cell, height):
        shape = Polygon(cell["polygon"])
        if not shape.is_valid or shape.area <= 0 or abs(shape.area-cell["area_mm2"]) > .001:
            raise ValueError("Space geometry")
        points = [self.add("IFCCARTESIANPOINT","("+_number(x)+","+_number(y)+")")
                  for x,y in list(orient(shape,sign=1).exterior.coords)[:-1]]
        ring = self.add("IFCPOLYLINE","("+",".join(points+[points[0]])+")")
        profile = self.add("IFCARBITRARYCLOSEDPROFILEDEF",".AREA.","$",ring)
        solid = self.add("IFCEXTRUDEDAREASOLID",profile,self.axis,self.z,_number(height))
        body = self.add("IFCSHAPEREPRESENTATION",context,"'Body'","'SweptSolid'","("+solid+")")
        geometry = self.add("IFCPRODUCTDEFINITIONSHAPE","$","$","("+body+")")
        space = self.add("IFCSPACE",_id(),"$",_string(cell["name"]),"$","$",self.relative(parent),
                         geometry,"$",".ELEMENT.",".SPACE.","$")
        area = self.add("IFCQUANTITYAREA","'NetFloorArea'","$","$",_number(shape.area/1e6),"$")
        quantities = self.add("IFCELEMENTQUANTITY",_id(),"$","'Qto_SpaceBaseQuantities'","$","$","("+area+")")
        self.add("IFCRELDEFINESBYPROPERTIES",_id(),"$","$","$","("+space+")",quantities)
        return space


def export(floors, lang="fr"):
    if len(floors) > 1:
        from level_review import validate_stack
        validate_stack(floors)
    elif len(floors) != 1 or floors[0].get("level"):
        raise ValueError("Incomplete building")
    model = _SpatialModel()
    add = model.add
    length = add("IFCSIUNIT","*",".LENGTHUNIT.",".MILLI.",".METRE.")
    area = add("IFCSIUNIT","*",".AREAUNIT.","$",".SQUARE_METRE.")
    volume = add("IFCSIUNIT","*",".VOLUMEUNIT.","$",".CUBIC_METRE.")
    units = add("IFCUNITASSIGNMENT",f"({length},{area},{volume})")
    context = add("IFCGEOMETRICREPRESENTATIONCONTEXT","$","'Model'","3","0.00001",model.axis,"$")
    detail = ("Enveloppes spatiales indicatives, hors exécution." if lang == "fr"
              else "Conceptual spatial volumes, not for construction.")
    if len(floors) == 1:
        detail += " Hauteur supposée 3 m." if lang == "fr" else " Assumed height 3 m."
    project = add("IFCPROJECT",_id(),"$","'SMK'",_string(detail),"$","$","$",f"({context})",units)
    place = model.relative("$")
    building = add("IFCBUILDING",_id(),"$","'SMK'","$","$",place,"$","$",".ELEMENT.","$","$","$")
    model.contains(project,[building])
    storeys = []
    for plan in floors:
        if plan.get("kind") != "architecture" or any(i["severity"]=="critical" for i in audit(plan,lang)):
            raise ValueError("Invalid model")
        level = plan.get("level",{})
        z = level.get("elevation_mm",0)
        origin = model.relative(place,z)
        name = level.get("label","RDC" if lang=="fr" else "Ground floor")
        storey = add("IFCBUILDINGSTOREY",_id(),"$",_string(name),"$","$",origin,"$","$",".ELEMENT.",_number(z))
        storeys.append(storey)
        height = level.get("stairs",{}).get("floor_height_mm",3000)
        model.contains(storey, [model.space(context,origin,c,height) for c in plan["cells"]
                                if c["role"] not in ("stairs","patio") and c["group"] != "outdoor"])
    model.contains(building, storeys)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    header = ["ISO-10303-21;","HEADER;","FILE_DESCRIPTION(('SMK conceptual space volumes'),'2;1');",
              f"FILE_NAME('SMK-ESPACES.ifc','{stamp}',('SMK'),('SMK'),'SMK 2.10','SMK','');",
              "FILE_SCHEMA(('IFC4'));","ENDSEC;","DATA;"]
    return ("\n".join(header + model.rows + ["ENDSEC;","END-ISO-10303-21;",""])).encode("ascii")
