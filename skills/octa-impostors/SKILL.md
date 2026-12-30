---
name: octa-impostors
description: Replace distant 3D models with 2-triangle cards (octahedral impostors) baked in Blender, with a ready-made lit URP shader for Unity. Use when a scene draws hundreds or thousands of copies of a prop, tree, rock or piece of debris, when far objects cost too many triangles, or when the user asks for impostors, imposter cards, billboards or a last LOD.
---

# Octa impostors

A card shows a photo of the model taken from the closest of 144 directions. The atlas also stores normals and heights, so the card is lit like the model, crosses water and ground at the right place, and turns without visible jumps.

`<skill>` below is the folder of this file.

## 1. Check that it fits

Good: many copies, small on screen, rigid. One atlas holds many models and gives one material.

Not good, say so instead of baking:
- skinned or deforming models, glass, very close objects
- a handful of copies: a plain LOD mesh is simpler. In Unity 6.2 or newer, turn on **Generate Mesh LODs** in the model import settings (instanced draws ignore them)
- light models: at 300 triangles, cards gained almost nothing in a full game scene, and a decimated mesh of about 60 triangles was faster and stayed real 3D. Below about 1,000 triangles, try Blender's Decimate modifier first and measure both
- a non-uniform scale at run time: bake it with `scale` in the list, then use a uniform scale

## 2. Bake

Needs Blender 4.2 or newer. On Windows it is usually `C:\Program Files\Blender Foundation\Blender X.Y\blender.exe`.

```
blender -b --factory-startup -P <skill>/scripts/bake.py -- --out OUT --name Props --size 64 crate.fbx rock.glb barrel.obj
```

- `--size`: pixels per view. Take the height in pixels of the biggest model at the switch distance, rounded up to a multiple of 4. 48 to 64 for small props, 128 for trees.
- `--views`: 12 by default (144 views). Even numbers only. 16 for long thin models.
- The atlas is at most 8192 pixels wide. Split into several atlases if the script says so.
- `--list items.json` instead of files sets `scale`, `texture` or `ao` per model. The format is at the top of `bake.py`.

It prints `BAKED ...` and writes `Props_color.png`, `Props_normal.png` and `Props.json`. **Open the color image and check it**: every model present, right colors, nothing cut. Wrong or white color means that the base color is not on a Principled BSDF: pass `texture` in a list.

The color, normal and transparency come from the Principled BSDF. Smoothness and metallic are one average per model.

## 3. Unity (URP)

1. Copy `<skill>/unity/` to `Assets/OctaImpostor/`, and the three baked files together to any folder in `Assets/`.
2. Select the `.json`, then menu **Assets > Octa Impostor > Build From Selected Json**. From code: `OctaImpostors.OctaImpostorBuilder.Build("Assets/.../Props.json")`. This makes `Props.mat` and one quad mesh per model, `Props_crate.asset`. Run it again after each bake: references stay.
3. Use it in one of two ways.

**GameObjects**: select them, then **GameObject > Octa Impostor > Add As Last LOD**. The object must have the name of the model. From code: `AddLod(target, quad, 0.05f)`; 0.05 is the share of the screen height where the card takes over.

**Instancing**: draw the quad like the model, with the same matrix (position, rotation, uniform scale).

```csharp
var rp = new RenderParams(impostorMaterial) { worldBounds = bounds, shadowCastingMode = ShadowCastingMode.Off };
Graphics.RenderMeshInstanced(rp, quadMesh, 0, farMatrices, count); // near ones keep the real mesh
```

The matrix must be the one of the model in file space, Y up. An FBX exported without "Apply Transform" keeps a rotation on its root in Unity: include it in the mesh matrix, not in the card matrix. `AddLod` handles this.

4. On the material, turn on **One view only** (from code: `material.SetFloat("_OneView", 1); material.EnableKeyword("_ONE_VIEW");`). Blending three views costs about as much GPU time as a 300-triangle model, so keep it for heavy models that visibly jump when they rotate.

## 4. Choose the switch distance, then measure

Start where the model is as tall as one view (`--size`) and move closer until someone sees it. Add a margin of about 10 % between the two directions, or objects at the limit flicker between card and model.

Compare GPU time in a build, before and after. Report the measured numbers, never the triangle count alone: fewer triangles do not help a scene limited by the CPU or by pixels.

## Problems

| Symptom | Cause |
| --- | --- |
| Card mirrored, tilted or turned | The matrix contains the import rotation of the model (see Instancing) |
| Card stretched or at the wrong place | Non-uniform scale: bake it with `scale` |
| Pink | Not URP, or the `.hlsl` is not next to the `.shader` |
| Blurry | Too close for `--size` |
| Thin parts vanish far away | Lower **Cutoff** to 0.3 |
| Ghosting with TAA or motion blur | Cards write no motion vectors |

Other engines: the atlas and the json are plain files. Port `unity/OctaImpostor.hlsl`; axes are X right, Y up, Z forward, left-handed.
