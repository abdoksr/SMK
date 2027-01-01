"""SMK / P44. Interior study, local Blender 4.3 Cycles, metres, Z up.
Run in a fresh background process. Input is numeric scene data from SMK.
"""
import bpy
import json
import sys
import random
import importlib.util
from math import sin, cos, pi, tan, radians, ceil, sqrt, log2
from pathlib import Path
from mathutils import Vector, Matrix

ROOT = Path(__file__).resolve().parent
if not bpy.app.background:
    raise RuntimeError("Ouvrir un nouveau processus Blender en arrière-plan.")
spec = importlib.util.spec_from_file_location('smk_textiles', ROOT / 'textiles.py')
fabric = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fabric)
S = json.loads((ROOT / 'scene.json').read_text(encoding='utf-8'))
if S.get('format') != 'SMK-CYCLES-44':
    raise ValueError('Format SMK non reconnu')
opts = S['style']
H = S['height']
R = next(r for r in S['rooms'] if r['id'] == S['focus'])
rng = random.Random(440)
rand = rng.uniform
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
args = sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
res = min(4096, max(320, int(args[0]))) if args else 1920
samples = min(2048, max(1, int(args[1]))) if len(args)>1 else 128
scene.render.resolution_x = res
scene.render.resolution_y = round(res * .625)
scene.render.resolution_percentage = 100
scene.cycles.samples = samples
scene.cycles.glossy_bounces = 3
scene.cycles.sample_clamp_indirect = 2.
scene.cycles.sample_clamp_direct = 7.
scene.cycles.max_bounces = 5
scene.cycles.diffuse_bounces = 2
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = .025
scene.cycles.use_denoising = False
scene.cycles.use_preview_denoising = False
try:
    import _cycles
    scene.cycles.use_denoising = bool(getattr(_cycles,'with_openimagedenoise', False))
except ImportError:
    pass
# A normal and reflectance guided filter when the Blender package omits OIDN.
if not scene.cycles.use_denoising:
    scene.use_nodes=True
    tree=scene.node_tree
    layer=scene.view_layers[0]
    layer.cycles.denoising_store_passes=True
    passes=tree.nodes.get('Render Layers')
    guide=tree.nodes.new('CompositorNodeMixRGB')
    guide.blend_type='ADD'
    guide.inputs[0].default_value=.51
    guide.location=(70,-240)
    tree.links.new(passes.outputs['Denoising Albedo'],guide.inputs[1])
    tree.links.new(passes.outputs['Denoising Normal'],guide.inputs[2])
    denoise=tree.nodes.new('CompositorNodeBilateralblur')
    denoise.location=(340,20)
    denoise.sigma_color=.19
    denoise.sigma_space=2.1 if samples>=32 else 3.1
    denoise.iterations=2
    tree.links.new(guide.outputs[0],denoise.inputs[1])
    tree.links.new(passes.outputs[0],denoise.inputs[0])
    output=tree.nodes.get('Composite')
    output.location=(620,20)
    tree.links.new(denoise.outputs[0],output.inputs[0])
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = .5 + log2(opts['exposure'])
night = opts['time'] in ('night','dusk')
intensity = .25 if opts['time']=='night' else 1.1 if night else 1.41
world = scene.world = bpy.data.worlds.new('Lumière du ciel')
world.use_nodes = True
sky = world.node_tree.nodes.get('Background')
sky.inputs[0].default_value = (.42,.58,1,1) if night else (.81,.88,1,1)
sky.inputs[1].default_value = intensity
cam = bpy.data.cameras.new('SMK • 16/10')
cam.sensor_fit = 'HORIZONTAL'
cam.lens = cam.sensor_width/(3.2*tan(radians(S['fov'])/2))
cam.clip_start = .045
eye = scene.camera = bpy.data.objects.new('SMK • cadrage',cam)
scene.collection.objects.link(eye)
eye.location = S['eye']
eye.rotation_euler = Vector(S['ray']).to_track_quat('-Z','Y').to_euler()

def mat(name, rgb, rough=.58, metal=0., noise=0, bump=.001, contrast=.15,
        emit=0, anis=(1,1,1), veil=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb,1)
    m.use_nodes = True
    n,link = m.node_tree.nodes,m.node_tree.links.new
    bs = n.get('Principled BSDF')
    bs.inputs['Base Color'].default_value=(*rgb,1)
    bs.inputs['Roughness'].default_value=rough
    bs.inputs['Metallic'].default_value=metal
    if emit:
        bs.inputs['Emission Color'].default_value=(*rgb,1)
        attenuation=n.new('ShaderNodeMath')
        attenuation.operation='MULTIPLY'
        attenuation.inputs[1].default_value=emit
        link(n.new('ShaderNodeLightPath').outputs['Is Camera Ray'],attenuation.inputs[0])
        link(attenuation.outputs[0],bs.inputs['Emission Strength'])
        m.cycles.emission_sampling='NONE'
    if noise:
        co=n.new('ShaderNodeTexCoord')
        scale=n.new('ShaderNodeVectorMath')
        scale.operation='MULTIPLY'
        scale.inputs[1].default_value=anis
        link(co.outputs['Object'],scale.inputs[0])
        def texture(size):
            t=n.new('ShaderNodeTexNoise')
            link(scale.outputs[0],t.inputs[0])
            t.inputs['Scale'].default_value=size
            t.inputs['Detail'].default_value=5
            t.inputs['Roughness'].default_value=.62
            return t.outputs[0]
        hue=n.new('ShaderNodeValToRGB')
        for e,pos,c in zip(hue.color_ramp.elements,(.28,.72),(1-contrast,1+contrast)):
            e.position=pos
            e.color=(*[min(v*c,1) for v in rgb],1)
        link(texture(noise),hue.inputs[0])
        link(hue.outputs[0],bs.inputs['Base Color'])
        relief=n.new('ShaderNodeBump')
        relief.inputs['Strength'].default_value=.52
        relief.inputs['Distance'].default_value=bump
        link(texture(noise*8),relief.inputs['Height'])
        link(relief.outputs[0],bs.inputs['Normal'])
    if veil:
        mix=n.new('ShaderNodeMixShader')
        mix.inputs[0].default_value=veil
        link(bs.outputs[0],mix.inputs[1])
        link(n.new('ShaderNodeBsdfTransparent').outputs[0],mix.inputs[2])
        link(mix.outputs[0],n.get('Material Output').inputs[0])
    return m

ivory = mat('Chaux • sable',(.66,.56,.462),.83,noise=4.8,bump=.0019,contrast=.084)
stone = mat('Travertin adouci',(.61,.477,.335),.42,noise=4,bump=.002,contrast=.34,anis=(.9,1.2,6))
ceilmat = mat('Plâtre naturel',(.8,.735,.656),.9)
floor = mat('Pierre calcaire',(.58,.49,.40),.38,noise=2,bump=.0008,contrast=.16,anis=(.7,2,1))
dark = mat('Bronze patiné',(.048,.033,.022),.31,.63)
gold = mat('Laiton brossé',(.49,.26,.083),.31,.82,13)
oak = mat('Chêne',(.36,.21,.102),.41,noise=5,anis=(.52,13,1),contrast=.49)
wood = mat('Noyer',(.213,.114,.062) if opts['wood']=='walnut' else (.295,.134,.055),
           .415,noise=4.2,bump=.0006,contrast=.61,anis=(14,11,.49))
silk = mat('Voile',(.86,.755,.61),.73,veil=.53)
drape = mat('Lin',(.415,.303,.219),.91,noise=58,bump=.00065,anis=(2,2,.6))
glass = mat('Verre clair',(.31,.44,.5),.085,.6,veil=.948)
bulb = mat('Opaline', (1,.57,.27),emit=6 if night else 3.2)
alabaster = mat("Albâtre",(.885,.636,.405),.327,noise=7,bump=.00074,contrast=.45,emit=.67 if not night else 1.4)
led = mat('Gorge', (1,.575,.265),emit=16 if night else 11)
amber = mat('Grès de Safi',(.103,.021,.017),.244,noise=8,bump=.00047,contrast=.37)
leaf = mat('Olivier',(.097,.125,.042),.64)
leaf2 = mat('Olivier argenté',(.19,.213,.098),.66)
fabric.TINT = {'olive':(.23,.265,.113),'linen':(.52,.4,.29),
               'rust':(.38,.109,.042)}.get(opts['textile'],(.72,.57,.42))

# A moveable frame for each wall or item. Local front points toward -Y.
frame = Matrix.Identity(4)
def at(x=0,y=0,z=0,angle=0):
    global frame
    frame=Matrix.Translation((x,y,z)) @ Matrix.Rotation(angle,4,'Z')

def mesh(ma, verts, faces, bevel=0, smooth=False):
    data=bpy.data.meshes.new(ma.name)
    data.from_pydata(verts,[],faces)
    obj=bpy.data.objects.new(ma.name,data)
    scene.collection.objects.link(obj)
    data.materials.append(ma)
    obj.matrix_world=frame
    if smooth:
        for f in data.polygons:
            f.use_smooth=True
    if bevel:
        b=obj.modifiers.new('Arêtes adoucies','BEVEL')
        b.width=bevel
        b.segments=3
        b.harden_normals=True
        obj.modifiers.new('Normales','WEIGHTED_NORMAL')
    return obj

def box(ma,x,y,z,w,d,h,b=0):
    if min(w,d,h)<=0:
        return
    verts=[(x+i*w/2,y+j*d/2,z+k*h/2) for k in (-1,1) for i,j in ((-1,-1),(1,-1),(1,1),(-1,1))]
    return mesh(ma,verts,[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],min(b,min(w,d,h)*.45))

def lathe(ma,x,y,profile,n=48):
    verts=[(x+r*cos(2*pi*j/n),y+r*sin(2*pi*j/n),z) for z,r in profile for j in range(n)]
    faces=[(i*n+j,i*n+(j+1)%n,(i+1)*n+(j+1)%n,(i+1)*n+j)
           for i in range(len(profile)-1) for j in range(n)]
    return mesh(ma,verts,faces,smooth=True)

def lines(ma,paths,r,loops=False):
    cu=bpy.data.curves.new(ma.name,'CURVE')
    cu.dimensions='3D'
    cu.bevel_depth=r
    cu.bevel_resolution=2
    cu.use_fill_caps=True
    for path in paths:
        spl=cu.splines.new('POLY')
        spl.points.add(len(path)-1)
        for v,p in zip(spl.points,path):
            v.co=(*p,1)
        spl.use_cyclic_u=loops
    ob=bpy.data.objects.new(ma.name,cu)
    scene.collection.objects.link(ob)
    cu.materials.append(ma)
    ob.matrix_world=frame
    return ob

def light(name,typ,loc,power,radius,color,direction=(0,0,-1),length=0):
    ld=bpy.data.lights.new(name,typ)
    ld.energy=power
    ld.color=color
    if typ=='AREA':
        ld.size=radius
        if length:
            ld.shape='RECTANGLE'
            ld.size_y=length
    elif typ=='SUN':
        ld.angle=.055
    else:
        ld.shadow_soft_size=radius
    ob=bpy.data.objects.new(name,ld)
    scene.collection.objects.link(ob)
    ob.matrix_world=frame @ Matrix.Translation(loc) @ Vector(direction).to_track_quat('-Z','Y').to_matrix().to_4x4()
    return ob

def plants(x,y,z,size,branches):
    paths=[]
    verts,faces=[],[]
    for i in range(branches):
        a=6.28*i/branches
        reach=rand(.14,.58)*size
        dz=rand(.62,1.15)*size
        def stem(t):
            return Vector((x+reach*cos(a)*t**1.25,y+reach*sin(a)*t,z+dz*(1.25*t-.25*t*t)))
        paths.append([stem(j/8) for j in range(9)])
        for j in range(4,24):
            p=stem(j/24)
            ang=a+j*2.4
            tip=Vector((cos(ang),sin(ang),rand(.1,1.17)))*rand(.046,.095)*size
            delta=Vector((-sin(ang),cos(ang),rand(-.85,.85)))*.014*size
            k=len(verts)
            verts.extend((p,p+tip*.45+delta,p+tip+Vector((0,0,.012*size)),p+tip*.45-delta,p+tip*.5+Vector((0,0,.009*size))))
            faces.extend([(k+l,k+(l+1)%4,k+4) for l in range(4)])
    lines(wood,paths,.0035*size)
    plant=mesh(leaf,verts,faces)
    plant.data.materials.append(leaf2)
    for f in plant.data.polygons:
        f.material_index=(f.index//4)%3==0

def vase(x,y,z,k):
    shape=[(0,0),(0,.076),(.013,.079),(.09,.103),(.146,.099),(.17,.086),(.2,.042),(.24,.036),(.247,.037),(.247,.029),(.16,.028)]
    lathe(amber,x,y,[(z+h*k,r*k) for h,r in shape])
    plants(x,y,z+.229*k,.365*k,7)

def fitting(fn,w,d,x,y,yaw,elevation=.009):
    before=set(bpy.data.objects)
    fn(w,d)
    bpy.context.view_layer.update()
    matrix=Matrix.Translation((x,y,elevation)) @ Matrix.Rotation(yaw,4,'Z')
    for o in set(bpy.data.objects)-before:
        if not o.parent:
            o.matrix_world=matrix @ o.matrix_world

def curtains(width):
    # Deep pleats drape from a recessed track. Room-side blackout and
    # translucent layers have separate wave frequencies and grazing highlights.
    for sign in (-1,1):
        for ma,span,off,amp,waves in [(silk,width*.39,.078,.031,12),(drape,min(.33,width*.18),.14,.054,4)]:
            nx,ny=waves*10,28
            verts,faces=[],[]
            for i in range(ny+1):
                v=i/ny
                for j in range(nx+1):
                    u=j/nx
                    t=u*waves*pi*2+.6*sin(3*u+5*v)*v*v
                    x=sign*(width*.498-span*u*(.88+.12*v))
                    y=-off-amp*(cos(t)+.15*sin(t*2)+.09*sin(15*u+v*5))
                    z=H-.08-(H-.118)*v+.012*cos(t*.33)*v**5
                    verts.append((x,y,z))
                    if i*j:
                        k=i*(nx+1)+j
                        faces.append((k-nx-2,k-nx-1,k,k-1))
            mesh(ma,verts,faces,smooth=True)

def window(p):
    _,x,y,z,u,v,t=p
    horizontal=(u-x)>(v-y)
    span=max(u-x,v-y)
    mid=((x+u)/2,(y+v)/2)
    yaw=(0 if mid[1]>S['depth']/2 else pi) if horizontal else (pi/2 if mid[0]<S['width']/2 else -pi/2)
    at(*mid,0,yaw)
    for i in range(ceil(span/1.30)+1):
        box(dark,span*(i/ceil(span/1.30)-.5),0,(z+t)/2,.047,.073,t-z,.004)
    for zz in (z+.026,t-.026):
        box(dark,0,0,zz,span,.075,.052,.003)
    box(glass,0,.008,(z+t)/2,span,.005,t-z)
    box(stone,0,-.028,z,span+.046,.22,.038,.004)
    a,b,c,d=R['bounds']
    here=a-.2<=mid[0]<=c+.2 and b-.2<=mid[1]<=d+.2
    if opts['furnished']:
        if here:
            at(*(Vector(mid)+Vector((sin(yaw),-cos(yaw)))*.104),0,yaw)
            curtains(span)
        else:
            for i in range(12):
                box(wood,0,-.088,t-i*.037-.024,span-.052,.042,.007,.001)
    at(*mid,0,yaw)
    if opts['garden']!='none':
        for side in (-1,1):
            plants(side*span*.43,rand(1.45,2.5),rand(-.7,.2),rand(2.34,3.55),67)
    box(ivory,0,9,-1,23,.3,4.4)
    # A distant sunlit, terraced skyline outside the openings.
    for i in range(-4,5):
        xx=i*4.25
        roof=rand(1.7,4.26)
        box(ivory,xx,14,-.5,4.12,3.3,(roof+.5)*2)
        box(wood,xx,12.32,roof-1.46,1.22,.1,1.15)
        box(stone,xx,12.32,roof-.781,1.46,.73,.128,.018)
    if not night:
        light('Ciel diffus','AREA',(0,.33,(t+z)/2),91*span,span,(.82,.89,1),(0,-1,-.38),t-z)

def shell():
    for p in S['parts']:
        k,x,y,z,u,v,t=p
        at()
        if k=='window':
            window(p)
        else:
            ma=wood if k=='door' else stone if k=='stair' else ceilmat if k=='slab' else ivory
            box(ma,(x+u)/2,(y+v)/2,(z+t)/2,u-x,v-y,t-z,.003 if k=='door' else 0)
            if k=='slab' and abs(t)<.001:
                tile=opts['floor']=='zellige'
                plank=opts['floor']=='oak'
                step=.18 if plank else .27 if tile else 1.2
                length=1.63 if plank else step
                for i in range(ceil((v-y)/step)):
                    a=y+i*step
                    b=min(a+step,v)
                    start=x-(i%3)*.43 if plank else x
                    while start<u-.0001:
                        l,r=max(start,x),min(start+length,u)
                        ma=oak if plank else (stone if tile and i%2 else floor)
                        box(ma,(l+r)/2,(a+b)/2,.004,r-l-.001,b-a-.001,.008,.00085)
                        start+=length
    at()
    if not any(p[0]=='slab' and p[3]>=H-.001 for p in S['parts']):
        box(ceilmat,S['width']/2,S['depth']/2,H+.05,S['width'],S['depth'],.1)
    box(stone,S['width']/2,S['depth']/2,-S['elevation']-.21,65,65,.08)
    light('Soleil','SUN',(0,0,8),.5 if night else 11.8,.02,(.43,.64,1) if night else (1,.795,.555),-Vector(S['sun']))

def ceiling(x,y,u,v):
    at((x+u)/2,(y+v)/2)
    w,d=u-x,v-y
    for i in (0,1):
        for sign in (-1,1):
            for inset,breadth,h,ma in ((.085,.17,.092,ceilmat),(.185,.03,.064,ivory),(.21,.019,.041,bulb)):
                xyz=[0,0,H-h/2]
                xyz[i]=sign*([w,d][i]*.5-inset)
                dim=[w-.002,d-.002,h]
                dim[i]=breadth
                box(ma,*xyz,*dim,.006)
    for j in range(1,round(w/1.74)):
        x=-w/2+j*w/round(w/1.74)
        box(ceilmat,x,0,H-.031,.134,d-.41,.062,.009)
        box(ivory,x,0,H-.013,.21,d-.41,.026,.008)
    for j in (-1,1):
        light('Éclairage indirect','AREA',(j*w*.32,0,H-.165),21 if night else 3,.13,(1,.638,.345),(0,0,1),d*.78)

def cabinet(x,y,w,d,yaw):
    at(x,y,0,yaw)
    box(dark,0,0,.431,w-.065,d-.064,.842)
    n=ceil(w/.59)
    for j in range(n):
        a=w*((j+.5)/n-.5)
        box(wood,a,-.012,.461,w/n-.003,d-.028,.748,.004)
        box(gold,a,-d*.5-.004,.795,.132,.014,.009,.002)
    box(stone,0,-.004,.862,w,d+.03,.052,.006)
    box(dark,-w*.067,-.025,.889,min(.516,w*.5),min(.342,d*.63),.004,.002)
    lines(gold,[[(-w*.067,.194,.885),(-w*.067,.194,1.182),(-w*.067,-.029,1.182),(-w*.067,-.029,1.128)]],.014)
    if w>1.1:
        vase(-w*.357,0,.889,1.23)
        lathe(stone,-w*.27,-.075,[(.89,0),(.89,.068),(.97,.109),(.974,.103),(.898,.063),(.898,0)])

def table(x,y,w,d,yaw):
    at(x,y,0,yaw)
    for sign in (-1,1):
        box(stone,sign*w*.298,0,.175,.156,d*.66,.305,.023)
    box(stone,0,0,.357,w,d,.077,.036)
    if w>.74 and d>.36:
        vase(-w*.241,.035,.396,.91)
        box(wood,w*.181,-.027,.409,.29,.204,.026,.003)
        box(ivory,w*.181,-.027,.432,.254,.183,.02,.003)
        lathe(dark,w*.181,-.027,[(.442,0),(.442,.05),(.454,.07),(.5,.099),(.503,.097),(.47,.064),(.45,0)])

def suspended(x,y):
    at(x,y)
    for i in (-1,1):
        u,v,h,r=i*.302,i*.047,H-.78+i*.096,.263+i*.048
        lines(dark,[[(u,v,h),(u,v,H)]],.004)
        lathe(gold,u,v,[(H-.027,.04),(H,.04)])
        lathe(alabaster,u,v,[(h-.083+r*.41*(j/30)**2,max(.0001,r*j/30)) for j in range(31)])
        lathe(gold,u,v,[(h+.036,r),(h+.042,r+.001)])
        light('Albâtre','POINT',(u,v,h-.086),9 if night else 4,.153,(1,.665,.401))

def relief(ma,points,y,depth,b=.002):
    n=len(points)
    verts=[(x,pos,z) for pos in (y,y+depth) for x,z in points]
    faces=[list(range(n)),list(range(n*2-1,n-1,-1))]
    faces.extend(((i+1)%n,i,n+i,n+(i+1)%n) for i in range(n))
    return mesh(ma,verts,faces,b)

def lamp(y,z):
    lathe(bulb,0,y,[(z-.124,0),(z-.121,.063),(z+.119,.063),(z+.12,0)])
    for sign in (-1,1):
        lathe(dark,0,y,sorted((z+sign*u,r) for u,r in ((.105,.078),(.125,.094),(.135,.085),(.14,.076),(.199,.03),(.226,.018),(.245,.002))))
        lathe(gold,0,y,[(z+.13*sign-.004,.092),(z+.13*sign+.004,.092)])
    paths=[]
    for j in range(12):
        a=j*pi/6
        paths.append([(.081*cos(a),y+.081*sin(a),z+k*.13) for k in (-1,1)])
        for i in range(5):
            paths.append([(.079*cos(a+u),y+.079*sin(a+u),z+(i-2)*.048+v) for u,v in ((0,.024),(.258,0),(0,-.024),(-.258,0),(0,.024))])
    lines(dark,paths,.0037)
    lines(gold, [[(0,y,z+.224),(0,y,z+.311),(0,-.03,z+.311)]],.009)
    light('Lanterne','POINT',(0,y+.014,z),13 if night else .91,.145,(1,.446,.136))

def arch(w):
    # Each side of the arched surround is a proper solid with an inner reveal.
    r=w*.37
    h=min(H-.26,2.53)
    side=[(r,.08),(r,1.413),(r*.946,1.413),(r*.946,1.462),(r*.9,1.462),(r*.9,1.508)]
    for j in range(1,57):
        t=j/56
        side.append((r*(1-t)*(.9+1.62*t),1.508+(h-1.508)*(1.35*t-.35*t*t)))
    for sign in (-1,1):
        pts=[(sign*x,z) for x,z in side]+[(0,H-.087),(sign*w*.5,H-.087),(sign*w*.5,.08)]
        relief(ivory,pts if sign<0 else pts[::-1],-.159,.152,.004)
        lines(gold,[[(sign*x,-.155,z) for x,z in side]],.004)
        lines(led,[[(sign*x*.997,-.079,z) for x,z in side]],.004)
    box(mat('Joint brun',(.265,.106,.073)),0,-.021,h/2,w-.04,.024,h+.034)
    # Individually bevelled terracotta diamonds. Borders die into the reveal.
    tilemats=[mat('Zellige • grenat',(.101*q,.009*q,.014*q),rand(.148,.248),.08,10,.0014,.18)
              for q in (.72,.84,.94,1,1.1,1.21,1.32)]
    pitch=min(.093,w*.046)
    buckets=[([],[]) for m in tilemats]
    for j in range(ceil((h-.49)/pitch)):
        for i in range(-6,7):
            x=(i*2+j%2)*pitch
            if abs(x)>w*.485-pitch:
                continue
            z=.576+j*pitch
            if z>h+.012:
                continue
            a=pitch-.0021
            verts,faces=rng.choice(buckets)
            start=len(verts)
            dy=rand(-.004,.004)
            for layer in (-.045+rand(-.001,.001),-.026):
                verts.extend([(x+u,layer+dy*u/pitch,z+v) for u,v in ((a,0),(0,a),(-a,0),(0,-a))])
            for f in [(0,1,2,3),(7,6,5,4),(1,0,4,5),(2,1,5,6),(3,2,6,7),(0,3,7,4)]:
                faces.append(tuple(start+k for k in f))
    for ma,(verts,faces) in zip(tilemats,buckets):
        mesh(ma,verts,faces,.0021)
    lamp(-.22,1.794)

def bedwall(w):
    top=H-.08
    box(wood,0,-.011,top/2,w,.02,top)
    n=ceil(w/.031)
    pts=[]
    for j in range(n):
        x=w*((j+.5)/n-.5)
        z=1.78+.49*sin((j/n-.54)*4.55)
        box(stone,x,-.037,z/2,w/n-.002,.041,z,.005)
        pts.append((x,-.061,z))
    lines(led,[pts],.009)
    for sign in (-1,1):
        x=sign*(w*.5-.135)
        box(amber,x,-.088,.94,.248,.085,.97,.041)
        box(wood,x,-.185,.591,.253,.23,.054,.012)
        lathe(bulb,x,-.179,[(1.068,0),(1.068,.059),(1.272,.059),(1.273,0)])
        for z in (1.059,1.274):
            lathe(gold,x,-.179,[(z,.062),(z+.012,.062)])
        light('Chevet','POINT',(x,-.247,1.168),9 if night else 5,.094,(1,.629,.315))

def place(walls,item):
    l,b,r,t=walls
    kind,x,y,u,v=item
    w,d=u-x,v-y
    horizontal=(w<d if kind=='bed' else w>=d)
    if horizontal:
        yaw,edge=(pi,b) if y-b<=t-v else (0,t)
    else:
        yaw,edge=(pi/2,l) if x-l<=r-u else (-pi/2,r)
        w,d=d,w
    return (x+u)/2,(y+v)/2,w,d,yaw,edge

def backing(x,y,w,d,yaw,edge,bed):
    horizontal=abs(cos(yaw))>.5
    mid=x if horizontal else y
    # Require an uninterrupted support wall, with room for the relief.
    for kind,a,b,z,c,e,h in S['parts']:
        if kind not in ('wall','partition') or z>.15 or h<H-.092:
            continue
        surface=(b if cos(yaw)>0 else e) if horizontal else (c if sin(yaw)>0 else a)
        if abs(surface-edge)>.003:
            continue
        if abs((y if horizontal else x)-edge)-d/2<(.018 if bed else .16):
            continue
        width=min(w+(.61 if bed else .18),2*(mid-(a if horizontal else b)),2*((c if horizontal else e)-mid))
        if width < (w-.02 if bed else w*.8):
            continue
        at(x if horizontal else edge,edge if horizontal else y,0,yaw)
        if bed:
            bedwall(width)
        else:
            arch(width)
        break

def dressing(x,y,w,d,yaw,edge,walls):
    # A shallow dressing table, only on a solid continuation of the head wall.
    if w<1.2:
        return
    horizontal=abs(cos(yaw))>.5
    offset=w/2+1.08
    for sign in (-1,1):
        u=x+cos(yaw)*offset*sign if horizontal else edge
        v=edge if horizontal else y+sin(yaw)*offset*sign
        a,b,r,t=walls
        mid=u if horizontal else v
        if mid-.57<(a if horizontal else b) or mid+.57>(r if horizontal else t):
            continue
        if not any(k in ('wall','partition') and z<.01 and h>2.22
            and (min(abs(f-edge),abs(g-edge))<.002 and l<=mid-.57 and c>=mid+.57 if horizontal
                 else min(abs(l-edge),abs(c-edge))<.002 and f<=mid-.57 and g>=mid+.57)
            for k,l,f,z,c,g,h in S['parts']):
            continue
        px=u+sin(yaw)*.335
        py=v-cos(yaw)*.335
        if any(l-.57<px<c+.57 and f-.57<py<g+.57 for _,l,f,c,g in R['items']):
            continue
        if any(q[0]=='door' and q[1]-1<px<q[4]+1 and q[2]-1<py<q[5]+1 for q in S['parts']):
            continue
        at(u,v,0,yaw)
        box(wood,0,-.192,.706,1.062,.384,.124,.015)
        for k in range(48):
            box(wood,(k-23.5)*.0218,-.391,.706,.018,.015,.107,.006)
        box(stone,0,-.201,.784,1.084,.402,.035,.015)
        outline=[(-.36,.898),(.36,.898)]+[(.36*cos(i*pi/48),1.697+.36*sin(i*pi/48)) for i in range(49)]
        mirror=mat('Miroir fumé',(.69,.631,.529),.093,1.)
        relief(mirror,outline,-.05,.042)
        lines(gold,[[(i,-.054,j) for i,j in outline]],.012,True)
        vase(.312,-.191,.803,.93)
        lathe(drape,-.06,-.412,[(.023,.01),(.023,.195),(.051,.22),(.338,.22),(.381,.21),(.394,.18),(.397,0)])
        return

def dining(items):
    """Render the approved table and each measured chair, also after rotation."""
    top = next((it for it in items if it[0]=='dining_table'), None)
    if not top:
        return
    _,a,b,c,e = top
    x,y = (a+c)/2,(b+e)/2
    w,d = c-a,e-b
    yaw = 0 if w>=d else pi/2
    if yaw:
        w,d = d,w
    at(x,y,0,yaw)
    # Twin turned walnut pedestals, inset brass shoes and a honed stone top.
    for sign in (-1,1):
        cx=sign*w*.258
        lathe(gold,cx,0,[(.008,.141),(.026,.141),(.029,.133)])
        lathe(wood,cx,0,[(.024,.138),(.038,.148),(.065,.147),(.32,.107),
                          (.49,.098),(.64,.121),(.686,.154),(.692,.151)])
    box(wood,0,0,.699,w-.126,d-.126,.034,.012)
    box(stone,0,0,.733,w,d,.042,.016)
    # Preserve the fabric and botanical variations in the rest of the room.
    state=rng.getstate()
    vase(0,0,.754,.6)
    rng.setstate(state)
    for kind,l,f,r,t in items:
        if kind!='dining_chair':
            continue
        sx,sy=(l+r)/2,(f+t)/2
        u=(sx-x)*cos(yaw)+(sy-y)*sin(yaw)
        side=1 if (sy-y)*cos(yaw)-(sx-x)*sin(yaw)>0 else -1
        # The meal layout has two facing rows. Place settings follow their centres.
        if abs(u)+.226 < w/2 and d>=.70:
            at(x,y,0,yaw)
            v=side*(d/2-.172)
            lathe(ceilmat,u,v,[(.754,0),(.754,.076),(.76,.094),(.771,.132),
                              (.774,.132),(.774,.123),(.762,.085),(.762,0)])
            lathe(gold,u,v,[(.774,.13),(.7744,.128)])
            box(drape,u,v,.778,.078,.164,.009,.004)
            for sign in (-1,1):
                box(gold,u+sign*.16,v,.757,.013,.186,.006,.003)
            lathe(amber,u+side*.20,v-side*.099,[(.754,0),(.754,.030),(.836,.04),
                                                (.838,.04),(.838,.036),(.763,.027),(.763,0)],28)
        # +Y of each seat is its back, pointing away from the table.
        at(sx,sy,0,yaw+(pi if side<0 else 0))
        sw,sd=(t-f,r-l) if yaw else (r-l,t-f)
        box(wood,0,-.015,.389,sw-.042,sd-.068,.046,.017)
        box(drape,0,-.023,.439,sw-.01,sd-.052,.068,.029)
        for end in (-1,1):
            for sign in (-1,1):
                px,py=sign*(sw/2-.038),end*(sd/2-.046)
                lathe(gold,px,py,[(.008,.016),(.042,.017)],16)
                lines(wood,[[(px,py,.042),(px*.855,py*.86,.395)]],.018)
            lines(wood,[[(end*sw*.36,sd*.335,.39),(end*sw*.37,sd*.388,.735)]],.017)
        # A bowed backrest with a timber edge and a linen inner face.
        for ma,offset,thick,low,high in ((wood,0,.032,.60,.81),(drape,-.028,.029,.617,.794)):
            verts,faces=[],[]
            for j in range(25):
                q=j/12-1
                u=q*(sw/2-.012)
                v=sd/2-.007-.079*q*q+offset
                for yy,zz in ((v-thick,low),(v,low),(v,high),(v-thick,high)):
                    verts.append((u,yy,zz-.034*q*q))
                if j:
                    i=4*(j-1)
                    for k in range(4):
                        m,n=i+k,i+(k+1)%4
                        faces.append((m,n,n+4,m+4))
            faces.extend(((3,2,1,0),(96,97,98,99)))
            mesh(ma,verts,faces,.006)
    at()

def furnish():
    for room in S['rooms']:
        walls=room['bounds']
        dining(room['items'])
        for it in room['items']:
            kind=it[0]
            x,y,w,d,yaw,edge=place(walls,it)
            if kind=='counter':
                cabinet(x,y,w,d,yaw)
            if room!=R:
                continue
            if kind=='table':
                table(x,y,w,d,yaw)
                suspended(x,y)
            if kind in ('wardrobe','storage'):
                at(x,y,0,yaw)
                n=ceil(w/.52)
                for i in range(n):
                    xx=w*((i+.5)/n-.5)
                    box(wood,xx,0,1.17,w/n-.004,d,2.33,.006)
                    box(gold,xx-w/n*.33,-d/2-.014,1.16,.014,.024,.433,.003)
            if kind not in ('sofa','bed'):
                continue
            bed=kind=='bed'
            l,b,r,t=walls
            rw,rd=w+1.17,d+(.94 if bed else 1.72)
            if abs(sin(yaw))>.5:
                rw,rd=rd,rw
            rw,rd=min(r-l-.14,rw),min(t-b-.14,rd)
            cx=min(max(x+sin(yaw)*(.37 if bed else .85),l+.07+rw/2),r-.07-rw/2)
            cy=min(max(y-cos(yaw)*(.37 if bed else .85),b+.07+rd/2),t-.07-rd/2)
            fitting(fabric.rug,rw,rd,cx,cy,0)
            fitting(fabric.bed if bed else fabric.sofa,w,d,x,y,yaw,.019)
            backing(x,y,w,d,yaw,edge,bed)
            if not bed:
                ax=x+sin(yaw)*2.43-.085*cos(yaw)
                ay=y-cos(yaw)*2.43-.085*sin(yaw)
                if (l+.47<ax<r-.47 and b+.47<ay<t-.47
                    and any(q[0]=='table' for q in room['items'])
                    and not any(a-.79<ax<c+.79 and f-.79<ay<g+.79 for _,a,f,c,g in room['items'])
                    and not any(q[0]=='door' and q[1]-1.02<ax<q[4]+1.02 and q[2]-1.02<ay<q[5]+1.02 for q in S['parts'])
                    and (ax-S['eye'][0])**2+(ay-S['eye'][1])**2>1.17):
                    fitting(fabric.armchair,.81,.793,ax,ay,yaw+pi+.14,.021)
            if bed:
                dressing(x,y,w,d,yaw,edge,walls)
                at(x,y,0,yaw)
                # Pendant behind the bed centre, under the tray ceiling.
                for i in range(3):
                    u=(i-1)*.128
                    z=H-.55-i*.083
                    lines(gold,[[(u,-.22,H),(u,-.22,z)]],.003)
                    lathe(amber,u,-.22,[(z-.127,.067),(z-.122,.074),(z+.039,.074),(z+.057,.054),(z+.061,.005)])
                    lathe(bulb,u,-.22,[(z-.136,.001),(z-.131,.067)])

# P53. Metric fittings. Every feature wall ends before a bay or return wall.
def mineral(green):
    m=mat('Brèche verte' if green else 'Calacatta',(.5,.4,.32),.225,noise=11,bump=.00024)
    n,link=m.node_tree.nodes,m.node_tree.links.new
    pal=[(.26,(.009,.022,.015)),(.398,(.065,.105,.069)),(.446,(.022,.038,.023)),(.476,(.46,.43,.305)),(.506,(.79,.766,.63)),(.53,(.23,.27,.15)),(.538,(.043,.08,.063)),(.58,(.012,.025,.02)),(.66,(.174,.21,.107)),(.75,(.56,.54,.42))] if green else [(.25,(.75,.71,.64)),(.43,(.68,.64,.59)),(.462,(.49,.42,.346)),(.469,(.21,.16,.12)),(.477,(.62,.533,.426)),(.521,(.758,.74,.651)),(.621,(.67,.62,.56)),(.632,(.39,.33,.31)),(.636,(.19,.166,.12)),(.656,(.74,.65,.56))]
    ramp=n.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements.remove(ramp.color_ramp.elements[1])
    for i,(p,c) in enumerate(pal):
        e=ramp.color_ramp.elements.new(p) if i else ramp.color_ramp.elements[0]
        e.position=p
        e.color=(*c,1)
    tex=n.new('ShaderNodeTexNoise')
    tex.inputs['Scale'].default_value=2.3
    tex.inputs['Detail'].default_value=6
    tex.inputs['Distortion'].default_value=.38
    scale=n.new('ShaderNodeVectorMath')
    scale.operation='MULTIPLY'
    scale.inputs[1].default_value=(.82,1.36,2.1)
    link(n.new('ShaderNodeTexCoord').outputs['Object'],scale.inputs[0])
    link(scale.outputs[0],tex.inputs[0])
    link(tex.outputs[0],ramp.inputs[0])
    link(ramp.outputs[0],n.get('Principled BSDF').inputs['Base Color'])
    return m

def wet_room():
    l,b,r,t=R['bounds']
    green=opts.get('bath','jade')!='wine'
    accent=gold if green else dark
    slab=mineral(green)
    clay=mat('Mortier de pose',(.132,.107,.079),.82)
    tile=[]
    for i in range(7):
        col=(.012,.049,.022) if green else (.107,.011,.024)
        gl=mat('Bejmat • émail '+str(i),tuple(c*(.63+i*.14) for c in col),.131+i*.011,noise=4.4,bump=.00162,contrast=.34)
        bs=gl.node_tree.nodes.get('Principled BSDF')
        bs.inputs['Coat Weight'].default_value=.58
        bs.inputs['Coat Roughness'].default_value=.11
        tile.append(gl)
    mirror=mat('Argenture',(.76,.81,.76),.044,.98)
    basin=mat('Pierre bouchardée',(.767,.716,.602),.66,noise=55,bump=.0065,contrast=.66)
    soap=mat('Verre ambré',(.042,.012,.004),.137)
    def splash(cx,w):
        box(clay,cx,-.004,H*.5,w,.008,H)
        rows=ceil(H/.199)
        cols=round(w/.065)
        h=H/rows
        step=w/cols
        for i in range(cols):
            for j in range(rows):
                x=cx-w*.5+step*(i+.5)
                ob=box(rng.choice(tile),x,-.012,h*(j+.5),step-.0025,.013,h-.0027,.0025)
                slope=rand(-.034,.034)
                for pt in ob.data.vertices:pt.co.y+=slope*(pt.co.z-h*(j+.5))
    def bottle(x,y,z,k):
        lathe(soap,x,y,[(z,0),(z,.032*k),(z+.008*k,.033*k),(z+.104*k,.033*k),(z+.115*k,.016*k),(z+.137*k,.016*k)])
        lathe(dark,x,y,[(z+.131*k,.018*k),(z+.164*k,.018*k),(z+.164*k,0)])
        lathe(ivory,x,y,[(z+.034*k,.0332*k),(z+.081*k,.0332*k)])
    for item in R['items']:
        kind=item[0]
        x,y,w,d,yaw,_=place(R['bounds'],item)
        if kind=='toilet':
            at(x,y,0,yaw)
            box(ceilmat,0,0,.27,w*.78,d*.94,.338,.138)
            box(ceilmat,0,0,.447,w*.79,d*.91,.035,.017)
            continue
        if kind not in ('basin','shower'):
            continue
        if kind=='shower':
            # Use a real adjacent wall only, never create a wall inside the room.
            if min(abs(t-item[4]),abs(b-item[2]),abs(l-item[1]),abs(r-item[3]))>.04:continue
            if min(t-item[4],item[2]-b)<.04:
                yaw=0 if t-item[4]<.04 else pi
                w,d=item[3]-item[1],item[4]-item[2]
            else:
                yaw=pi/2 if item[1]-l<.04 else -pi/2
                w,d=item[4]-item[2],item[3]-item[1]
        a=x-sin(yaw)*d/2
        q=y+cos(yaw)*d/2
        if min(abs(l-a),abs(r-a),abs(b-q),abs(t-q))>.042:continue
        along=abs(cos(yaw))>.5
        u=a if along else q
        lo,hi=(l,r) if along else (b,t)
        # Keep joints outside the projection of all openings.
        for typ,X,Y,Z,U,V,T in S['parts']:
            if typ not in ('window','door'):continue
            if abs((Y+V)*.5-q if along else (X+U)*.5-a)>.22:continue
            start,end=(X,U) if along else (Y,V)
            if end<=u:lo=max(lo,end+.045)
            elif start>=u:hi=min(hi,start-.045)
            else:lo=hi
        width=min(hi-lo,2.45 if kind=='basin' else w+.65)
        if width<w-.01:continue
        at(a,q,0,yaw)
        offset=(min(hi-width/2,max(lo+width/2,u))-u)*(cos(yaw) if along else sin(yaw))
        splash(offset,width)
        if kind=='shower':
            box(slab,0,-d/2,.029,w-.01,d-.009,.044,.004)
            box(dark,0,-.076,.051,w*.57,.04,.004)
            box(accent,-w*.22,-.048,1.04,.119,.069,.214,.035)
            lines(accent,[[(-w*.22,-.058,1.044),(-w*.22,-.12,1.044),(-w*.22,-.12,.969)]],.016)
            lines(accent,[[(0,-.03,2.185),(0,-.41,2.185),(0,-.41,2.134)]],.013)
            box(accent,0,-.41,2.122,.278,.25,.026,.008)
            lines(accent,[[(-.27,-.11,1.52),(-.27,-.102,1.209)], [(-.27,-.102,1.209),(-.26,-.168,.806),(-.243,-.195,.556),(-.22,-.206,.509),(-.186,-.211,.49),(-.141,-.228,.516),(-.106,-.204,.64),(-.084,-.139,1.006)]],.008)
            lines(accent,[[(-.27,-.11,1.52),(-.27,-.102,1.272)]],.018)
            box(accent,-.27,-.062,1.313,.055,.086,.041,.01)
            box(slab,w*.203,-.097,1.302,w*.55,.16,.044,.005)
            for i in range(3):bottle(w*.3-.085*i,-.083,1.324,.94-i*.12)
            side=1 if (r-item[3]<.02 and yaw==0 or item[2]-b<.02 and yaw==pi/2) else -1
            X,Y,_=frame @ Vector((side*w/2,-d/2,0))
            if min(abs(l-X),abs(r-X),abs(t-Y),abs(b-Y))<.035:
                box(slab,side*(w/2-.012),-d/2,H/2,.022,d,H,.002)
            continue
        # The vanity footprint and basin are taken from the room model.
        box(wood,0,-d/2,.46,w-.012,d-.018,.45,.011)
        box(slab,0,-d/2,.742,w,d,.112,.006)
        box(slab,0,-.039,.935,w,.045,.30,.004)
        bowl=lathe(basin,0,-d*.586,[(.798,0),(.799,.103),(.816,.154),(.853,.168),(.917,.16),(.921,.147),(.909,.137),(.873,.113),(.84,.058),(.837,.015),(.836,0)],96)
        for v in bowl.data.vertices:
            v.co.x*=min(w*2.35,1.29)
            if v.co.z<.917 and abs(v.co.x)+abs(v.co.y+d*.586)>.13:v.co.z+=rand(-.002,.002)
        lines(accent,[[(0,-.039,1.057),(0,-.198,1.057),(0,-.207,1.044),(0,-.207,1.013)]],.012)
        for xx in (-.127,.127):
            lines(accent,[[(xx,-.05,1.035),(xx,-.094,1.035)]],.023)
        radius=min(.331,width*.29)
        oval=[(radius*cos(j*pi/64)*(1+.11*sin(3*j*pi/64)),1.615+.48*sin(j*pi/64)+.052*cos(j*pi/32)) for j in range(128)]
        relief(mirror,oval,-.056,.022,.006)
        lines(accent,[[(xx,-.056,zz) for xx,zz in oval]],.008,True)
        for sign in (-1,1):
            xx=sign*min(width*.42,radius+.173)
            box(accent,xx,-.043,1.60,.068,.054,.299,.023)
            lathe(accent,xx,-.1,[(1.472,.016),(1.524,.027),(1.568,.061)])
            lathe(bulb,xx,-.1,[(1.555,.021),(1.56,.044),(1.58,.051),(1.625,.05),(1.647,.035),(1.657,0)])
            light('Applique','POINT',(xx,-.127,1.603),2.6,.072,(1,.655,.363))
        vase(-w*.402,-.122,.8,.762)
        bottle(w*.409,-.129,.80,.837)
    at()
    light('Liseré','AREA',((l+r)*.5,b+.27,H-.345),14,.33,(1,.82,.59),(0,.7,-.5),1.9)
    light('Plafond diffus','AREA',((l+r)*.5,(b+t)*.5,H-.098),17 if night else 32,1.1,(1,.914,.834))

shell()
ceiling(*R['bounds'])
if opts['furnished']:
    if any(it[0]=='basin' for it in R['items']):
        wet_room()
        scene.view_settings.exposure -= .83
    else:
        furnish()
at()
# Small soft bounce from behind the eye, particularly in rooms without exterior light.
light('Réflecteur','AREA',S['eye'],(3 if night else 4) if any(o[0]=='basin' for o in R['items']) else 31 if night else 12,1.85,(1,.888,.76),S['ray'])
scene.render.image_settings.file_format='PNG'
scene.render.filepath=str(ROOT/'SMK.png')
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'SMK.blend'),compress=True)
bpy.ops.render.render(write_still=True)
