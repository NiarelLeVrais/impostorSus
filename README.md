# Octa impostors

Un skill pour Claude Code qui remplace les objets 3D lointains par des cartes de 2 triangles. Blender photographie chaque modèle sous 144 angles, et un shader Unity (URP) affiche la bonne photo, éclairée comme le vrai modèle.

![Vrais modèles et cartes](comparaison.png)

Mesure dans un build Unity 6.3 (URP, Forward+, occlusion ambiante), sur une GTX 1650 SUPER en 1080p, avec 14 969 déchets d'environ 300 triangles, en cartes au-delà de 20 m :

| | Triangles | Temps GPU par image |
| --- | --- | --- |
| Scène vide | | 0,98 ms |
| Vrais modèles | 4,45 millions | 4,19 ms |
| Cartes, trois vues mélangées | 0,26 million | 4,17 ms |
| Cartes, une seule vue | 0,26 million | 3,33 ms |

Avec des modèles aussi légers, seule l'option **une seule vue** fait gagner du temps. Le gain grandit avec le nombre de triangles des modèles. À mesurer dans chaque jeu.

Dans un vrai jeu complet, avec ces mêmes modèles légers, les cartes n'ont presque rien fait gagner. Des modèles allégés à environ 60 triangles ont été plus rapides, et restent de la vraie 3D. Les cartes sont donc à garder pour des modèles nettement plus lourds.

## Installer

Dans Claude Code, depuis le dossier reçu :

```
/plugin marketplace add C:/chemin/vers/octa-impostors
/plugin install octa-impostors@octa-impostors
```

Si le dépôt est sur GitHub, remplacer le chemin par `compte/octa-impostors`.

Autre façon : copier `skills/octa-impostors` dans `~/.claude/skills/` (tous les projets) ou dans `.claude/skills/` d'un projet.

## Utiliser

Demander à Claude, par exemple : « Fais des imposteurs pour les arbres de Assets/Models/Trees. » Il faut Blender 4.2 ou plus récent, et Unity avec URP pour le shader. Le détail est dans [SKILL.md](skills/octa-impostors/SKILL.md).

## État

Version 0.1.1.

- Cuisson essayée avec Blender 4.4, sur des fichiers FBX, glTF et OBJ.
- Essayé dans Unity 6.3 avec URP 17.3 : construction des cartes, niveaux de détail et build Windows. Orientation vérifiée avec des fichiers FBX, glTF (glTFast) et OBJ.
- Pas encore essayé : ombres portées par les cartes, autres versions de Unity, cartes graphiques AMD et mobiles.

Pas prévu pour les personnages animés, le verre ou les objets vus de près.

Licence MIT. La technique des vues octaédriques est connue et publique ; ce code a été écrit pour ce dépôt.
