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

Au premier lancement, la fenêtre **⚙ Serveurs…** demande de déclarer le ou les SQL Server de WinMedia :
nom, adresse (ex. `.\SQLEXPRESS`, `NOM-DU-PC\SQLEXPRESS`, `tcp:192.168.1.11,1433`), base, et usage :
**"Copie ou réplique" (lecture seule, par défaut)** ou **"Base de travail"** (les corrections peuvent y être écrites).
Les copies datées faites par WinMedia (nom de base terminé par 12 chiffres) restent toujours en lecture seule.
Avant la première écriture, un avertissement rappelle l'absence de garantie et l'intérêt d'une sauvegarde.

Dans l'onglet Règles, chaque installation choisit ses règles (par exemple garder ou non les interprètes en majuscules)
et peut activer un avertissement quand une correction ajoute des accents (utile si le RDS les affiche mal).

Longueur du RDS : la règle "Trop long pour le RDS" signale les fiches dont "Interprète - Titre" dépasse la limite
choisie dans l'onglet Règles (64 caractères par défaut, norme RDS RadioText). Pour les fiches des catégories
musicales (commentaire MUSIC dans WinMedia), la version (remix, radio edit...) est retirée du titre en premier,
puis le feat. ; si le champ Version de la fiche est vide, ils y sont rangés ("feat. X (Remix)") : ce champ
n'apparaît pas dans le RadioText. Un champ Version déjà rempli n'est jamais modifié, sauf s'il contient un feat.
qui tient dans le titre. Les autres fiches (émissions, habillage...) ne sont que signalées, et leur champ Version
n'est jamais touché. Quand un titre a un remix et un feat., l'ordre retenu est "Titre (feat. X) (Version)". Si c'est encore trop long, la parenthèse
de fin du titre (sous-titre) va aussi dans le champ Version quand il est libre et qu'elle y tient (longueur maximale
du champ lue dans la base).

Fiche mal remplie : un nom de fichier (".mp3", ".wav"...), un nom générique ("Track 05", "Unknown Artist") ou un
interprète identique au titre sont signalés ; l'extension est retirée, le reste est à vérifier à la main.

Réglages enregistrés dans `%APPDATA%\WMTools` (serveurs, sélections, graphies volontaires, règles, historique).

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
