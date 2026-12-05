# WMTools (WinMedia Tools)

Outil Windows d'analyse et de correction de la bibliothèque WinMedia de Graffiti Radio
(anciennement Graffiti Bibliothèque ; les réglages de `%APPDATA%\GraffitiBibliotheque` sont repris au premier lancement).

Utilisation : cocher des catégories puis "Analyser" ; dans Statistiques, cliquer sur un chiffre pour voir les titres ;
dans Corrections, double-cliquer sur une ligne pour la corriger ("Corriger dans WinMedia" ou "Garder pour plus tard") ;
cliquer sur un titre de colonne pour trier ; "Cocher toute la liste" coche les lignes affichées.
Onglet Règles : activer ou désactiver chaque règle, voir les règles toujours appliquées, gérer les graphies volontaires.
Un doublon (nom déjà porté par une autre fiche, refusé par WinMedia) est expliqué dans une fenêtre dédiée.

Version 2 : l'outil peut **écrire les corrections validées** dans WinMedia, une fiche à la fois
(jamais les doublons), uniquement sur la base de travail du PC onair. Chaque écriture fait comme WinMedia :
interprète et/ou titre dans `Media`, `Modify` en heure UTC, une ligne dans `Journal`.
Juste avant d'écrire, l'outil relit la fiche : si elle a changé entre-temps, il ne touche à rien.
Les lignes à écrire se cochent dans la colonne ✓ (une proposition modifiée est cochée automatiquement, en vert) ; les coches sont gardées entre deux sessions (`a-appliquer.json`).
Historique et annulation dans l'outil (`%APPDATA%\WMTools\historique.json`).
La table `Artist` ("Artiste associé") n'est jamais modifiée. Sur la réplique du PC coor et les copies datées : lecture seule.

- Choix d'une ou plusieurs catégories, sélections enregistrées (une par animateur·rice par exemple).
- Statistiques : titres par catégorie, ajoutés depuis moins de 6 mois, il y a plus de 3 ans, jamais diffusés, fiches à vérifier.
- Recherche dans les catégories et dans les corrections ; bouton "Toute la bibliothèque" (toutes les catégories musicales).
- Onglet Bibliothèque : toutes les fiches analysées (interprète, titre, catégories, date d'ajout, dernière diffusion, nombre de diffusions), recherche, tri, export.
- Corrections proposées selon la charte d'écriture (majuscules, " - ", "/", feat., tirets bas, encodage, apostrophes, doublons), graphie officielle via MusicBrainz, export en tableur.

## Utilisation

Télécharger `WMTools.exe` (page Releases) et le lancer sur un PC du réseau de la radio. La connexion utilise la session Windows.

Serveurs proposés :
- **PC onair** (`tcp:192.168.1.11,1433`) : la base de travail partagée par tous les postes WinMedia, à jour.
- **PC coor** (`.\SQLEXPRESS`) : réplique recréée chaque nuit à 2h30, avec des copies datées (`WinMedia2612...`).

Seules les appartenances en cours sont prises en compte : WinMedia garde les anciennes dans `Belong` avec une date de fin (`Ending`).

Réglages enregistrés dans `%APPDATA%\WMTools` (sélections, graphies volontaires).
