"""Offer the day rooms the full courtyard frontage in an L-stair house.

The courtyard can also be served from the return at the rear. That return
already connects both stair landings and must retain its full clear route.
This geometry is only a candidate. The usual room, WC, furnished circulation,
vertical alignment and project checks still decide whether it is usable.
"""
from shapely import box, Polygon
from corner_stair import QuarterPlate, CourtyardLivingPlate
from dining import Table
from wc_clearance import PAN_DEPTH, USE


class SideCourt:
    """In the unreflected drawing, enter the court through its left edge."""

    garden_living = False

    def draw(self, layout, schedule):
        self.side_court = not self.roof
        if self.side_court and not self.compact:
            raise ValueError("day")
        p = super().draw(layout,schedule)
        if self.side_court:
            p["side_court"] = True
            # The cupboard is now part of the return, so dimension its actual
            # joinery rather than a fictitious separate room. Measure after
            # reflection to preserve the correct witness points on both hands.
            cabinet = next(o for o in p["objects"] if o["kind"] == "storage"
                           and o["cell"] == p["level"]["landing_cell"])
            x, y, r, u = map(round, Polygon(cabinet["polygon"]).bounds)
            p["dimensions"].extend([(0, x, r, y, y), (1, y, u, x, x)])
        return p

    def day_end(self, layout):
        left = self.a + (1200,1300,1400)[layout] + self.t
        # Where both day rooms need a door, reserve one threshold on the
        # horizontal wall and one on the vertical return.
        return max(self.core,left + (2000 if self.garden_living else 1100)) if layout else self.core

    def night_end(self, layout, schedule):
        width = self.right - self.a - self.t
        left = self.a + round(width * (.5,.55,.45)[layout]) + self.t
        return max(self.core, left+1100) if len(schedule) == 2 else self.core

    def court_daylight(self, room):
        x = max(self.corner+self.a, self.hall_end+self.t) + 100
        self.window(room,[x,self.lip,self.right-100,self.lip+self.a])

    def landing_shape(self, base, stairs):
        shape = super().landing_shape(base, stairs)
        if not self.side_court:
            return shape
        y = self.water_top + self.t
        self.court_sill = y + 50
        if self.top - y < 2000 or self.corner-self.cabinet < 900:
            raise ValueError("court_door")
        return shape.union(box(self.cabinet, y, self.corner, self.top))

    def court_entry(self, hall):
        self.vertical_slider(hall,0,self.court_sill,self.corner,self.a,900)
        self.ops[-1]["court_access"] = True

    def services(self, access):
        if not self.side_court:
            return super().services(access)
        x,r,y,u = self.core+self.t,self.corner,self.lip+self.t,self.water_top
        self.item(access,"storage",self.cabinet+25,self.top-530,r-self.cabinet-50,530)
        if self.index:
            self.window(access,[r,self.court_sill,r+self.a,self.court_sill+900])
        self.wall(self.core,self.lip,x,u)
        self.wall(x,self.lip,r,y)
        self.wall(self.core,u,r,u+self.t)
        i = self.space("wc",self.tr("Salle d’eau + WC","Shower room + WC"),box(x,y,r,u))
        # Turn the slider and its symbols together. A full panel must fit
        # beside the opening on the dry side of the bathroom.
        if u-y < 1700:
            raise ValueError("l_bath")
        self.vertical_slider(i,access,y,self.core,self.t,800)
        self.item(i,"shower",r-850,y,850,850)
        self.item(i,"toilet",x,u-630,PAN_DEPTH,390)
        self.item(i,"basin",r-410,u-650,410,550)
        self.plan["wc_clearance_mm"] = USE
        self.window(i,[r,u-550,r+self.a,u])

    def vertical_slider(self,i,access,y,axis,t,width):
        lines = self.g["doors"]
        n0 = len(lines)
        self.sliding(i,access,y,axis,t,width)
        y0,x0,y1,x1 = self.ops[-1]["box"]
        self.ops[-1]["box"] = [x0,y0,x1,y1]
        marker = lines[-1]
        lines[-1:] = [marker[:2],marker[2:]]
        lines[n0:] = [[(b,a) for a,b in line] for line in lines[n0:]]

    def reception_plan(self, left, hall, layout):
        front, back, right = self.a, self.low, self.right
        guest = layout == 2
        west_kitchen = self.garden_living and not guest
        east_tail = west_kitchen or layout > 0
        width = min(right-left-3670, round((.34,.39,.36)[layout]*(right-left)))
        if width < 1850 or back-front < 4000 or self.hall < 1000:
            raise ValueError("day")
        split = left + width if west_kitchen else right-width
        self.wall(left,back,self.hall_end+self.t,back+self.t)
        west = box(left,front,split,back)
        east = box(split,front,right,self.lip)
        if east_tail:
            east = east.union(box(self.hall_end+self.t,back,split,self.lip))
        else:
            west = west.union(box(self.hall_end+self.t,back,split,self.lip))
        living = self.space("living",self.tr("Séjour","Living room"),east if west_kitchen else west)
        kitchen = self.space("kitchen",self.tr("Cuisine ouverte","Open kitchen"),west if west_kitchen else east)
        entry = next(i for i,c in self.cells.items() if c["role"]=="entry")
        self.hinged(living if west_kitchen or not layout else kitchen,hall,
                    back+self.t+(self.hall-900)//2,self.hall_end,1,vertical=True,opposite=True)
        if layout == 1 or guest and self.garden_living:
            self.hinged(kitchen if west_kitchen else living,hall,self.hall_end-1000,back,-1,opposite=True)
        if west_kitchen:
            if not self.site.privacy:
                self.hinged(kitchen,entry,back-1000,left-self.t,1,vertical=True)
            self.frontage(living,split,right,2100)
            self.frontage(kitchen,left+600,split,1150)
        else:
            if guest:
                screen = (front+900, back-1400-self.t, left-self.t, back-1400)
                self.wall(*screen)
                remainder = Polygon(self.cells[entry]["polygon"]).difference(box(*screen))
                self.room(entry,remainder)
                self.cells[entry]["requested"] = round(remainder.area/1e6,2)
                self.hinged(living,entry,back-1200,left-self.t,1,vertical=True,opposite=True)
            self.frontage(living,left,split,2100)
            self.frontage(kitchen,split,right-600,1150)
        self.window(living if west_kitchen else kitchen,[max(split+100,self.corner+self.a+100),self.lip,right-100,self.lip+self.a])
        k = left if west_kitchen else right-600
        self.item(kitchen,"counter",k,front+160,600,2150)
        self.item(kitchen,"fridge",k,front+2360,600,600)
        if west_kitchen:
            self.item(living,"sofa",right-820,back-2800,810,1900)
            table_x = split+1450
        elif guest:
            self.item(living,"sofa",split-820,front+300,810,1900)
            table_x = left+1450
        else:
            self.item(living,"sofa",left+10,front+300,810,1900)
            table_x = split-1450
        for kind, contour, line in Table(4,table_x,front+1400,False).pieces():
            self.objects.append(dict(cell=living,kind=kind,polygon=contour[:-1]))
            self.g["fixtures"].append(contour)
            if line:
                self.g["fixtures"].append(line)
        self.plan.update(furnishing=True,dining_seats=4)


class SidePlate(SideCourt,QuarterPlate):
    pass


class SideGardenPlate(SideCourt,CourtyardLivingPlate):
    garden_living = True
