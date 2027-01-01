"""SMK P55. Import only the local GLB made by the studio, preserve projection."""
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
    denoise.sigma_color=.19
    denoise.sigma_space=2.1 if samples>=32 else 3.1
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
for o in scene.objects:
    if o.type=="LIGHT" and o.data.type=="SUN":
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = (-Vector(s["sun"])).to_track_quat("-Z","Y")
        o.data.angle = .055
        o.data.energy = .6 if night else 5.3
        o.data.color = (.48,.66,1) if night else (1,.77,.56) if s["time"]!="noon" else (1,.94,.87)
    if o.type=="MESH" and o.name.startswith("SMK Envelope"):
        m=o.active_material
        if not m or not m.use_nodes:
            continue
        nodes=m.node_tree.nodes
        bs=nodes.get("Principled BSDF")
        if not bs:
            continue
        if bs.inputs["Roughness"].default_value>.65:
            link=m.node_tree.links.new
            tex=nodes.new("ShaderNodeTexNoise")
            tex.inputs["Scale"].default_value=114
            tex.inputs["Detail"].default_value=4
            link(nodes.new("ShaderNodeTexCoord").outputs["Object"],tex.inputs[0])
            bump=nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value=.38
            bump.inputs["Distance"].default_value=.00186
            link(tex.outputs[0],bump.inputs["Height"])
            link(bump.outputs[0],bs.inputs["Normal"])
        if bs.inputs["Metallic"].default_value>.4:
            bs.inputs["Roughness"].default_value=.13
world=scene.world=bpy.data.worlds.new("Ciel de présentation")
world.use_nodes=True
nodes,link=world.node_tree.nodes,world.node_tree.links.new
bg=nodes.get("Background")
bg.inputs[1].default_value=.22 if night else .85
direction=nodes.new("ShaderNodeTexCoord")
split=nodes.new("ShaderNodeSeparateXYZ")
link(direction.outputs["Normal"],split.inputs[0])
angle=nodes.new("ShaderNodeMath")
angle.operation="MULTIPLY"
angle.inputs[1].default_value=-1.38
link(split.outputs[2],angle.inputs[0])
sky=nodes.new("ShaderNodeValToRGB")
sky.color_ramp.elements[0].color=(.54,.47,.47,1) if night else (1.42,1.58,1.61,1)
sky.color_ramp.elements[1].color=(.05,.14,.28,1) if night else (.37,.67,1.,1)
link(angle.outputs[0],sky.inputs[0])
link(sky.outputs[0],bg.inputs[0])
scene.view_settings.view_transform="AgX"
scene.view_settings.look="AgX - Medium High Contrast"
scene.view_settings.exposure=-.18+math.log2(s["exposure"])
scene.render.filepath=str(root/"Facade.png")
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(root/"Facade.blend"),compress=True)
bpy.ops.render.render(write_still=True)
