using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.AssetImporters;
using UnityEngine;

namespace OctaImpostors
{
    /// <summary>
    /// Turns the files written by bake.py into Unity assets: one material and one quad mesh per model.
    /// Menus: Assets/Octa Impostor/... with the .json selected, then with GameObjects selected.
    /// </summary>
    public static class OctaImpostorBuilder
    {
        [Serializable]
        class Atlas
        {
            public int views, size, columns, rows;
            public Item[] items;
        }

        [Serializable]
        class Item
        {
            public string name;
            public float[] centre;
            public float radius, extent, smoothness, metallic;
        }

        const string ShaderName = "Octa Impostor/Lit";

        [MenuItem("Assets/Octa Impostor/Build From Selected Json")]
        static void BuildSelected()
        {
            foreach (string path in SelectedJson())
                Build(path);
        }

        [MenuItem("Assets/Octa Impostor/Build From Selected Json", true)]
        static bool CanBuildSelected() => SelectedJson().Length > 0;

        static string[] SelectedJson() => Selection.objects.Select(AssetDatabase.GetAssetPath)
            .Where(path => path.EndsWith(".json", StringComparison.OrdinalIgnoreCase)).ToArray();

        /// <summary>jsonPath: "Assets/.../Name.json", next to Name_color.png and Name_normal.png. Safe to run again.</summary>
        public static Material Build(string jsonPath)
        {
            string stem = jsonPath.Substring(0, jsonPath.Length - ".json".Length);
            var atlas = JsonUtility.FromJson<Atlas>(File.ReadAllText(jsonPath));
            if (atlas.items == null || atlas.items.Length == 0 || atlas.views < 2)
                throw new InvalidDataException($"{jsonPath} was not written by bake.py.");
            Shader shader = Shader.Find(ShaderName);
            if (shader == null)
                throw new InvalidOperationException($"Shader \"{ShaderName}\" is missing or does not compile.");

            int side = Mathf.Max(atlas.columns, atlas.rows) * atlas.views * atlas.size;
            var material = LoadOrCreate(stem + ".mat", () => new Material(shader));
            material.shader = shader;
            material.SetTexture("_ColorAtlas", ImportTexture(stem + "_color.png", side, true));
            material.SetTexture("_NormalAtlas", ImportTexture(stem + "_normal.png", side, false));
            material.SetVector("_Grid", new Vector4(atlas.columns, atlas.rows, atlas.views, atlas.size));
            material.enableInstancing = true;
            EditorUtility.SetDirty(material);

            for (int i = 0; i < atlas.items.Length; i++)
            {
                Mesh mesh = LoadOrCreate($"{stem}_{atlas.items[i].name}.asset", () => new Mesh());
                FillQuad(mesh, atlas.items[i], i % atlas.columns, i / atlas.columns);
                EditorUtility.SetDirty(mesh);
            }

            AssetDatabase.SaveAssets();
            Debug.Log($"Octa Impostor: {atlas.items.Length} models built from {jsonPath}");
            return material;
        }

        static T LoadOrCreate<T>(string path, Func<T> create) where T : UnityEngine.Object
        {
            var asset = AssetDatabase.LoadAssetAtPath<T>(path);
            if (asset != null)
                return asset;
            asset = create();
            AssetDatabase.CreateAsset(asset, path);
            return asset;
        }

        static Texture2D ImportTexture(string path, int side, bool isColor)
        {
            if (!(AssetImporter.GetAtPath(path) is TextureImporter importer))
                throw new FileNotFoundException("Copy the whole output of bake.py, this file is missing: " + path);
            importer.textureType = TextureImporterType.Default;
            importer.sRGBTexture = isColor;
            importer.alphaSource = TextureImporterAlphaSource.FromInput;
            importer.alphaIsTransparency = false; // bake.py already painted around the shapes
            importer.npotScale = TextureImporterNPOTScale.None;
            importer.maxTextureSize = Mathf.NextPowerOfTwo(side);
            importer.mipmapEnabled = true;
            importer.mipMapsPreserveCoverage = isColor; // thin objects do not vanish far away
            importer.alphaTestReferenceValue = 0.5f;
            importer.wrapMode = TextureWrapMode.Clamp;
            importer.filterMode = FilterMode.Trilinear;
            importer.textureCompression = TextureImporterCompression.CompressedHQ;
            importer.SaveAndReimport();
            return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
        }

        static void FillQuad(Mesh mesh, Item item, int column, int row)
        {
            var centre = new Vector3(item.centre[0], item.centre[1], item.centre[2]);
            var slot = new Vector3(column, row, item.extent);
            var surface = new Vector2(item.smoothness, item.metallic);
            mesh.Clear();
            mesh.SetVertices(new[] { centre, centre, centre, centre }); // the shader opens the quad
            mesh.SetUVs(0, new[] { new Vector2(-1, -1), new Vector2(-1, 1), new Vector2(1, 1), new Vector2(1, -1) });
            mesh.SetUVs(1, new[] { slot, slot, slot, slot });
            mesh.SetUVs(2, new[] { surface, surface, surface, surface });
            mesh.SetTriangles(new[] { 0, 1, 2, 0, 2, 3 }, 0, false);
            mesh.bounds = new Bounds(centre, Vector3.one * item.extent * 2f);
        }

        [MenuItem("GameObject/Octa Impostor/Add As Last LOD", false, 20)]
        static void AddToSelection()
        {
            foreach (GameObject target in Selection.gameObjects)
                AddLod(target, FindQuad(target.name), 0.05f);
        }

        /// <summary>The quad whose name ends with the name of the model, without Unity's " (1)" suffix.</summary>
        static Mesh FindQuad(string objectName)
        {
            string name = objectName.Split(new[] { " (" }, StringSplitOptions.None)[0].Trim();
            string path = AssetDatabase.FindAssets("t:Mesh").Select(AssetDatabase.GUIDToAssetPath)
                .FirstOrDefault(p => p.EndsWith($"_{name}.asset", StringComparison.OrdinalIgnoreCase));
            if (path == null)
                throw new FileNotFoundException($"No impostor called \"{name}\". Bake it, then build its json.");
            return AssetDatabase.LoadAssetAtPath<Mesh>(path);
        }

        /// <summary>
        /// Adds the impostor under target and shows it below screenHeight (0.05: 5 % of the screen height).
        /// The rotation and position of target are free. Its scale must be uniform.
        /// </summary>
        public static LODGroup AddLod(GameObject target, Mesh quad, float screenHeight)
        {
            string quadPath = AssetDatabase.GetAssetPath(quad);
            string folder = Path.GetDirectoryName(quadPath);
            Material material = AssetDatabase.FindAssets("t:Material", new[] { folder }).Select(AssetDatabase.GUIDToAssetPath)
                .Where(p => quadPath.Replace('\\', '/').StartsWith(p.Substring(0, p.Length - ".mat".Length) + "_", StringComparison.Ordinal))
                .Select(AssetDatabase.LoadAssetAtPath<Material>).FirstOrDefault(m => m.shader.name == ShaderName);
            if (material == null)
                throw new FileNotFoundException("No impostor material next to " + quadPath);
            if (target.TryGetComponent(out LODGroup existing) && existing.GetLODs().Any(l => l.renderers.Any(r => r != null && r.sharedMaterial == material)))
                return existing;

            Renderer[] models = target.GetComponentsInChildren<Renderer>();
            var child = new GameObject("Impostor", typeof(MeshFilter), typeof(MeshRenderer));
            Undo.RegisterCreatedObjectUndo(child, "Add impostor");
            child.transform.SetParent(target.transform, false);
            // Unity may store the axis conversion and the units of a file on the root of the model: undo them for the card.
            GameObject source = PrefabUtility.GetCorrespondingObjectFromOriginalSource(target);
            if (source != null && AssetImporter.GetAtPath(AssetDatabase.GetAssetPath(source)) is ModelImporter or ScriptedImporter) // glTF: scripted
            {
                Transform root = source.transform;
                Quaternion undo = Quaternion.Inverse(root.localRotation);
                child.transform.localScale = Vector3.one / root.localScale.x;
                child.transform.localRotation = undo;
                child.transform.localPosition = undo * -root.localPosition / root.localScale.x;
            }

            child.GetComponent<MeshFilter>().sharedMesh = quad;
            var renderer = child.GetComponent<MeshRenderer>();
            renderer.sharedMaterial = material;

            LODGroup group = existing != null ? existing : Undo.AddComponent<LODGroup>(target);
            LOD[] lods = existing != null ? existing.GetLODs() : new[] { new LOD(screenHeight, models) };
            // Existing levels stay; the last one now stops where the impostor starts.
            lods[lods.Length - 1].screenRelativeTransitionHeight = Mathf.Max(screenHeight,
                lods[lods.Length - 1].screenRelativeTransitionHeight);
            float last = lods[lods.Length - 1].screenRelativeTransitionHeight;
            group.SetLODs(lods.Append(new LOD(Mathf.Min(0.002f, last * 0.5f), new Renderer[] { renderer })).ToArray());
            group.RecalculateBounds();
            return group;
        }
    }
}
