"""SMK textile fittings for Cycles. Local metres, +Z up, -Y forward.

All upholstery, seams, folds, embroidery and weave are generated here.
Only the caller places the completed pieces within the measured room.
"""
from math import cos, exp, pi, sin, sqrt
from random import Random
import bpy

TINT = (.72, .57, .42)
_WINE = (.105, .008, .015)
_PEARL = (.84, .75, .62)
_TAUPE = (.45, .31, .207)
_WOOD = (.088, .038, .018)


def _cloth(color, pitch=.0018, wool=.3):
    # Object coordinates retain a common physical weave across different sizes.
    name = "SMK Fibre " + "-".join(f"{v:.4f}" for v in (*color, pitch, wool))
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = (*color, 1.)
    nodes = m.node_tree.nodes
    link = m.node_tree.links.new
    surface = nodes.get("Principled BSDF")
    surface.inputs["Roughness"].default_value = .84 if wool else .36
    surface.inputs["Sheen Weight"].default_value = wool * .55
    surface.inputs["Sheen Roughness"].default_value = .68
    surface.inputs["Sheen Tint"].default_value = (*[v**.5 for v in color], 1.)
    coords = nodes.new("ShaderNodeTexCoord").outputs["Object"]

    def noise(x, y, frequency, detail):
        node = nodes.new("ShaderNodeTexNoise")
        node.location = (x, y)
        node.inputs["Scale"].default_value = frequency
        node.inputs["Detail"].default_value = detail
        node.inputs["Roughness"].default_value = .68
        link(coords, node.inputs["Vector"])
        return node.outputs["Fac"]

    grain = noise(-1000, 0, .68 / pitch, 2.)
    nap = noise(-1000, 300, 14., 3.)
    mixed = nodes.new("ShaderNodeMixRGB")
    mixed.location = (-700, 100)
    mixed.inputs[0].default_value = .22
    link(grain, mixed.inputs[1])
    link(nap, mixed.inputs[2])
    dye = nodes.new("ShaderNodeValToRGB")
    dye.location = (-460, 280)
    for e, t, light in zip(dye.color_ramp.elements, (.26, .74), (.54, 1.27)):
        e.position = t
        e.color = (*[min(1., v * light) for v in color], 1.)
    link(mixed.outputs[0], dye.inputs[0])
    link(dye.outputs[0], surface.inputs["Base Color"])
    bump = nodes.new("ShaderNodeBump")
    bump.location = (-370, -70)
    bump.inputs["Strength"].default_value = .34 + wool * .46
    bump.inputs["Distance"].default_value = pitch * .92
    link(grain, bump.inputs["Height"])
    link(bump.outputs[0], surface.inputs["Normal"])
    return m


def _object(data, mat, pos, rot):
    obj = bpy.data.objects.new(data.name, data)
    bpy.context.collection.objects.link(obj)
    obj.location, obj.rotation_euler = pos, rot
    data.materials.append(mat)
    return obj


def _grid(name, mat, pos, rows, closed=True, ends=False, rot=(0, 0, 0)):
    count, n = len(rows), len(rows[0])
    faces = []
    for j in range(count - 1):
        for i in range(n if closed else n - 1):
            a, b = j*n + i, j*n + (i+1) % n
            faces.append((a, b, b+n, a+n))
    if ends:
        faces.extend((tuple(range(n-1, -1, -1)), tuple(range((count-1)*n, count*n))))
    mesh = bpy.data.meshes.new("SMK " + name)
    mesh.from_pydata([v for row in rows for v in row], [], faces)
    mesh.polygons.foreach_set("use_smooth", [True] * len(faces))
    mesh.update()
    return _object(mesh, mat, pos, rot)


def _threads(mat, pos, paths, radius=.0016, closed=False, rot=(0, 0, 0)):
    curve = bpy.data.curves.new("SMK fil", "CURVE")
    curve.dimensions = '3D'
    curve.bevel_depth, curve.bevel_resolution = radius, 1
    for path in paths:
        spline = curve.splines.new("POLY")
        spline.points.add(len(path)-1)
        spline.points.foreach_set("co", [v for p in path for v in (*p, 1.)])
        spline.use_cyclic_u = closed
    return _object(curve, mat, pos, rot)


def _round(a, b, radius):
    """Even samples on the straight stretches as well as the corners."""
    for u in range(4):
        x, y = ((a-radius, b-radius), (radius-a, b-radius),
                (radius-a, radius-b), (a-radius, radius-b))[u]
        for i in range(6):
            t = (u + i/6)*pi/2
            yield x + radius*cos(t), y + radius*sin(t)
        for i in range(18):
            yield (x*(1-i/9) if u % 2 == 0 else (-a if u == 1 else a),
                   y*(1-i/9) if u % 2 else (b if u == 0 else -b))


def _soft(name, mat, pos, size, radius, puff=0., welt=False, rot=(0, 0, 0)):
    a, b, h = (v/2 for v in size)
    r = min(a*.93, b*.93, radius)
    e = min(r*.92, h*.95)
    rows = []
    for side in (-1, 1):
        group = []
        for j in range(7):
            t = j*pi/12
            dr = e*(1-cos(t))
            z = side * (h-e+e*sin(t))
            group.append([(x, y, z) for x, y in _round(a-dr, b-dr, r-dr)])
        if puff:
            for j in range(1, 12):
                s = 1-j/12
                row = [(x*s, y*s, side*(h+puff*(1-(x*s/a)**2)*(1-(y*s/b)**2)))
                       for x, y, _ in group[6]]
                group.append(row)
        if welt and side == 1:
            _threads(mat, pos, [group[2]], .0022, True, rot)
        rows.extend(group[::-1] if side < 0 else group)
    _grid(name, mat, pos, rows, ends=True, rot=rot)


def _pillow(mat, pos, w, h, thick, rot, seed):
    """Tension at the four corners; short asymmetrical folds under the welt."""
    def shape(v):
        return (-1 if v < 0 else 1) * abs(v)**.36

    def point(t, phi):
        s = cos(phi)
        x, y = shape(cos(t)), shape(sin(t))
        radial = 1-.105*(1-x*x)*(y*y)-.09*(1-y*y)*(x*x)
        hem = .005*sin(t*8+seed) + .004*cos(t*13)
        z = thick*.5 * sin(phi) * (1+.18*s - .56*abs(x*y)**2*s*s)
        crease = .007*exp(-((s-.96)/.075)**2)
        z += hem*s**3 + crease*(sin(29*t+seed+4*s)+.6*cos(45*t-11*s))
        return (x*s*radial*w/2, y*s*radial*h/2, z)

    def ring(phi):
        return [point(t*pi/80, phi) for t in range(160)]
    rows = [ring(pi*j/38) for j in range(-18, 19)]
    _grid("coussin", mat, pos, rows, ends=True, rot=rot)
    _threads(mat, pos, [rows[18]], .002, True, rot)


def _throw(w, d):
    # Soft drape over the right bolster with a tasseled return.
    mat = _cloth(_WINE, .0028, .55)
    guide = [(-.47, .420), (-.42, .425), (-.34, .429), (-.26, .43), (-.213, .456),
             (-.161, .54), (-.133, .607), (-.085, .631), (-.04, .624), (-.011, .616),
             (.005, .596), (.011, .533), (.023, .42), (.017, .295), (.021, .185)]
    rows = []
    for step in range((len(guide)-1)*5+1):
        i = min(len(guide)-2, step//5)
        f = step/5-i

        def interp(axis):
            a, b, c, e = (guide[max(0, min(j, len(guide)-1))][axis] for j in (i-1, i, i+1, i+2))
            return b + .5*f*((c-a)+f*(2*a-5*b+4*c-e+f*(-a+3*b-3*c+e)))

        x, z = interp(0), interp(1)
        row = []
        t = step/((len(guide)-1)*5)
        for k in range(71):
            s = k/70
            fold = .009 + .008*cos(29*s+2*t) + .006*cos(54*s-5*t) + .003*sin(89*s+t)
            turn = max(0., min(1., (t-.55)*8))
            row.append((w*.5+x+turn*fold+.016*cos(13*s)*(1-t)**5-.004*sin(5*t)*s,
                        d*(-.485+.45*s+.056*t)+.009*sin(18*t+s),
                        z+(1-turn)*fold+t**6*(.037*cos(10*s)-s*.087)))
        rows.append(row)
    obj = _grid("plaid", mat, (0, 0, 0), rows, False)
    obj.modifiers.new("épaisseur", "SOLIDIFY").thickness = .006
    _threads(mat, (0, 0, 0), [[p, (p[0]+.004*cos(i*4), p[1]+.003*sin(i), p[2]-.035-.006*sin(i*3))]
                           for i, p in enumerate(rows[-1])], .002)


def sofa(w, d):
    """Two upholstered seats with loose cushions and a tasseled throw."""
    # Reserve clearance within the plan for the drape and piping.
    w -= .116
    mat = _cloth(TINT, .0025, .44)
    hw, hd = w/2, d/2
    arm = min(.142, w*.1)
    _soft("noyer", _cloth(_WOOD, .005, 0), (0, 0, .062), (w-.09, d-.1, .124), .025)
    _soft("socle", mat, (0, 0, .182), (w, d, .163), .065)
    _soft("dossier", mat, (0, hd-.069, .476), (w, .138, .642), .065)
    for side in [-1, 1]:
        _soft("accoudoir", mat, (side*(hw-arm/2), -.034, .395),
              (arm, d-.07, .475), arm*.46, .009, True)
        span = hw-arm
        _soft("assise", mat, (side*span/2, -.067, .342),
              (span-.004, d-.137, .165), .057, .014, True)
        _soft("dos", mat, (side*span/2, hd-.236, .63),
              (span-.003, .478, .152), .065, .018, True, (1.44, 0, 0))
    _pillow(_cloth(_WINE), (-hw+arm+.217, hd-.402, .623), .456, .458, .164, (1.26, -.14, .27), 1)
    _pillow(_cloth(_TAUPE), (-hw+arm+.456, hd-.454, .582), .384, .394, .151, (1.22, .19, .25), 2)
    _pillow(_cloth(_PEARL, .003, .54), (hw-arm-.273, hd-.412, .617),
            .47, .464, .18, (1.28, .21, -.19), 3)
    _throw(w, d)


def rug(w, d):
    """A pile rug with a sparse, stitched diamond border and a knotted fringe."""
    a, b = w/2, d/2-.055
    mat = _cloth((.69, .55, .41), .005, .84)
    _soft("laine", mat, (0, 0, .008), (w, b*2, .012), .015)
    air = Random(104)
    ink = _cloth((.21, .103, .068), .004, .67)
    motif = []
    for offset in (.041, .063):
        motif.append([(x, y, .014) for x, y in _round(a-offset, b-offset, .012)])
    for i in range(-int((a-.14)/.254), int((a-.14)/.254)+1):
        for j in range(-int((b-.14)/.227), int((b-.14)/.227)+1):
            if (i+j) % 2:
                continue
            u, v = i*.254, j*.227
            for k in (-1, 1):
                for l in (-1, 1):
                    motif.append([(u+k*.024+x, v+l*.019+y, .014)
                                  for x, y in [(-.017, 0), (0, .016), (.017, 0), (0, -.016)]])
    for side in (-1, 1):
        for axis, t in enumerate((a, b)):
            n = max(1, int((t-.12)/.053))
            for j in range(n):
                c = (j-(n-1)/2)*(t-.12)*2/n
                motif.append([((c+x, side*(b-.107+y), .014) if not axis
                               else (side*(a-.107+y), c+x, .014))
                              for x, y in [(-.042, 0), (0, .018), (.042, 0), (0, -.018)]])
    _threads(ink, (0, 0, 0), motif, .0027, True)
    fringe = []
    for side in (-1, 1):
        for j in range(int(w/.013)):
            x = -a+.007+j*.013
            fringe.append([(x, side*(b-.002), .008), (x, side*(b+.011), .006),
                           (x+air.uniform(-.005, .005), side*(b+air.uniform(.038, .053)), .003)])
    _threads(mat, (0, 0, 0), fringe, .0024)


def _linen(w, bottom, top, h, mat, runner=False):
    """Conform a wrinkled rectangular spread around the sides and foot."""
    n, steps = 100, 39 if runner else 80
    hw = w/2
    rows = []
    for j in range(steps+1):
        s = j/steps
        y = bottom+(top-bottom)*s
        tip = 0 if runner else max(0., 1-s*8)
        edge = 1.-tip**2
        roll = .019*exp(-((s-.902)/.029)**2) if not runner else 0.
        row = []
        for i in range(n+1):
            x = (i/n*2-1)
            side = max(0., (abs(x)-.81)/.19)
            # Pressed-on top, with fabric gathered where the three faces meet.
            waves = .006*sin(y*21+x*3) + .004*sin(y*45-x)
            stripe = .008*sin(y*15-12*x)*side + .004*cos(y*38+x*4)
            u = abs(x)/.81*hw if not side else hw+.029*side**.48 + (.007+stripe)*side
            u = u if x > 0 else -u
            v = y if not tip else bottom+(top-bottom)/8-.032*sqrt(tip)-.007*sin(x*22)*tip
            corner = min(tip, side)
            u -= corner*x*.024
            v += corner*.021
            fall = (.292 if runner else .254) * (max(tip, side)**1.45 + .15*corner)
            # Unequal half-waves running in from both free edges.
            ripples = .002*sin(u*27+y*12) + .002*sin(u*17-32*y)
            ripples += exp(-((x+.63)/.24)**2) * waves
            if runner:
                ripples += .005*cos(14*u+12*v)+.003*sin(32*v+u*5)
            wrinkle = .006*cos(19*y-4*x)*side + .012*cos(20*x-y*4)*tip
            z = h-fall + roll+(.003*cos(x*6)+ripples)*edge + wrinkle
            row.append((u, v+.007*sin(x*20)*(1-side), z))
        rows.append(row)
    obj = _grid("jeté" if runner else "couette", mat, (0, 0, 0), rows, False)
    thick = obj.modifiers.new("volume", "SOLIDIFY")
    thick.thickness = .018 if runner else .023
    thick.offset = -1
    obj.modifiers.new("ourlet", "SUBSURF").levels = 1
    if runner:
        _threads(_cloth(_TAUPE), (0, 0, .002), [rows[2], rows[3], rows[-3], rows[-4]], .002)


def bed(w, d):
    """Headboard, plinth, pillows, bedspread and runner in one footprint."""
    w -= .094
    d -= .048
    hd = d/2
    fabric = _cloth(TINT, .003, .58)
    white = _cloth(_PEARL)
    _soft("sommier", _cloth(_WOOD, .004, 0), (0, 0, .079), (w-.23, d-.22, .158), .026)
    _soft("tour de lit", fabric, (0, -.044, .231), (w, d-.088, .24), .093, .012, True)
    _soft("matelas", white, (0, -.046, .403), (w-.072, d-.123, .204), .068, .009)
    count = 2 if w > 1.08 else 1
    for i in range(count):
        span = w/count
        cx = (i-.5*(count-1))*span
        _soft("tête de lit", fabric, (cx, hd-.068, .639),
              (span-.003, 1.053, .134), .119, .023, True, (pi/2, 0, 0))
        _pillow(white, (cx, hd-.294, .730), span-.046, .498, .203,
                (1.25, (-1)**i*.028, 0), 2+i)
        _pillow(_cloth(_WINE), (cx, hd-.461, .674), span-.146, .392, .166,
                (1.24, (-1)**i*.057, .034), 6+i)
    start = (-hd+.028-(hd-.44)*.125)/.875
    _linen(w-.035, start, hd-.44, .533, white)
    _linen(w-.009, -hd+.134, -hd+.62, .548, _cloth(_WINE, .003, .48), True)


def armchair(w, d):
    """Wrap-around bouclé club chair. Rounded rim slopes towards the front."""
    mat = _cloth(TINT, .0047, .74)
    _soft("piètement", _cloth(_WOOD, .004, 0), (0, 0, .048), (w*.72, d*.73, .094), .24)
    _soft("assise", mat, (0, -d*.073, .256), (w*.84, d*.82, .354), .213, .018)
    r = min(w, d)*.087
    n = 72
    arc = []
    for k in range(n+1):
        t = (2*k/n-1)*1.94
        nx, ny = sin(t), cos(t)
        x, y = (w*.50-r)*nx, (d*.50-r)*ny
        height = .786 - .184*(k*2/n-1)**2
        arc.append((x, y, nx, ny, height))
    rows = []
    # Horizontal sections of the curved back, from bottom lip to crown.
    for k in range(19):
        u = (k-9)/9
        radius = r*sqrt(1-u**6)
        row = []
        for sign in (1, -1):
            for x, y, nx, ny, high in arc[::sign]:
                row.append((x+nx*sign*radius, y+ny*sign*radius, .091+(high-.091)*(u+1)/2))
            x, y, nx, ny, high = arc[-1 if sign == 1 else 0]
            for j in range(1, 12):
                t = j*pi/12
                row.append((x+sign*radius*(nx*cos(t)+ny*sin(t)),
                            y+sign*radius*(ny*cos(t)-nx*sin(t)), .091+(high-.091)*(u+1)/2))
        rows.append(row[::-1])
    _grid("fauteuil", mat, (0, 0, 0), rows)


def seat_linen():
    """Warm oat weave, with a quiet echo of the selected upholstery."""
    oat = (.511, .423, .351)
    tint = tuple(.63 * v + .37 * t for v, t in zip(oat, TINT))
    return _cloth(tint, .00221, .563)


def napkin(x, y, angle, phase):
    """Gathered linen through a brass ring, stitched along the two short hems."""
    body = _cloth((.324, .156, .091), .0015, .47)
    seam = _cloth((.659, .507, .314), .0013, .31)
    pos, rot = (x, y, .781), (0., 0., angle)
    rows, hems = [], []
    for j in range(35):
        v = j/17 - 1
        # The same fold is compressed in the ring and released at both ends.
        pull = 1 - exp(-10*v*v)
        row = []
        for i in range(47):
            u = i/23 - 1
            r = (.024 + .033*pull) * u
            s = v*(.094 + .003*cos(8*u+phase)) + .005*sin(2*u+phase)*pull
            h = (.005 + .005*pull)*cos(u*3.1*pi + phase + v*v)
            row.append((r, s, h - .006*pull))
        rows.append(row)
        if j in (1, 2, 32, 33):
            hems.append(row)
    cloth = _grid("serviette", body, pos, rows, closed=False, rot=rot)
    cloth.modifiers.new("Double pli", "SOLIDIFY").thickness = .0028
    return cloth, _threads(seam, pos, hems, .00084, rot=rot)
