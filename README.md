# Octa impostors

Un skill pour Claude Code qui remplace les objets 3D lointains par des cartes de 2 triangles. Blender photographie chaque modèle sous 144 angles, et un shader Unity (URP) affiche la bonne photo, éclairée comme le vrai modèle.

![Vrais modèles et cartes](comparaison.png)

Mesure sur une GTX 1650 SUPER, en 1080p, avec 14 982 déchets à l'écran, dont 95 % en cartes (au-delà de 20 m) :

| | Triangles | Temps GPU |
| --- | --- | --- |
| Vrais modèles | 4,47 millions | 3,47 ms |
| Cartes, trois vues mélangées | 0,25 million | 1,91 ms |
| Cartes, une seule vue | 0,25 million | 0,96 ms |

Mesuré avec le shader du dépôt dans un petit programme Direct3D 11, une passe, éclairage simple. Le gain dans un vrai jeu dépend de la scène.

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

Version 0.1.0.

- Cuisson essayée avec Blender 4.4, sur des fichiers FBX, glTF et OBJ.
- Shader compilé avec les fichiers d'URP 17.3 (Unity 6.3) et exécuté hors de Unity.
- **Pas encore essayé dans l'éditeur Unity** : menus, niveaux de détail, ombres.

Pas prévu pour les personnages animés, le verre ou les objets vus de près.

Licence MIT. La technique des vues octaédriques est connue et publique ; ce code a été écrit pour ce dépôt.
