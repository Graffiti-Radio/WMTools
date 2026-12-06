# WMTools (WinMedia Tools)

Outil libre pour Windows qui analyse et corrige la bibliothèque musicale d'une installation **WinMedia**
(logiciel d'automation radio) : statistiques, graphie des titres et des interprètes, doublons.

> **Outil non officiel.** WMTools n'est ni développé, ni validé, ni soutenu par l'éditeur de WinMedia.
> WinMedia est une marque de son éditeur. WMTools lit la base SQL Server de WinMedia et peut, si vous
> le décidez, y écrire des corrections : utilisez-le en connaissance de cause (voir l'avertissement en bas de page).

## Ce que fait WMTools

- **Catégories** : choix d'une ou plusieurs catégories, sélections enregistrées, bouton "Toute la bibliothèque".
- **Statistiques** : titres par catégorie, ajoutés depuis moins de 6 mois, il y a plus de 3 ans, jamais diffusés,
  fiches à vérifier. Chaque chiffre est cliquable et affiche les titres concernés.
- **Bibliothèque** : toutes les fiches analysées (interprète, titre, catégories, date d'ajout, dernière diffusion,
  nombre de diffusions), recherche, tri, export en tableur.
- **Corrections** : propositions selon une charte d'écriture (majuscules, initiales et sigles, " - ", "/",
  feat., tirets bas, encodage, apostrophes, doublons), graphie officielle via MusicBrainz, export en tableur.
  Double-clic sur une ligne pour la corriger, ou coche de plusieurs lignes et écriture en série.
- **Règles** : chaque règle s'active ou se désactive ; graphies volontaires (jamais signalées) consultables.

## Écriture dans WinMedia

WMTools peut écrire les corrections **validées une par une** par l'utilisateur :

- une fiche à la fois, jamais ses doublons ;
- comme le fait WinMedia : interprète et/ou titre dans `Media`, `Modify` en heure UTC, une ligne dans `Journal` ;
- juste avant d'écrire, la fiche est relue : si elle a changé entre-temps, rien n'est écrit ;
- un nom déjà porté par une autre fiche (refusé par WinMedia) est expliqué dans une fenêtre "Doublon" ;
- historique et annulation dans l'outil (`%APPDATA%\WMTools\historique.json`) ;
- la table `Artist` ("Artiste associé") n'est jamais modifiée.

Sur une copie ou une réplique de la base, l'outil reste en lecture seule.

**Avant d'écrire dans une base en production, faites une sauvegarde de la base WinMedia** et testez d'abord
sur quelques fiches sans enjeu.

## Installation

Télécharger `WMTools.exe` depuis la page **Releases** et le lancer sur un PC du réseau qui accède au
SQL Server de WinMedia. La connexion utilise la session Windows (authentification intégrée) ;
le pilote ODBC SQL Server de Windows suffit.

Limite de la version actuelle : les serveurs proposés dans la liste et l'autorisation d'écriture sont réglés
pour l'installation de Graffiti Radio, où l'outil a été développé. Une autre adresse peut être saisie à la main
(lecture). Un réglage des serveurs, propre à chaque installation, est prévu.

Réglages enregistrés dans `%APPDATA%\WMTools` (sélections, graphies volontaires, règles, historique).

## Développement

Python 3, Tkinter, pyodbc. L'exécutable est compilé par GitHub Actions (PyInstaller). Tests : `pytest tests`.

## Licence

Copyright © 2026 Lyonel Bernard et les contributeurs de WMTools.

WMTools est un logiciel libre : vous pouvez le redistribuer et le modifier selon les termes de la
**GNU General Public License version 3** (GPL-3.0), telle que publiée par la Free Software Foundation.
Toute version modifiée et redistribuée doit rester sous cette même licence, avec son code source.
Le texte complet est dans le fichier [LICENSE](LICENSE).

## Avertissement et limitation de responsabilité

Conformément aux articles 15 et 16 de la GPL-3.0, WMTools est fourni **"tel quel", sans aucune garantie**, expresse ou implicite, notamment de bon fonctionnement,
d'adéquation à un usage particulier ou d'absence d'erreur.

L'utilisateur est seul responsable de l'usage qu'il fait de l'outil, des corrections qu'il valide et des
sauvegardes de ses données. **En aucun cas les auteurs et contributeurs de WMTools ne pourront être tenus
pour responsables** d'un dommage direct ou indirect, quel qu'il soit, résultant de son utilisation ou de
l'impossibilité de l'utiliser : perte ou altération de données, interruption de diffusion, dysfonctionnement
de WinMedia ou de tout autre logiciel, perte d'exploitation.

L'utilisation de WMTools peut ne pas être prévue par votre contrat avec l'éditeur de WinMedia : renseignez-vous
avant de modifier votre base.
