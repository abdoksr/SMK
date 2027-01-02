"""Cross-check issued Studio dimensions against the source polygons, in mm.

The order is the native SMK layout contract, not a rule for third-party drawings.
Measurements are taken from the plan, never from a cached dimension summary.
"""
from shapely import Polygon, LineString, get_parts
from audit_openings import tags


def inspect(plan):
    data = plan["dimensions"]
    level = plan["level"]
    width, depth = (round(plan[k]*1000) for k in ("width","depth"))
    thickness = round(plan["envelope"]["wall"]*1000)
    partition = round(plan["envelope"]["partition"]*1000)
    stair = level["stairs"]
    x, y, right, top = stair["box"]
    north = y!=thickness
    lip = y if north else top
    index = 0
    faults, room_rows = [], []

    def next_row(name, matches):
        nonlocal index
        index += 1
        raw = data[index-1] if index<=len(data) else None
        if not (isinstance(raw,(tuple,list)) and len(raw)==5 and
                all(type(n) in (float,int) and abs(n)<=2000000 and int(n)==n for n in raw)
                and raw[2]>raw[1] and matches(tuple(raw))):
            faults.append({"number":index,"target":name})
            return None
        return raw[2]-raw[1]

    def exact(name, *values):
        return next_row(name,lambda d:d==values)

    half = thickness//2
    border = half if north else depth-half
    exact("X",0,0,width,border,border)
    exact("Y",1,0,depth,half,half)
    for op,tag in zip(plan["openings"],tags(plan)):
        if op["kind"]=="open":
            continue
        a,b,r,t=op["box"]
        j=50 if op["kind"]=="door" else 0
        if r-a>=t-b:
            next_row(tag,lambda d:d[:4]==(0,a+j,r-j,(b+t)//2) and d[4] in (b,t) and d[2]-d[1]==op["clear"])
        else:
            exact(tag,1,b+j,t-j,(a+r)//2,a)
    for cell in plan["cells"]:
        n=cell["number"]
        shape=Polygon(cell["polygon"])
        def span(axis):
            def compatible(d):
                vertical,lo,hi,at,ref=d
                if vertical!=axis or ref!=at:
                    return False
                # A continuous section, even for the short leg of an L-shaped room.
                segment=LineString(((at,0),(at,depth))) if axis else LineString(((0,at),(width,at)))
                return any(s.length and s.bounds[axis]==lo and s.bounds[axis+2]==hi
                           for s in get_parts(shape.intersection(segment)))
            return next_row(f"{n:02d}-{'Y' if axis else 'X'}",compatible)
        if n==stair["cell"]:
            w=exact("S-X",0,x,right,lip-520 if north else lip+520,lip)
            h=exact("S-Y",1,y,top,right-145,right-145)
        else:
            w,h=span(0),span(1)
        room_rows.append(dict(cell=n,role=cell["role"],name=cell["name"],x_mm=w,y_mm=h,
                              area_mm2=round(shape.area),requested=cell.get("requested"),
                              automatic=bool(cell.get("automatic")),irregular=not shape.equals(shape.envelope)))
    end=top-stair["landing_mm"] if north else y+stair["landing_mm"]
    exact("S1",0,x,x+stair["flight_width_mm"],lip-230 if north else lip+230,lip)
    exact("S2",1,end if north else y,top if north else end,right-235,right)
    exact("S3",1,y+partition if north else end,end if north else top-partition,x+185,x)
    if len(data)>index:
        faults.append(dict(number=index+1,target="+"))
    return dict(label=level["label"],count=len(data),expected=index,faults=faults,rooms=room_rows)


def require(floors):
    for plan in floors:
        check=inspect(plan)
        if check["faults"]:
            first=check["faults"][0]
            raise ValueError(f"{check['label']} dimension {first['number']} / {first['target']}")
