"""Indicative finishes and room references. All artwork is a separate overlay in mm."""
from shapely import Polygon, box, get_parts
from shapely.affinity import translate

COPPER = "#965432"
PETROL = "#35565B"


def planks(d, poly, pitch):
    """Staggered oak with alternating grain. Clip ends to the *actual* boundary."""
    x,y,r,t=poly.bounds
    if (r-x)*(t-y)>110e6:
        return
    shades=("#F2E6D2","#F6EDDD","#EFE2CC","#F8F0E2","#F1E5D3")
    row=0
    while y+pitch*row<t:
        v=y+pitch*row
        a=x
        b=x+((row*3)%7+1)*pitch
        col=0
        while a<r:
            if (row+col)%3 != 1:
                slab=box(a,v,min(r,b),min(t,v+pitch))
                for piece in get_parts(slab.intersection(poly)):
                    if piece.geom_type=="Polygon" and piece.area>1 and not piece.interiors:
                        d.path(piece.exterior.coords,"SOLS",None,.1,shades[(row*7+col*3)%5])
            a,b=b,b+pitch*8
            col+=1
        row+=1


def contact(d):
    """Soft edge under furniture only. Never cover a wall, opening or stair."""
    rooms={c.get("number"):s for c,s in d.rooms if c["role"]!="stairs"}
    for obj in d.plan["objects"]:
        room=rooms.get(obj.get("cell"))
        if room is None or obj["kind"] not in {"bed","sofa","table","dining_table","desk","wardrobe","chair","dining_chair"}:
            continue
        shape=Polygon(obj["polygon"])
        for x,y,ink in [(38,-58,"#DFD3C0"),(22,-33,"#CEC1AE")]:
            for part in get_parts(translate(shape,x,y).intersection(room)):
                if part.geom_type=="Polygon" and not part.interiors and part.area>1:
                    d.path(part.exterior.coords,"OMBRES",None,.1,ink)


def entry(d):
    """Locate the outer door even for a north-facing or reflected house."""
    for o in d.plan["openings"]:
        if o["kind"]!="door" or 0 not in (o["a"],o["b"]) or o.get("vehicle_access"):
            continue
        x,y,r,t=o["box"]
        if t!=d.h or (r-x)<4*d.scale:
            continue
        mid,k=(x+r)/2,d.scale
        d.path([(mid,t+.55*k),(mid-1.6*k,t+3.5*k),(mid+1.6*k,t+3.5*k)],
               "REPERES",None,.1,COPPER)
        if d.colour:
            d.text((mid,t+6*k),d.tr("ENTRÉE","ENTRY"),7.3,COPPER,True)
        break


def references(d, number, x, y, w, h, tag):
    """Number is from the approved room schedule, not its index in the layout."""
    from studio_sheets import rectangle
    if tag:
        ink=PETROL if d.colour else "#515D61"
        left=x-w/2
        d.path(rectangle(left,y-h/2,tag,h),"REPERES",None,.1,ink)
        d.text((left+tag*.5,y),f"{number:02d}",7.8,"#FFFFFF",True)
    return x+tag/2
