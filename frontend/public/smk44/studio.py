"""SMK / P95. Interior study, local Blender 4.3 Cycles, metres, Z up.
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
scene.cycles.sample_clamp_indirect = 3.2
scene.cycles.sample_clamp_direct = 14.
scene.cycles.max_bounces = 5
scene.cycles.diffuse_bounces = 2
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = .027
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
    denoise.sigma_color=.166 if samples>=24 else .18
    denoise.sigma_space=1.88 if samples>=24 else 2.45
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
cam.shift_y = S.get('shift',0)/3.2
# Perspective section only. The physical doorway view keeps the ordinary clip.
cam.shift_x = S.get('pan',0)/2
cam.clip_start = S.get('cutNear',.045)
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
    # Keep invisible fill cards out of mirror reflections.
    if name in ('Réflecteur','Éclat','Douche','Liseré','Plafond diffus','Tablette'):
        ob.visible_glossy=False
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
        warm=opts['time'] in ('dawn','honey')
        meal=here and any(item[0]=='dining_table' for item in R['items'])
        sky_colour=(.754,.862,1) if meal else (1,.81,.615) if warm else (.832,.903,1)
        light('Ciel diffus','AREA',(0,.33,(t+z)/2),(75 if meal else 116 if warm else 141)*span,
              span,sky_colour,(0,-1,-.38),t-z)
        if here and warm:
            # Bounce from the reveal at grazing incidence towards the table.
            # No change to sun position or camera exposure.
            if meal:
                light('Retour de pierre','AREA',(-span*.227,-.084,z+.15),
                      17.7*span,.43,(1,.885,.741),(-.52,-1,-.068),.29)
                light('Jour indirect','AREA',(span*.331,-.101,t-.093),
                      19.4*span,.42,(.607,.779,1),(.341,-1,-.377),.859)
                # Cool, shaped light from the real window, aimed at the table.
                # This fill does not replace the sun direction from the project.
                _,a,b,c,d=next(i for i in R['items'] if i[0]=='dining_table')
                source=Vector((span*.183,-.068,t-.159))
                aim=(frame.inverted() @ Vector(((a+c)/2,(b+d)/2,.776)))-source
                fill=light('Clarté','AREA',source,21.18*span,.57,(.741,.847,1),aim,.343)
                fill.data.spread=1.192
            light('Retour de baie','AREA',(span*.26,-.036,1.681),(12.3 if meal else 18.6)*span,.137,
                  (1,.719,.426),(.7,-1,-.29),min(.958,t-z))

def shell():
    for p in S['parts']:
        k,x,y,z,u,v,t=p
        at()
        if k=='window':
            window(p)
        else:
            ma=wood if k=='door' else stone if k=='stair' else ceilmat if k=='slab' else ivory
            box(ma,(x+u)/2,(y+v)/2,(z+t)/2,u-x,v-y,t-z,.003 if k=='door' else 0)
            if k=='door' and opts['furnished'] and not any(o[0]=='basin' for o in R['items']):
                joinery(p)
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
    horizontal=(w<d if kind in ('bed','toilet') else w>=d)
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

def olive_crown(bark):
    # A mature pot specimen has staggered growth, irregular forks, and
    # alternate dark and silver leaf faces. Radial pruning keeps the crown
    # within the same 0.4 m free circle used by the placement check.
    g=random.Random(671)
    branches=[]; twigs=[]
    blades=[]; polygons=[]; color=[]
    def point(v):
        reach=sqrt(v.x*v.x+v.y*v.y)
        if reach>.385:
            v.x*=.385/reach
            v.y*=.385/reach
        v.z=min(v.z,H-.264)
        return v
    def spray(start,end,rotation):
        drift=Vector((.037*cos(rotation),.037*sin(rotation),.031))
        def curve(t):
            return point(start.lerp(end,t)+drift*sin(pi*t))
        twigs.append([curve(k/5) for k in range(6)])
        for k in range(2,13):
            p=curve(k/12)
            a=rotation+k*2.39+g.uniform(-.35,.35)
            tip=point(p+Vector((cos(a),sin(a),g.uniform(-.59,1.12)))*g.uniform(.052,.097))
            if (tip-p).length<.017: continue
            across=Vector((-sin(a),cos(a),g.uniform(-.58,.58)))*g.uniform(.009,.014)
            center=p.lerp(tip,.48)+Vector((0,0,.014))
            v=len(blades)
            blades.extend((p,point(center+across),tip,point(center-across),
                           point(center+Vector((0,0,.005)))))
            polygons.extend((v+i,v+(i+1)%4,v+4) for i in range(4))
            color.append(g.randrange(6))
    for j in range(13):
        a=j*2.39
        d=g.uniform(.128,.265)
        p0=Vector((0,0,.693+j*.021))
        p1=Vector((d*cos(a),d*sin(a),1.147+g.uniform(-.08,.089)+j*.046))
        p2=p1+Vector((.034*cos(a),.053*sin(a),.181))
        branches.append([p0,p0.lerp(p1,.291)+Vector((.041*cos(a),.046*sin(a),0)),p1,p2])
        for k in range(6):
            s=p0.lerp(p1, .744+k*.041) if k<5 else p2
            ph=a+k*2.39
            base=point(s+Vector((.077*cos(ph),.077*sin(ph),g.uniform(.092,.219))))
            twigs.append([s,base])
            for i in range(4):
                ang=ph+i*1.571
                tip=point(base+Vector((g.uniform(.061,.155)*cos(ang),
                    g.uniform(.061,.155)*sin(ang),g.uniform(.078,.262))))
                spray(base,tip,ang)
    lines(bark,branches,.0083)
    lines(bark,twigs,.0025)
    plant=mesh(leaf,blades,polygons)
    plant.data.materials.append(leaf2)
    plant.data.materials.append(mat('Feuille de printemps',(.264,.294,.13),.624))
    for face in plant.data.polygons:
        face.material_index=(0,0,0,1,1,2)[color[face.index//4]]

# P68. Preserve dining furniture positions and all architectural openings.
def olive_at_wall(room):
    # A small specimen in a tapered pot on the free end of the dining wall.
    l,b,r,t=room['bounds']
    if opts.get('garden')=='none':
        return
    for side in (-1,1):
        cx,cy,_=frame @ Vector((1.41*side,-.413,0))
        if not (l+.4<cx<r-.4 and b+.4<cy<t-.4):
            continue
        def close(x,y,u,v,d):
            return max(x-cx,0,cx-u)**2+max(y-cy,0,cy-v)**2<d*d
        if any(close(x,y,u,v,.415) for _,x,y,u,v in room['items']):
            continue
        if any(close(x,y,u,v,1.062) for k,x,y,_,u,v,_ in S['parts'] if k=='door'):
            continue
        if any(close(x,y,u,v,.325) for k,x,y,_,u,v,_ in S['parts'] if k=='window'):
            continue
        pot=mat('Pot de Tamegroute',(.215,.154,.107),.78,noise=23,bump=.0031,contrast=.46)
        at(cx,cy)
        lathe(pot,0,0,[(.008,.122),(.012,.139),(.092,.161),(.249,.203),(.332,.192),
                        (.391,.147),(.412,.145),(.443,.157),(.447,.157),(.447,.139),(.413,.128)])
        lathe(dark,0,0,[(.415,.134),(.418,0)])
        bark=mat('Vieil olivier',(.103,.061,.032),.86,noise=43,bump=.0014,anis=(3,2,.56))
        lathe(bark,0,0,[(.415,.062),(.451,.035),(.712,.022),(.95,.021),(.977,.01)])
        olive_crown(bark)
        # Thrown clay rings catch the window light on the shoulder.
        for h in (.28,.291,.312):
            radius=.203-(h-.249)*.132
            lathe(pot,0,0,[(h-.003,radius-.0005),(h,radius+.003),(h+.004,radius-.001)])
        break

def joinery(p):
    # Retain exactly the rectilinear leaf; constrain trim to the panel itself.
    _,a,b,z,c,e,h=p
    across=c-a>=e-b
    w,d=(c-a,e-b) if across else (e-b,c-a)
    if w<.45 or h<1.6:
        return
    for side in (-1,1):
        at((a+c)/2,(b+e)/2,0,(0 if across else pi/2)+(pi if side<0 else 0))
        y=-d/2-.003
        for sign in (-1,1):
            box(dark,sign*(w*.5-.029),y,(z+h)/2,.027,.009,h-z-.024,.002)
        box(dark,0,y,h-.024,w-.033,.009,.023,.002)
        for j in range(5):
            box(wood,w*(.5*side)-side*(.071+.015*j),y,(z+h)/2,.009,.011,h-z-.104,.002)
        x=side*(w*.5-.15)
        lines(gold,[[(x,y,1.033),(x,y-.05,1.033),(x-.117*side,y-.05,1.033)]],.011)
        box(dark,x,y-.007,1.011,.036,.009,.19,.004)
    at()


def table_crystal():
    # Optical thickness comes from the two walls of the turned cup or carafe.
    # A transparent shadow path avoids opaque shadows on the stone table.
    ma=mat('Cristal fumé',(.753,.846,.763),.052)
    n,link=ma.node_tree.nodes,ma.node_tree.links.new
    bs=n.get('Principled BSDF')
    bs.inputs['Transmission Weight'].default_value=1
    bs.inputs['IOR'].default_value=1.5
    blend=n.new('ShaderNodeMixShader')
    link(n.new('ShaderNodeLightPath').outputs['Is Shadow Ray'],blend.inputs[0])
    link(bs.outputs[0],blend.inputs[1])
    link(n.new('ShaderNodeBsdfTransparent').outputs[0],blend.inputs[2])
    link(blend.outputs[0],n.get('Material Output').inputs[0])
    return ma

def tablescape(w,d,crystal,paint):
    if w<1.46 or d<.749:
        return
    # Leave the two opposite place settings clear. The central strip is
    # just over 140 mm wide on the 750 mm dining table.
    cx=w*.18
    lathe(crystal,-cx,0,[(.754,0),(.754,.048),(.761,.055),(.787,.056),
                        (.899,.051),(.941,.032),(.967,.025),(.99,.026),
                        (.999,.03),(1.003,.029),(1.003,.026),(.989,.023),
                        (.966,.022),(.943,.029),(.9,.048),(.784,.053),(.766,.05),(.766,0)],64)
    lathe(gold,-cx,0,[(.966,.0256),(.976,.0258)],64)
    lathe(wood,-cx,0,[(.99,.021),(1.006,.023),(1.009,.029),(1.028,.028),(1.03,0)])
    lathe(paint,cx,0,[(.754,0),(.754,.032),(.764,.036),(.77,.048),
                     (.785,.062),(.792,.068),(.795,.068),(.795,.065),(.777,.048),(.769,0)])
    lathe(gold,cx,0,[(.793,.0682),(.795,.0681),(.796,.064)])
    peel=mat('Mandarine',(.846,.196,.012),.317,noise=108,bump=.00024,contrast=.227)
    for k in range(4):
        dx=.031*cos(k*2*pi/3) if k<3 else 0
        dy=.031*sin(k*2*pi/3) if k<3 else 0
        z=.797 if k<3 else .835
        lathe(peel,cx+dx,dy,[(z-.022*cos(pi*i/24),.025*sin(pi*i/24)) for i in range(25)],36)
        lathe(leaf,cx+dx,dy,[(z+.021,.004),(z+.026,.001)],16)

def fluted_wall(width):
    # Reversible panelling in front of one continuous solid face. A shallow
    # ribbed profile keeps the passage and the skirting free.
    wall=mat('Noyer cannelé',(.183,.091,.045) if opts['wood']=='walnut' else (.299,.119,.047),
             .409,noise=6,bump=.00039,contrast=.544,anis=(19,1,.55))
    bottom=.155
    top=H-.072
    box(dark,0,-.004,(bottom+top)/2,width,.008,top-bottom,.003)
    ribs=round(width/.041)
    step=width/ribs
    for i in range(ribs):
        u=(i+.5)*step-width*.5
        box(wall,u,-.015,(bottom+top)*.5,step-.0028,.02,top-bottom-.014,.0086)
    for edge in (-1,1):
        u=edge*(width*.5-.006)
        box(gold,u,-.021,(bottom+top)*.5,.008,.013,top-bottom,.002)
    box(gold,0,-.021,bottom,width,.012,.007,.002)
    light('Boiserie','AREA',(0,-.137,top-.097),7.6 if night else 4.12,width*.935,
          (1,.769,.489),(0,.175,-1),.072)


def meal_lights(w):
    if H<2.38:
        return
    z=min(2.059,H-.39)
    patina=mat('Bronze satiné',(.114,.064,.039),.239,.79,noise=23,bump=.000142)
    opal=mat('Verre sablé',(.832,.693,.504),.352,noise=12,bump=.000075,contrast=.287,emit=1.53 if night else .698)
    opal.node_tree.nodes.get('Principled BSDF').inputs['Coat Weight'].default_value=.29
    box(patina,0,0,H-.075,w*.61,.107,.041,.013)
    # Suspensions with turned shades, a spun lip and an opal diffuser.
    for j in (-1,1):
        cx=j*w*.312
        h=z-j*.052
        q=min(.211,w*.132)
        lines(patina,[[(cx,0,H-.073),(cx,0,h+.164)]],.0042)
        lathe(gold,cx,0,[(h+.143,.027),(h+.156,.028),(h+.163,.013),(h+.181,.008)])
        lathe(amber,cx,0,[(h+.164,.02),(h+.225,.016),(h+.233,.007)])
        profile=[(h+.151-.13*k/40,q*(.103+.896*(k/40)**1.92)) for k in range(41)]
        for t in (.128,.16,.418,.46):
            radius=q*(.103+.896*t**1.92)
            level=h+.151-.13*t
            lathe(gold,cx,0,[(level-.002,radius+.002),(level+.001,radius+.0015)],48)
        lathe(patina,cx,0,profile,64)
        lathe(gold,cx,0,[(h+.019,q*.99),(h+.023,q*1.005),(h+.026,q*.99)],64)
        lathe(opal,cx,0,[(h-.053+.079*(k/40)**2,q*.97*k/40) for k in range(41)],64)
        light('Îlot de lumière','AREA',(cx,0,h-.069),7.4 if night else 5.61,q,(1,.674,.401))

def dining_art(room,top):
    # Find a continuous vertical support beyond the short end of the table.
    # No rearrangement, no decor placed over a window, door or room opening.
    _,a,b,c,e=top
    l,f,r,t=room['bounds']
    across=c-a>e-b
    x,y=(a+c)*.5,(b+e)*.5
    scale=min(1.,(H-.24)/2.34)
    if scale<.89:
        return
    mid=y if across else x
    for gap,wall,yaw in sorted([(a-l,l,pi/2),(r-c,r,-pi/2)] if across else [(b-f,f,pi),(t-e,t,0)]):
        if not (.73<gap<2.41):
            continue
        def support(seg,extent=.92):
            k,x1,y1,z,x2,y2,top=seg
            if k not in ('wall','partition') or z>.19 or top<2.42:
                return False
            edge,lo,hi=(x2 if yaw>0 else x1,y1,y2) if across else (y2 if yaw==pi else y1,x1,x2)
            return abs(edge-wall)<.002 and lo<mid-extent and hi>mid+extent
        if not any(support(s) for s in S['parts']):
            continue
        # Widen the panel only on a wall with a clear 2.40 m support.
        panel=any(support(s,1.20) for s in S['parts'])
        if panel:
            at(wall if across else mid,mid if across else wall,-.067,yaw)
            fluted_wall(2.333)
        at(wall if across else mid,mid if across else wall,-.067,yaw)
        if panel:
            # Advance the existing picture by the thickness of the panelling.
            dx,dy,_=frame @ Vector((0,-.021,0))
            at(dx,dy,-.067,yaw)
        box(wood,0,-.027,1.475,1.589,.046,1.246,.006)
        box(dark,0,-.051,1.475,1.554,.003,1.211)
        canvas=mat('Lin écru',(.597,.494,.366),.829,noise=134,bump=.00087)
        earth=mat('Terre de Marrakech',(.325,.064,.035),.785,noise=7,bump=.0025)
        coal=mat('Noir de vigne',(.032,.023,.02),.76,noise=7,bump=.002)
        ocre=mat('Ocre de vallée',(.513,.28,.085),.743,noise=8,bump=.0016)
        jade=mat('Ombre de cyprès',(.072,.095,.063),.72,noise=4,bump=.001)
        box(canvas,0,-.053,1.475,1.526,.018,1.184,.0025)
        # A low-relief landscape in three hand-cut ochre layers.
        relief(ocre,[(.323+.156*cos(2*pi*j/72),1.799+.156*sin(2*pi*j/72)) for j in range(72)],-.066,.004,.001)
        for j,(pigment,lo,hi,elev) in enumerate([(earth,-.665,.665,1.467),(jade,-.665,.665,1.352),(coal,-.665,.665,1.169)]):
            path=[(lo,.983),(hi,.983)]
            for k in range(120,-1,-1):
                u=k/120
                val=elev+.109*sin(5.34*u+j*1.53)+.061*sin(7.21*u+1.57*j)+.018*sin(19*u+.84*j)
                path.append((lo+(hi-lo)*u,max(1.002,val)))
            relief(pigment,path,-.068-.004*j,.004,.001)
        for j in range(4):
            center=-.353
            radius=.18-j*.016
            top=1.644
            path=[(center-radius,-.081,1.263)]
            path.extend((center+radius*cos(pi*k/60),-.081,top+radius*sin(pi*k/60)) for k in range(60,-1,-1))
            path.append((center+radius,-.081,1.263))
            lines(gold if j==0 else canvas,[path],.0046)
        # Set the picture lighting in the ceiling, clear of the projected
        # pendants. The wall is lit without a bar crossing either shade.
        at(wall if across else mid,mid if across else wall,0,yaw)
        lathe(dark,0,-.585,[(H-.069,.029),(H-.068,.052),(H-.042,.052),(H-.002,.047)])
        lathe(alabaster,0,-.585,[(H-.069,0),(H-.069,.029)])
        beam=light('Tableau','SPOT',(0,-.585,H-.081),8.04 if night else 6.43,.061,
                   (1,.83,.641),(0,.585,1.56-H))
        beam.data.spot_size=1.42
        beam.data.spot_blend=.917
        olive_at_wall(room)
        at()
        break


def skirting(room):
    # A setback stone skirting follows only the faces of solid sections.
    # Restrict the projection to the given room and break at every door.
    x,y,u,v=room['bounds']
    for kind,a,b,h,c,d,t in S['parts']:
        if kind not in ('wall','partition') or h>.003 or t<.1: continue
        if d-b>c-a:
            low,high=max(b,y),min(d,v)
            if high-low<=.05:continue
            if abs(x-c)<.001: at(x,(low+high)*.5,0,pi/2)
            elif abs(u-a)<.001: at(u,(low+high)*.5,0,-pi/2)
            else:continue
        else:
            low,high=max(a,x),min(c,u)
            if high-low<=.05:continue
            if abs(y-d)<.001: at((low+high)*.5,y,0,pi)
            elif abs(v-b)<.001: at((low+high)*.5,v)
            else:continue
        box(stone,0,-.006,.044,high-low-.003,.012,.072,.002)
        box(dark,0,-.004,.083,high-low-.003,.008,.006,.001)
    at()


def dining(items,room):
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
    meal_lights(w)
    skirting(room)
    at(x,y,0,yaw)
    l,f,r,t=room['bounds']
    rw,rd=w+1.062,2.38
    mx,my=(rw/2,rd/2) if not yaw else (rd/2,rw/2)
    if l+mx+.02<x<r-mx-.02 and f+my+.02<y<t-my-.02 and not any(
        k=='door' and x-mx-.14<c and x+mx+.14>a and y-my-.14<e and y+my+.14>b
        for k,a,b,_,c,e,_ in S['parts']):
        fitting(fabric.rug,rw,rd,x,y,yaw)

    # Twin turned walnut pedestals, inset brass shoes and a honed stone top.
    walnut=mat('Noyer fumé',(.113,.049,.024) if opts['wood']=='walnut' else (.248,.093,.037),
               .379,noise=5.1,bump=.000319,contrast=.552,anis=(12,13,.644))
    linen=fabric.seat_linen()
    cord=mat('Passepoil de siège',(.243,.144,.082),.789,noise=43,bump=.0004)
    paint=mat('Signature de Safi',(.03,.081,.072),.167,noise=73,bump=.00008)
    plate=mat('Grès émaillé',(.662,.586,.444),.239,noise=65,bump=.00014,contrast=.176)
    crystal=table_crystal()

    for sign in (-1,1):
        cx=sign*w*.258
        lathe(gold,cx,0,[(.008,.141),(.026,.141),(.029,.133)])
        lathe(walnut,cx,0,[(.024,.138),(.038,.148),(.065,.147),(.32,.107),
                          (.49,.098),(.64,.121),(.686,.154),(.692,.151)])
        flutes=[]
        for i in range(39):
            phi=2*pi*i/39
            flutes.append([(cx+r*cos(phi),r*sin(phi),h) for h,r in
                ((.065,.147),(.32,.107),(.49,.098),(.64,.121),(.686,.154))])
        lines(walnut,flutes,.0047)
    box(gold,0,0,.712,w-.069,d-.069,.005,.002)
    box(walnut,0,0,.699,w-.126,d-.126,.034,.012)
    box(stone,0,0,.733,w,d,.042,.016)
    # Preserve the fabric and botanical variations in the rest of the room.
    state=rng.getstate()
    tablescape(w,d,crystal,paint)
    vase(0,0,.754,.723)
    plants(0,0,.919,.268,23)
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
            lathe(plate,u,v,[(.754,0),(.754,.076),(.76,.094),(.771,.132),
                              (.774,.132),(.774,.123),(.762,.085),(.762,0)])
            lathe(gold,u,v,[(.774,.13),(.7744,.128)])
            lathe(paint,u,v,[(.774,.126),(.775,.123),(.774,.121)])
            # Slightly different folds and orientation for each place.
            angle=.116*sin(3*u+side)
            for obj in fabric.napkin(u,v,angle,2*u-side*.417):
                # These local transforms do not need a full scene update.
                obj.matrix_world=frame @ Matrix.Translation(obj.location) @ obj.rotation_euler.to_matrix().to_4x4()
            lines(gold,[[(u+.027*cos(j*pi/18)*cos(angle),v+.027*cos(j*pi/18)*sin(angle),
                          .781+.014*sin(j*pi/18)) for j in range(36)]],.003,True)
            for sign in (-1,1):
                xx=u+sign*side*.155
                box(gold,xx,v+side*.032,.757,.016,.121,.005,.002)
                if sign==1:
                    box(gold,xx,v-side*.039,.758,.021,.024,.004,.002)
                    for n in range(4):
                        box(gold,xx+n*.006-.009,v-side*.071,.758,.003,.049,.003,.001)
                else:
                    box(gold,xx,v-side*.053,.759,.019,.088,.004,.002)
            gx,gy=u+side*.20,v-side*.099
            lathe(crystal,gx,gy,[(.754,0),(.754,.029),(.759,.032),(.774,.0335),
                                 (.849,.037),(.854,.0369),(.854,.0347),(.849,.0347),
                                 (.774,.0313),(.763,.03),(.763,0)],48)
            for hz,rad in ((.773,.0333),(.777,.0337),(.85,.037)):
                lathe(gold,gx,gy,[(hz,rad+.00031),(hz+.0018,rad+.00051)],48)
        # +Y of each seat is its back, pointing away from the table.
        at(sx,sy,0,yaw+(pi if side<0 else 0))
        sw,sd=(t-f,r-l) if yaw else (r-l,t-f)
        box(walnut,0,-.015,.389,sw-.042,sd-.068,.046,.017)
        box(linen,0,-.023,.439,sw-.01,sd-.052,.068,.029)
        c=[]
        for j in range(97):
            phi=2*pi*j/96
            xx,yy=cos(phi),sin(phi)
            c.append(((1 if xx>0 else -1)*abs(xx)**.19*(sw*.5-.005),
                      (1 if yy>0 else -1)*abs(yy)**.19*(sd*.5-.026)-.023,.439))
        lines(cord,[c],.0021,True)
        for end in (-1,1):
            for sign in (-1,1):
                px,py=sign*(sw/2-.038),end*(sd/2-.046)
                lathe(gold,px,py,[(.008,.016),(.042,.017)],16)
                lines(walnut,[[(px,py,.042),(px*.855,py*.86,.395)]],.018)
            lines(walnut,[[(end*sw*.36,sd*.335,.39),(end*sw*.37,sd*.388,.735)]],.017)
        # A bowed backrest with a timber edge and a linen inner face.
        for ma,offset,thick,low,high in ((walnut,0,.032,.60,.81),(linen,-.028,.029,.617,.794)):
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
        for zz in (.632,.779):
            lines(cord,[[(q*(sw/2-.012),sd/2-.066-.079*q*q,zz-.034*q*q)
                         for q in (i/20-1 for i in range(41))]],.0019)
    at()
    dining_art(room,top)

def furnish():
    for room in S['rooms']:
        walls=room['bounds']
        dining(room['items'],room)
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

# P59. Mineral veins use metres in object space. Two strata with different
# directions break up the contours of the vein without rescaling each slab.
def mineral(green):
    m=mat('Brèche verte' if green else 'Calacatta',(.5,.4,.32),.198,noise=32,bump=.000145)
    n,link=m.node_tree.nodes,m.node_tree.links.new
    bs=n.get('Principled BSDF')
    bs.inputs['Coat Weight'].default_value=.21
    bs.inputs['Coat Roughness'].default_value=.155
    coords=n.new('ShaderNodeTexCoord').outputs['Object']
    def fold(tilt,stretch,scale,distort):
        axes=n.new('ShaderNodeVectorRotate')
        axes.inputs['Axis'].default_value=(.24,1,.35) if green else (1,.236,.192)
        axes.inputs['Angle'].default_value=tilt
        link(coords,axes.inputs['Vector'])
        elongate=n.new('ShaderNodeVectorMath')
        elongate.operation='MULTIPLY'
        elongate.inputs[1].default_value=stretch
        link(axes.outputs[0],elongate.inputs[0])
        tex=n.new('ShaderNodeTexNoise')
        tex.inputs['Scale'].default_value=scale
        tex.inputs['Detail'].default_value=8.
        tex.inputs['Roughness'].default_value=.57
        tex.inputs['Distortion'].default_value=distort
        link(elongate.outputs[0],tex.inputs[0])
        return tex.outputs[0]
    def dye(t,pal):
        ramp=n.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements.remove(ramp.color_ramp.elements[1])
        for i,(p,c) in enumerate(pal):
            e=ramp.color_ramp.elements.new(p) if i else ramp.color_ramp.elements[0]
            e.position=p
            e.color=(*c,1)
        link(t,ramp.inputs[0])
        return ramp.outputs[0]
    pal=[(.26,(.009,.022,.015)),(.398,(.065,.105,.069)),(.446,(.022,.038,.023)),
         (.471,(.46,.43,.305)),(.506,(.79,.766,.63)),(.53,(.23,.27,.15)),
         (.538,(.043,.08,.063)),(.58,(.012,.025,.02)),(.66,(.174,.21,.107)),(.75,(.56,.54,.42))] if green else [
         (.25,(.78,.76,.699)),(.39,(.686,.622,.589)),(.412,(.291,.264,.216)),
         (.426,(.493,.481,.467)),(.43,(.198,.161,.132)),(.434,(.56,.526,.49)),
         (.461,(.791,.749,.686)),(.535,(.821,.788,.728)),(.586,(.694,.683,.655)),
         (.606,(.533,.514,.49)),(.623,(.253,.212,.176)),(.628,(.612,.572,.536)),
         (.636,(.354,.268,.181)),(.646,(.75,.703,.653))]
    broad=dye(fold(-.64,(.58,1.09,2.24) if green else (.56,.884,3.8),
                   3.12 if green else 1.17,1.02 if green else .65),pal)
    narrow=dye(fold(.97,(.81,2.4,1.87),3.7,.74),[
        (.255,(.74,.63,.54)),(.392,(.72,.64,.53)),(.44,(.18,.104,.05)),
        (.46,(.82,.81,.76)),(.52,(.94,.85,.67)),(.6,(.09,.06,.02)),(.61,(.78,.7,.62))])
    mix=n.new('ShaderNodeMixRGB')
    mix.blend_type='MULTIPLY'
    mix.inputs[0].default_value=.48 if green else .27
    link(broad,mix.inputs[1]); link(narrow,mix.inputs[2])
    # Calcite threads split the major strata. The narrow transition either
    # side of the centre produces a luminous seam with an ochre shoulder.
    trace=dye(fold(.71,(.45,3.8,1.39),4.45,1.16),[
        (.395,(0,0,0)),(.489,(.01,.01,.01)),(.496,(1,1,1)),
        (.503,(.27,.27,.27)),(.508,(.02,.02,.02)),(.625,(0,0,0))])
    seam=n.new('ShaderNodeMixRGB')
    link(trace,seam.inputs[0])
    link(mix.outputs[0],seam.inputs[1])
    seam.inputs[2].default_value=(.82,.75,.53,1) if green else (.492,.299,.095,1)
    link(seam.outputs[0],bs.inputs['Base Color'])
    return m

def gilded_sconce(xx,metal):
    # A hand-shaped brass reflector, clear of the service wall and the mirror.
    z=1.625
    sign=1 if xx>0 else -1
    # A shallow hammered shell and independently shaded rim and socket.
    metal=mat('Laiton repoussé' if opts.get("bath","jade")!="wine" else 'Bronze moulé',
              (.648,.369,.115) if opts.get("bath","jade")!="wine" else (.127,.069,.026),.319,.83,
              noise=59,bump=.00014,contrast=.078)
    brass=metal.node_tree.nodes.get('Principled BSDF')
    brass.inputs['Coat Weight'].default_value=.24
    brass.inputs['Coat Roughness'].default_value=.336
    lines(metal,[[(xx,-.019,z-.119),(xx,-.041,z-.119)]],.0445)

    vertices=[]
    faces=[]
    for j in range(25):
        v=j/24
        half=.015+.091*sin(pi*v)**.59
        for k in range(17):
            u=k/8-1
            vertices.append((xx+u*half+sign*.063*(v-.34)**2,-.038-.044*u*u-.096*(v-.49)**2,z-.195+v*.394+.046*u*v*sign))
            if j and k:
                a=len(vertices)-1
                faces.append((a-18,a-17,a,a-1))
    s=mesh(metal,vertices,faces,smooth=True)
    s.modifiers.new('Feuille','SOLIDIFY').thickness=.0035
    lines(metal,[[vertices[17*j+k] for j in range(25)] for k in (0,16)],.0026)
    lathe(metal,xx,-.149,[(z-.186+.022*sin(i*pi/24),.023*cos(i*pi/24)) for i in range(-12,13)])
    for h in (-.086,-.080,-.073,-.065):
        lathe(metal,xx,-.149,[(z+h-.004,.026),(z+h,.033),(z+h+.003,.028)])

    lines(metal,[[(xx,-.042,z-.109),(xx,-.149,z-.109),(xx,-.149,z-.076)]],.013)
    lathe(metal,xx,-.149,[(z-.187,.004),(z-.162,.016),(z-.14,.008),(z-.124,.027),
        (z-.088,.029),(z-.079,.019),(z-.069,.026),(z-.055,.043)])
    diffuser=mat('Opale satinée',(1,.79,.457),.26,noise=23,bump=.00003,contrast=.083,emit=4.88)
    lathe(diffuser,xx,-.149,[(z+.073*sin(j*pi/48),.064*cos(j*pi/48)) for j in range(-24,25)])
    # Keep the working surface behind the globe lit, even at grazing angles.
    light('Applique','POINT',(xx,-.13,z+.074),2.62 if night else 1.94,.068,(1,.697,.355))
    light('Couronne','POINT',(xx,-.13,z-.061),1.06,.064,(1,.655,.336))

def bejmat(green,i):
    col=(.024,.059,.022) if green else (.063,.0092,.0175)
    m=mat('Bejmat • émail '+str(i),tuple(c*(.69+i*.109) for c in col),.162+i*.006,noise=8.5,bump=.00037,contrast=.36)
    n,link=m.node_tree.nodes,m.node_tree.links.new
    bs=n.get('Principled BSDF')
    bs.inputs['Coat Weight'].default_value=.88
    bs.inputs['Coat Roughness'].default_value=.065+i*.009
    # Second, long ripple for the waviness of hand-glazed earthenware.
    noise=n.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value=25.
    noise.inputs['Detail'].default_value=2.7
    noise.inputs['Roughness'].default_value=.47
    link(n.new('ShaderNodeTexCoord').outputs['Object'],noise.inputs['Vector'])
    normal=n.new('ShaderNodeBump')
    normal.inputs['Strength'].default_value=.74
    normal.inputs['Distance'].default_value=.0054
    link(noise.outputs['Fac'],normal.inputs['Height'])
    fine=n.new('ShaderNodeTexNoise')
    fine.inputs['Scale'].default_value=92.
    fine.inputs['Detail'].default_value=2.3
    link(n.new('ShaderNodeTexCoord').outputs['Object'],fine.inputs['Vector'])
    skin=n.new('ShaderNodeBump')
    skin.inputs['Strength'].default_value=.53
    skin.inputs['Distance'].default_value=.00093
    link(fine.outputs[0],skin.inputs['Height'])
    link(normal.outputs['Normal'],skin.inputs['Normal'])
    link(skin.outputs['Normal'],bs.inputs['Coat Normal'])
    return m

def quarried_bowl(w,d,rough):
    # Jagged exterior and a polished hollow cut from the same stone.
    rim=.921
    weight=min(1.,w/.54,d/.42)
    y=-d*.589
    N=236
    gen=random.Random(652)
    verts=[]; faces=[]
    profile=[(.798,0),(.799,.11),(.807,.14),(.825,.158)]
    profile += [(.835+j*.0024,.158+.012*sin(.51+j*.069)) for j in range(34)]
    profile += [(rim,.155),(rim,.146),(.916,.143),(.90,.136),(.865,.106),(.84,.055),(.838,.014)]
    for j,(z,r) in enumerate(profile):
        for k in range(N):
            v=2*pi*k/N
            jag=.0042*sin(4*v)+.0023*cos(9*v)+.0038*cos(5*v)
            p=(j>2 and j<38)
            # Chiselling follows diagonal seams. Avoid uniformly scattered
            # displacement, which reads as a single coarse render texture.
            facet=.0038*sin(16*v+.148*j)+.0036*cos(24*v-.118*j)
            nick=.0051*max(0,sin(32*v+.219*j))**3
            a=r+(jag+facet-nick+gen.uniform(-.00195,.00195) if p else 0)
            verts.append((weight*1.206*a*cos(v),y+weight*a*sin(v),z+(gen.uniform(-.0014,.0014) if p else 0)))
            if j:
                first=(j-1)*N
                t=first+(k+1)%N
                faces.append((first+k,t,t+N,first+k+N))
    obj=mesh(rough,verts,faces)
    obj.data.materials.append(mat('Calcaire poli',(.767,.716,.602),.34,noise=63,bump=.0002))
    for f in obj.data.polygons:
        if f.index>=38*N:
            f.material_index=1
            f.use_smooth=True
    lathe(gold,0,y,[(.834,0),(.836,.018),(.84,.018),(.841,0)])


def reflected_joinery(item,room):
    # A *physical* display on the solid face above the WC, never an image
    # mapped to a mirror. Keep every piece inside the fixture footprint.
    l,b,r,t=room['bounds']
    x,y,w,d,yaw,_=place(room['bounds'],item)
    a=x-sin(yaw)*d*.5
    q=y+cos(yaw)*d*.5
    along=abs(cos(yaw))>.5
    wall=q if along else a
    center=a if along else q
    radius=min(.312,w*.477)
    zmin=1.181
    zmax=min(H-.3,2.343)
    if radius<.184 or zmax-zmin<.977 or d<.24:return
    # Require uninterrupted physical support. Door and window limits apply
    # even when a wall runs continuously beneath the sill of a window.
    support=False
    for kind,X,Y,Z,U,V,T in S['parts']:
        lo,hi=(X,U) if along else (Y,V)
        near,far=(Y,V) if along else (X,U)
        if max(near-wall,wall-far,0)>.212:continue
        if kind in ('door','window') and lo<center+radius+.032 and hi>center-radius-.032:
            return
        if (kind in ('wall','partition') and Z<=zmin and T>=zmax and
                min(abs(near-wall),abs(far-wall))<.003 and lo<center-radius and hi>center+radius):
            support=True
    if not support:return
    at(a,q,0,yaw)
    recess=mat('Tambour de noyer',(.167,.074,.033),.403,noise=4.5,bump=.00031,
               anis=(19,1,.71),contrast=.475)
    lime=mat('Tadelakt perle',(.653,.558,.408),.43,noise=5,bump=.0014,contrast=.217)
    clay=mat('Grès émaillé olive',(.042,.114,.048),.186,noise=11,bump=.00024)
    crown=zmax-radius
    def profile(k):
        return [(-k,zmin),(k,zmin)]+[(k*cos(j*pi/64),crown+k*sin(j*pi/64)) for j in range(65)]
    relief(recess,profile(radius),-.054,.031,.004)
    relief(lime,profile(radius-.031),-.057,.006,.003)
    lines(gold,[[(xx,-.059,zz) for xx,zz in profile(radius-.019)]],.0037,True)
    base=zmin+.042
    upper=base+.397
    for height in (base,upper):
        box(recess,0,-.106,height,2*radius,.152,.029,.005)
        box(gold,0,-.18,height+.003,2*radius-.012,.009,.006,.002)
    for sign in (-1,1):
        for j in range(4):
            xx=sign*(radius-.005-j*.006)
            lines(recess,[[(xx,-.053,base),(xx,-.053,crown)]],.0032)
    # Concealed under-shelf lighting and a real wall wash. Keep the emitter
    # out of direct reflections while preserving the reflected illuminated scene.
    light('Éclat','AREA',(0,-.134,upper-.028),.59,radius*1.72,(1,.781,.565),(0,.14,-1),.027)
    light('Éclat','AREA',(.031,-.332,zmax+.071),4.06,radius*1.58,(1,.869,.674),(-.052,.45,-1),.108)
    # Olive-green vessels and two rolled hand towels.
    for j,k in enumerate((.87,.55)):
        xx=(j*.49-.44)*radius
        lathe(clay,xx,-.118,[(upper+.014+z*k,r*k) for z,r in
            ((0,0),(.002,.038),(.066,.059),(.101,.054),(.133,.026),(.167,.015),(.171,.019),(.174,.018),(.171,.014),(.14,.014))])
    state=rng.getstate()
    plants(-.44*radius,-.118,upper+.154,.265,12)
    rng.setstate(state)
    for j in (0,1):
        center=(.53-j*1.06)*radius
        for i in range(3):
            hh=base+.041+.052*i
            box(lime,center,-.111,hh,radius*.817,.121,.052,.021)
            box(recess,center-.061,-.171,hh,.003,.003,.032,.001)
    at()


def wet_room():
    l,b,r,t=R['bounds']
    green=opts.get('bath','jade')!='wine'
    accent=mat('Laiton champagne',(.714,.457,.167),.213,.775,noise=15,bump=.000109,contrast=.175,
               anis=(1,1,6)) if green else mat('Graphite satiné',(.127,.105,.093),.206,.769,
                                                 noise=11,bump=.000093,contrast=.139,anis=(1,1,7))
    slab=mineral(green)
    clay=mat('Mortier de pose',(.216,.198,.145) if green else (.389,.274,.197),.82)
    tile=[bejmat(green,i) for i in range(7)]
    mirror=mat('Argenture',(.945,.956,.953),.008,1.)
    basin=mat('Pierre bouchardée',(.716,.664,.549),.74,noise=64,bump=.0042,contrast=.53)
    soap=mat('Verre ambré',(.062,.014,.004) if green else (.035,.008,.002),.135,.24)
    def splash(cx,w):
        # Merge tiles by glaze instead of placing one modifier stack per tile.
        box(clay,cx,-.00683,H*.5,w,.01366,H)
        rows=ceil(H/.199)
        cols=max(1,round(w/.065))
        h=H/rows
        step=w/cols
        buckets=[([],[]) for _ in tile]
        corners=((0,1,2,3),(7,6,5,4),(1,0,4,5),(2,1,5,6),(3,2,6,7),(0,3,7,4))
        for i in range(cols):
            x=cx-w*.5+step*(i+.5)
            for j in range(rows):
                verts,faces=rng.choice(buckets)
                base=len(verts)
                slope=rand(-.026,.026); lean=rand(-.047,.047)
                pos=rand(-.0197,-.0181)
                for side in (-1,1):
                    for xx,zz in ((-1,-1),(1,-1),(1,1),(-1,1)):
                        u=xx*(step*.5-rand(.0011,.00148))
                        z=zz*(h*.5-rand(.00108,.00153))
                        verts.append((x+u,pos+slope*z+lean*u if side<0 else -.006,h*(j+.5)+z))
                faces.extend(tuple(base+k for k in face) for face in corners)
        for ma,(verts,faces) in zip(tile,buckets):
            if verts:
                mesh(ma,verts,faces,.0021)
    def bottle(x,y,z,k):
        lathe(soap,x,y,[(z,0),(z,.032*k),(z+.008*k,.033*k),(z+.104*k,.033*k),(z+.115*k,.016*k),(z+.137*k,.016*k)])
        lathe(dark,x,y,[(z+.131*k,.018*k),(z+.164*k,.018*k),(z+.164*k,0)])
        lathe(ivory,x,y,[(z+.034*k,.0332*k),(z+.081*k,.0332*k)])
        for h in (.036,.04,.074,.08):
            lathe(accent,x,y,[(z+h*k,.0334*k),(z+(h+.002)*k,.0334*k)])
        box(dark,x+.017*k,y,z+.167*k,.05*k,.009*k,.011*k,.003)
        for h in (.151,.154):
            lathe(gold,x,y,[(z+h*k,.0182*k),(z+(h+.0016)*k,.0182*k)])
        for h in (.054,.057,.063):
            lathe(dark,x,y,[(z+h*k,.0334*k),(z+(h+.001)*k,.0334*k)])
    tiled=set()
    for item in R['items']:
        kind=item[0]
        x,y,w,d,yaw,_=place(R['bounds'],item)
        if kind=='toilet':
            at(x,y,0,yaw)
            # Width is across the bowl. Position the cistern against the
            # same short end of the rectangle as on the bathroom sheet.
            porcelain=mat('Porcelaine',(.824,.81,.76),.185)
            tank=min(.162,d*.255)
            box(porcelain,0,(d-tank)/2,.553,w,tank,.566,.033).name='WC • Réservoir'
            box(porcelain,0,(d-tank)/2,.839,w,tank,.027,.012)
            lathe(accent,0,(d-tank)/2,[(.853,0),(.853,.031),(.86,.031),(.86,0)])
            def oval(profile):
                obj=lathe(porcelain,0,0,profile,64)
                for vertex in obj.data.vertices:
                    vertex.co.x*=w*.44
                    vertex.co.y=vertex.co.y*(d-tank)*.492-tank/2
                return obj
            oval([(.01,.0),(.01,.64),(.031,.65),(.133,.65),(.199,.71),
                  (.274,.926),(.311,.98),(.352,1.),(.399,1.),(.408,.98),
                  (.41,.75),(.402,.73),(.32,.68),(.232,.25),(.229,0)]).name='WC • Cuvette'
            oval([(.416,.0),(.416,.89),(.422,.992),(.432,.999),
                  (.449,.993),(.455,.95),(.458,0.)])
            box(porcelain,0,(d-2*tank)/2-.028,.271,w*.64,.112,.23,.041)
            if green:reflected_joinery(item,R)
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
        width=min(hi-lo,3.8)
        if width<w-.01:continue
        at(a,q,0,yaw)
        offset=(min(hi-width/2,max(lo+width/2,u))-u)*(cos(yaw) if along else sin(yaw))
        side_key=(round(a if not along else q,3),along,round(lo,3),round(hi,3))
        if side_key not in tiled:
            splash(offset,width)
            tiled.add(side_key)
        if kind=='shower':
            light('Douche','AREA',(-.195,-.642,min(2.311,H-.182)),6.46 if not green else 2.71,
                  .139,(1,.835,.631),(.133,.65,-1),.64)
            box(slab,0,-d/2,.029,w-.01,d-.009,.044,.004)
            box(dark,0,-.076,.051,w*.57,.04,.004)
            if along and w>=1.79999 and item[1]-l<.001 and r-item[3]<.001:
                # Model two side screens only when both returns exist.
                # Match the 900 mm central opening of the A3 plan.
                pane=(w-.9)/2
                seal=mat('Chant de verre',(.067,.234,.183),.089,.241,veil=.61)
                for side in (-1,1):
                    edge=side*(.45+pane/2)
                    box(glass,edge,-d+.012,1.0565,pane,.01,2.007,.001).name='Douche • Paroi'
                    box(accent,side*(w/2-.013),-d+.012,1.0565,.026,.027,2.007,.002)
                    box(accent,edge,-d+.012,.056,pane,.022,.014,.002)
                    box(seal,side*.453,-d+.012,1.0565,.006,.014,2.007,.001)
                    box(seal,edge,-d+.012,2.06,pane,.012,.005,.001)
                    box(accent,edge,-d+.012,2.069,pane,.018,.012,.002)
                    box(accent,side*.457,-d+.012,1.065,.014,.017,2.016,.002)
                # Recessed wash and vertical highlights on the shower fittings.
                light('Douche','AREA',(0,-.52,H-.105),17.8,w*.64,(1,.929,.813),(0,.44,-1),.072)
                light('Reflet oblique','AREA',(.13,-.824,1.485),
                      4.12,.071,(1,.891,.784),(-.19,1,-.075),1.26)
                light('Éclat','AREA',(-.49,-.692,1.467),
                      5.28,.173,(1,.919,.864),(.38,.71,-.309),.926)
            # Real fittings and reveals at the room scale. Socket and short
            # temperature lever use the same plumbing centre as the plan.
            if not green:
                light('Reflet céramique','AREA',(-min(width*.39,.923),-.716,1.626),
                    2.31,.064,(1,.925,.821),(.52,1,-.02),1.153)
                light('Reflet oblique','AREA',(.17,-.718,1.579),
                    .84,.082,(.874,.928,1),(-.19,1,-.075),.756)
                light('Éclat','AREA',(.031,-1.034,1.692),
                    8.76,.538,(.861,.922,1),(-.36,.71,-.309),.922)
                # Narrow grazing source picks out the brushed edges of the arm,
                # hand shower, joints and the knurling of both controls.
                strip=light('Bronze','AREA',(-.628,-.741,1.411),.86,.064,(1,.902,.778),(.52,1,-.28),1.31)
                strip.data.spread=1.48
                light('Éclat','AREA',(.285,-.39,1.71),3.06,.144,(.831,.919,1),(-.49,.46,-.59),.542)
            satin=mat('Bronze rainuré',(.257,.151,.078),.227,.861,noise=17,bump=.000119,
                      contrast=.27,anis=(.8,1,7))
            box(satin,-w*.22,-.042,1.04,.12,.043,.218,.019)
            box(accent,-w*.22,-.061,1.04,.114,.017,.212,.016)
            for cz in (.994,1.104):
                lines(satin,[[(-w*.22,-.068,cz),(-w*.22,-.074,cz)]],.039)
                lines(accent,[[(-w*.22,-.075,cz),(-w*.22,-.106,cz)]],.032)
                lines(satin,[[(-w*.22,-.106,cz),(-w*.22,-.11,cz)]],.032)
                lines(accent,[[(-w*.22,-.11,cz),(-w*.22,-.118,cz)]],.031)
                grooves=[]
                for k in range(42):
                    dx=.032*cos(k*pi/21)
                    dz=.032*sin(k*pi/21)
                    grooves.append([(-w*.22+dx,-.079,cz+dz),(-w*.22+dx,-.104,cz+dz)])
                lines(satin,grooves,.001)
                lines(gold,[[(-w*.22,-.074,cz),(-w*.22,-.076,cz)]],.033)
                lines(satin,[[(-w*.22,-.119,cz),(-w*.22-.031,-.127,cz-.017)]],.0058)
            lines(satin,[[(0,-.013,2.185),(0,-.044,2.185)]],.036)
            lines(accent,[[(0,-.03,2.185),(0,-.41,2.185),(0,-.41,2.134)]],.013)
            for h in (1.222,1.247,1.275,1.393,1.399):
                yy=-.102-(h-1.251)*.008/.269
                rr=.015 if h<1.251 else .0188
                lathe(satin,-.27,yy,[(h,rr),(h+.003,rr)])
            box(accent,0,-.41,2.122,.278,.25,.026,.008)
            box(satin,0,-.41,2.109,.27,.241,.006,.003)
            box(accent,0,-.41,2.106,.266,.237,.005,.002)
            for ix in range(-4,5):
                for iy in range(-4,5):
                    box(satin,ix*.027,iy*.024-.41,2.102,.006,.006,.006,.0025)
            # Bend the flexible hose continuously. The return is connected
            # to the water outlet, rather than terminating in empty space.
            start=Vector((-.27,-.102,1.209))
            knee=Vector((-.335,-.221,.218))
            knee2=Vector((-.024,-.241,.185))
            end=Vector((-.084,-.127,1.006))
            hose=[]
            for j in range(73):
                p=j/72
                hose.append((1-p)**3*start+3*(1-p)**2*p*knee+
                            3*(1-p)*p*p*knee2+p**3*end)
            lines(accent,[hose],.008)
            lines(satin,[[(-.084,-.025,1.006),(-.084,-.127,1.006)]],.015)
            lines(accent,[[(-.084,-.041,1.006),(-.084,-.082,1.006)]],.022)
            lines(satin,[[(-.27,-.103,1.213),(-.27,-.103,1.267)]],.014)
            lines(accent,[[(-.27,-.11,1.52),(-.27,-.102,1.251)]],.018)
            box(accent,-.27,-.062,1.313,.055,.086,.041,.01)
            box(satin,-.27,-.128,1.476,.023,.004,.094,.001)
            for h in range(10):
                for i in (-1,0,1):
                    box(dark,-.27+i*.006,-.131,1.438+h*.008,.003,.003,.003,.001)
            # Shallow, demountable shelf with a bronze recess. No structural cuts.
            sx=w*.194
            sw=min(.485,w*.528)
            # Folded bronze sides carry a stone sill and a deeply set back.
            # The lip of the lintel conceals the LED from the normal eye level.
            backing=mat('Laque aubergine',(.066,.017,.024),.239,.149,noise=17,bump=.00031)
            box(satin,sx,-.029,1.296,sw,.015,.352,.002)
            for k in range(7):
                box(backing,sx+sw*(k-3)/7,-.039,1.296,sw/7-.0019,.011,.32,.0017)
            box(slab,sx,-.099,1.131,sw,.15,.026,.003)
            box(satin,sx,-.098,1.462,sw,.148,.026,.003)
            box(accent,sx,-.167,1.452,sw,.014,.021,.002)
            box(satin,sx,-.173,1.133,sw,.004,.004,.001)
            for sign in (-1,1):
                face=sx+sign*(sw*.5-.006)
                box(accent,face,-.098,1.296,.012,.148,.305,.002)
                box(satin,face,-.171,1.296,.012,.004,.307,.0015)
            box(led,sx,-.125,1.447,sw-.046,.013,.004)
            light('Tablette','AREA',(sx,-.125,1.44),2.91,sw-.068,(1,.677,.413),(0,.48,-1),.031)
            for j in (-1,0,1):
                bottle(sx+sw*(.217*j-.031),-.099,1.144,1.14+j*.153)
            # Finish only the existing return with stone. Trim at any opening.
            for side in (1,-1):
                X,Y,_=frame @ Vector((side*w/2,-d/2,0))
                if min(abs(l-X),abs(r-X),abs(t-Y),abs(b-Y))>=.031:
                    continue
                # The vanity already owns its tiled wall. Do not duplicate
                # glazing there when the shower spans the whole rear wall.
                if any(o[0]=='basin' and (min(abs(o[1]-X),abs(o[3]-X)) if along
                          else min(abs(o[2]-Y),abs(o[4]-Y)))<.03 for o in R['items']):
                    continue
                available=t-b if along else r-l
                reach=min(3.8,available) if green else min(max(d,1.35),available)
                for typ,x1,y1,_,x2,y2,_ in S['parts']:
                    if typ not in ('window','door'):
                        continue
                    if abs((x1+x2)*.5-X if along else (y1+y2)*.5-Y)>.22:
                        continue
                    for ex,ey in ((x1,y1),(x2,y2)):
                        dist=-(frame.inverted() @ Vector((ex,ey,0))).y
                        if dist>0:
                            reach=min(reach,dist-.035)
                if reach>.1 and green:
                    # Align the reflected finish with the return as seen in the glass.
                    xx,yy,_=frame @ Vector((side*w/2,-reach/2,0))
                    at(xx,yy,0,yaw-side*pi/2)
                    splash(0,reach)
                    at(a,q,0,yaw)
                elif reach>.1:
                    box(slab,side*(w/2-.012),-reach/2,H/2,.022,reach,H,.003)
                    box(satin,side*(w/2-.026),-.028,H/2,.008,.02,H,.003)
                    box(satin,side*(w/2-.013),-reach+.007,H/2,.028,.013,H,.002)
            continue
        # The vanity footprint and basin are taken from the room model.
        box(wood,0,-d/2,.46,w-.012,d-.018,.45,.011)
        box(slab,0,-d/2,.742,w,d,.112,.006)
        box(slab,0,-.039,.935,w,.045,.30,.004)
        box(accent,0,-.061,1.086,w,.012,.005,.002)
        box(accent,0,-d+.001,.692,w-.008,.005,.008,.0015)
        quarried_bowl(w,d,basin)
        # Recessed edge, two timber doors and brushed pulls on the original footprint.
        for sig in (-1,1):
            box(wood,sig*w*.242,-d+.004,.456,.476*w,.019,.426,.005)
            box(accent,sig*.023,-d-.009,.534,.006,.019,.123,.002)
        box(dark,0,-d*.5,.68,w-.03,d-.028,.018,.002)
        for k in range(1,20):
            dx=w*(k/20-.5)
            if abs(dx)<.045: continue
            box(wood,dx,-d-.008,.456,.013,.012,.417,.004)
        for xx in (0,-.127,.127):
            lines(dark,[[(xx,-.061,1.057),(xx,-.065,1.057)]],.042)
            for yy,rr in ((.065,.041),(.068,.040),(.071,.039),(.074,.037)):
                lines(accent,[[(xx,-yy,1.057),(xx,-yy-.003,1.057)]],rr)
        lines(accent,[[(0,-.039,1.057),(0,-.172,1.057)]+
            [(0,-.172-.035*sin(i*pi/40),1.022+.035*cos(i*pi/40)) for i in range(1,21)]+
            [(0,-.207,1.013)]],.012)
        for xx in (-.127,.127):
            lines(accent,[[(xx,-.05,1.057),(xx,-.105,1.057)]],.023)
            lines(accent,[[(xx,-.104,1.057),(xx,-.104,.982)]],.006)
            lines(accent,[[(xx,-.104,1.057),(xx,-.111,1.057)]],.024)
            for i in range(40):
                zz=1.057+.023*cos(pi*i/20)
                px=xx+.023*sin(pi*i/20)
                lines(accent,[[(px,-.08,zz),(px,-.101,zz)]],.0009)
            lines(dark,[[(xx,-.111,1.057),(xx,-.1117,1.057)]],.017)
            lines(accent,[[(xx,-.1117,1.057),(xx,-.113,1.057)]],.015)
        lathe(accent,0,-.207,[(1.008,.011),(1.009,.013),(1.022,.013),(1.024,.011)])
        lathe(dark,0,-.207,[(1.007,0),(1.007,.010)])
        free=width/2-abs(offset)
        radius=min(.327,free*.565)
        if radius>.13:
            oval=[(radius*cos(j*pi/64)*(1-.097*sin(3*j*pi/64))+.047*sin(j*pi/64),
                   1.613+.463*sin(j*pi/64)+.017*cos(j*pi/32)+.065*cos(j*pi/64)) for j in range(128)]
            relief(dark,[(x*1.028,1.613+(z-1.613)*1.02) for x,z in oval],-.047,.018,.006)
            relief(mirror,oval,-.056,.022,.005)
            lines(accent,[[(xx,-.059,zz) for xx,zz in oval]],.0077,True)
            lines(gold,[[(xx*1.02,-.054,1.613+(zz-1.613)*1.013) for xx,zz in oval]],.0026,True)
            if free>=radius+.361:
                for sign in (-1,1):
                    gilded_sconce(sign*(radius+.234),accent)
        if free>.83:
            # Compact hand towel, woven edge and narrow hanging loop.
            tx=.627
            lines(accent,[[(tx,-.038,1.238),(tx,-.089,1.238)]],.018)
            lines(accent,[[(tx+.124*cos(j*pi/36),-.089,1.114+.124*sin(j*pi/36)) for j in range(72)]],.006,True)
            cloth=mat('Fouta',(.596,.492,.347),.88,noise=143,bump=.00057)
            for layer in (1,-1):
                verts=[]; faces=[]; edge=[]
                for j in range(31):
                    s=j/30
                    path=[]
                    for k in range(61):
                        u=k/60-.5
                        px=tx+u*(.128+.124*s)
                        py=-.089+layer*(.023+.019*sin(28*u+.5*s)*(.41+.59*s))
                        pz=1.003-s*(.338+.044*layer)-.034*sin(pi*s)+.018*cos(6.28*u)
                        verts.append((px,py,pz))
                        if j and k:
                            idx=len(verts)-1
                            faces.append((idx-62,idx-61,idx,idx-1))
                        if j in (25,27,28):
                            path.append((px,py+layer*.001,pz))
                    if path:
                        edge.append(path)
                mesh(cloth,verts,faces,smooth=True)
                lines(wood,edge,.0019)
            # Cloth fold wrapping the lower edge of the ring.
            box(cloth,tx,-.089,1.008,.126,.069,.061,.023)
        if w>=.49:
            lathe(amber,-w*.407,-.118,[(.798,0),(.798,.037),(.882,.041),(.906,.023),(.954,.015)])
            plants(-w*.407,-.118,.948,.373,13)
            bottle(w*.397,-.134,.798,.913)
        # Light is bounced towards the diaphanous ceramic glaze, not painted on it.
        light('Éclat','AREA',(-.67,-min(1.21,d*2.7),1.435),7.3,.139,(1,.901,.784),(.2,1,-.28),1.25)
        # Tight, grazing vertical reflections, kept outside the mirror by the
        # physical sight lines. Narrow strips help reveal glaze undulations.
        if green:
            light('Reflet latéral','AREA',(-min(width*.43,.844),-.409,1.434),1.35,
                  .053,(1,.951,.879),(.021,1,-.02),1.014)
            light('Reflet ambré','AREA',(min(width*.43,.917),-.501,1.428),.68,
                  .035,(1,.79,.51),(-.045,1,-.21),.776)
            light('Éclat','AREA',(.48,-.693,1.317),1.92,.181,(1,.857,.708),(-.29,.21,-.415),.312)
            # A strip across the faucet catches its curved shoulder.
            edge=light('Laiton','AREA',(-.24,-.574,1.103),.54,.053,(1,.92,.79),(.34,1,-.001),.19)
            edge.data.spread=1.26
            light('Éclat','AREA',(.209,-.474,1.052),.61,.12,(1,.901,.744),(-.217,.4,-.01),.05)

    at()
    light('Liseré','AREA',((l+r)*.5,b+.27,H-.345),14,.33,(1,.82,.59),(0,.7,-.5),1.9)
    light('Plafond diffus','AREA',((l+r)*.5,(b+t)*.5,H-.098),17 if night else 28,1.1,(1,.914,.834))

shell()
ceiling(*R['bounds'])
if opts['furnished']:
    if any(it[0]=='basin' for it in R['items']):
        wet_room()
        scene.view_settings.exposure -= .83
    else:
        scene.view_settings.exposure -= .34 if not night else .02
        if not night and any(it[0]=='dining_table' for it in R['items']):
            scene.view_settings.exposure -= .153
        furnish()
at()
# Small soft bounce from behind the eye, particularly in rooms without exterior light.
light('Réflecteur','AREA',S['eye'],(3 if night else 4) if any(o[0]=='basin' for o in R['items']) else 23 if night else 6.75,1.85,(1,.888,.76),S['ray'])
scene.render.image_settings.file_format='PNG'
scene.render.filepath=str(ROOT/'SMK.png')
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'SMK.blend'),compress=True)
bpy.ops.render.render(write_still=True)
