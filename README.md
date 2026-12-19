# GoH Faction Builder

GoH Faction Builder est un logiciel Windows autonome en Python/PySide6 pour creer une faction jouable dans **Call to Arms: Gates of Hell - Ostfront**. Il lit les dossiers Vanilla, les archives `.pak` et les mods personnels sans modifier les sources.

## Lancer depuis les sources

```powershell
.\.venv\Scripts\python.exe -m goh_faction_builder
```

Si `.venv` n'existe pas encore:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m goh_faction_builder
```

## Construire le `.exe`

```powershell
.\build_windows.ps1
```

Le dossier portable est genere dans `dist\GoH Faction Builder`.

## Utilisation

1. Ouvrir l'onglet `Projet`.
2. Selectionner le dossier Gates of Hell, par exemple `E:\SteamLibrary\steamapps\common\Call to Arms - Gates of Hell`.
3. Ajouter les mods personnels a utiliser comme bibliotheques.
4. Choisir un dossier de sortie.
5. Cliquer sur `Reanalyser les ressources`.
6. Creer la faction, puis ouvrir l'onglet `Escarmouche`: choisir les armes Early/Mid/Late, ajouter les vehicules utiles, puis cliquer `Generer faction escarmouche`.
7. Valider dans `Validation et export`.
8. Exporter.

## Importer une faction existante

Apres une analyse du catalogue, l'onglet `Faction` propose `Import catalogue`. Choisissez une faction source detectee (`ger`, `rus`, `usa`, etc.) et, si besoin, une periode precise. Le logiciel importe les breeds, squads, entrees Multiplayer, vehicules references, doctrines et localisations en les renommant avec l'identifiant de votre faction. Les breeds importes conservent leur definition brute tant qu'ils ne sont pas modifies. Les blocs Vanilla complets des declarations `inf`, unites, vehicules de squad, canons tractes et doctrines sont aussi conserves puis remappes (`side`, `d(...)`, crews, `c1(...)`, etc.) afin que l'export reste proche des fichiers GoH originaux.

Pour continuer une faction deja presente dans un mod, utilisez `Ouvrir faction existante` dans l'onglet `Faction`. Le logiciel passe en mode `Ajouter a un mod existant`, ajoute ce dossier aux sources personnelles, liste les factions detectees et ouvre la faction choisie en conservant ses IDs/chemins originaux. Vous pouvez ensuite modifier les fichiers dans l'interface, puis reexporter dans le meme mod. Les fichiers existants remplaces sont sauvegardes dans `_gohfb_backups`.

## Compatibilite armes-munitions

Le catalogue analyse les fichiers `set/stuff`. Une arme telle que `k98` declare une reference de remplissage comme:

```text
{filling "ammo rifle_ger clip" 5}
```

Le logiciel normalise cette reference vers `rifle_ger clip ammo` et propose immediatement cette munition dans l'editeur de breed. Pour les familles comme `mgun_ger`, il propose toutes les variantes detectees (`belt`, `drum`, AP, etc.) si elles existent dans les sources actives. Les lance-flammes Vanilla utilisant `("filling" fuel(100))` sont aussi relies a `flame_thrower ammo`. Les liens manuels sont sauvegardes dans le projet.

## Recherche, filtres et categories

Les longues listes principales utilisent des listes deroulantes recherchables au clavier. Les recherches du catalogue sont insensibles aux majuscules et aux accents. Le catalogue classe les armes en armes d'infanterie ou armes de vehicule, separe les casques/couvre-chefs des autres objets, affiche la categorie stricte detectee et permet de sauvegarder une correction manuelle de categorie dans le projet.

Dans l'onglet `Breeds`, le selecteur `Arme` n'affiche que les armes principales d'infanterie. Les canons de chars, artilleries, autocanons et armes montees restent exclus de ce selecteur et sont signales par validation si un ancien projet les a ajoutes dans un inventaire de soldat. Les munitions compatibles peuvent etre filtrees par recherche avant ajout.

## Generateur escarmouche

L'onglet `Escarmouche` est l'unique endroit pour generer une faction jouable. Il regroupe les listes d'armes Early/Mid/Late, la selection de vehicules/canons et le bouton `Generer faction escarmouche`. Le generateur cree automatiquement les roles essentiels: fusilier, chef de squad, assaut, mitrailleur, antichar, mineur antichar, sniper, grenadier, operateur radio, lance-flammes, ingenieur, medecin, tankiste et equipage. Quand un catalogue est charge, l'outil choisit uniquement les armes detectees, ajoute la premiere munition compatible connue, ajoute des bandages de la nationalite active quand ils existent, ajoute l'equipement de role disponible et choisit un casque adapte au role si le catalogue en propose un.

Le meme bouton cree les squads d'infanterie/support, les squads de vehicules avec equipages, les entrees Multiplayer, les doctrines de lobby et les localisations manquantes. Il peut etre relance: les elements generes par ce moteur sont remplaces proprement, tandis que les couts manuels peuvent etre conserves si `Recalculer couts` n'est pas coche.

Le bouton `Dupliquer depuis catalogue` transforme un breed Vanilla ou mod en breed du projet: comportement, skin, portrait, icone, priorite d'icone, tags, nationalite, armures, perks, veterancy, inventaire et `in_hands` sont importes dans les champs editables quand ils existent dans le fichier source. Les ressources detectees dans le catalogue peuvent aussi remplir directement les champs de breed adaptes: skin, portrait, icone, casque, armure ou perk. Une liste de casques issue du catalogue permet aussi de choisir rapidement le casque du breed courant.

## Vehicules et squads

Les variantes techniques ou detruites `x`/`xx` sont masquees de la liste jouable par defaut et restent consultables avec le filtre technique. Quand un vehicule indique un nombre d'equipage detectable, cette information est affichee et conservee dans le projet. L'ajout d'un vehicule a une squad peut proposer automatiquement un chef et des tankmen quand les breeds de roles existent.

L'editeur de squad permet de filtrer les breeds par role, dupliquer une ligne de membre, reordonner les membres et voir le total de soldats. Les periodes des breeds, squads et entrees Multiplayer sont selectionnables dans des listes recherchables. L'onglet `Faction` contient aussi une commande pour appliquer une periode a tout le projet en une fois.

## Securite de travail

Les chemins sont memorises localement et les principales modifications passent par un historique d'annulation accessible depuis `Fichier > Annuler`. Lorsqu'un projet a un chemin connu, une autosauvegarde `*.autosave.gohfaction.json` est ecrite a cote du fichier projet apres les changements importants. L'asterisque dans le titre signale les modifications non enregistrees.

## CLI utile

```powershell
.\.venv\Scripts\python.exe -m goh_faction_builder --goh-root "E:\SteamLibrary\steamapps\common\Call to Arms - Gates of Hell" --scan
.\.venv\Scripts\python.exe -m goh_faction_builder --project examples\minimal\ager_demo.gohfaction.json --preview
.\.venv\Scripts\python.exe -m goh_faction_builder --project examples\minimal\ager_demo.gohfaction.json --autofill-weapons --generate-skirmish --save-project examples\minimal\ager_playable.gohfaction.json
.\.venv\Scripts\python.exe -m goh_faction_builder --project examples\minimal\ager_demo.gohfaction.json --import-faction ger --import-period mid --save-project examples\minimal\ager_import.gohfaction.json
.\.venv\Scripts\python.exe -m goh_faction_builder --goh-root "E:\SteamLibrary\steamapps\common\Call to Arms - Gates of Hell" --mod "E:\SteamLibrary\steamapps\common\Call to Arms - Gates of Hell\mods\MonMod" --create-project monmod.gohfaction.json --import-faction ger --import-period mid --faction-id fib --faction-name "FIB" --side ger --nationality ger --reference-faction ger
.\.venv\Scripts\python.exe -m goh_faction_builder --project examples\minimal\ager_demo.gohfaction.json --export exports\ager_demo
```

L'export GUI et l'export CLI refusent d'ecrire si la validation contient une erreur bloquante: source introuvable, catalogue vide malgre les sources configurees, arme ou munition manquante, vehicule absent, dependance personnalisee introuvable, preset de squad manquant ou syntaxe generee invalide. Quand un catalogue Vanilla est charge, l'export reecrit aussi les `roster_<periode>.set` et `only_roster_<periode>.set` pour que GoH charge directement `inf_<faction>.set` et `units_<faction>.set`. Il ecrit aussi les fichiers parents `set/multiplayer/games/*.set` qui utilisent les alliances, tout le dossier `set/multiplayer/games/presets`, et `alliances_generic.inc` modifie pour que la faction apparaisse dans le lobby Escarmouche/Battle Zones. L'export ecrit aussi `ability.inc` dans chaque dossier de breeds genere (`resource/set/breed/mp/<faction>/<periode>/ability.inc`) pour que les breeds importes qui contiennent `(include "ability.inc")` ne fassent pas crasher le jeu.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Les tests couvrent le parseur, les includes, la priorite Vanilla/mod/projet, la detection des armes, des munitions, des perks, des references de skins/portraits/icones, la compatibilite munitions, les liens manuels, la generation des breeds, squads, Multiplayer, doctrines, rosters, localisation, validation, sauvegarde et export complet.

## Limites restantes

- L'integration autonome de vehicules de mods personnels copie le dossier du vehicule selectionne et les dependances explicites detectees (`.def`, `.inc`, `.mdl`, `.mtl`, `.ply`, textures et sons). Les references construites dynamiquement par scripts ou conventions non declarees doivent encore etre verifiees dans GoH.
- Un breed duplique depuis le catalogue conserve maintenant son brut pour un export sans modification. Si vous l'editez et l'enregistrez dans l'interface, le fichier est regenere a partir des champs connus.
- Les portraits et icones personnalises references par chemin explicite sont copies a l'export; les references purement symboliques Vanilla restent utilisees comme dependances du jeu.
- Aucun adaptateur ou profil Valour n'est inclus.

Voir aussi [supported_files.md](supported_files.md).
