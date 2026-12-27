"""P14 service core. All dimensions in millimetres; no change to requested laundry area."""
from shapely import Polygon, box, union_all

from extended_bands import _equip
from wc_clearance import PAN_DEPTH, USE


def _wet_span(d):
    """Fit a WC + shower against the court and a separate storage door beside it."""
    x, y = d.core+d.t, d.lip+d.t
    width = d.corner-x
    if width < 2200+d.t+1000 or d.top-y < 3100:
        return None
    # Keep 800 mm circulation behind the bathroom or use the full depth.
    depth = 2700 if d.top-y >= 2700+d.t+800 else d.top-y
    if y+depth-1150 < max(y+920,d.recess+d.a+60)+400:
        return None
    return d.corner-2200, y, d.corner, y+depth


def compact_services(d, access):
    """Split an oversized service bay without moving the wet stack or its window."""
    slab = _wet_span(d)
    if not slab:
        return False
    left,y,r,top = slab
    x,u,t = d.core+d.t,d.top,d.t
    partial = top < u
    wc = d.space("wc", d.tr("WC" if d.shop else "Salle d’eau + WC",
                             "WC" if d.shop else "Shower room + WC"), box(*slab))
    d.wall(x,d.lip,r if d.cut else d.right,y)
    d.wall(left-t,y,left,top)
    d.hinged(wc,access,left+120,d.lip,1)
    d.item(wc,"toilet",left+305,top-PAN_DEPTH,390,PAN_DEPTH)
    d.item(wc,"basin",r-410,y+240,410,550)
    d.plan["wc_clearance_mm"] = USE
    if not d.shop:
        d.item(wc,"shower",r-850,top-850,850,850)
    if d.cut:
        d.wall(r,d.lip,r+t,d.recess)
        sill = max(y+920,d.recess+d.a+60)
        d.window(wc,[r,sill,r+d.a,min(sill+550,top-1150)])
    else:
        d.wall(r,y,r+t,u)
        store = d.space("storage",d.tr("Réserve","Store"),box(r+t,y,d.right,u))
        d.hinged(store,access,r+t+100,d.lip,1)
        _equip(d,"storage",store,r+t,d.right,y,u,True)
    end = left-t
    if partial:
        d.wall(end,top,r,top+t)
    # Wide strips can fit two independent uses. Put shelving on the return
    # wall so it does not obstruct the door or the route behind the wet room.
    if end-x >= 3600+t:
        split = x+(end-x-t)//2
        d.wall(split,y,split+t,u)
        n = d.space("storage", d.tr("Local matériel","Equipment store") if d.shop else
                    d.tr("Dressing","Dressing room"), box(x,y,split,u))
        d.hinged(n,access,x+50,d.lip,1)
        d.item(n,"storage" if d.shop else "wardrobe",split-580,y+1100,580,u-y-1200)
        x = split+t
    shape = box(x,y,end,u)
    if partial:
        shape = shape.union(box(end,top+t,r,u))
    n = d.space("storage",d.tr("Rangement","Storage") if d.shop else d.tr("Lingerie","Linen store"),shape)
    d.hinged(n,access,x+50,d.lip,1)
    if not partial:
        d.item(n,"storage",x+30,u-510,end-x-60,510)
    elif end-x >= 1500:
        d.item(n,"storage",x,y+1100,500,top-y-1200)
    if partial:
        d.item(n,"storage",r-500,top+t+20,500,u-top-t-40)
    return True


def align_laundry(d, hall):
    """On very wide lots move the laundry over the court-side service stack."""
    slab = _wet_span(d)
    x,r,u = d.core+d.t,d.corner,d.top
    width = r-x
    if not slab or d.site.laundry >= width*1800:
        return False
    size = min(width-d.t-1000,d.site.laundry//2000)
    if size < 1700:
        raise ValueError("laundry")
    y = u-round(d.site.laundry/size)
    if y-d.t-d.a < 1800 or u-y < 1800:
        raise ValueError("laundry")
    left = r-size
    n = d.space("laundry",d.tr("Buanderie","Laundry"),box(left,y,r,u),d.site.laundry/1e6)
    d.wall(left-d.t,y-d.t,left,u)
    d.wall(left,y-d.t,r,y)
    d.wall(d.core,d.low,x,d.lip)
    d.wall(d.a,d.low,d.core,d.low+d.t)
    d.plan["covered_area"] = ((d.core+d.t)*(d.h-d.low)+(size+d.a+d.t)*(d.h-y+d.t))/1e6
    reserved = [Polygon(c["polygon"]) for c in d.cells.values()]
    outdoors = d.inside.difference(union_all([*reserved,*d.partitions]))
    outer = d.space("terrace",d.tr("Terrasse","Terrace"),outdoors)
    d.hinged(outer,hall,d.a+150,d.low,-1)
    d.hinged(n,outer,left+120,y-d.t,1)
    d.item(n,"washer",left+80,u-650,600,650)
    d.item(n,"basin",r-610,u-520,540,520)
    return True
