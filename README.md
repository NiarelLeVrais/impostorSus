# impostorSus

**Des objets 3D lointains remplacés par des cartes de 2 triangles.** Blender photographie chaque modèle sous 144 angles, un shader Unity affiche la bonne photo, éclairée comme le vrai modèle. Le tout est un skill pour Claude Code : tu lui demandes, il s'occupe de la cuisson et du branchement.

![Les 144 photos de six modèles](images/atlas.png)

*Six modèles, 144 photos chacun, dans une seule texture.*

*In English: a Claude Code skill that bakes octahedral impostors in Blender and renders them with a lit URP shader in Unity. The skill itself is written in English.*

## Voir la différence

![Vrais modèles à gauche, cartes à droite](images/comparaison.png)

![Vrais modèles en haut, cartes en bas, en rotation](images/rotation.gif)

La palette montre la limite : un objet plat et ajouré se déforme quand on le voit de près et de côté. Au loin, ça ne se remarque pas.

## Est-ce pour toi ?

| Ta scène | Le bon outil |
| --- | --- |
| Des centaines de copies d'un modèle lourd (arbre, rocher, épave) | **Les cartes de ce dépôt** |
| Des milliers de copies d'un modèle léger, moins de 1 000 triangles | Le modificateur Decimate de Blender |
| Beaucoup d'objets différents, peu de copies | Les Mesh LOD d'Unity (6.2 ou plus récent) |
| Personnages animés, verre, objets vus de près | Le vrai modèle |

## Installer

Dans Claude Code :

```
/plugin marketplace add NiarelLeVrais/impostorSus
/plugin install octa-impostors@octa-impostors
```

Sans plugin : copier `skills/octa-impostors` dans `~/.claude/skills/` pour tous tes projets, ou dans `.claude/skills/` pour un seul.

Il faut **Blender 4.2** ou plus récent, et **Unity avec URP** pour le shader.

## Utiliser

Demande à Claude, par exemple :

> Fais des imposteurs pour les arbres de Assets/Models/Trees.

Ou à la main :

1. **Cuire les photos**

   ```
   blender -b --factory-startup -P skills/octa-impostors/scripts/bake.py -- --out sortie --name Props --size 64 caisse.fbx rocher.glb
   ```

2. **Copier** `skills/octa-impostors/unity/` et les trois fichiers obtenus dans `Assets/`.
3. **Construire les cartes** : sélectionner le `.json`, puis menu **Assets > Octa Impostor > Build From Selected Json**.
4. **Les poser** : sélectionner les objets, puis **GameObject > Octa Impostor > Add As Last LOD**.

Les réglages, le rendu par instances et les pannes courantes sont dans [SKILL.md](skills/octa-impostors/SKILL.md).

## Ce que ça fait gagner

Build Unity 6.3, URP, GTX 1650 SUPER, 1080p, 14 969 objets d'environ 300 triangles, en cartes au-delà de 20 m :

| | Triangles | Temps GPU par image |
| --- | --- | --- |
| Scène vide | | 0,98 ms |
| Vrais modèles | 4,45 millions | 4,19 ms |
| Cartes, trois vues mélangées | 0,26 million | 4,17 ms |
| Cartes, une seule vue | 0,26 million | 3,33 ms |

Ces modèles sont déjà légers, donc le gain est petit. Dans un vrai jeu complet, il était presque nul, et des modèles réduits à environ 60 triangles ont été plus rapides. Plus tes modèles sont lourds, plus les cartes devraient gagner. **Mesure toujours dans ton jeu, avant et après.**

## Comment ça marche

- **Cuisson** : 12 × 12 directions réparties sur toute la sphère, pour la couleur, le relief et la hauteur.
- **Affichage** : la carte prend la photo la plus proche de l'angle de vue, ou en mélange trois.
- **Lumière** : le relief enregistré réagit au soleil, aux lampes et à la brume.
- **Contact** : la hauteur enregistrée fait couper l'eau et le sol au bon endroit.

## Contenu

| Fichier | Rôle |
| --- | --- |
| [`SKILL.md`](skills/octa-impostors/SKILL.md) | Le mode d'emploi que Claude suit |
| [`scripts/bake.py`](skills/octa-impostors/scripts/bake.py) | La cuisson dans Blender |
| [`unity/OctaImpostor.shader`](skills/octa-impostors/unity/OctaImpostor.shader) et [`.hlsl`](skills/octa-impostors/unity/OctaImpostor.hlsl) | L'affichage dans Unity |
| [`unity/Editor/OctaImpostorBuilder.cs`](skills/octa-impostors/unity/Editor/OctaImpostorBuilder.cs) | Les menus d'Unity |

## État : 0.1.3

- **Essayé** : Blender 4.4, fichiers FBX, glTF et OBJ, Unity 6.3 avec URP 17.3, build Windows.
- **Pas encore essayé** : ombres portées par les cartes, autres versions d'Unity, cartes graphiques AMD, mobiles.

## Licence

[MIT](LICENSE). La technique des vues octaédriques est connue et publique ; ce code a été écrit pour ce dépôt.
