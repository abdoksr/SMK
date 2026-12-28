"""Stacked houses with a rear recess or an internal patio.

All lengths below the API boundary are integer millimetres. Street is at y=0,
looking up the drawing. Generate with the void on the right and reflect the
entire drawing (including stair and court metadata) to put it on the left.
Room areas except explicit requests are measurements of proposals, never an
inferred user brief. No planning, fire, structure or headroom certification.
"""
from dataclasses import dataclass
from itertools import product
from math import isfinite

from shapely import Polygon, box, union_all
from shapely.errors import GEOSException

from comfort import review, bed_offset, _reach
from dining import Table, dining_valid
from extended_bands import _equip
from extended_geometry import Drawing
from levels_layout import BAY, FLIGHT, LANDING, _stairs, label_stair
from plan_geometry import reflect
from plan_quality import audit
from residential_geometry import draw_day, measure
import residential_night
from residential_services import compact_services, align_laundry
from wc_clearance import PAN_DEPTH, USE


@dataclass(frozen=True)
class Site:
    width: int
    depth: int
    court_width: int
    court_depth: int
    wall: int
    partition: int
    heights: tuple
    roof_height: int
    laundry: int
    left: bool
    start: int
    commercial: bool
    bedrooms: int
    fr: bool
    reception: str | None = None
    kitchen: str = "open"
    privacy: bool = False

    patio = False

    @property
    def court_rect(self):
        x = 0 if self.left else self.width-self.court_width
        return [x, self.depth-self.court_depth, x+self.court_width, self.depth]

    def text(self, fr, en):
        return fr if self.fr else en

    @property
    def core_depth(self):
        # A short court must not truncate the stair or the shower room.
        risers = [round(h/(680 if h >= 4800 else 340)) for h in self.heights]
        return max(self.court_depth, self.partition+3100,
                   self.partition+LANDING+(max(risers)-1)*280)

    @property
    def slot(self):
        return self.width - self.court_width - 2*self.wall - BAY - self.partition


class Plate(Drawing):
    """Reuse SMK wall cuts, leaf sweeps, room dimensions and annotation layout."""

    def __init__(self, site, level, hall, compact=False, niche=False):
        self.site = site
        self.index = level
        self.cut = level >= site.start
        self.roof = level == len(site.heights)
        self.shop = level == 0 and site.commercial
        self.tr = site.text
        footprint = (dict(shape="L", side="east", edge="north",
                          notch_width_mm=site.court_width, notch_depth_mm=site.court_depth)
                     if self.cut else None)
        if site.patio:
            footprint = dict(shape="O", side="center", rect=site.court_rect)
        env = dict(width=site.width/1000, depth=site.depth/1000,
                   wall=site.wall/1000, partition=site.partition/1000, min_door=.8)
        size = (site.width, site.depth, site.wall, site.partition, 800)
        super().__init__([], env, size, "stepped_levels", footprint)
        self.right = self.w-self.a
        self.top = self.h-self.a
        self.lip = self.top - site.core_depth
        self.recess = self.top - site.court_depth
        self.corner = self.right - site.court_width
        self.low = self.lip - hall - self.t
        self.core = self.a + BAY
        self.hall = hall
        self.hall_end = self.right
        self.compact = compact and self.cut and not self.roof and not self.shop and self.recess == self.lip
        self.niche = niche and not site.commercial and self.corner-self.core-self.t >= 2400

    def extend_right(self, shape):
        if self.hall_end < self.right:
            return shape.union(box(self.hall_end+self.t, self.low, self.right, self.lip))
        return shape

    def court_daylight(self, room):
        if self.hall_end < self.right:
            self.window(room, [self.hall_end+self.t+100, self.recess, self.right-100, self.recess+self.a])

    def space(self, role, name, shape, request=None):
        n = len(self.cells)+1
        cell = dict(number=n, name=name, role=role, group=role, master=False,
                    requested=request if request is not None else round(shape.area/1e6, 2),
                    automatic=request is None)
        self.cells[n] = cell
        self.plan["cells"].append(cell)
        self.room(n, shape)
        return n

    def stair(self):
        i = self.index
        height = self.site.heights[min(i, len(self.site.heights)-1)]
        # A double-height shop needs two stacked doglegs and an intermediate
        # landing inside the private stair, separate from any shop mezzanine.
        pairs = 2 if i == 0 and self.shop and height >= 4800 else 1
        steps = round(height/(340*pairs))
        run = self.top-self.lip-self.t-LANDING
        going = min(280, run//(steps-1))
        if going < 270 or not 140 <= height/(2*steps*pairs) <= 185:
            raise ValueError("stair")
        n = self.space("stairs", self.tr("Escalier", "Stairs"),
                       box(self.a, self.lip, self.core, self.top))
        stair = _stairs(self, n, self.lip, going, steps, height/pairs, not self.roof, i > 0)
        stair.update(floor_height_mm=height, flight_count=2*pairs, risers=steps*2*pairs,
                     intermediate_landing_mm=height//2 if pairs == 2 else None)
        self.wall(self.core, self.lip, self.core+self.t, self.top)
        return stair

    def services(self, access):
        if self.site.reception and compact_services(self, access):
            return
        x, y, r, u = self.core+self.t, self.lip+self.t, self.corner, self.top
        shape = box(x, y, r, u)
        door_x = x+120
        if self.niche and self.cut and self.site.start == 0:
            # Reclaim an entrance-side slice of the oversized wet core, while
            # preserving alignment of the remaining wet area on every floor.
            split = x+1000
            end = y+2200
            shape = shape.difference(box(x, y, split+self.t, end+self.t))
            store = self.space("storage", self.tr("Rangement", "Storage"), box(x,self.lip,split,end))
            self.wall(split,self.lip,split+self.t,end)
            self.wall(x,end,split+self.t,end+self.t)
            self.item(store,"storage",x+40,end-600,920,600)
            xwall = split+self.t
            door_x = xwall+40
        else:
            xwall = x
        n = self.space("wc", self.tr("WC" if self.shop else "Salle d’eau + WC",
                                     "WC" if self.shop else "Shower room + WC"), shape)
        self.wall(xwall, self.lip, r if self.cut else self.right, y)
        self.hinged(n, access, door_x, self.lip, 1)
        self.item(n, "toilet", r-695 if self.shop else x+305, u-PAN_DEPTH, 390, PAN_DEPTH)
        self.item(n, "basin", r-410, y+(1750 if self.niche and self.cut and self.site.start == 0 else 240), 410, 550)
        self.plan["wc_clearance_mm"] = USE
        if not self.shop:
            self.item(n, "shower", r-850, u-850, 850, 850)
        if self.cut:
            self.wall(r, self.lip, r+self.t, self.recess)
            sill = max(y+920, self.recess+self.a+60)
            end = min(sill+550, u-1150)
            if end-sill < 400:
                raise ValueError("court")
            self.window(n, [r, sill, r+self.a, end])
        else:
            self.wall(r, y, r+self.t, u)
            store = self.space("storage", self.tr("Réserve", "Store"), box(r+self.t, y, self.right, u))
            self.hinged(store, access, r+self.t+100, self.lip, 1)
            _equip(self, "storage", store, r+self.t, self.right, y, u, True)

    def terrace(self, hall):
        """Separate the roof access from actual outdoor surface and laundry."""
        if self.site.reception and align_laundry(self, hall):
            return
        x, r, u = self.core + self.t, self.corner, self.top
        if self.site.laundry < (r-x)*1800:
            r = min(r-self.t-1000, x+self.site.laundry//2000)
        if r-x < 1700:
            raise ValueError("laundry")
        y = u - round(self.site.laundry/(r-x))
        if y - self.t - self.a < 1800 or u-y < 1800:
            raise ValueError("laundry")
        laundry = self.space("laundry", self.tr("Buanderie", "Laundry"), box(x, y, r, u),
                             self.site.laundry / 1e6)
        self.wall(x, y-self.t, r, y)
        if r < self.corner:
            self.wall(r, y-self.t, r+self.t, u)
        edge = self.t if r < self.corner else self.a
        self.plan["covered_area"] = ((self.core+self.t)*(self.h-self.low) +
                                     (r+edge-x)*(self.h-y+self.t))/1e6
        self.wall(self.core, min(y-self.t, self.low), x, self.lip)
        self.wall(self.a, self.low, self.core, self.low+self.t)
        reserved = [Polygon(c["polygon"]) for c in self.cells.values()]
        outdoors = self.inside.difference(union_all([*reserved, *self.partitions]))
        n = self.space("terrace", self.tr("Terrasse", "Terrace"), outdoors)
        self.hinged(n, hall, self.a+150, self.low, -1)
        self.hinged(laundry, n, x+120, y-self.t, 1)
        self.item(laundry, "washer", x+80, u-650, 600, 650)
        self.item(laundry, "basin", r-610, u-520, 540, 520)

    def frontage(self, n, x, r, span=1550):
        width = min(span, r-x-500)
        start = (x+r-width)//2
        self.window(n, [start, 0, start+width, self.a])

    def commercial(self, left):
        r, s = self.right, self.core+self.t
        shop_shape = box(left, self.a, r, self.low).union(box(s, self.low, r, self.lip))
        n = self.space("retail", self.tr("Commerce", "Shop"), shop_shape)
        self.wall(left, self.low, self.core, self.low+self.t)
        self.wall(self.core, self.low, s, self.lip)
        self.hinged(n, 0, left+150, 0, 1)
        self.frontage(n, left+1350, r, 3200)
        return n

    def day(self, left, hall, layout, entry):
        right, front, back = self.right, self.a, self.low
        kw = min(right-left-3850, max(1850, round(.31*(right-left))))
        if kw < 1850 or back-front < 3550:
            raise ValueError("day")
        if layout == 1:
            l, r, k, end = left+kw, right, left, left+kw
        else:
            l, r, k, end = left, right-kw, right-kw, right
        # Alternatives change the connections, not only the split ratio.
        service = layout == 1 and entry and back-front >= 4070
        open_hall = layout == 1 and not service
        self.wall(end if open_hall else left, back, self.hall_end+self.t if self.hall_end<right else right, back+self.t)
        living_shape = box(l, front, r, back)
        kitchen_shape = box(k, front, end, back+self.t if open_hall else back)
        if layout == 1:
            living_shape = self.extend_right(living_shape)
        else:
            kitchen_shape = self.extend_right(kitchen_shape)
        day = self.space("living", self.tr("Séjour", "Living room"), living_shape)
        kitchen = self.space("kitchen", self.tr("Cuisine ouverte", "Open kitchen"), kitchen_shape)
        self.court_daylight(day if layout == 1 else kitchen)
        if service:
            self.hinged(kitchen, entry, back-980, left-self.t, 1, vertical=True)
        self.hinged(day, hall, l+100, back, -1)
        self.frontage(day, l, r, 2100)
        self.frontage(kitchen, k, end, 1150)
        side = k if k == left else end-600
        self.item(kitchen, "counter", side, front+160, 600, 2150)
        self.item(kitchen, "fridge", side, front+2360, 600, 600)
        if layout == 2:
            self.hinged(kitchen, hall, k+100, back, -1)
        self.item(day, "sofa", r-820, front+300, 810, 1900)
        table = Table(4, l+1450, front+1450, False)
        for kind, contour, line in table.pieces():
            self.objects.append(dict(cell=day, kind=kind, polygon=contour[:-1]))
            self.g["fixtures"].append(contour)
            if line:
                self.g["fixtures"].append(line)
        self.plan.update(furnishing=True, dining_seats=4)

    def night(self, hall, kinds, layout):
        usable = self.right - self.a - self.t
        split = self.a + round(usable * (.5, .55, .45)[layout])
        if len(kinds) == 2:
            self.wall(split, self.a, split+self.t, self.low)
            spans = [(self.a, split), (split+self.t, self.right)]
        else:
            spans = [(self.a, self.right)]
        for (role, name), (l, r) in zip(kinds, spans, strict=True):
            if r-l < 2700:
                raise ValueError("sleep")
            shape = box(l, self.a, r, self.low)
            n = self.space(role, name, self.extend_right(shape) if r==self.right else shape)
            if role == "bedroom" and residential_night.offset(self, n, hall, l, r):
                self.frontage(n, l, r)
                continue
            self.hinged(n, hall, l+100, self.low, -1)
            self.frontage(n, l, r)
            if r==self.right:
                self.court_daylight(n)
            if role == "bedroom" and r == self.right and self.hall_end < self.right:
                # Keep access to the new window bay clear: the usual wardrobe
                # along the back would close the entire width of the return.
                h = self.low-self.a
                self.item(n, "bed", r-1980, self.a+bed_offset(h,580,225),1950,1400)
                self.item(n, "wardrobe", r-580, self.low-1800,580,1300)
            else:
                _equip(self, "living" if role == "family" else role, n, l, r, self.a, self.low, False)

    # Subclasses may change reception access without duplicating the stack.
    reception_plan = draw_day

    def landing_shape(self, base, stairs):
        return base

    def draw(self, layout, schedule):
        stairs = self.stair()
        short = self.roof or self.shop
        residential_day = self.site.reception and not (short or schedule)
        direct = residential_day and self.site.kitchen == "courtyard"
        if residential_day and getattr(self, "side_court", False):
            self.hall_end = self.day_end(layout)
            self.wall(self.hall_end, self.low+self.t, self.hall_end+self.t, self.recess)
        elif residential_day and (direct or self.compact):
            # Maintain a second, independent door from the landing to the court.
            end = self.right - self.t - 1100
            if end >= self.corner + self.a + 1200:
                self.hall_end = end
                self.wall(end, self.low+self.t, end+self.t, self.recess)
            elif direct:
                raise ValueError("court_door")
        elif self.compact:
            # Preserve a direct route to every door and the courtyard access.
            # The rightmost habitable room can then gain its own court-facing
            # bay, without sacrificing any existing room or opening.
            end = max(self.corner+self.a+1200, self.right-1450)
            if not schedule and layout == 2:
                left = self.a + ((1200,1300,1400)[layout]+self.t if self.index == 0 else 0)
                kw = min(self.right-left-3850, max(1850, round(.31*(self.right-left))))
                end = max(end,self.right-kw+100+self.door+100)
            if getattr(self, "side_court", False):
                end = self.night_end(layout, schedule)
            if self.right-end >= self.t+800:
                self.hall_end = end
                self.wall(end,self.low+self.t,end+self.t,self.lip)
        landing = box(self.a, self.low+self.t, self.core if short else self.hall_end, self.lip)
        if self.cut and not short and self.recess > self.lip:
            landing = landing.union(box(self.corner+self.t, self.lip, self.hall_end, self.recess))
        hall = self.space("corridor", self.tr("Palier", "Landing"), self.landing_shape(landing, stairs))
        if self.roof:
            self.terrace(hall)
        else:
            left, entry = self.a, None
            if self.index == 0:
                edge = left+(1200, 1300, 1400)[layout]
                entry = self.space("entry", self.tr("Entrée", "Entrance"), box(left, self.a, edge, self.low+self.t))
                self.wall(edge, self.a, edge+self.t, self.low+self.t)
                self.hinged(entry, 0, left+100, 0, 1)
                left = edge+self.t
            if self.shop:
                access = self.commercial(left)
            else:
                access = hall
                if schedule:
                    self.wall(left, self.low, self.hall_end+self.t if self.hall_end<self.right else self.right, self.low+self.t)
                    self.night(hall, schedule, layout)
                elif residential_day:
                    self.reception_plan(left, hall, layout)
                else:
                    self.day(left, hall, layout, entry)
            self.services(access)
            if self.index == self.site.start and getattr(self, "side_court", False):
                self.court_entry(hall)
            elif self.index == self.site.start:
                offset = (self.corner+self.a+100 if self.hall_end<self.right else
                          self.corner+self.a+(self.site.court_width-self.a-1000)//2)
                self.hinged(hall, 0, offset, self.recess, -1)
                self.ops[-1]["court_access"] = True
        from residential_edit import side_window
        side_window(self)
        from residential_climate import add_court_window
        add_court_window(self)
        plan = self.finish()
        if stairs.get("kind") != "l":
            label_stair(self, stairs)
        plan.setdefault("covered_area", self.outer.area/1e6)
        i = self.index
        heights = self.site.heights
        labels = [self.tr("RDC", "Ground floor"), *[self.tr(f"R+{n}", f"Level {n}") for n in range(1, len(heights))],
                  self.tr("Terrasse", "Roof")]
        level = dict(index=i, label=labels[i], elevation_mm=sum(heights[:i]),
                     stairs=stairs, landing_depth_mm=self.hall, landing_cell=hall)
        plan.update(level=level, engine_version="P16" if len(heights)==4 or self.site.patio else "P14" if self.site.reception else "P12", label=level["label"], elevation_mm=level["elevation_mm"],
                    height_mm=self.site.roof_height if self.roof else heights[i],
                    court_mm=None, footprint_area=self.outer.area/1e6)
        if self.cut:
            plan["court_mm"] = self.site.court_rect
        plan["outdoor"] = round(sum(c["area_mm2"] for c in self.cells.values() if c["role"] == "terrace")/1e6, 2)
        plan["usable_area"] = round(sum(c["area_mm2"] for c in self.cells.values()
                                        if c["role"] not in ("stairs", "terrace"))/1e6, 2)
        plan["indoor_area"] = round(plan["area"]-plan["outdoor"], 2)
        plan["requested_area"] = None
        if self.site.left:
            reflect(plan, east=True)
            if self.cut:
                plan["footprint"]["side"] = "west"
                plan["court_mm"] = [0, self.recess+self.a, self.site.court_width, self.h]
            x, y, r, u = stairs["box"]
            stairs["box"] = [self.w-r, y, self.w-x, u]
        plan["quality"] = _measures(plan)
        level["section"] = dict(base_mm=plan["elevation_mm"], top_mm=plan["elevation_mm"]+plan["height_mm"],
                                height_mm=plan["height_mm"], risers=stairs["risers"] if not self.roof else 0,
                                rise_mm=stairs["rise_mm"] if not self.roof else None,
                                court_open=bool(plan["court_mm"]))
        return plan


def _measures(plan):
    """Report exact geometry, not a subjective quality or compliance score."""
    rooms = {c["number"]: c for c in plan["cells"]}
    court = plan["court_mm"]
    names = []
    for o in plan["openings"]:
        if o["kind"] != "window" or o["b"] or not court:
            continue
        x,y,r,u = o["box"]
        cx,cy,cr,cu = court
        if ((u == cy or y == cu) and cx <= x < r <= cr or
                cy <= y < u <= cu and (x == cr or r == cx)):
            if rooms[o["a"]]["name"] not in names:
                names.append(rooms[o["a"]]["name"])
    def area(roles):
        return round(sum(c["area_mm2"] for c in rooms.values() if c["role"] in roles)/1e6,2)
    return dict(circulation_m2=area({"stairs","corridor"}), landing_m2=area({"corridor"}),
                wet_room_m2=area({"wc"}), storage_m2=area({"storage"}),
                court_window_rooms=names)


def _schedule(site, layout):
    tr = site.text
    night = [("bedroom", tr("Chambre", "Bedroom")+" "+str(n+1)) for n in range(site.bedrooms)]
    count = 2*(len(site.heights)-int(site.commercial)-1)
    if len(night) < count:
        night.append(("family", tr("Salon familial", "Family room")))
    if len(night) < count:
        night.append(("office", tr("Bureau", "Study")))
    # Five uses on three upper floors. Keep a full-width family room
    # together instead of inventing a sixth room or repeating a bedroom.
    if len(night) == 5:
        bedrooms, family, study = night[:3], night[3], night[4]
        schedules = ([bedrooms[:2], [bedrooms[2], study], [family]],
                     [[family], [study, bedrooms[0]], bedrooms[1:]],
                     [[bedrooms[2], study], [family], bedrooms[:2]])
        return (None, *schedules[layout], None)
    if layout == 1:
        night.reverse()
    if layout == 2 and len(night) == 4:
        night[1], night[3] = night[3], night[1]
    if layout == 2 and len(night) == 6:
        night[1], night[5] = night[5], night[1]
    pairs = [night[i:i+2] for i in range(0, len(night), 2)]
    return (*([None]*(1+int(site.commercial))), *pairs, None)


def _validate_stack(site, plans):
    """Check landings on both flights, stacked wet areas, street and court access."""
    roof = len(site.heights)
    if len(plans) != roof+1:
        return False
    shaft = plans[0]["level"]["stairs"]["box"]
    x, y, r, top = shaft
    corner = plans[0]['level']['stairs'].get('kind') == 'l'
    if not corner and (r-x != BAY or top-y != site.core_depth):
        return False
    wet = None
    bedrooms = 0
    for index, p in enumerate(plans):
        level = p["level"]
        stairs = level["stairs"]
        if (level["index"] != index or level["elevation_mm"] != sum(site.heights[:index])
                or p["elevation_mm"] != level["elevation_mm"]
                or p["height_mm"] != (*site.heights, site.roof_height)[index]
                or (stairs["down"], stairs["up"], stairs["opening"]) != (index > 0, index < roof, index > 0)
                or stairs["box"] != shaft or stairs["landing_mm"] < LANDING
                or stairs["flight_width_mm"] != FLIGHT or not 270 <= stairs["going_mm"] <= 300
                or (not corner and top-y != stairs["run_mm"]+stairs["landing_mm"]+site.partition)
                or abs(stairs["risers"]*stairs["rise_mm"]-site.heights[min(index, roof-1)]) > .03):
            return False
        rooms = {c["number"]: Polygon(c["polygon"]) for c in p["cells"]}
        hall = level["landing_cell"]
        if corner:
            from corner_stair import verify_core
            if not verify_core(p):
                return False
        else:
            if (not rooms[stairs["cell"]].equals(box(*shaft))
                    or not rooms[hall].covers(box(x, y-FLIGHT, r, y))
                    or not any(o["kind"] == "open" and {o["a"], o["b"]} == {stairs["cell"], hall}
                               and list(o["box"]) == [x, y, r, y] for o in p["openings"])):
                return False
            obstacles = union_all([Polygon(o["polygon"]) for o in p["objects"]] +
                                  [Polygon(o["swing"]) for o in p["openings"] if o["swing"]])
            up, down = (r-FLIGHT, x) if site.left else (x, r-FLIGHT)
            for active, start in ((stairs["up"], up), (stairs["down"], down)):
                if active and obstacles.intersection(box(start, y-FLIGHT, start+FLIGHT, y+FLIGHT)).area:
                    return False
        expected = None
        if index >= site.start:
            expected = site.court_rect
        if expected != p["court_mm"]:
            return False
        court_doors = street_doors = kitchen_doors = 0
        for o in p["openings"]:
            if o["a"] and o["b"]:
                continue
            # Street, or a measured face of the recess. No party-wall windows.
            a, b, c, d = o["box"]
            street = b == 0
            court = expected and (d == expected[1] and expected[0] <= a < c <= expected[2]
                                  or expected[1] <= b < d <= expected[3]
                                  and (a == expected[2] if site.left else c == expected[0]))
            if site.patio:
                court = court or (b == expected[3] and expected[0] <= a < c <= expected[2]
                                  or a == expected[2] and expected[1] <= b < d <= expected[3])
            side_street = (o.get("side_street") and o["kind"] == "window"
                           and (a == 0 or c == site.width) and 0 <= b < d <= site.depth)
            if not street and not court and not side_street:
                return False
            if o["kind"] == "door":
                if street:
                    street_doors += 1
                elif (o.get("court_access") and o["a"] == level.get("court_landing_cell", hall)
                      and any(c["number"] == o["a"] and c["role"] == "corridor" for c in p["cells"])):
                    court_doors += 1
                elif o.get("court_access") and any(c["number"] == o["a"] and c["role"] == "kitchen"
                                                   for c in p["cells"]):
                    kitchen_doors += 1
                else:
                    return False
        if (street_doors != (1+int(site.commercial)+int(bool(getattr(site, "combined", False))) if index == 0 else 0)
                or kitchen_doors != int(site.kitchen == "courtyard" and index == site.start)
                or court_doors != int(index == site.start)):
            return False
        bedrooms += sum(c["role"] == "bedroom" for c in p["cells"])
        slab = [rooms[c["number"]] for c in p["cells"] if c["role"] in ("wc", "laundry")]
        if len(slab) != 1:
            return False
        if wet is not None:
            if index < roof and not wet.equals(slab[0]):
                return False
            if index == roof and wet.intersection(slab[0]).is_empty:
                return False
        wet = slab[0]
        if index == roof and abs(wet.area-site.laundry) > 5000:
            return False
    return bedrooms == site.bedrooms


def _option(*args, **kwargs):
    return residential_night.checked_option(_checked_option, *args, **kwargs)


def _checked_option(site, layout, hall, lang, compact=False, niche=False, *, night_edits,
            plate_cls=Plate, schedule_fn=_schedule, measure_fn=measure, alternate_route=False):
    plans, warnings = [], []
    for index, schedule in enumerate(schedule_fn(site, layout)):
        cls = plate_cls
        if not index and alternate_route and site.commercial and plate_cls is Plate:
            from mixed_residential import ServicePlate
            cls = ServicePlate
        plate = cls(site, index, hall, compact, niche)
        plate.night_edits = night_edits
        plate.alternate_route = alternate_route and index == 0
        plan = plate.draw(layout, schedule)
        findings = audit(plan, lang)+review(plan, lang)
        # A new courtyard-facing bay must itself be reachable (not merely a
        # disconnected strip of usable area obstructed by existing furniture).
        if plan.get("court_mm"):
            cx, cy, cr, cu = plan["court_mm"]
            window_bays = []
            for o in plan["openings"]:
                if o["kind"] != "window":
                    continue
                x, y, r, u = o["box"]
                if u == cy and cx <= x < r <= cr:
                    window_bays.append((o["a"], box((x+r)/2-400, y-800, (x+r)/2+400, y)))
                elif site.patio and y == cu and cx <= x < r <= cr:
                    window_bays.append((o["a"], box((x+r)/2-400, u, (x+r)/2+400, u+800)))
                elif site.patio and x == cr and cy <= y < u <= cu:
                    window_bays.append((o["a"], box(r, (y+u)/2-400, r+800, (y+u)/2+400)))
            if window_bays:
                floors = {c["number"]: Polygon(c["polygon"]) for c in plan["cells"]}
                obstacles = union_all([Polygon(o["polygon"]) for o in plan["objects"]])
                reach = _reach(plan, floors, obstacles)
                for room, square in window_bays:
                    if (reach.is_empty or not floors[room].covers(square) or obstacles.intersection(square).area > 1
                            or reach.distance(square.centroid) > 0.01):
                        return None, site.text("Accès à la baie sur cour insuffisant.", "Insufficient access to courtyard window.")
        for item in findings:
            detail = f"{plan['label']} · {item['location']} · {item['message']}"
            if item["severity"] == "critical" or item["id"] in ("FITTING_ACCESS", "APPROACH_SWING"):
                return None, detail
            warnings.append(detail)
        if plan.get("furnishing") and not dining_valid(plan):
            return None, site.text("Recul et accès à la table insuffisants.", "Insufficient dining clearance.")
        plan["issues"] = findings
        plans.append(plan)
    if not _validate_stack(site, plans):
        return None, site.text("Superposition des niveaux ou accès à revoir.", "Review stack alignment and access.")
    if any(p["level"]["section"]["top_mm"] != q["level"]["section"]["base_mm"]
           for p,q in zip(plans,plans[1:])):
        return None, site.text("Hauteurs superposées incohérentes.", "Inconsistent vertical elevations.")
    if plans[0]["level"]["stairs"].get("kind") == "l":
        from corner_stair import coordinate
        coordinate(plans, lang)
        if plans[0].get("side_court"):
            warnings.append(site.text(
                "Accès latéral à la cour par le retour de l’escalier. Trajet plus long à apprécier. "
                "Placard intégré à la surface du palier. Confirmer les menuiseries coulissantes.",
                "Side courtyard access via the stair return. Review the longer route. "
                "Cupboard included in landing area. Confirm sliding door hardware."))
        warnings.append(site.text("Coupe développée de l’escalier. Dalle et hauteurs à confirmer.",
                                  "Developed stair section. Check slab and actual heights."))
    else:
        warnings.append(site.text(
            "Coupe de principe : cotes sol à sol uniquement ; dalle, hauteur libre et échappée d’escalier à valider.",
            "Indicative section: floor-to-floor levels only; slab, clear height and stair headroom require validation."))
    measured = {"residential": measure_fn(site, plans)} if site.reception else {}
    return dict(floors=plans, warnings=warnings, **measured, usable_area=round(sum(p["usable_area"] for p in plans), 2),
                section=[p["level"]["section"] for p in plans]), None


def _mm(value):
    if (type(value) not in (int, float) or not isfinite(value) or value <= 0 or value > 100
            or abs(value*1000-round(value*1000)) > .00001):
        raise ValueError("dimension")
    return round(value*1000)


def propose(*, width, depth, court_width, court_depth, side="left", start=0, commercial=False,
            heights=(3, 3, 3), wall=.2, partition=.1, laundry=9, roof_height=2.8, bedrooms=None,
            balanced=False, lang="fr", profile=None, storeys=3, stair_kind="u"):
    """Propose a programme from a rectangular lot in metres, never a compliance verdict.

    The drawing uses a validated common core, an upper wet stack and a front
    day/night strip. Balanced mode tries the compact landing first. Any failed
    floor invalidates its complete alternative. No user programme is rescaled.
    """
    result = dict(feasible=False, issues=[], checks=[], variants=[], attempts=0)
    fr = lang == "fr"

    def fail(message, english):
        result["issues"] = [message if fr else english]
        return result

    if stair_kind not in ("u", "l"):
        return fail("Choisir un escalier en U ou en L.", "Choose a U or L stair.")
    if type(storeys) is not int or storeys not in (3, 4):
        return fail("Préciser un R+2 ou R+3.", "Specify three or four storeys.")
    if bedrooms is None:
        bedrooms = 2 if commercial else 3
    if (side not in ("left", "right", "center") or type(start) is not int or start not in (0, 1)
            or type(commercial) is not bool or type(balanced) is not bool):
        return fail("Préciser le côté de la cour et son départ au RDC ou au R+1.",
                    "Specify the rear corner and the court start level (ground or first floor).")
    if commercial and start != 1:
        return fail("Le schéma avec commerce exige une cour à partir du R+1. Confirmer ce point.",
                    "This retail layout requires a court from level 1. Confirm this choice.")
    capacity = 2*(storeys-int(commercial)-1)
    minimum = max(capacity-3, storeys-1-int(commercial))
    if type(bedrooms) is not int or not minimum <= bedrooms <= capacity:
        return fail(f"Cette distribution accueille {minimum} à {capacity} chambres.",
                    f"This layout supports {minimum} to {capacity} bedrooms.")
    choices = {}
    if profile is not None:
        if (not isinstance(profile, dict) or profile.get("reception", "modern") not in ("moroccan","modern","both")
                or profile.get("kitchen","open") not in ("open","closed","semi","courtyard")
                or type(profile.get("privacy",False)) is not bool):
            return fail("Vérifier les choix de réception, de cuisine et d’intimité.",
                        "Check reception, kitchen and privacy choices.")
        choices = dict(reception=profile.get("reception","modern"),
                       kitchen=profile.get("kitchen","open"), privacy=profile.get("privacy",False))
        if choices["reception"] == "both" and bedrooms >= capacity:
            return fail("Aucun espace libre pour le salon familial avec ce nombre de chambres dans ce modèle.",
                        "No free space for the family room with this bedroom count in this layout family.")
        if choices["kitchen"] == "courtyard" and start != int(commercial):
            return fail("L’accès direct exige une cour qui débute au niveau de la cuisine.",
                        "A direct courtyard door requires the court to start on the kitchen level.")
    site_cls, plate_cls = Site, Plate
    if stair_kind == "l":
        if side == "center" or commercial or start:
            return fail("Le L nécessite une maison avec cour arrière latérale depuis le RDC.",
                        "L stairs require a house with a rear corner court from ground level.")
        from corner_stair import QuarterPlate
        plate_cls = QuarterPlate
    if side == "center":
        if commercial or start != 0 or choices.get("kitchen") == "courtyard":
            return fail("Patio central étudié depuis le RDC, sans commerce ni accès cuisine direct.",
                        "Central patio supported from ground level without retail or a direct kitchen door.")
        from patio_levels import PatioSite, PatioPlate
        site_cls, plate_cls = PatioSite, PatioPlate
    try:
        if not isinstance(heights, (list, tuple)) or len(heights) != storeys:
            raise ValueError("heights")
        site = site_cls(_mm(width), _mm(depth), _mm(court_width), _mm(court_depth), _mm(wall), _mm(partition),
                    tuple(map(_mm, heights)), _mm(roof_height), _mm(laundry)*1000,
                    side == "left", start, commercial, bedrooms, fr, **choices)
    except (ValueError, ArithmeticError):
        return fail(f"Fournir les dimensions positives en mètres et {storeys} hauteurs de sol à sol.",
                    f"Provide positive dimensions in metres and {storeys} floor-to-floor heights.")
    if (not 150 <= site.wall <= 400 or not 80 <= site.partition <= 200
            or not 2000 <= site.roof_height <= 4000
            or not all(2400 <= h <= 3600 or i == 0 and commercial and 4800 <= h <= 6000
                       for i, h in enumerate(site.heights))):
        return fail("Épaisseurs ou hauteurs hors des plages du modèle. Sol à sol de 2,40 à 3,60 m, "
                    "ou de 4,80 à 6 m pour le commerce en double hauteur.",
                    "Thickness or height outside model range. Floor-to-floor height must be 2.40–3.60 m "
                    "or 4.80–6.00 m for the double-height shop.")
    if site.court_width < site.wall+1200 or site.slot < 1900:
        return fail(f"Dans cette distribution, la cour laisse {site.slot/1000:g} m pour les pièces d’eau. "
                    "Il faut au moins 1,90 m nets à côté de la cage et une cour assez large pour une porte.",
                    f"The court leaves {site.slot/1000:g} m for wet rooms. This layout needs at least 1.90 m "
                    "beside the stair and a court wide enough for a doorway.")
    front = site.depth-2*site.wall-site.core_depth-site.partition-FLIGHT
    if site.patio:
        x, y, r, u = site.court_rect
        front = y-2*site.wall-site.partition-FLIGHT
        if (not x < site.width/2 < r or not y < site.depth/2 < u or
                site.width-r-2*site.wall < 2700 or site.depth-u-2*site.wall < 2900):
            return fail("Patio intérieur impossible dans ce modèle. Prévoir 2,70 m nets à droite et 2,90 m au fond.",
                        "This courtyard layout needs 2.70 m clear on the right and 2.90 m behind the patio.")
    if front < 3550:
        return fail(f"La bande sur rue mesure au plus {front/1000:g} m de profondeur dans ce modèle. "
                    "La distribution proposée demande 3,55 m pour le mobilier et les accès.",
                    f"The front strip is at most {front/1000:g} m deep. This layout needs 3.55 m for furniture and access.")
    explanations = {
        "l_space": ("Le L, son palier d’arrivée, le passage et la salle d’eau ne tiennent pas ensemble dans ce noyau.",
                    "The L stair, its arrival, the return path and bathroom do not fit this core."),
        "l_height": ("Hauteurs incompatibles avec les volées superposées et la dalle de 180 mm.",
                     "Heights incompatible with stacked flights and 180 mm slab."),
        "l_bath": ("La salle d’eau n’a plus assez de profondeur avec le L et le passage.",
                   "Insufficient bathroom depth beside the L stair and its return path."),
        "profile": ("Les choix résidentiels ne sont pas tous vérifiés dans ce modèle.",
                    "The layout could not satisfy all residential choices."),
        "sedari": ("Recul insuffisant pour le sedari en L et sa zone d’usage de 80 cm.",
                   "Insufficient clearance for the L-shaped seating and its 800 mm approach."),
        "court_route": ("Accès de 80 cm aux deux portes sur cour non vérifié.",
                        "Could not verify an 800 mm route to both court doors."),
        "court_door": ("Cour trop étroite pour les deux accès depuis le palier et la cuisine.",
                       "The court is too narrow for separate doors from the landing and kitchen."),
        "court": ("Profondeur de cour insuffisante pour la baie hors douche dans ce modèle.",
                  "The court depth does not accommodate a window away from the shower in this layout."),
        "day_route": ("Accès au salon ou à la cuisine insuffisant pour un passage de 80 cm.",
                      "Insufficient clearance for an 800 mm route to the living room or kitchen."),
        "day": ("Largeur insuffisante pour le séjour, la cuisine et la table.", "Too narrow for living, kitchen and dining."),
        "sleep": ("La façade ne permet pas deux chambres dans ce schéma.", "The front is too narrow for this bedroom layout."),
        "stair": ("Le giron ou le palier ne tient pas dans la profondeur disponible.",
                  "Stair going or landing does not fit the available depth."),
        "laundry": ("La buanderie demandée ne tient pas sur cette terrasse.", "Laundry does not fit this roof layout."),
    }
    first_failure = None
    compact_possible = site.core_depth == site.court_depth
    niche_possible = not site.patio and not site.commercial and site.start == 0 and site.slot >= 2400
    refinements = [(c,n) for c,n in ((True,True),(True,False),(False,True),(False,False))
                   if (not c or compact_possible) and (not n or niche_possible)]
    if stair_kind == "l":
        refinements = [(c, False) for c in ((True, False) if compact_possible else (False,))]
    plate_types = (plate_cls,)
    if stair_kind == "l" and site.reception == "modern" and site.kitchen == "open":
        # An explicitly sized salon needs the width solver on the original
        # rectangular day strip. Never supersede that request for diversity.
        from residential_edit import target_m2
        if not target_m2.get():
            from corner_stair import CourtyardLivingPlate
            from compact_l24 import SidePlate, SideGardenPlate
            plate_types = ((SideGardenPlate, CourtyardLivingPlate, plate_cls)
                           if balanced else (SidePlate, plate_cls))
    for layout in range(3):
        halls = (1000, 1100) if balanced else (1100, 1000)
        # Try the service connection / screened guest route first. Keep the
        # original distribution available if a tighter plate cannot fit it.
        alternate = (site.reception and not site.commercial and
                     (layout == 2 or layout == 1 and site.kitchen in ("closed", "courtyard")))
        # Reuse the shop lobby options also for stacks with three upper floors.
        # If their complete geometry fails, retry the original direct route.
        shop_lobby = site.commercial and site.reception and layout != 0
        routes = (True, False) if alternate or shop_lobby else (False,)
        # Each candidate goes through the very same floor and stack audits.
        # Keep the original compact and full landings available as fallback.
        for candidate, reroute, (compact, niche), hall in product(plate_types, routes, refinements, halls):
            result["attempts"] += 1
            try:
                option, reason = _option(site, layout, hall, lang, compact, niche, plate_cls=candidate, alternate_route=reroute)
                if option and candidate is not plate_cls:
                    from plan_circulation import links, walkable
                    ground = option["floors"][0]
                    if links(ground) != walkable(ground):
                        raise ValueError("day_route")
            except (ValueError, ArithmeticError, GEOSException) as error:
                pair = explanations.get(str(error), ("Géométrie non vérifiée.", "Unverified geometry."))
                option, reason = None, site.text(*pair)
            if option:
                if site.patio:
                    option["warnings"].append(site.text(
                        "Patio intérieur traversant tous les niveaux. Bureau, galerie, bibliothèque et rangements "
                        "proposés dans les ailes latérale et arrière. Vérifier ces usages, l’éclairement et les vues.",
                        "Open patio on all levels. Proposed study, gallery, library and storage in the side and rear "
                        "wings. Review these uses, daylight and overlooking."))
                if commercial:
                    option["warnings"].append(site.text(
                        "Le palier privé dessert le logement. Mezzanine commerciale et accès dédié à étudier séparément.",
                        "The private landing serves the home. Shop mezzanine and separate access require a further study."))
                option["id"] = "ABC"[len(result["variants"])]
                result["variants"].append(option)
                break
            first_failure = first_failure or reason
    if not result["variants"]:
        return fail("Aucun plan complet dans ce modèle. "+first_failure,
                    "No complete plan within this layout family. "+first_failure)
    result.update(feasible=True, checks=[
        site.text("Cour et enveloppe vérifiées par niveau, accès à la cour à son départ.",
                  "Court and envelope checked per level, access at its base."),
        site.text("Cage commune alignée, paliers et superposition des pièces d’eau contrôlés.",
                  "Aligned stair core, checked landings and stacked wet rooms."),
        site.text("Passages de 80 cm, débattements, zone WC de 80 × 80 cm et table de quatre places vérifiés.",
                  "800 mm routes, door swings, 800 × 800 mm WC clearances and four seats checked."),
        site.text("Les baies supplémentaires sur cour et leurs accès sont vérifiés lorsque la distribution le permet.",
                  "Additional courtyard windows and their access are checked when the layout allows."),
    ])
    return result
