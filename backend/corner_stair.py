"""Quarter-turn residential core. Coordinates and elevations are millimetres.

The short return corridor stays OUTSIDE both flights, so the occupant arriving
at the top can reach the next departure without crossing an open shaft.
"""
from shapely import Polygon, box, union_all, get_parts, Point
from stepped_levels import Plate
from levels_layout import FLIGHT, LANDING, RAIL
from studio_plan import rect, outline, ellipse
from wc_clearance import PAN_DEPTH, USE
import stair_design as engine

SLAB = 180
HEADROOM = 2100


def select(site, preference=0):
    """Reserve the arrival, inside passage, service closet and washroom before fitting."""
    width = site.width - 2*site.wall - site.court_width
    depth = site.core_depth
    h = site.heights[0]
    if len(set(site.heights)) != 1 or min(site.roof_height, h)-SLAB < HEADROOM:
        raise ValueError("l_height")
    if site.slot < 2300 or site.slot > 4100 or depth != site.court_depth:
        raise ValueError("l_space")
    # Keep the established riser count and prefer the previous going. No
    # reduction of the 1 m flight, landing or 800 mm access path is permitted.
    count = 2*round(h/340)
    if not engine.MIN_RISE <= h/count <= engine.MAX_RISE:
        raise ValueError("l_height")
    for g in (280, 290, 300, 270):
        fits = [f for f in engine._candidates("l", count, FLIGHT, g, RAIL, LANDING)
                if width-f.width >= FLIGHT+850 and depth >= f.depth
                and f.width >= 2*FLIGHT+site.partition and f.depth >= 2*FLIGHT+site.partition]
        if fits:
            # Every split has identical rise, going, landing and total run.
            # A different split moves both access points on all storeys.
            fits.sort(key=lambda f: (abs(f.first-f.last), f.width))
            return fits[min(preference, len(fits)-1)], g
    raise ValueError("l_space")


def _points(shape):
    if shape.geom_type != "Polygon" or shape.interiors or not shape.is_valid:
        raise ValueError("l_space")
    return [(round(x), round(y)) for x,y in list(shape.simplify(0).exterior.coords)[:-1]]


def transform(s, fn):
    for step in s["steps"]:
        for field in ("nose","polygon","walk"):
            step[field] = [fn(*p) for p in step[field]]
        step["label"] = fn(*step["label"])
    for field in ("exit","opening_polygon"):
        s[field] = [fn(*p) for p in s[field]]
    s["arrival_label"] = fn(*s["arrival_label"])


def footprint(s):
    return union_all([Polygon(v["polygon"]) for v in s["steps"]])


class QuarterPlate(Plate):
    flight_preference = 0

    def stair(self):
        fit, g = select(self.site, self.flight_preference)
        h = self.site.heights[0]
        n = fit.n
        steps, edge = engine._layout("l", fit, dict(height=h, flight=FLIGHT, going=g))
        if not engine._checked(fit,steps,edge,g):
            raise ValueError("stair")
        x, y = self.a, self.top-fit.depth
        r, z = x+fit.width, self.top-FLIGHT
        down, up = self.index > 0, not self.roof
        s = dict(kind="l", turn="right", steps=steps, exit=edge, box=[x,y,r,self.top],
                 arrival_label=(fit.width+130, fit.depth-250), opening_polygon=[],
                 up=up,down=down,opening=down,risers=n,going_mm=g,flight_width_mm=FLIGHT,
                 run_mm=fit.first*g,return_mm=fit.last*g,rail_mm=RAIL,landing_mm=LANDING,
                 floor_height_mm=h,rise_mm=round(h/n,3),flight_count=2,slab_mm=SLAB)
        transform(s,lambda a,b:(round(x+a), round(y+b)))
        shape = footprint(s)
        s["opening_polygon"] = _points(shape) if down else []
        i = s["cell"] = self.space("stairs", self.tr("Escalier en L","L stair"), shape)
        self.return_edge = r
        self.water_top = z-FLIGHT-2*self.t
        self.cabinet = self.corner-min(1100,self.corner-r-FLIGHT)
        if self.water_top - self.lip - self.t < 1650:
            raise ValueError("l_bath")
        self.wall(x+FLIGHT,y,x+FLIGHT+self.t,z-self.t)
        self.wall(x+FLIGHT,z-self.t,r,z)
        self.g["stair_treads"] = [t["nose"] for t in steps]+[s["exit"]]
        rails = self.g["stair_rails"] = [
            [(x+FLIGHT,y),(x+FLIGHT,z),(r,z)]]
        # Close the unused end on the bottom and top floors.
        for active, bounds in ((up,(x,y,x+FLIGHT,y+60)),(down,(r-60,z,r,self.top))):
            if not active:
                self.objects.append(dict(cell=i, kind="guardrail", polygon=rect(*bounds)))
                rails.append(outline(*bounds))
        a,b,c = x+FLIGHT//2,y+g//2,self.top-FLIGHT//2
        m,half=r-g//2,3*g//8
        if up:
            path=[(a,b),(a,c),(m-half,c)]
            arrow=[(m+half,c),(m-half,c-g//3),(m-half,c+g//3),(m+half,c)]
        else:
            path=[(m,c),(a,c),(a,b+half)]
            arrow=[(a,b-half),(a-g//3,b+half),(a+g//3,b+half),(a,b-half)]
        self.g["stair_route"]=[path,ellipse(*path[0],g//3,g//3),arrow]
        return s

    def landing_shape(self, base, stairs):
        x,y,r,u = stairs["box"]
        z = u-FLIGHT
        # Wrap the landing round the inside of the L. End the corridor at
        # a usable storage recess instead of extending it to the outer wall.
        return union_all([base, box(x,self.lip,self.core,y),
            box(x+FLIGHT+self.t,self.lip,self.core,z-self.t),
            box(self.core,self.water_top+self.t,self.cabinet,z-self.t),
            box(r,z-self.t,self.cabinet,u)])

    def closet(self):
        x, r, y, u = self.cabinet, self.corner, self.water_top+self.t, self.top
        i = self.space("storage",self.tr("Rangement","Storage"),box(x,y,r,u))
        self.item(i,"storage",x+25,u-530,r-x-50,530)

    def services(self, access):
        self.closet()
        x,y,r,u=self.core+self.t,self.lip+self.t,self.corner,self.water_top
        self.wall(self.core,self.lip,x,u)
        self.wall(x,self.lip,r,y)
        self.wall(self.core,u,r,u+self.t)
        i=self.space("wc",self.tr("Salle d’eau + WC","Shower room + WC"),box(x,y,r,u))
        self.sliding(i,access,x+80,self.lip,self.t,800)
        # Keep arrowhead and shaft separate for DXF readers rejecting
        # a repeated tip in the middle of an open polyline.
        marker = self.g["doors"][-1]
        if len(marker) == 5 and marker[1] == marker[3]:
            self.g["doors"][-1:] = [marker[:2], marker[2:]]
        self.item(i,"shower",x,u-850,850,850)
        self.item(i,"toilet",r-1120,u-PAN_DEPTH,390,PAN_DEPTH)
        self.item(i,"basin",r-410,y+100,410,550)
        self.plan["wc_clearance_mm"]=USE
        self.window(i,[r,y+760,r+self.a,y+1310])

    def terrace(self, hall):
        self.closet()
        x,r,u = self.core+self.t,self.corner,self.water_top
        depth = round(self.site.laundry/(r-x))
        y = u-depth
        if depth<1800 or y-self.t-self.a<1800 or y>self.lip:
            raise ValueError("laundry")
        self.wall(self.core,min(y-self.t,self.low),x,u)
        self.wall(x,y-self.t,r,y)
        self.wall(self.core,u,r,u+self.t)
        self.wall(r,y-self.t,r+self.t,self.recess)
        self.wall(self.a,self.low,self.core,self.low+self.t)
        laundry=self.space("laundry",self.tr("Buanderie","Laundry"),box(x,y,r,u),self.site.laundry/1e6)
        reserved=[Polygon(c["polygon"]) for c in self.cells.values()]
        outdoors=self.inside.difference(union_all([*reserved,*self.partitions]))
        terrace=self.space("terrace",self.tr("Terrasse","Terrace"),outdoors)
        self.hinged(terrace,hall,self.a+150,self.low,-1)
        self.hinged(laundry,terrace,x+100,y-self.t,1)
        self.item(laundry,"washer",x+80,u-650,600,650)
        self.item(laundry,"basin",r-610,u-520,540,520)
        self.plan["covered_area"]=((self.core+self.t)*(self.h-self.low)+
                                   (r+self.a-x)*(self.h-y+self.t))/1e6

    def draw(self,layout,schedule):
        plan=super().draw(layout,schedule)
        s=plan["level"]["stairs"]
        if self.site.left:
            transform(s,lambda x,y:(self.w-x,y))
            s["turn"]="left"
        plan["engine_version"]="P21"
        return plan


class CourtyardLivingPlate(QuarterPlate):
    """Alternative service and reception routes for a modern open day floor."""

    def draw(self, layout, schedule):
        self.flight_preference = layout
        return super().draw(layout, schedule)

    def reception_plan(self, left, hall, layout):
        from dining import Table
        if layout == 2:
            # Preserve the screened guest door. A second, independent return
            # leads straight to the stair without traversing the kitchen.
            if not self.alternate_route:
                raise ValueError("day_route")
            super().reception_plan(left, hall, layout)
            living = next(i for i, c in self.cells.items() if c["role"] == "living")
            right = max(x for x, _ in self.cells[living]["polygon"])
            self.hinged(living, hall, right-1010, self.low, -1, opposite=True)
            return

        # Put cooking against the entrance partition. The salon now opens
        # on both the street and the court, keeping the original court door
        # on the landing. No service shortcut across a requested privacy wall.
        front, back, right = self.a, self.low, self.right
        width = min(right-left-3670, round((.34, .39)[layout]*(right-left)))
        if not self.compact or self.hall_end >= right or width < 1850 or back-front < 4000:
            raise ValueError("day")
        split = left+width
        self.wall(left, back, self.hall_end+self.t, back+self.t)
        living = self.space("living", self.tr("Séjour", "Living room"),
                            self.extend_right(box(split, front, right, back)))
        kitchen = self.space("kitchen", self.tr("Cuisine ouverte", "Open kitchen"),
                             box(left, front, split, back))
        if not self.site.privacy:
            entry = next(i for i, c in self.cells.items() if c["role"] == "entry")
            self.hinged(kitchen, entry, back-1000, left-self.t, 1, vertical=True)
        self.hinged(living, hall, split+110, back, -1)
        if layout == 1:
            self.hinged(kitchen, hall, split-1020, back, -1, opposite=True)
        self.frontage(living, split, right, 2100)
        self.frontage(kitchen, left+600, split, 1150)
        self.court_daylight(living)
        self.item(kitchen, "counter", left, front+160, 600, 2150)
        self.item(kitchen, "fridge", left, front+2360, 600, 600)
        # Reserve 900 mm behind the sofa to turn towards the court window.
        self.item(living, "sofa", right-820, back-2800, 810, 1900)
        table = Table(4, split+1450, front+1400, False)
        for kind, contour, line in table.pieces():
            self.objects.append(dict(cell=living, kind=kind, polygon=contour[:-1]))
            self.g["fixtures"].append(contour)
            if line:
                self.g["fixtures"].append(line)
        self.plan.update(furnishing=True, dining_seats=4)


def thresholds(s):
    x, y, right, top = s["box"]
    if s["turn"] == "left":
        return (box(right-FLIGHT, y-FLIGHT, right, y),
                box(x-FLIGHT, top-FLIGHT, x, top))
    return (box(x,y-FLIGHT,x+FLIGHT,y), box(right,top-FLIGHT,right+FLIGHT,top))


def verify_core(plan):
    """A bounding box cannot certify a concave stair or the return to its foot."""
    level=plan["level"]
    s=level["stairs"]
    area=footprint(s)
    rooms={c["number"]: Polygon(c["polygon"]) for c in plan["cells"]}
    corridor=rooms[level["landing_cell"]]
    steps=s["steps"]
    if (not area.equals(rooms[s["cell"]]) or area.bounds!=tuple(s["box"])
            or len(steps)+1 != s["risers"] or sum(t["landing"] for t in steps)!=1
            or not SLAB<=s["slab_mm"]<=350 or s["flight_width_mm"]!=FLIGHT or s["landing_mm"]!=LANDING
            or not 270<=s["going_mm"]<=300 or s["kind"]!="l"):
        return False
    if s["down"] and not Polygon(s["opening_polygon"]).equals(area):
        return False
    if not s["down"] and s["opening_polygon"]:
        return False
    # Reconstruct the selected flight pair independently of the projected
    # strokes. A translated riser, shifted landing or broken walk must fail.
    x,y,r,t = s["box"]
    g = s["going_mm"]
    fit = next((f for f in engine._candidates("l",s["risers"],FLIGHT,g,RAIL,LANDING)
                if (f.width,f.depth)==(r-x,t-y)),None)
    if (not fit or fit.first*g!=s["run_mm"] or fit.last*g!=s["return_mm"]
            or s["turn"] not in ("left","right") or s["rise_mm"]!=round(s["floor_height_mm"]/s["risers"],3)):
        return False
    ref,edge=engine._layout("l",fit,dict(flight=FLIGHT,going=g,height=s["floor_height_mm"],turn=s["turn"]))
    check=dict(steps=ref, exit=edge, opening_polygon=[],
               arrival_label=(-130 if s["turn"]=="left" else fit.width+130,fit.depth-250))
    transform(check,lambda a,b:(round(x+a),round(y+b)))
    if any(check[k]!=s[k] for k in ("steps","exit","arrival_label")):
        return False
    expected=[t["nose"] for t in steps]+[s["exit"]]
    if plan["geometry"]["stair_treads"]!=expected:
        return False
    start,finish=thresholds(s)
    forbidden = union_all([Polygon(o["polygon"]) for o in plan["objects"]] +
                          [Polygon(o["swing"]) for o in plan["openings"] if o["swing"]])
    # Only the landing itself is usable for returning. Do not allow a path
    # through a shaft, adjacent room or above the first flight.
    free=corridor.difference(forbidden)
    if not all(free.covers(zone) for zone in (start,finish)):
        return False
    routes=get_parts(free.buffer(-400+.001))
    if not any(part.covers(start.centroid) and part.covers(finish.centroid) for part in routes):
        return False
    for i,step in enumerate(steps,1):
        poly=Polygon(step["polygon"])
        length=FLIGHT if step["landing"] else s["going_mm"]
        if (step["number"]!=i or abs(step["z"]-s["floor_height_mm"]*i/s["risers"])>.001
                or abs(poly.area-length*FLIGHT)>.01 or not poly.contains(Point(step["label"]))):
            return False
    for active, zone in ((s["up"],start),(s["down"],finish)):
        if active and not any(o["kind"]=="open" and o["clear"]>=FLIGHT and
                              {o["a"],o["b"]}=={s["cell"],level["landing_cell"]} and
                              box(*o["box"]).distance(zone.centroid)<=FLIGHT/2 for o in plan["openings"]):
            return False
    return True


def coordinate(stack, lang, beams=()):
    """Cross-check built geometry and obstructions at each flight and landing."""
    fr=lang=="fr"
    def fail(message,english):
        raise ValueError(message if fr else english)
    first=stack[0]["level"]["stairs"]
    slab=first["slab_mm"]
    if any(p["level"]["stairs"]["slab_mm"] != slab for p in stack):
        fail("Dalles incompatibles entre niveaux.", "Inconsistent floor slabs.")
    x,y,right,top=first["box"]
    minimum=float("inf")
    for b in beams:
        if (not 1<=b["level"]<len(stack) or not 0<=b["x"]<b["right"]<=stack[0]["width"]*1000
                or not 0<=b["y"]<b["top"]<=stack[0]["depth"]*1000 or not slab<=b["drop"]<=1500):
            fail("Poutre hors emprise ou niveau absent.", "Beam outside footprint or missing storey.")
    for i,p in enumerate(stack):
        s=p["level"]["stairs"]
        if not verify_core(p) or s["steps"]!=first["steps"] or s["exit"]!=first["exit"]:
            fail("Incohérence des volées ou du chemin de retour.", "Flight or return path mismatch.")
        p["level"]["beams"]=[b for b in beams if b["level"]==i+1]
        if i==len(stack)-1:
            minimum=min(minimum,p["height_mm"]-slab)
            continue
        above=stack[i+1]
        upper=above["level"]["stairs"]
        h=p["height_mm"]
        opening=Polygon(upper["opening_polygon"])
        if (above["elevation_mm"]!=p["elevation_mm"]+h or s["floor_height_mm"]!=h
            or not opening.equals(footprint(s)) or not s["up"] or not upper["down"]):
            fail("La trémie ne correspond pas à la volée.", "Opening does not match the flight.")
        # At identical XY, compare a tread to the underside of the next
        # flight (model slab thickness assumed below the tread) or the roof overhead.
        minimum=min(minimum,h-slab)
        for step,over in zip(s["steps"],upper["steps"],strict=True):
            surface=Polygon(step["polygon"])
            limit=h+(over["z"] if upper["up"] else above["height_mm"])-slab
            minimum=min(minimum,limit-step["z"])
        for b in p["level"]["beams"]:
            shape=box(b["x"],b["y"],b["right"],b["top"])
            for step in s["steps"]:
                if shape.intersection(Polygon(step["polygon"])).area>0:
                    gap=h-b["drop"]-step["z"]
                    fail(f"Poutre sous {above['label']} dans la trémie, marche {step['number']}. Espace calculé {gap:.0f} mm. Revoir la structure.",
                         f"Beam below {above['label']} crosses the opening at step {step['number']}. Calculated gap {gap:.0f} mm. Review structure.")
            hall=next(c for c in p["cells"] if c["number"]==p["level"]["landing_cell"])
            if shape.intersection(Polygon(hall["polygon"])).area>0:
                minimum=min(minimum,h-b["drop"])
    if minimum<HEADROOM:
        fail(f"Passage vertical de {minimum:.0f} mm, objectif d’étude {HEADROOM} mm.",
             f"Clear height {minimum:.0f} mm, study target {HEADROOM} mm.")
    summary=dict(kind="l",width_mm=right-x,depth_mm=top-y,risers=first["risers"],
                 rise_mm=first["rise_mm"],going_mm=first["going_mm"],landing_mm=LANDING,
                 flight_width_mm=FLIGHT,clearance_mm=round(minimum),slab_mm=slab,
                 flights=2*(len(stack)-1),beams_checked=bool(beams),
                 warning=(("Seules les poutres saisies sont contrôlées." if beams else "Aucune poutre renseignée.")
                          +f" Dalle et épaisseur sous marches supposées de {slab} mm. Retour par palier prolongé, pièces d’eau et terrasse redistribuées. Structure et échappée à confirmer."
                          if fr else ("Only entered beams checked." if beams else "No beams supplied.")+
                          f" Assumed slab and stair depth {slab} mm. Extended return landing, rearranged bathrooms and roof. Verify structure and headroom."))
    for p in stack:
        p["stair_review"]=summary
    return summary
