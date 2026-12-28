"""A closed parking bay with a separate shop and private stair frontage."""
from shapely import box
from studio_plan import outline
from mixed_residential import MixedPlate


class CombinedPlate(MixedPlate):
    combined = True

    def commercial(self, left):
        if self.site.garage!=1 or not self.site.combined:
            raise ValueError('garage')
        # Keep the commercial strip behind the parking connected to the
        # service core. Passenger access remains on the shop side of the wall.
        end=left+3700
        start=end+self.t
        edge=self.core+self.t
        if self.low-self.a<5100 or self.right-start<3500 or end<=edge:
            raise ValueError('garage')
        garage=self.space('garage',self.tr('Garage','Garage'),box(left,self.a,end,self.low))
        self.wall(end,self.a,start,self.low)
        self.wall(left,self.low,start,self.low+self.t)
        self.wall(self.core,self.low+self.t,edge,self.lip)
        shop=box(start,self.a,self.right,self.lip).union(box(edge,self.low+self.t,start,self.lip))
        store=self.space('retail',self.tr('Commerce','Shop'),shop)
        self.hinged(store,0,start+150,0,1)
        self.frontage(store,start+1350,self.right,2300)
        self.sliding(garage,0,left+200,0,self.a,3200)
        self.ops[-1].update(vehicle_access=True,mechanism='overhead')
        self.g['doors'].pop()
        x,y=left+640,self.a+300
        self.item(garage,'car',x,y,1800,4200)
        self.g['fixtures'].extend([outline(x+120,y+780,x+1680,y+3400),
                                  [(x+120,y+780),(x+260,y+1390),(x+1540,y+1390),(x+1680,y+780)],
                                  [(x+120,y+3400),(x+260,y+2920),(x+1540,y+2920),(x+1680,y+3400)]])
        return store
