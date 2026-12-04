"""Re-export CesiumMan without its texture (which carries the Cesium logo): mesh, skin and walk cycle only."""
import bpy, os, sys
src, dst = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
for img in list(bpy.data.images): bpy.data.images.remove(img)
for m in list(bpy.data.materials):
    m.name = "figure"
dims = [o.dimensions[:] for o in bpy.context.scene.objects if o.type == "MESH"]
print("mesh dims", dims, "actions", [a.name for a in bpy.data.actions])
bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB", export_image_format="NONE", export_animations=True)
