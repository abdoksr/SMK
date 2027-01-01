"""SMK P79–P80. Import only the local GLB made by the studio, preserve projection."""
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
scene.cycles.max_bounces = 4
scene.cycles.glossy_bounces = 2
scene.cycles.diffuse_bounces = 2
scene.cycles.sample_clamp_indirect = 2.5
scene.cycles.adaptive_threshold = .062
scene.cycles.adaptive_min_samples = 5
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
    denoise.sigma_color=.125
    denoise.sigma_space=1.38 if samples>=24 else 1.94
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
    variation=Random(85+profile)
    bend=Vector((variation.uniform(-.56,.76),variation.uniform(-.65,.78),0.))
    r.random()
    def core(t):return Vector((0,0,8*t))+bend*(t*t)
    N=95 if near else 32
    for j in range(N):
        t=j/N
        start,end=core(t),core((j+1)/N)
        a=.153+.105*(1-t)**14+.073*t**7
        b.tube(1 if variation.random()<.47 else 0,start,end,a*variation.uniform(1.0,1.08),a*.985,14)
        if near:
            for k in range(8):
                alpha=k*pi/4+j*.39+variation.uniform(-.21,.21)
                e=Vector((cos(alpha),sin(alpha),0))
                v=Vector((-sin(alpha),cos(alpha),0))
                c=start+e*a
                span=variation.uniform(.034,.063)
                tip=c+e*variation.uniform(.012,.036)+Vector((0,0,variation.uniform(.03,.094)))
                b.face(variation.randint(0,1),c-v*span,tip,c+v*span,c+Vector((0,0,-.057)))
    crown=core(1)
    count=variation.randint(43,54) if near else 26
    skirt=variation.uniform(.91,1.32)
    for j in range(count):
        q=(j+.45)/count
        alpha=2.39996*j+r.uniform(-.17,.17)
        u=Vector((cos(alpha),sin(alpha),0))
        v=Vector((-sin(alpha),cos(alpha),0))
        up=Vector((0,0,1))
        root=crown-up*(q*.81)
        length=(1.03+2.18*sin(pi*(.01+.9*q)))*r.uniform(.88,1.12)
        lift=2.99-2.95*q
        fall=1.05+q*1.47*skirt
        def arc(t):
            return root+u*(length*t)+up*(lift*t-fall*t*t)+v*(.18*t*t)
        p=root
        for j1 in range(1,11):
            a=arc(j1*.1)
            b.tube(2 if q<.85 else 0,p,a,.046-.0042*(j1-1),.046-.0042*j1,4)
            p=a
        leaf_count=50 if near else 21
        mat=2+int(r.random()*4) if q<.88 else 6
        for k in range(leaf_count):
            t=(k+.5)*.8/leaf_count+.19
            size=(.22+.56*sin(t*pi))*r.uniform(.83,1.15)
            for sg in (-1,1):
                a=t+r.uniform(-.008,.008)
                direction=(u*r.uniform(.29,.64)+v*sg*r.uniform(.44,.77)-
                           up*(q*.38+r.uniform(.28,.65)))*size
                blade(b,mat if r.random()<.77 else 3,arc(a),direction,u,.026 if near else .044)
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

def hedge_module(k):
    # Clipped myrtle is modelled by a leafy skin over the opaque heart.
    # Shared half-metre modules keep the foreground inexpensive in Cycles.
    b=Batch()
    r=Random(8915+k)
    b.box(3,0,0,.43,.455,.46,.74)
    for i in range(665):
        a,bend=r.uniform(-.26,.26),r.uniform(-.26,.26)
        kf=i%5
        if kf==4:
            p=Vector((a,bend,.79+r.uniform(-.015,.034)))
            out=Vector((0,0,1))
        else:
            sign=-1 if kf<2 else 1
            q=sign*r.uniform(.233,.265)
            h=r.uniform(.035,.81)
            p=Vector((q,a,h)) if kf%2 else Vector((a,q,h))
            out=Vector((sign,0,0)) if kf%2 else Vector((0,sign,0))
        v=Vector((r.uniform(-.6,.6),r.uniform(-.6,.6),r.uniform(-.1,.8)))
        u=(out+v).normalized()*r.uniform(.038,.088)
        tangent=u.orthogonal().normalized()
        blade(b,r.choice((2,2,3,4,4,5)),p,u,tangent,r.uniform(.011,.026))
    return b.mesh("Haie taillée "+str(k),hedge_leaves)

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

def succulent(profile):
    # Broad grey-green leaves arranged as rosettes with arched, folded tips.
    b=Batch()
    r=Random(6610+profile)
    for k in range(49):
        q=(k+.5)/49
        phi=k*2.399963+r.uniform(-.12,.12)
        u=Vector((cos(phi),sin(phi),0))
        v=Vector((-u.y,u.x,0))
        z=Vector((0,0,1))
        spread=r.uniform(.87,1.14)*(.048+.58*q)
        lift=r.uniform(.8,1.14)*(.15+.65*(1-q))
        width=r.uniform(.056,.076)*(.7+.4*q)
        m=r.choice([0,1,1,2])
        for j in range(6):
            t=j/5
            w=(1-t**4)*width
            center=z*(lift*t+.154*sin(pi*t)*q)+u*(t**1.32*spread)
            rim=center+z*(.53*w)
            edge=(rim-v*w,center,rim+v*w)
            if j:
                for i in (0,1):
                    if j==5:b.face(m,prev[i],center,prev[i+1])
                    else:b.face(m,prev[i],edge[i],edge[i+1],prev[i+1])
            prev=edge
    return b.mesh("Agave · rosette "+str(profile),sage)

def massif():
    # Occluding bands in the far field suggest the Atlas. Their restrained
    # emissive component acts as aerial perspective, without a fog volume.
    hues=[(.83,.831,.84),(.572,.607,.625),(.402,.494,.5)]
    if night:hues=[(.055,.078,.135),(.031,.054,.084),(.018,.034,.052)]
    rr=Random(75)
    for rank,col in enumerate(hues):
        m=solid("Horizon minéral "+str(rank),tuple(c*.27 for c in col),.96)
        m.cycles.emission_sampling='NONE'
        p=m.node_tree.nodes.get('Principled BSDF')
        p.inputs['Emission Color'].default_value=tone(col)
        p.inputs['Emission Strength'].default_value=.89
        radius=max(W,D,12)*(8.3-rank*.68)
        b=Batch()
        n=900
        phase=rr.uniform(0,tau)
        for k in range(n+1):
            t=tau*k/n
            a=.108-.031*rank+.025*cos(6*t+phase)+.012*cos(17*t+.91)+.006*sin(45*t-.83)+.003*cos(148*t+phase)
            a+=rr.uniform(-.0038,.0038)
            x=W*.5+radius*cos(t)
            y=D*.5+radius*sin(t)
            hi=(x,y,radius*a)
            lo=(x,y,-2.8)
            if k:b.face(0,prevlo,prevhi,hi,lo)
            prevlo,prevhi=lo,hi
        ob=plant(b.mesh("Horizon · relief lointain "+str(rank),[m]),0,0,0)
        ob.visible_shadow=False
        ob.visible_diffuse=False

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
        o.data.angle=.042 if dusk else .013 if lit else .008
        o.data.energy=1.05 if dusk else .69 if night else 8.65 if lit else 9.1
        o.data.color=(1,.46,.25) if dusk else (.36,.58,1) if night else (1,.74,.545) if lit else (1,.935,.865)

# Revisiting a saved study never turns its ivory or clay finish into rose.
def lime_finish():
    # The trowel and aggregate use the same metre scale across all envelope
    # meshes. A second fine field varies the colour, not just the normals.
    base=(.509,.167,.139)
    m=pigment(solid("Enduit à la chaux · argile rose",base,.84),base,.61,.094,109,.0037)
    t=m.node_tree
    add,link=t.nodes.new,t.links.new
    bs=t.nodes.get('Principled BSDF')
    coarse=bs.inputs['Base Color'].links[0].from_socket
    coord=next(n for n in t.nodes if n.type=='TEX_COORD')
    fine=add('ShaderNodeTexNoise')
    fine.location=(-780,670)
    fine.inputs['Scale'].default_value=31.
    fine.inputs['Roughness'].default_value=.67
    fine.inputs['Detail'].default_value=3.0
    # Directional strokes on a mineral render, in metres across every pier.
    brush=add('ShaderNodeVectorMath')
    brush.operation='MULTIPLY'
    brush.inputs[1].default_value=(1.63,1.63,.37)
    link(coord.outputs['Object'],brush.inputs[0])
    link(brush.outputs[0],fine.inputs['Vector'])
    tint=add('ShaderNodeValToRGB')
    tint.location=(-500,680)
    lo,hi=tint.color_ramp.elements
    lo.position=.32
    hi.position=.68
    lo.color=(.66,.61,.58,1.)
    hi.color=(1.28,1.33,1.35,1.)
    link(fine.outputs[0],tint.inputs[0])
    combine=add('ShaderNodeMixRGB')
    combine.location=(-111,365)
    combine.blend_type='MULTIPLY'
    combine.inputs[0].default_value=.89
    link(coarse,combine.inputs[1])
    link(tint.outputs[0],combine.inputs[2])
    link(combine.outputs[0],bs.inputs['Base Color'])
    return m

def eased_edges(mat,radius):
    # A Cycles shading bevel changes normals locally. The CAD source,
    # silhouette, UVs and vertex/index buffers remain exactly as imported.
    t=mat.node_tree
    bs=t.nodes.get('Principled BSDF')
    bevel=t.nodes.new('ShaderNodeBevel')
    bevel.location=(-130,-310)
    bevel.samples=3
    bevel.inputs['Radius'].default_value=radius
    normal=bs.inputs['Normal']
    if normal.is_linked:
        t.links.new(normal.links[0].from_socket,bevel.inputs['Normal'])
    t.links.new(bevel.outputs[0],normal)
    if mat==stucco and not night:
        # Sunlight makes even the shared slab/wall edges visible to the
        # bevel shader. Exclude these internal joints from the daylight
        # highlight using slab elevations in the file, in metres.
        slab={round(v.co.z,3) for o in envelope if bsdf(o) and
              abs(bsdf(o).inputs['Roughness'].default_value-.91)<.005 and
              not any(n.type=='TEX_IMAGE' for n in o.active_material.node_tree.nodes)
              for v in o.data.vertices if v.co.z>0}
        wall={round(v.co.z,3) for o in envelope if bsdf(o) and
              abs(bsdf(o).inputs['Roughness'].default_value-.88)<.005
              for v in o.data.vertices}
        levels=sorted(z for z in wall if any(.09<z-h<.44 for h in slab))
        if not levels:return
        coords=t.nodes.new('ShaderNodeNewGeometry')
        z=t.nodes.new('ShaderNodeSeparateXYZ')
        t.links.new(coords.outputs['Position'],z.inputs[0])
        distance=None
        def value(operation,a,b):
            node=t.nodes.new('ShaderNodeMath')
            node.operation=operation
            t.links.new(a,node.inputs[0])
            if isinstance(b,float):node.inputs[1].default_value=b
            else:t.links.new(b,node.inputs[1])
            return node.outputs[0]
        for height in levels:
            d=value('COMPARE',z.outputs[2],height)
            d.node.inputs[2].default_value=radius*1.6
            distance=d if distance is None else value('MAXIMUM',d,distance)
        mask=value('MULTIPLY_ADD',distance,-radius)
        mask.node.inputs[2].default_value=radius
        t.links.new(mask,bevel.inputs['Radius'])

stucco=lime_finish()
eased_edges(stucco,.016)
# Glass relies on the real garden reflection and existing window geometry.
glass=solid("Verre · reflet du jardin",(.055,.078,.099),.024,.28)
glass_bs=glass.node_tree.nodes.get('Principled BSDF')
if night:
    glass_bs.inputs['Metallic'].default_value=0.
    glass_bs.inputs['Base Color'].default_value=(.85,.866,.895,1)
glass_bs.inputs['Transmission Weight'].default_value=.95 if night else .43
glass_bs.inputs['IOR'].default_value=1.49
glass_bs.inputs['Coat Weight'].default_value=.28 if night else .74
glass_bs.inputs['Coat Roughness'].default_value=.026
for ob in envelope:
    p=bsdf(ob)
    if not p:continue
    rough=p.inputs["Roughness"].default_value
    if .905<rough<.915 and arch and any(n.type=='TEX_IMAGE' for n in ob.active_material.node_tree.nodes):
        ob.active_material=stucco
    elif .09<rough<.12:
        ob.active_material=glass
    elif .395<rough<.405 and p.inputs["Metallic"].default_value==0 and p.inputs["Emission Strength"].default_value>0:
        p.inputs['Emission Color'].default_value=(1,.59,.22,1)
        p.inputs['Emission Strength'].default_value=8.5 if night else 2.9
    elif night and abs(rough-.94)<.001 and p.inputs['Emission Strength'].default_value>0:
        # Light seen through the existing fabric folds behind each real bay.
        p.inputs['Emission Color'].default_value=(1.,.426,.143,1)
        tree=ob.active_material.node_tree
        # The exported sheer is one mesh with several folds. Keep the
        # imperfection continuous over the folds and vary transmitted light.
        mapping=tree.nodes.new('ShaderNodeTexCoord')
        weave=tree.nodes.new('ShaderNodeTexWave')
        weave.bands_direction='X'
        weave.inputs['Scale'].default_value=3.97
        weave.inputs['Distortion'].default_value=.65
        weave.inputs['Detail Scale'].default_value=.22
        tree.links.new(mapping.outputs['Object'],weave.inputs[0])
        # Broad falloff across and between rooms, a much lower contrast
        # on the fold scale. Only the original sheer emits light.
        ambient=tree.nodes.new('ShaderNodeTexNoise')
        ambient.inputs['Scale'].default_value=.61
        ambient.inputs['Detail'].default_value=1.34
        tree.links.new(mapping.outputs['Object'],ambient.inputs['Vector'])
        combine=tree.nodes.new('ShaderNodeMixRGB')
        combine.inputs[0].default_value=.077
        tree.links.new(ambient.outputs[0],combine.inputs[1])
        tree.links.new(weave.outputs[0],combine.inputs[2])
        light=tree.nodes.new('ShaderNodeMapRange')
        light.inputs['From Min'].default_value=.29
        light.inputs['From Max'].default_value=.77
        light.inputs['To Min'].default_value=.065 if dusk else .056
        light.inputs['To Max'].default_value=1.05 if dusk else .89
        tree.links.new(combine.outputs[0],light.inputs['Value'])
        tree.links.new(light.outputs['Result'],p.inputs['Emission Strength'])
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
        if abs(rough-.73)<.01:eased_edges(ob.active_material,.005)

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
            lawn=(.34,.235,.137) if dry else (.053,.081,.027)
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
    massif()
    palms=[palm(1),palm(2),palm(3,False),palm(8),palm(16),palm(20,False)]
    myrtles=[shrub(i) for i in range(3)]
    clips=[hedge_module(i) for i in range(4)]
    herbs=[grass(i) for i in range(2)]
    def phoenix(k,x,y,h):
        offset=Random(int((x+87)*971+y*79))
        species=offset.choice(([0,3],[1,4],[2,5])[k])
        ob=plant(palms[species],x,y,-.169,h/8,U(0,tau))
        width=offset.uniform(.84,1.2)
        ob.scale.x*=width
        ob.scale.y*=width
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
        phoenix(1,W+22.34,front(19.03),h*.77+10.14)
        phoenix(0,W+17.85,front(18.96),h*.74+9.24)
        # Two palms across the street appear only as reflections at the
        # entrance angle. Their roots stay clear of the street and apron.
        phoenix(1,-6.41,front(20.3),h+7.64)
        phoenix(0,-3.12,front(21.75),h+1.6)
    for side in (-1,1):
        reach=(tx if side<0 else W-tx)
        start=tx+side*1.58
        count=max(1,round((reach+2.7)/.455))
        pitch=(reach+2.7)/count
        order=Random(750+side)
        for j in range(count):
            x=start+side*(j+.5)*pitch
            # A gradual step down at the gate leaves the threshold visible.
            high=(.66 if dry else .89)*(.7+.30*min(1,j/6))
            ob=plant(order.choice(clips),x,front(5.83),-.159,1,order.randrange(4)*pi/2)
            ob.scale=(pitch/.458,pitch/.458,high*order.uniform(.98,1.015))
        for j in range(round(12*(reach+1.6))):
            plant(rng.choice(herbs),start+side*U(0,reach+2.7),front(U(6.11,6.45)),-.169,U(.17,.48),U(0,tau))
        hedge(-2.87 if side<0 else W+(6.85 if pool else 2.91),front(4.8),0,-sign,D+8,.68 if pool and side>0 else 1.19)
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
    # Perennial planting in the two existing beds. Keep the drawn path and
    # entrance clear even when the door sits close to a corner.
    rr=Random(785)
    agaves=[succulent(i) for i in range(3)]
    for side in (-1,1):
        reach=tx if side<0 else W-tx
        if reach<1.6:continue
        n=max(1,int((reach-.7)/1.07))
        for j in range(n):
            x=tx+side*(1.67+(reach-.89)*(j+.41)/n)
            f=front(rr.uniform(2.89,3.21))
            plant(rr.choice(agaves),x,f,.065,rr.uniform(.7,1.06),rr.uniform(0,tau))
    if not dry:
        # Extend planting beyond the hedge so distant silhouettes do not
        # end abruptly at the edge of the lawn.
        for side in (-1,1):
            for j in range(7):
                x=W+10.7+rr.uniform(.5,8.) if side>0 else -8.-rr.uniform(.4,8.)
                y=front(-D+j*2.2-rr.uniform(4.5,6.8))
                phoenix(2,x,y,rr.uniform(6,11.3))
        for j in range(88):
            x=rr.uniform(-9,W+11)
            y=front(-D-rr.uniform(4.3,9.3))
            plant(rr.choice(myrtles),x,y,-.33,rr.uniform(1.43,3.28),rr.uniform(0,tau))
        for side in (-1,1):
            x=-4.85 if side<0 else W+(8.43 if pool else 5.41)
            for j in range(36):
                y=front(6.31-rr.uniform(0,D+10.1))
                scale=rr.uniform(.91,2.38)
                plant(rr.choice(myrtles),x+side*rr.uniform(.7,2.1),y,-.31,scale,rr.uniform(0,tau))
                if j%3==0:plant(rr.choice(agaves),x-side*rr.uniform(.25,.68),y,-.165,rr.uniform(.68,1.55),rr.uniform(0,tau))
    # Replace the two browser urns with thrown terracotta, set beside the
    # entrance rather than in the route to the door.
    if min(tx,W-tx)>1.64:
        earthenware=(.39,.141,.064)
        clay=pigment(solid("Jarre · terre tournée",earthenware,.67),earthenware,4.7,.26,87,.002)
        palette=[clay,solid("Terreau",(.037,.022,.017)),solid("Col · ocre",(.56,.237,.094))]
        urn=Batch()
        profile=[(.163,0),(.163,.029),(.177,.037),(.231,.183),(.286,.398),
                 (.291,.481),(.283,.545),(.257,.607),(.216,.649),(.18,.68),
                 (.18,.7),(.196,.703),(.198,.727),(.172,.728),(.165,.701),(.165,.666)]
        for k in range(32):
            a=tau*k/32
            b=tau*(k+1)/32
            def pos(point,angle):
                r,z=point
                return (r*cos(angle),r*sin(angle),z)
            for i,(p,q) in enumerate(zip(profile,profile[1:])):
                urn.face(2 if i in (0,10,12) else 0,pos(p,a),pos(p,b),pos(q,b),pos(q,a))
            urn.face(1,pos(profile[-1],a),pos(profile[-1],b),(0,0,.68))
        jar=urn.mesh("Jarre · seuil",palette)
        for side in (-1,1):
            x=tx+side*1.36
            y=front(.976)
            sc=.96 if side<0 else .83
            plant(jar,x,y,-.038,sc)
            plant(rr.choice(agaves),x,y,-.038+.67*sc,.77*sc,rr.uniform(0,tau))
    # A thin-cut stone finish follows the existing paving modules.
    sandstone=[(.55,.429,.31),(.49,.383,.276),(.48,.383,.292),(.56,.454,.34)]
    slabs=[pigment(solid('Pierre · travertin '+str(i),c),c,5.9,.13,76,.003) for i,c in enumerate(sandstone)]
    paving=Batch()
    for j in range(14):
        y=front(1.21+.323+j*.66)
        for k in (-1,1):
            paving.box(rr.randrange(4),tx+k*.53,y,-.044,1.055,.636,.002)
    plant(paving.mesh('Seuil · dalles taillées',slabs),0,0,0)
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
        def lantern(x,y,z,watts,soft=.19):
            lamp=bpy.data.lights.new("Balisage · jardin","POINT")
            lamp.energy=watts
            lamp.color=(1,.485,.19)
            lamp.shadow_soft_size=soft
            ob=bpy.data.objects.new(lamp.name,lamp)
            ob.location=(x,y,z)
            scene.collection.objects.link(ob)
        for side in (-1,1):
            lantern(tx+side*.56,front(.612),1.43,11,.27)
            for d in (1.71,4.55,7.39):
                lantern(tx+side*1.23,front(d),.37,7.5,.135)
        # Diffuse uplight grazes the real piers, avoiding proxy apertures.
        for x in (W*.14,W*.78):
            if abs(tx-x)>1.1:
                lantern(x,front(1.12),.218,16,.255)
        # Amber light catches the bark from below the two near crowns.
        for x,y in ((-3.86,front(-.72)),(W+(7.59 if pool else 3.9),front(-D-3.1 if pool else -1.5))):
            spot=bpy.data.lights.new("Palmeraie · contre-plongée","SPOT")
            spot.color=(1.,.51,.213)
            spot.energy=86 if dusk else 62
            spot.shadow_soft_size=.19
            spot.spot_size=1.02
            spot.spot_blend=.88
            fixture=bpy.data.objects.new(spot.name,spot)
            fixture.location=(x+.46,y+.42*sign,.051)
            fixture.rotation_euler=Vector((-.46,-sign*.42,3.3)).to_track_quat('-Z','Y').to_euler()
            scene.collection.objects.link(fixture)
        # Find the projecting limestone ledge underneath each blind arch.
        # Its upper surface carries a recessed uplight. Never create light
        # strips behind real glazing, on bare walls or in mid-air.
        stone=[o.matrix_world@v.co for o in envelope if bsdf(o) and
               abs(bsdf(o).inputs['Roughness'].default_value-.73)<.005
               for v in o.data.vertices]
        for cap in envelope:
            if len(cap.data.vertices)!=432 or cap.active_material!=stucco:continue
            u,v,_=cap.dimensions
            if min(u,v)<.59:continue
            points=[cap.matrix_world@Vector(pt) for pt in cap.bound_box]
            cx,cy,_=sum(points,Vector())/8.
            base=min(p.z for p in points)
            shelf=[p.z for p in stone if p.z<base and abs(p.x-cx)<.48*u and abs(p.y-cy)<.48*v]
            if not shelf:continue
            wash=bpy.data.lights.new("Éclairage indirect · arcade","AREA")
            wash.shape='RECTANGLE'
            wash.size=max(u,v)*.41
            wash.size_y=.11
            wash.energy=wash.size*(12.8 if dusk else 8.9)
            wash.color=(1,.583,.26)
            fixture=bpy.data.objects.new(wash.name,wash)
            fixture.rotation_euler=(pi,0,0 if u>v else pi*.5)
            fixture.location=(cx,cy,max(shelf)+.023)
            scene.collection.objects.link(fixture)
    if pool:
        if not dry:
            # The oblique camera also looks down on the lawn and past the
            # far corner. Keep the extra plants clear of the coping.
            dx=1.28
            depth=(D*.5+5.46-3.26)/5
            for i in range(4):
                for j in range(5):
                    a=plant(turf,W+1.23+dx*i,front(-D*.5+3.26+j*depth),-.159)
                    a.scale=(dx,sign*depth,rr.uniform(.73,1.08))
            for side in (-1,1):
                reach=tx if side<0 else W-tx
                for j in range(max(0,int(reach-1.11))):
                    patch=plant(turf,tx+side*(1.12+j),front(3.69),-.159)
                    patch.scale=(side,1.76*sign,.81)
            for k in range(52):
                x=W+rr.uniform(1.43,5.92)
                y=front(rr.uniform(2.49,4.52))
                species=agaves if k%4==0 else herbs
                plant(rr.choice(species),x,y,-.169,rr.uniform(.39,1.07),rr.uniform(0,tau))
            for j in range(58):
                x=W+rr.uniform(-3.1,10.36)
                y=front(-D-rr.uniform(5.42,14.4))
                plant(rr.choice(myrtles),x,y,-.38,rr.uniform(1.96,4.5),rr.uniform(0,tau))
            for i,(dx,dist,alt) in enumerate(((1.53,7.99,7.5),(4.62,6.42,5.24),
                      (5.8,11.38,6.38),(-8.14,10.02,7.64),(-12.38,4.07,5.79))):
                phoenix(i%2,W+dx,front(-D-dist),alt)
        # Lower planting at the inlet keeps the water visible from the path.
        for k in range(15):
            x=W+rr.uniform(2.9,5.9)
            py=front(-D/2-3.72-rr.uniform(0,.32))
            plant(rr.choice(agaves if k%4==0 else herbs),x,py,-.159,rr.uniform(.39,.91),rr.uniform(0,tau))
        for obj in meshes:
            if obj.name.startswith(("SMK Basin","SMK Deck")):
                obj.hide_render=True
                obj.hide_set(True)
        coping=pigment(solid("Margelle · pierre",(.59,.48,.36)),(.59,.48,.36),4,.15)
        eased_edges(coping,.006)
        # A shallow basin, not a caustic simulation. Project a distorted
        # cell pattern through ripples and let the sky and planting reflect
        # from their true positions via the water normal.
        water=solid("Bassin · reflet",(.012,.148,.154),.075)
        t=water.node_tree
        add,link=t.nodes.new,t.links.new
        p=t.nodes.get('Principled BSDF')
        p.inputs['IOR'].default_value=1.333
        p.inputs['Coat Weight'].default_value=.73
        p.inputs['Coat Roughness'].default_value=.024
        p.inputs['Coat IOR'].default_value=1.333
        coords=add('ShaderNodeTexCoord')
        coords.location=(-1310,0)
        flow=add('ShaderNodeVectorMath')
        flow.location=(-1120,0)
        flow.operation='MULTIPLY'
        flow.inputs[1].default_value=(1.34,.73,1)
        link(coords.outputs['Object'],flow.inputs[0])
        waves=add('ShaderNodeTexNoise')
        waves.location=(-900,0)
        waves.inputs['Scale'].default_value=3.31
        waves.inputs['Roughness'].default_value=.5
        waves.inputs['Detail'].default_value=2.3
        link(flow.outputs[0],waves.inputs[0])
        warp=add('ShaderNodeVectorMath')
        warp.location=(-690,350)
        warp.operation='MULTIPLY_ADD'
        warp.inputs[1].default_value=(.51,.57,0)
        link(waves.outputs['Color'],warp.inputs[0])
        link(coords.outputs['Object'],warp.inputs[2])
        cells=add('ShaderNodeTexVoronoi')
        cells.location=(-470,380)
        cells.voronoi_dimensions='2D'
        cells.feature='DISTANCE_TO_EDGE'
        cells.inputs['Scale'].default_value=2.15
        link(warp.outputs[0],cells.inputs[0])
        glaze=add('ShaderNodeValToRGB')
        glaze.location=(-226,330)
        edge,deep=glaze.color_ramp.elements
        edge.color=(.091,.39,.441,1)
        deep.position=.39
        deep.color=(.003,.065,.095,1)
        mid=glaze.color_ramp.elements.new(.052)
        mid.color=(.007,.132,.153,1)
        link(cells.outputs['Distance'],glaze.inputs[0])
        link(glaze.outputs[0],p.inputs['Base Color'])
        bump=add('ShaderNodeBump')
        bump.location=(-347,-161)
        bump.inputs['Strength'].default_value=.69
        bump.inputs['Distance'].default_value=.026
        link(waves.outputs[0],bump.inputs['Height'])
        link(bump.outputs[0],p.inputs['Normal'])
        link(bump.outputs[0],p.inputs['Coat Normal'])
        b=Batch()
        for i in (-1,1):
            for j in range(10):
                b.box(0,W+4.5+i*1.525,D*.5-2.925+j*.65,-.10,.25,.645,.12)
            for j in range(4):
                b.box(0,W+4.5-1.05+j*.70,D*.5+i*3.125,-.10,.695,.25,.12)
        for j in range(10):
            b.box(0,W+2.47,D*.5-2.925+j*.65,-.102,.76,.645,.116)
        # Flush limestone steppers connect the apron and the poolside strip.
        for j in range(7):
            b.box(0,W+1.65,D*.5+(j-3)*.863,-.105,.802,.739,.111)
        b.box(1,W+4.5,D*.5,-.12,2.8,6,.08)
        plant(b.mesh("Bassin latéral · hypothèse", [coping,water]),0,0,0)

if garden!='none' and 4<W<50 and 4<D<50 and envelope and 'x' in entry:
    leafcolors=[(.071,.047,.03),(.114,.083,.054),(.032,.077,.034),(.026,.05,.024),
                (.077,.132,.049),(.107,.164,.063),(.193,.155,.066)]
    leaves=[solid("Palmeraie · teinte "+str(k),c,.79 if k<2 else .61) for k,c in enumerate(leafcolors)]
    for k,m in enumerate(leaves):
        t=m.node_tree
        bs=t.nodes.get('Principled BSDF')
        if k<2:
            pigment(m,leafcolors[k],13,.43,73,.002)
            continue
        # Thin leaves transmit warmer light along their shaded sides.
        mix=t.nodes.new('ShaderNodeMixShader')
        mix.location=(515,10)
        th=t.nodes.new('ShaderNodeBsdfTranslucent')
        th.location=(190,-290)
        r,g,b=leafcolors[k]
        th.inputs['Color'].default_value=(1.42*r,1.52*g,b,1)
        mix.inputs[0].default_value=.17
        t.links.new(bs.outputs[0],mix.inputs[1])
        t.links.new(th.outputs[0],mix.inputs[2])
        t.links.new(mix.outputs[0],t.nodes.get('Material Output').inputs[0])
    hedge_leaves=leaves
    if not night:
        # Pale new myrtle leaves have a softer reflection than the mature palms.
        hedge_leaves=leaves[:2]+[solid("Myrte · pousse "+str(i),c,.83)
            for i,c in enumerate(((.079,.163,.046),(.047,.093,.027),
                                   (.126,.221,.069),(.163,.259,.10)))]
    sage=[solid("Agave · ton "+str(k),c,.56) for k,c in enumerate([(.054,.139,.11),(.116,.238,.174),(.089,.146,.069)])]
    landscape()

world=scene.world=bpy.data.worlds.new("Ciel de présentation")
world.use_nodes=True
world.cycles.sampling_method="MANUAL"
world.cycles.sample_map_resolution=256
nodes,link=world.node_tree.nodes,world.node_tree.links.new
bg=nodes.get("Background")
bg.inputs[1].default_value=.66 if dusk else .34 if night else .43
direction=nodes.new("ShaderNodeTexCoord")
split=nodes.new("ShaderNodeSeparateXYZ")
link(direction.outputs["Normal"],split.inputs[0])
angle=nodes.new("ShaderNodeMath")
angle.operation="MULTIPLY"
angle.inputs[1].default_value=-1.36
link(split.outputs[2],angle.inputs[0])
sky=nodes.new("ShaderNodeValToRGB")
sky.color_ramp.elements[0].color=(1.13,.669,.596,1) if dusk else (.29,.48,.83,1) if night else (4.38,4.76,5.14,1)
sky.color_ramp.elements[1].color=(.137,.25,.49,1) if dusk else (.045,.15,.4,1) if night else (.32,.93,1.94,1)
link(angle.outputs[0],sky.inputs[0])
if night:
    if dusk:
        blue=sky.color_ramp.elements.new(.37)
        blue.color=(.189,.334,.66,1)
    link(sky.outputs[0],bg.inputs[0])
else:
    # A paler horizon over a blue sky. Soft cloud veils share the same
    # angular coordinates in the reflection, ambient light and camera.
    mid=sky.color_ramp.elements.new(.44)
    mid.color=(1.85,3.98,5.92,1)
    sky.color_ramp.interpolation='EASE'
    warp=nodes.new("ShaderNodeVectorMath")
    warp.operation='MULTIPLY'
    warp.inputs[1].default_value=(5.,5.,14.)
    link(direction.outputs["Normal"],warp.inputs[0])
    cloud=nodes.new("ShaderNodeTexNoise")
    cloud.inputs['Scale'].default_value=.89
    cloud.inputs['Detail'].default_value=5.5
    cloud.inputs['Roughness'].default_value=.59
    link(warp.outputs[0],cloud.inputs['Vector'])
    coverage=nodes.new("ShaderNodeMapRange")
    coverage.inputs['From Min'].default_value=.43
    coverage.inputs['From Max'].default_value=.71
    coverage.inputs['To Max'].default_value=.49
    link(cloud.outputs[0],coverage.inputs['Value'])
    sky_tone=nodes.new('ShaderNodeMixRGB')
    sky_tone.inputs[2].default_value=(4.8,5.4,6.1,1)
    link(coverage.outputs[0],sky_tone.inputs[0])
    link(sky.outputs[0],sky_tone.inputs[1])
    link(sky_tone.outputs[0],bg.inputs[0])
    bg.inputs[1].default_value=.37
scene.view_settings.view_transform="AgX"
scene.view_settings.look="AgX - Medium High Contrast"
scene.view_settings.exposure=(.79 if dusk else .49 if night else -.06)+math.log2(s["exposure"])
scene.render.filepath=str(root/"Facade.png")
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(root/"Facade.blend"),compress=True)
bpy.ops.render.render(write_still=True)
