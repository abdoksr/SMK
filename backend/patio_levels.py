"""Residential patio with an interior open shaft through every floor, in mm."""
from shapely import Polygon, box, union_all

from levels_layout import BAY
from stepped_levels import Site, Plate


class PatioSite(Site):
    patio = True

    @property
    def court_rect(self):
        # Keep the plot centre in the void, reserving a wet bay alongside
        # the stairs, and a furnished street strip before the landing.
        x = max((self.width-self.court_width)//2, 2*self.wall+BAY+self.partition+2200)
        y = max((self.depth-self.court_depth)//2, 3550+2*self.wall+1100+self.partition)
        return [x, y, x+self.court_width, y+self.court_depth]

    @property
    def core_depth(self):
        return self.court_depth+2*self.wall

    @property
    def slot(self):
        return self.court_rect[0]-2*self.wall-BAY-self.partition


class PatioPlate(Plate):
    """Four occupied wings. The patio belongs to no room, even on the roof."""

    def __init__(self, site, *args):
        super().__init__(site, *args)
        x, y, r, u = site.court_rect
        self.corner, self.wing = x-self.a, r+self.a
        self.lip = self.recess = y-self.a
        self.low = self.lip-self.hall-self.t
        self.end = u+self.a

    def stair(self):
        # The common dogleg helper places the midlanding against the back
        # wall. In this layout that is the end of the west wing only.
        full_height = self.h
        self.h, self.top = self.end+self.a, self.end
        try:
            return super().stair()
        finally:
            self.h, self.top = full_height, full_height-self.a

    def services(self, access):
        self.top = self.end
        try:
            super().services(access)
        finally:
            self.top = self.h-self.a
        a, t, left, right, end = self.a, self.t, self.corner, self.right, self.end
        wing = self.wing
        aisle = right-1100
        self.wall(a, end, left, end+t)
        self.wall(wing, self.lip, aisle-t, self.lip+t)
        self.wall(aisle-t, self.lip, aisle, end+t)
        self.wall(wing, end, aisle-t, end+t)
        study = self.space("office", self.tr("Bureau", "Study"), box(wing, self.lip+t, aisle-t, end))
        self.hinged(study, access, wing+120, self.lip, 1)
        self.window(study, [wing-a,self.lip+1200,wing,self.lip+2200])
        self.item(study,"desk",aisle-t-1300,end-600,1300,600)

        # The rear common space has direct circulation along the east wall.
        # The study is never the sole way to reach the back of the dwelling.
        self.wall(left-t, end+t, left, self.top)
        store = self.space("storage", self.tr("Rangement", "Storage"), box(a,end+t,left-t,self.top))
        self.item(store,"storage",a,end+t+200,600,self.top-end-t-400)
        rear = union_all([box(left,end,wing,end+t),box(aisle,self.lip,right,end+t),
                          box(left,end+t,right,self.top)])
        library = self.space("library", self.tr("Bibliothèque et galerie","Library and gallery"), rear)
        self.hinged(store,library,end+t+180,left-t,-1,vertical=True)
        self.window(library,[left+a+300,end-a,wing-a-300,end])
        self.item(library,"storage",left+200,self.top-400,wing-left-400,400)
        self.item(library,"desk",right-2700,self.top-600,1800,600)

    def terrace(self, hall):
        a, t, end, x, r = self.a, self.t, self.end, self.core+self.t, self.corner
        y = end-round(self.site.laundry/(r-x))
        if y-t-a < 1800 or end-y < 1800:
            raise ValueError("laundry")
        laundry = self.space("laundry", self.tr("Buanderie", "Laundry"), box(x,y,r,end),
                             self.site.laundry/1e6)
        self.wall(a,end,r,end+t)
        self.wall(x,y-t,r,y)
        self.wall(r,y-t,r+t,self.lip)
        self.wall(self.core,min(y-t,self.low),x,self.lip)
        self.wall(a,self.low,self.core,self.low+t)
        reserved = [Polygon(c["polygon"]) for c in self.cells.values()]
        roof_core = union_all([*reserved,*self.partitions])
        outdoors = self.inside.difference(roof_core)
        if outdoors.geom_type != "Polygon" or outdoors.interiors:
            raise ValueError("laundry")
        terrace = self.space("terrace", self.tr("Terrasse","Terrace"), outdoors)
        # Include the parapet thickness only where it closes the occupied roof.
        self.plan["covered_area"] = (roof_core.area + a*(end+t-self.low) +
                                     a*(end-max(self.lip,y-t)))/1e6
        self.hinged(terrace,hall,a+150,self.low,-1)
        self.hinged(laundry,terrace,x+120,y-t,1)
        self.item(laundry,"washer",x+80,end-650,600,650)
        self.item(laundry,"basin",r-610,end-520,540,520)
