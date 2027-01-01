"""SMK P58–P62. Import only the local GLB made by the studio, preserve projection."""
from pathlib import Path
import math
import sys
import json
import bpy
from mathutils import Vector

if not bpy.app.background:
    raise RuntimeError("Utiliser un nouveau processus Blender en arrière-plan")
root = Path(__file__).resolve().parent
s = json.loads((root / "cadrage.json").read_text(encoding="utf-8"))
if s.get("format") != "SMK-EXTERIEUR-55":
    raise ValueError("Format inconnu")
args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
w = max(320, min(4096, int(args[0]))) if args else 1600
samples = max(1, min(512, int(args[1]))) if len(args)>1 else 48
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(root / "SMK.glb"))
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = samples
scene.cycles.max_bounces = 5
scene.cycles.diffuse_bounces = 2
scene.cycles.sample_clamp_indirect = 2.5
scene.cycles.adaptive_threshold = .025
scene.cycles.use_denoising = False
try:
    import _cycles
    scene.cycles.use_denoising = bool(getattr(_cycles,"with_openimagedenoise",False))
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
    denoise.sigma_color=.13
    denoise.sigma_space=1.46 if samples>=24 else 2.45
    denoise.iterations=2
    tree.links.new(guide.outputs[0],denoise.inputs[1])
    tree.links.new(passes.outputs[0],denoise.inputs[0])
    output=tree.nodes.get('Composite')
    output.location=(620,20)
    tree.links.new(denoise.outputs[0],output.inputs[0])
scene.render.resolution_x = w
scene.render.resolution_y = round(w*.625)
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
camera = next(o for o in scene.objects if o.type=="CAMERA")
scene.camera = camera
cam = camera.data
cam.sensor_fit = "HORIZONTAL"
cam.lens = cam.sensor_width / (3.2*math.tan(math.radians(s["fov"])/2))
cam.shift_y = s["shift"]/3.2
camera.location = s["eye"]
camera.rotation_mode = "QUATERNION"
camera.rotation_quaternion = Vector(s["ray"]).to_track_quat("-Z","Y")
night = s["time"] in ("night","dusk")
from random import Random
from math import sin, cos, pi, tau
import numpy as np

# Dimensions in metres. Preserve the shell, lens, light direction and every bay.
# Only presentation finishes and the optional illustrative planting change.
time=s['time']
dusk=time=='dusk'
rng=Random(62058)
U=rng.uniform
def tone(col,f=1):
    return tuple(c*f for c in col)+(1.,)

def solid(name,col,rough=.72,met=0.):
    m=bpy.data.materials.new(name)
    m.diffuse_color=tone(col)
    m.use_nodes=True
    p=m.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value=tone(col)
    p.inputs['Roughness'].default_value=rough
    p.inputs['Metallic'].default_value=met
    return m

def pigment(m,col,scale=2.,var=.15,grain=68.,amp=.002):
    """Triplanar pigment, pores and a rough surface. No texture download."""
    tree=m.node_tree
    add,link=tree.nodes.new,tree.links.new
    bs=tree.nodes.get('Principled BSDF')
    coords=add('ShaderNodeTexCoord')
    coords.location=(-1040,80)
    for k,f in enumerate((scale,grain)):
        tex=add('ShaderNodeTexNoise')
        tex.location=(-810,300-460*k)
        tex.inputs['Scale'].default_value=f
        tex.inputs['Detail'].default_value=5 if not k else 2.2
        tex.inputs['Roughness'].default_value=.75
        link(coords.outputs['Object'],tex.inputs['Vector'])
        if k:
            bump=add('ShaderNodeBump')
            bump.location=(-370,-210)
            bump.inputs['Strength'].default_value=.5
            bump.inputs['Distance'].default_value=amp
            link(tex.outputs['Fac'],bump.inputs['Height'])
            link(bump.outputs[0],bs.inputs['Normal'])
        else:
            ramp=add('ShaderNodeValToRGB')
            ramp.location=(-390,260)
            lo,hi=ramp.color_ramp.elements
            lo.position=.26
            hi.position=.73
            lo.color=tone(col,1-var)
            hi.color=tone(col,1+var)
            link(tex.outputs['Fac'],ramp.inputs[0])
            link(ramp.outputs[0],bs.inputs['Base Color'])
    return m

# Batched editable geometry. Linked plant specimens share mesh data across
# positions, including in the final .blend on a two-core workstation.
class Batch:
    def __init__(self):
        self.v=[]
        self.f=[]
        self.i=[]
    def face(self,m,*verts):
        i=len(self.v)
        self.v.extend(verts)
        self.f.append(tuple(range(i,i+len(verts))))
        self.i.append(m)
    def tube(self,m,p,q,a,b,n=7):
        z=q-p
        if z.length<.00001:return
        x=z.orthogonal().normalized()
        y=z.cross(x).normalized()
        v=x
        for j in range(1,n+1):
            t=tau*j/n
            u=x*cos(t)+y*sin(t)
            self.face(m,p+v*a,p+u*a,q+u*b,q+v*b)
            v=u
    def box(self,m,x,y,z,a,b,c):
        lo=[(x+u*a/2,y+v*b/2,z-c/2) for u,v in ((1,1),(-1,1),(-1,-1),(1,-1))]
        hi=[(l,k,z+c/2) for l,k,_ in lo]
        self.face(m,*hi)
        self.face(m,*lo[::-1])
        for j in range(4):
            self.face(m,lo[j-1],lo[j],hi[j],hi[j-1])
    def mesh(self,name,palette):
        me=bpy.data.meshes.new(name)
        me.from_pydata(self.v,[],self.f)
        for mat in palette:me.materials.append(mat)
        me.polygons.foreach_set('material_index',np.asarray(self.i,dtype=np.int32))
        me.update()
        return me

def plant(mesh,x,y,z,height=1,angle=0):
    ob=bpy.data.objects.new(mesh.name,mesh)
    ob.location=(x,y,z)
    ob.scale=(height,height,height)
    ob.rotation_euler.z=angle
    scene.collection.objects.link(ob)
    return ob

def blade(batch,m,p,u,v,w):
    # A folded, tapered leaflet catches a narrow strip of light along its ridge.
    high=p+u*.44+Vector((0,0,w*.37))
    tip=p+u
    batch.face(m,p,high-v*w,tip,high)
    batch.face(m,p,high,tip,high+v*w)

def palm(profile,near=True):
    # Date palms with long pinnate fronds and leaf scars laid in staggered whorls.
    b=Batch()
    r=Random(123+profile)
    bend=Vector((.21,-.37,.0))*r.uniform(-1,1)
    def core(t):return Vector((0,0,8*t))+bend*(t*t)
    N=64 if near else 26
    for j in range(N):
        t=j/N
        start,end=core(t),core((j+1)/N)
        a=.153+.105*(1-t)**14+.073*t**7
        b.tube(1 if j%3 else 0,start,end,a*1.08,a*.97,11)
        if near:
            for k in range(8):
                alpha=k*pi/4+j*.34
                e=Vector((cos(alpha),sin(alpha),0))
                v=Vector((-sin(alpha),cos(alpha),0))
                c=start+e*a
                b.face(k%2,c-v*.061,c+e*.046+Vector((0,0,.065)),c+v*.061,c+Vector((0,0,-.093)))
    crown=core(1)
    count=35 if near else 24
    for j in range(count):
        q=(j+.45)/count
        alpha=2.39996*j+r.uniform(-.17,.17)
        u=Vector((cos(alpha),sin(alpha),0))
        v=Vector((-sin(alpha),cos(alpha),0))
        up=Vector((0,0,1))
        root=crown-up*(q*.81)
        length=(1.03+2.18*sin(pi*(.01+.9*q)))*r.uniform(.88,1.12)
        lift=2.99-2.95*q
        fall=1.05+q*1.47
        def arc(t):
            return root+u*(length*t)+up*(lift*t-fall*t*t)+v*(.18*t*t)
        p=root
        for j1 in range(1,11):
            a=arc(j1*.1)
            b.tube(2 if q<.85 else 0,p,a,.046-.0042*(j1-1),.046-.0042*j1,4)
            p=a
        leaf_count=36 if near else 19
        mat=2+int(r.random()*4) if q<.88 else 6
        for k in range(leaf_count):
            t=(k+.5)*.8/leaf_count+.19
            size=(.26+.54*sin(t*pi))*r.uniform(.89,1.11)
            for sg in (-1,1):
                a=t+r.uniform(-.008,.008)
                direction=(u*r.uniform(.29,.64)+v*sg*r.uniform(.44,.77)-
                           up*(q*.38+r.uniform(.28,.65)))*size
                blade(b,mat if r.random()<.77 else 3,arc(a),direction,u,.031 if near else .059)
    return b.mesh("Phoenix · palme "+str(profile),leaves)

def shrub(k):
    b=Batch()
    r=Random(k+2917)
    for n in range(420):
        phi=r.uniform(0,tau)
        u=Vector((cos(phi),sin(phi),0))
        v=Vector((-u.y,u.x,0))
        a=r.uniform(.02,1)
        p=Vector((0,0,.22+a*.68))+u*(r.uniform(.38,.60)*(1-a*a)**.5)
        orient=u*r.uniform(.04,.11)+Vector((0,0,r.uniform(-.03,.095)))
        blade(b,2+int(r.random()*4),p,orient,v,r.uniform(.026,.044))
        if n%6==0:
            b.tube(0,Vector((0,0,.09)),p,.011,.003,3)
    return b.mesh("Myrte · "+str(k),leaves)

def grass(k):
    b=Batch()
    r=Random(3145+k)
    for j in range(165):
        phi=r.uniform(0,tau)
        u=Vector((cos(phi),sin(phi),0))
        v=Vector((-u.y,u.x,0))
        t=r.random()
        a=u*(t*.18)
        h=r.uniform(.61,.97)
        d=Vector((0,0,h))
        mid=a+u*(.12*t)+d*.52
        end=a+u*(.38*t)+d*(1.-t*.62)
        wide=v*r.uniform(.009,.021)
        c=r.choice([2,4,4,5,5,6])
        b.face(c,a-wide,mid-wide,mid+wide,a+wide)
        b.face(c,mid-wide,end,mid+wide)
    return b.mesh("Graminées · "+str(k),leaves)

def bsdf(o):
    m=o.active_material
    return m.node_tree.nodes.get('Principled BSDF') if m and m.use_nodes else None

# Original exports can omit the P62 hints. The paved apron is centred at W/2,D/2.
meshes=[o for o in scene.objects if o.type=='MESH']
envelope=[o for o in meshes if o.name.startswith("SMK Envelope")]
site=[o for o in meshes if o.name.startswith("SMK Site")]
apron=next((o for o in site if len(o.data.vertices)==4),None)
W=float(s.get('width',apron.location.x*2 if apron else 0))
D=float(s.get('depth',apron.location.y*2 if apron else 0))
arch=s.get('facade')=='rose' or ('facade' not in s and any(len(o.data.vertices)==432 for o in envelope))
path=next((o for o in site if len(o.data.vertices)==120 and bsdf(o) is None),None)
entry=s.get('entry')
if entry is None and path:
    center=sum((Vector(v) for v in path.bound_box),Vector())/8
    entry={'x':center.x,'sign':-1 if center.y>D*.5 else 1}
entry=entry or {}
garden=s.get('garden','riad' if len(site)>1 else 'none')
dry=garden=='dry'
pool=s.get('pool') is True and D>=7 and garden!='none'
lit=time in ('dawn','honey','dusk')
for o in scene.objects:
    if o.type=="LIGHT" and o.data.type=="SUN":
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = (-Vector(s["sun"])).to_track_quat("-Z","Y")
        o.data.angle=.033 if lit else .025
        o.data.energy=1.1 if dusk else .89 if night else 7.6 if lit else 9.1
        o.data.color=(1,.46,.25) if dusk else (.36,.58,1) if night else (1,.737,.541) if lit else (1,.935,.865)

# Revisiting a saved study never turns its ivory or clay finish into rose.
stucco=pigment(solid("Enduit à la chaux · argile rose",(.57,.216,.159),.85),
                (.51,.168,.135),2.88,.21,94,.0058)
glass=solid("Verre · reflet du jardin",(.067,.098,.119),.035,.49)
glass_bs=glass.node_tree.nodes.get('Principled BSDF')
glass_bs.inputs['Transmission Weight'].default_value=.38
glass_bs.inputs['IOR'].default_value=1.46
for ob in envelope:
    p=bsdf(ob)
    if not p:continue
    rough=p.inputs["Roughness"].default_value
    if .905<rough<.915 and arch and any(n.type=='TEX_IMAGE' for n in ob.active_material.node_tree.nodes):
        ob.active_material=stucco
    elif .09<rough<.12:
        ob.active_material=glass
    elif p.inputs["Metallic"].default_value>.4:
        p.inputs['Roughness'].default_value=.27
    elif rough>.68 and rough<.93:
        tree=ob.active_material.node_tree
        n=tree.nodes.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value=64
        tree.links.new(tree.nodes.new('ShaderNodeTexCoord').outputs['Object'],n.inputs[0])
        bump=tree.nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value=.38
        bump.inputs['Distance'].default_value=.002
        tree.links.new(n.outputs['Fac'],bump.inputs['Height'])
        tree.links.new(bump.outputs[0],p.inputs['Normal'])

# Procedural planting stays off the architecture and clear of the entrance.
def landscape():
    tx=entry['x']
    sign=-entry['sign']
    def front(d):return (D if sign==1 else 0)+sign*d
    for ob in meshes:
        if ob.name.startswith("SMK Plants"):
            ob.hide_render=True
            ob.hide_set(True)
    for ob in site:
        if ob==apron:
            lawn=(.34,.235,.137) if dry else (.035,.058,.019)
            ob.active_material=pigment(solid("Sol du jardin",lawn,.95),lawn,3,.43,113,.0078)
        elif ob.dimensions.z>1.8 and len(ob.data.vertices)>15000:
            # Browser vegetation is replaced locally by Cycles planting.
            ob.hide_render=True
            ob.hide_set(True)
        elif ob.dimensions.z>12 and max(ob.dimensions.xy)>145:
            # Keep the abstract skyline for users who wish to restore it.
            ob.hide_render=True
            ob.hide_set(True)
        elif bsdf(ob) is None and ob!=path:
            ob.hide_render=True
            ob.hide_set(True)
    palms=[palm(1),palm(2),palm(3,False)]
    myrtles=[shrub(i) for i in range(3)]
    herbs=[grass(i) for i in range(2)]
    def phoenix(k,x,y,h):
        plant(palms[k],x,y,-.169,h/8,U(0,tau))
    h=min(10,max(6.7,max(ob.dimensions.z for ob in envelope)*.89))
    phoenix(0,-3.86,front(-.72),h*.91)
    phoenix(1,W+(7.59 if pool else 3.9),front(-D-3.1 if pool else -1.5),h*1.1)
    if not dry:phoenix(0,W+(9.91 if pool else 4.92),front(-D-6.1 if pool else -3.79),h*.69)
    for k in range(40 if not dry else 22):
        a=k*tau/(40 if not dry else 22)
        d=U(2.56,3.6)*max(11,W,D)
        x=W*.5+d*cos(a)
        y=D*.5+d*sin(a)
        if 10.1<sign*(y-front(0))<18.6:continue
        phoenix(2,x,y,U(4.5,12))
    def hedge(x,y,sx,sy,width,alt):
        n=max(1,int(width/.36))
        for j in range(n):
            t=(j+.5)*width/n
            plant(rng.choice(myrtles),x+t*sx+U(-.08,.08),y+t*sy+U(-.08,.08),
                  -.157,alt*U(.89,1.08),U(0,tau))
    # A distant green belt and layered foreground avoid a horizon of proxy blocks.
    if not dry:
        rr=Random(620)
        for j in range(175):
            a=tau*j/175
            d=rr.uniform(2.91,3.26)*max(W,D,10)
            x=W*.5+d*cos(a)
            y=D*.5+d*sin(a)
            if 8<sign*(y-front(0))<20.8:continue
            top=rr.uniform(2.8,5.9)
            plant(rr.choice(myrtles),x,y,-.55,top,rr.uniform(0,tau))
        for k in (-1,1):
            phoenix(2,W*.5+k*(W*.55+7.86),front(-D-3.1),h*.75)
            phoenix(1,W*.5+k*(W*.55+9.94),front(-D-2.81),h*.9)
            for j in range(22):
                plant(rr.choice(myrtles),W*.5+k*rr.uniform(W*.55+6.24,W*.55+11.7),
                      front(-D-rr.uniform(2.7,7.)), -.49,rr.uniform(2,5.1),rr.uniform(0,tau))
        # Taller crowns cast a late-afternoon shadow across the lime finish.
        # These two palms stand beyond the street, not on the paving.
        phoenix(1,W+22.34,front(19.03),h*.77+11.47)
        phoenix(0,W+17.85,front(18.96),h*.74+10.51)
    for side in (-1,1):
        reach=(tx if side<0 else W-tx)
        start=tx+side*1.58
        hedge(start,front(5.83),side,0,reach+2.7,.83 if dry else 1.07)
        for j in range(round(12*(reach+1.6))):
            plant(rng.choice(herbs),start+side*U(0,reach+2.7),front(U(6.11,6.45)),-.169,U(.17,.48),U(0,tau))
        hedge(-2.87 if side<0 else W+(6.85 if pool else 2.91),front(4.8),0,-sign,D+8,1.43)
        n=max(1,int((reach-.34)*7))
        for j in range(n):
            px=start+side*(j+.5)*(reach-.34)/n
            py=front(U(1.75,3.38))
            if j%4==0 and not dry:plant(rng.choice(myrtles),px,py,.049,U(.43,.88),U(0,tau))
            else:plant(rng.choice(herbs),px,py,.047,U(.33,.86),U(0,tau))
        for j in range(24):
            y=front(U(-D-1,2))
            if pool and side>0 and abs(y-D*.5)<4.03:continue
            plant(rng.choice(herbs),-1.98 if side<0 else W+2.14,y,-.17,U(.37,1.12),U(0,tau))
    hedge(-3.32,front(-D-2.65),1,0,W+6.6,1.47)
    if not dry:
        # Sparse blades on the lawn retain visible detail near the ground.
        b=Batch()
        rr=Random(625)
        for k in range(5400):
            x=rr.random()
            y=rr.random()
            a=rr.uniform(0,tau)
            v=Vector((cos(a),sin(a),0))
            u=Vector((sin(a),-cos(a),0))
            p=Vector((x,y,0.))
            b.face(rr.choice([2,3,3,4,5]),p-.008*u,p+.008*u,
                   p+v*rr.uniform(.005,.046)+Vector((0,0,rr.uniform(.016,.052))))
        turf=b.mesh('Gazon · jardin',leaves)
        for side in (-1,1):
            reach=tx if side<0 else W-tx
            for j in range(int((reach+5.0)/1.4)):
                off=tx+side*(1.15+j*1.4)
                for k in range(3):
                    a=plant(turf,off,front(6.32+1.35*k),-.159)
                    a.scale=(side*1.4,sign*1.35,rr.uniform(.76,1.08))
            if not (side>0 and pool):
                for k in range(20):
                    plant(rr.choice(herbs),(-3.86 if side<0 else W+3.9)+rr.uniform(-.7,.7),
                          front((-.72 if side<0 else -1.5)+rr.uniform(-.75,.71)),
                          -.17,rr.uniform(.43,1.11),rr.uniform(0,tau))
    # P55 omits the grip on the front leaf of the rose option. Match its
    # exterior door centre and fit all added hardware inside that leaf.
    if arch and abs(sign)==1 and "entry" not in s:
        metal=solid("Laiton satiné",(.57,.303,.105),.26,.83)
        seam=solid("Joint du noyer",(.027,.011,.008),.56)
        door=Batch()
        panels=[v.co for ob in envelope if bsdf(ob) and
                abs(bsdf(ob).inputs['Roughness'].default_value-.53)<.005
                for v in ob.data.vertices if -.005<v.co.z<.01 and
                abs(v.co.x-tx)<1 and abs(front(0)-v.co.y)<.22]
        if panels:
            d=max(sign*(v.y-front(0)) for v in panels)
            selected=[v.x for v in panels if abs(sign*(v.y-front(0))-d)<.005]
            lo,hi=min(selected),max(selected)
            if hi-lo>.54 and abs((hi+lo)/2-tx)<.02:
                a=lo+.133
                door.box(0,a,front(d+.103),1.05,.026,.031,1.31)
                for z in (.48,1.62):door.box(0,a,front(d+.053),z,.023,.106,.024)
                for k in range(1,9):door.box(1,lo+(hi-lo)*k/9,front(d+.002),1.04,.004,.004,2.035)
                plant(door.mesh("Menuiserie · entrée",[metal,seam]),0,0,0)
    # A study in a hypothetical garden. It does not enter the IFC or the measurements.
    if night:
        for side in (-1,1):
            lamp=bpy.data.lights.new("Balisage · seuil","POINT")
            lamp.energy=17
            lamp.color=(1,.56,.27)
            lamp.shadow_soft_size=.19
            ob=bpy.data.objects.new(lamp.name,lamp)
            ob.location=(tx+side*.67,front(.65),.23)
            scene.collection.objects.link(ob)
    if pool:
        for obj in meshes:
            if obj.name.startswith(("SMK Basin","SMK Deck")):
                obj.hide_render=True
                obj.hide_set(True)
        coping=pigment(solid("Margelle · pierre",(.59,.48,.36)),(.59,.48,.36),4,.12)
        water=solid("Bassin · reflet",(.012,.148,.154),.14,.19)
        p=water.node_tree.nodes.get('Principled BSDF')
        p.inputs['Coat Weight'].default_value=.82
        p.inputs['Coat Roughness'].default_value=.036
        pigment(water,(.018,.143,.152),1.2,.36,4,.036)
        b=Batch()
        for i in (-1,1):
            for j in range(10):
                b.box(0,W+4.5+i*1.525,D*.5-2.925+j*.65,-.10,.25,.645,.12)
            for j in range(4):
                b.box(0,W+4.5-1.05+j*.70,D*.5+i*3.125,-.10,.695,.25,.12)
        b.box(0,W+2.47,D*.5,-.102,.76,6.5,.116)
        b.box(1,W+4.5,D*.5,-.12,2.8,6,.08)
        plant(b.mesh("Bassin latéral · hypothèse", [coping,water]),0,0,0)

if garden!='none' and 4<W<50 and 4<D<50 and envelope and 'x' in entry:
    leafcolors=[(.114,.064,.033),(.174,.106,.067),(.035,.076,.026),(.018,.04,.012),
                (.073,.104,.032),(.098,.134,.044),(.193,.155,.066)]
    leaves=[solid("Palmeraie · teinte "+str(k),c,.79 if k<2 else .61) for k,c in enumerate(leafcolors)]
    landscape()

world=scene.world=bpy.data.worlds.new("Ciel de présentation")
world.use_nodes=True
nodes,link=world.node_tree.nodes,world.node_tree.links.new
bg=nodes.get("Background")
bg.inputs[1].default_value=.28 if night else .43
direction=nodes.new("ShaderNodeTexCoord")
split=nodes.new("ShaderNodeSeparateXYZ")
link(direction.outputs["Normal"],split.inputs[0])
angle=nodes.new("ShaderNodeMath")
angle.operation="MULTIPLY"
angle.inputs[1].default_value=-1.36
link(split.outputs[2],angle.inputs[0])
sky=nodes.new("ShaderNodeValToRGB")
sky.color_ramp.elements[0].color=(1.48,.63,.36,1) if dusk else (.29,.48,.83,1) if night else (3.6,4.56,5.08,1)
sky.color_ramp.elements[1].color=(.15,.43,1.15,1) if dusk else (.045,.15,.4,1) if night else (.28,.6,1.18,1)
link(angle.outputs[0],sky.inputs[0])
link(sky.outputs[0],bg.inputs[0])
scene.view_settings.view_transform="AgX"
scene.view_settings.look="AgX - Medium High Contrast"
scene.view_settings.exposure=-.04+math.log2(s["exposure"])
scene.render.filepath=str(root/"Facade.png")
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(root/"Facade.blend"),compress=True)
bpy.ops.render.render(write_still=True)
