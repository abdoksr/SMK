"""P14. Mixed use across a single stair, in measured millimetres.

Same room, wall, equipment, stair, route, section and export primitives as
stepped_levels. Ground flat and duplex share a foyer, not a stair: close the
private doors and each dwelling becomes a separate connected component.
"""
from dataclasses import dataclass

from shapely import Polygon, box, union_all
from shapely.errors import GEOSException

from comfort import _reach
from extended_bands import _equip
from levels_layout import BAY
from residential_geometry import draw_day, measure
from stepped_levels import Plate, Site, _mm, _option, _schedule
from studio_plan import outline


@dataclass(frozen=True)
class MixedSite(Site):
    garage: int = 0
    units: str = "family"


def schedule(site, layout):
    if site.units == "family":
        return _schedule(site, layout)
    if site.units == "flats":
        return ("flat", "flat", "flat", None)
    return ("flat", None, [("bedroom", site.text("Chambre ", "Bedroom ")+str(i))
                           for i in (2,3)], None)


class MixedPlate(Plate):
    private = None

    def commercial(self, left):
        if not self.site.garage:
            return super().commercial(left)
        # Overhead door; frame and straight approach entirely within the
        # parcel. Keep a walkable lane to the rear even with both cars parked.
        count = self.site.garage
        right, edge = self.right, self.core+self.t
        clear = 3200 if count == 1 else 5200
        offset = edge+(right-edge-clear-100)//2
        if offset < edge or self.lip-self.a < 5400:
            raise ValueError("garage")
        shape = box(left,self.a,right,self.low).union(box(edge,self.low,right,self.lip))
        room = self.space("garage", self.tr("Garage", "Garage"), shape)
        self.wall(left,self.low,self.core,self.low+self.t)
        self.wall(self.core,self.low,edge,self.lip)
        self.sliding(room, 0, offset, 0, self.a, clear)
        self.ops[-1].update(vehicle_access=True, mechanism="overhead")
        self.g["doors"].pop()  # omit the horizontal translation symbol
        for i in range(count):
            x, y = offset + 450 + i*2600, self.a+300
            self.item(room,"car",x,y,1800,4200)
            self.g["fixtures"].extend([outline(x+120,y+780,x+1680,y+3400),
                                       [(x+120,y+780),(x+260,y+1390),(x+1540,y+1390),(x+1680,y+780)],
                                       [(x+120,y+3400),(x+260,y+2920),(x+1540,y+2920),(x+1680,y+3400)]])
        return room

    def _isolate(self, hall):
        # The stair landing must span both flights. In a duplex the common
        # foyer precedes a lockable gate to the private stair and upper home.
        x, y, r, t = self.a, self.low+self.t, self.core, self.t
        original = Polygon(self.cells[hall]["polygon"])
        bottom = y
        if self.site.units == "duplex":
            bottom = y+1000+t
            foyer = self.space("corridor", self.tr("Sas commun","Shared foyer"),box(x,y,r,y+1000))
            self.wall(x,y+1000,r,bottom)
            self.hinged(foyer,hall,x+100,y+1000,-1)
            self.ops[-1].update(unit_access=True, unit_id="B")
            access = foyer
        else:
            access = hall
        self.room(hall,box(x,bottom,r,self.lip))
        self.cells[hall]["requested"] = round((r-x)*(self.lip-bottom)/1e6,2)
        self.wall(r,y,r+t,self.lip)
        shape = original.difference(box(0,0,r+t,self.top))
        self.private = self.space("corridor", self.tr("Dégagement privé","Private hall"),shape)
        self.hinged(self.private,access,y+50,r,1,vertical=True)
        self.ops[-1].update(unit_access=True, unit_id="ABC"[self.index-int(self.site.commercial)])

    def night(self, hall, kinds, layout):
        if kinds != "flat":
            return super().night(hall, kinds, layout)
        # Replace the single crosswall with the bedroom strip and the
        # residential day strip. The latter draws its own kitchen openings.
        wall = self.partitions[-1]
        left = int(wall.bounds[0])
        if not wall.equals(box(left,self.low,self.right,self.low+self.t)):
            raise ValueError("distribution")
        self.partitions.pop()
        self._isolate(hall)
        end = min(self.right-self.t-5650, max(left+2800, self.core+self.t+2450)+(0,200,400)[layout])
        if end-left < 2700 or end-self.core-self.t < 2350:
            raise ValueError("distribution")
        self.wall(left,self.low,end+self.t,self.low+self.t)
        self.wall(end,self.a,end+self.t,self.low)
        bed = self.space("bedroom",self.tr("Chambre","Bedroom"),box(left,self.a,end,self.low))
        self.hinged(bed,self.private,self.core+self.t+50,self.low,-1)
        self.frontage(bed,left,end)
        _equip(self,"bedroom",bed,left,end,self.a,self.low,False)
        draw_day(self,end+self.t,self.private,layout)

    def services(self, access):
        super().services(self.private or access)

    def hinged(self, i, j, offset, axis, sign, vertical=False, opposite=False):
        if self.private and not j and axis == self.recess and self.cells[i]["role"] == "corridor":
            i = self.private
        super().hinged(i,j,offset,axis,sign,vertical,opposite)

    def draw(self, layout, kinds):
        if self.site.units == "duplex" and self.index == 0:
            self.low -= 1000+self.t
        p = super().draw(layout, kinds)
        if self.private:
            p["level"]["court_landing_cell"] = self.private
            areas = {c["number"]: c["area"] for c in p["cells"]}
            p["quality"].update(landing_m2=areas[p["level"]["landing_cell"]],
                                private_hall_m2=areas[self.private])
        p["engine_version"] = "P14"
        return p


def _parking(plan, count):
    """Read back the reflected car footprints, approach strips and real gate."""
    doors = [o for o in plan["openings"] if o.get("vehicle_access")]
    cars = [o for o in plan["objects"] if o["kind"] == "car"]
    if len(doors) != 1 or len(cars) != count:
        raise ValueError("garage")
    door = doors[0]
    x,y,r,t = door["box"]
    floors = {c["number"]: Polygon(c["polygon"]) for c in plan["cells"]}
    ids = [c["number"] for c in plan["cells"] if c["role"] == "garage"]
    if (ids != [door["a"]] or door["kind"] != "door" or y or door["b"]
            or door["clear"] != r-x-100 or door["clear"] < 2600*count
            or door.get("mechanism") != "overhead"):
        raise ValueError("garage")
    garage = floors[door["a"]]
    mask = garage.union(box(x+50,y,r-50,t))
    parked = union_all([Polygon(o["polygon"]) for o in plan["objects"]])
    reach = _reach(plan, floors, parked)
    for car in cars:
        body = Polygon(car["polygon"])
        a,b,c,d = body.bounds
        approach = box(a-300,0,c+300,d)
        obstacles = union_all([Polygon(o["polygon"]) for o in plan["objects"] if o is not car]
                              +[Polygon(o["swing"]) for o in plan["openings"] if o.get("swing")]
                              +[Polygon(w) for k in ("walls","partitions") for w in plan["geometry"][k]])
        if (not body.equals(box(a,b,a+1800,b+4200)) or not garage.covers(body)
                or car["cell"] != door["a"] or not mask.covers(approach)
                or obstacles.intersection(approach).area):
            raise ValueError("garage")
        # At least one reachable 800 mm square beside the parked car.
        # Door swing of a particular vehicle is outside this early study.
        sides = (box(z,b+1700,z+800,b+2500) for z in (a-800,c))
        if reach.is_empty or not any(garage.covers(z) and not obstacles.intersection(z).area
                                     and reach.distance(z.centroid) <= .01 for z in sides):
            raise ValueError("garage")
    return door["clear"]


def _units(site, floors):
    if site.units == "family":
        homes = [(1,2)]
    elif site.units == "flats":
        homes = [(i,) for i in range(int(site.commercial),3)]
    else:
        homes = [(0,), (1,2)]
    # Close private doors, join floors by the actual aligned stair and
    # verify the resulting components, including every bedroom and WC.
    links, gates, roles = {}, {}, {}
    for i, p in enumerate(floors):
        for c in p["cells"]:
            key = (i,c["number"])
            roles[key] = c["role"]
            links[key] = set()
        for o in p["openings"]:
            if not o["b"] or o["kind"] not in ("door","open"):
                continue
            a, b = (i,o["a"]), (i,o["b"])
            if o.get("unit_access"):
                if o["kind"] != "door" or o["clear"] < 800 or o["unit_id"] in gates:
                    raise ValueError("access")
                gates[o["unit_id"]] = (a,b)
            else:
                links[a].add(b)
                links[b].add(a)
        stair = (i,p["level"]["stairs"]["cell"])
        if i:
            links[last].add(stair)
            links[stair].add(last)
        last = stair

    def visit(first):
        seen, todo = set(), [first]
        while todo:
            v = todo.pop()
            if v not in seen:
                seen.add(v)
                todo.extend(links[v]-seen)
        return seen

    street = next(k for k,v in roles.items() if v == "entry")
    common = visit(street)
    expected_gates = set() if site.units == "family" else set("ABC"[:len(homes)])
    if set(gates) != expected_gates or any(roles[k] in ("garage", "retail") for k in common):
        raise ValueError("access")
    result = []
    for j, indices in enumerate(homes):
        key = "ABC"[j]
        if site.units == "family":
            found = common
        else:
            if key not in gates:
                raise ValueError("access")
            a,b = gates[key]
            if a not in common:
                a,b = b,a
            if a not in common or b in common:
                raise ValueError("access")
            found = visit(b)
        expected = {k for k,v in roles.items() if k[0] in indices and v in ("bedroom","living","kitchen","wc")}
        actual = {k for k in found if roles[k] in ("bedroom","living","kitchen","wc")}
        if (expected != actual or {roles[k] for k in actual} != {"bedroom","living","kitchen","wc"}
                or any(roles[k] in ("garage", "retail") for k in found)):
            raise ValueError("access")
        for i in indices:
            floors[i]["quality"]["unit_id"] = key
        result.append(dict(id=key, levels=list(indices), bedrooms=sum(roles[k]=="bedroom" for k in found)))
    return result


def measured(site, floors):
    result = measure(site, floors)
    if site.units != "family":
        # Re-run kitchen configuration and seating checks on every day floor.
        for i in range(1,3):
            if i > int(site.commercial) and any(c["role"] == "living" for c in floors[i]["cells"]):
                measure(site, floors, day_index=i)
    homes = _units(site, floors)
    result.update(units=site.units, unit_count=len(homes), dwellings=homes, garage_spaces=site.garage,
                  garage_clear_mm=_parking(floors[0],site.garage) if site.garage else 0)
    return result


_MESSAGES = {
    "garage": ("Accès rectiligne et passage libre non vérifiés pour ce garage.",
               "Unable to verify a straight vehicle approach and clear pedestrian lane."),
    "access": ("Les portes ne séparent pas tous les logements.", "Incomplete separation of the dwellings."),
    "distribution": ("La façade ne permet pas cette répartition entre chambre, salon et cuisine.",
                     "The bedroom, living and kitchen strips do not fit this frontage."),
    "profile": ("Configuration de la cuisine ou de la réception non vérifiée.",
                "Kitchen or reception configuration not verified."),
    "laundry": ("La buanderie ne tient pas dans cette distribution.", "Laundry does not fit this layout."),
    "court_door": ("Largeur insuffisante pour les deux accès à la cour.", "Insufficient width for both court doors."),
    "day": ("Bande sur rue insuffisante pour le salon et la cuisine.", "Insufficient space for living and kitchen."),
}


def propose(*, width, depth, court_width, court_depth, side="left", start=0, commercial=False,
            heights=(3,3,3), wall=.2, partition=.1, laundry=9, roof_height=2.8, bedrooms=None,
            balanced=False, lang="fr", profile=None, garage=0, units="family"):
    """Generate complete R+2 options or explain the unsupported combination."""
    result = dict(feasible=False, issues=[], checks=[], variants=[], attempts=0)
    fr = lang == "fr"

    def fail(message, english):
        result["issues"] = [message if fr else english]
        return result

    if (type(garage) is not int or garage not in (0,1,2) or type(commercial) is not bool
            or units not in ("family","flats","duplex") or type(balanced) is not bool
            or type(start) is not int or start not in (0,1) or side not in ("left","right")):
        return fail("Vérifier le programme, le côté et le départ de la cour.",
                    "Check dwelling type, garage capacity, courtyard side and level.")
    base = commercial or bool(garage)
    if garage and commercial:
        return fail("Commerce et garage simultanés au RDC restent à étudier manuellement.",
                    "A shop and garage on the same floor require a manual study.")
    if start != int(base):
        return fail("Cour requise au R+1 sur garage ou commerce, au RDC sans local.",
                    "Start the court on level 1 above a shop or garage, on the ground otherwise.")
    if units == "duplex" and base:
        return fail("Le duplex occupe R+1 et R+2 et exige un appartement au RDC dans ce modèle.",
                    "The duplex occupies both upper levels above a ground-floor flat in this model.")
    if units == "family" and not base:
        from stepped_levels import propose as single_family
        return single_family(width=width, depth=depth, court_width=court_width, court_depth=court_depth,
                             side=side, start=start, commercial=commercial, heights=heights, wall=wall,
                             partition=partition, laundry=laundry, roof_height=roof_height, bedrooms=bedrooms,
                             balanced=balanced, lang=lang, profile=profile)
    required = 3-int(base)
    if bedrooms is None:
        bedrooms = required
    if type(bedrooms) is not int or bedrooms not in ((1,2) if units == "family" else (required,)):
        if units == "family":
            return fail("Une ou deux chambres à l’étage dans ce modèle.", "One or two bedrooms upstairs in this model.")
        if units == "duplex":
            return fail("Ce modèle prévoit une chambre au RDC et deux dans le duplex.",
                        "One bedroom in the ground flat and two in the duplex are required.")
        return fail(f"Ce modèle demande {required} chambres au total, une par étage habité.",
                    f"This model requires {required} bedrooms, one per residential storey.")
    p = {} if profile is None else profile
    if (not isinstance(p,dict) or p.get("reception","modern") not in ("modern","moroccan","both")
            or p.get("kitchen","open") not in ("open","closed","semi","courtyard")
            or type(p.get("privacy",False)) is not bool):
        return fail("Vérifier réception, cuisine et intimité.", "Check reception, kitchen and privacy.")
    if units != "family" and p.get("kitchen") == "courtyard":
        return fail("Un accès direct à la cour pour chaque cuisine est impossible aux niveaux en surplomb.",
                    "Direct court access from every kitchen is not possible above the courtyard.")
    if p.get("reception") == "both" and (bedrooms != 1 or units != "family"):
        return fail("Le salon familial supplémentaire ne tient pas dans cette distribution.",
                    "The additional family room does not fit this layout.")
    try:
        if not isinstance(heights,(list,tuple)) or len(heights)!=3:
            raise ValueError("heights")
        s = MixedSite(_mm(width),_mm(depth),_mm(court_width),_mm(court_depth),_mm(wall),_mm(partition),
                      tuple(map(_mm,heights)),_mm(roof_height),_mm(laundry)*1000,side=="left",start,
                      base,bedrooms,fr,p.get("reception","modern"),p.get("kitchen","open"),
                      p.get("privacy",False),garage,units)
    except (ValueError,ArithmeticError):
        return fail("Dimensions en mètres et trois hauteurs requises.", "Provide dimensions in metres and three heights.")
    if (not 150<=s.wall<=400 or not 80<=s.partition<=200 or not 2000<=s.roof_height<=4000
            or not all(2400<=h<=3600 or not i and commercial and 4800<=h<=6000 for i,h in enumerate(s.heights))):
        return fail("Épaisseurs ou hauteurs hors des plages du modèle.", "Thickness or height outside this model.")
    min_front = 2*s.wall+BAY+2*s.partition+2350+5650
    if units != "family" and s.width < min_front:
        return fail(f"Les logements indépendants exigent ici une façade d’au moins {min_front/1000:g} m "
                    f"pour la cage, les accès et les pièces sur rue. Façade disponible {s.width/1000:g} m.",
                    f"The independent flats need at least {min_front/1000:g} m of frontage for the stair, "
                    f"doors and street-facing rooms. Available frontage {s.width/1000:g} m.")
    if s.court_width < s.wall+1200 or s.slot<1900:
        return fail("Il faut une cour accessible et 1,90 m nets pour les sanitaires à côté de l’escalier.",
                    "An accessible court and a 1.90 m wet strip beside the staircase are required.")
    if s.depth-2*s.wall-s.core_depth-s.partition-1000 < 3550:
        return fail("La profondeur disponible pour la bande sur rue est inférieure à 3,55 m.",
                    "Available front strip depth is below 3.55 m.")
    reasons = []
    for layout in range(3):
        for hall in ((1000,1100) if balanced else (1100,1000)):
            result["attempts"] += 1
            try:
                option,reason = _option(s, layout, hall, lang, plate_cls=MixedPlate,
                                        schedule_fn=schedule, measure_fn=measured)
            except (ValueError,ArithmeticError,GEOSException) as exc:
                option = None
                reason = s.text(*_MESSAGES.get(str(exc),("Géométrie non vérifiée.","Unverified geometry.")))
            if not option:
                reasons.append(reason)
                continue
            if garage:
                option["warnings"].append(s.text(
                    "Voiture type de 1,80 × 4,20 m, porte à levage vertical. Vérifier virage depuis la rue, pente et hauteur libre.",
                    "1.80 × 4.20 m car, overhead door. Street turn, slope and headroom require verification."))
            if units == "duplex":
                option["warnings"].append(s.text(
                    "Escalier et terrasse réservés au duplex. La cour dessert le logement du RDC.",
                    "Private stair and terrace for the duplex. The court serves the ground flat."))
            option["id"] = "ABC"[len(result["variants"])]
            result["variants"].append(option)
            break
    if not result["variants"]:
        return fail(reasons[0], reasons[0])
    checks = [s.text("Escalier et sanitaires superposés, portes, passages et mobilier vérifiés par niveau.",
                     "Stair and wet stack, doors, clear routes and furniture verified per floor.")]
    if garage:
        checks.append(s.text("Garage avec approche rectiligne depuis le seuil et entrée piétonne indépendante.",
                             "Garage with straight approach from threshold and separate pedestrian entry."))
    if units != "family":
        checks.append(s.text("Les portes privatives séparent les logements. Salon, cuisine, sanitaires et chambre vérifiés.",
                             "Private doors separate the homes. Living room, kitchen, bathroom and bedroom verified."))
    result.update(feasible=True, checks=checks)
    return result
