# Bird asset pipeline

High-detail source → baked, lightweight game assets in `public/birds/`.

| step | file | what it does |
|---|---|---|
| anatomy | `forms.py` | proportions of the 12 species (body, head, bill, tail, wing, legs) |
| sculpt | `anatomy.py` | blends the volumes into one continuous body surface |
| plumage | `plumage.py` | field marks, painted in anatomical coordinates |
| groom | `groom.py` | lays ~2,200 individual feathers tail-to-head and bakes colour + relief |
| mesh | `mesh.py` | body + bill + eyes + legs + tail + wings as one skinned mesh, 3 LODs, folded and spread wing poses |
| export | `build.py` | ambient occlusion, quantised meshes, WebP atlases, content hash |

```
pip install numpy scipy numba opencv-python pillow bpy   # bpy (Blender) is only used for its ray-casting BVH
python3 build.py                  # everything (~2 min)
python3 build.py tree-sparrow     # one species
python3 build.py --tex hawfinch   # textures only
```

The runtime lives in `components/birds/` (`model.ts` rig + shader, `garden.ts` page strip, `gallery.ts` for `/?birds`).
