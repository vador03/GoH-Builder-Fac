# Fichiers Gates of Hell pris en charge

Le logiciel lit les sources Vanilla, mods personnels et projet actuel depuis les dossiers et les archives `.pak` compatibles ZIP.

Fichiers analyses:

- `resource/set/**/*.set`
- `resource/set/**/*.inc`
- `resource/set/ability/*.set`
- `resource/set/stuff/**` sans extension
- `resource/set/stuff/**/*.ammo`
- `resource/set/stuff/**/*.weapon`
- `resource/set/stuff/**/*.pattern`
- `resource/inventory/**/*.def`
- `resource/inventory/**/*.mdl`
- `resource/-vehicle/**/*.def`
- `resource/-vehicle/**/*.mdl`
- `resource/entity/inventory/**/*.def`
- `resource/entity/inventory/**/*.mdl`
- `resource/entity/-vehicle/**/*.def`
- `resource/entity/-vehicle/**/*.mdl`
- Ressources de mods/projet copiees a l'export: `*.ply`, `*.mtl`, `*.dds`, `*.tga`, `*.png`, `*.wav`, `*.ogg`
- `resource/properties/**/*.inc`
- `localizations/default/interface/text/**/*.pot`
- `localizations/fr/interface/text/**/*.po`

Structures exportees:

- `mod.info`
- `resource/set/breed/<chemin>.set`
- `resource/set/breed/mp/<faction>/<periode>/ability.inc`
- `resource/set/multiplayer/armies/<faction>.set`
- `resource/set/multiplayer/games/*.set` qui chargent les alliances multijoueur
- `resource/set/multiplayer/games/presets/alliances_generic.inc`
- `resource/set/multiplayer/games/presets/**/*.inc`
- `resource/set/multiplayer/units/<periode>/inf_<faction>.set`
- `resource/set/multiplayer/units/<periode>/units_<faction>.set`
- `resource/set/multiplayer/units/roster_<periode>.set`
- `resource/set/multiplayer/units/only_roster_<periode>.set`
- `localizations/default/interface/text/desc/desc_faction_<faction>.pot`
- `localizations/fr/interface/text/desc/desc_faction_<faction>.po`
- Ressources de vehicules integres sous `resource/entity/-vehicle/**`, `resource/texture/**`, `resource/sound/**` ou le chemin source equivalent detecte.
- Import catalogue Vanilla/mod: blocs simples `("squad_with...")`, blocs `{...}` de squads vehiculees, canons tractes `towed_gun...`, entrees `doctrine_t*`, tags et options inconnues conservees dans `raw_entry`.

Regles confirmees sur la version locale inspectee:

- Les `.pak` Vanilla sont des ZIP lisibles avec `zipfile`.
- Les breeds Vanilla sont sous `set/breed/mp/<side>/<period>/`.
- Les declarations MP sont sous `set/multiplayer/units/<period>/inf_<side>.set` et `units_<side>.set`.
- Les rosters chargeurs escarmouche sont sous `set/multiplayer/units/roster_<period>.set` et `only_roster_<period>.set`.
- Le lobby Escarmouche/Battle Zones charge les armees depuis `set/multiplayer/games/*.set`, puis `set/multiplayer/games/presets/alliances_generic.inc`.
- Les armes et munitions exploitables pour l'inventaire sont principalement sous `set/stuff`.
- Les abilities/perks sont detectes sous `set/ability/*.set`.
- Les skins, portraits et icones symboliques sont indexes depuis les references trouvees dans les breeds Vanilla, mods et projet.
- Les objets visuels d'inventaire sont sous `inventory/-weapon` et `inventory/-ammo`.
- Les vehicules peuvent etre sous `-vehicle/<side>/<category>/.../*.def` ou `entity/-vehicle/<side>/<category>/.../*.def` selon la source.
