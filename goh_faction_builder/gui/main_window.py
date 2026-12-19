from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QPointF, Qt, QUrl
from PySide6.QtGui import QAction, QBrush, QColor, QDesktopServices, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QColorDialog,
    QCompleter,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..breed_import import clone_breed_from_catalog_item
from ..catalog import build_catalog
from ..classification import (
    EQUIPMENT_CATEGORIES,
    INFANTRY_WEAPON_CATEGORIES,
    KNOWN_PERIODS,
    is_headgear,
    is_infantry_weapon,
    is_playable_vehicle,
    normalize_search_text,
    resource_override_key,
)
from ..default_breeds import create_default_role_breeds, select_default_portrait, select_default_skin
from ..faction_import import (
    catalog_faction_display_name,
    catalog_factions,
    catalog_factions_for_source,
    catalog_periods_for_faction,
    import_faction_from_catalog,
)
from ..generation import build_export_plan, export_project, generate_breed_file, generate_squad_entry, preview_diff
from ..models import (
    Breed,
    Catalog,
    ConquestEntry,
    Doctrine,
    FactionProject,
    InventoryItem,
    LocalizationEntry,
    ModSource,
    MultiplayerEntry,
    ResearchNode,
    Squad,
    SquadMember,
    VehicleSelection,
    project_from_dict,
    project_to_dict,
)
from ..periods import apply_period_to_project
from ..project_io import load_project, save_project
from ..settings import apply_settings_to_sources, detect_steam_goh_roots, load_settings, save_settings, settings_from_sources, settings_path
from ..skirmish_auto import (
    WEAPON_POOL_FIELDS,
    WEAPON_POOL_LABELS,
    autofill_weapon_pools,
    derive_weapon_pools_from_breeds,
    ensure_weapon_pools,
    generate_skirmish_from_weapon_pools,
    weapons_for_pool_field,
)
from ..source_reader import SourceResolver
from ..validation import validate_project


RESEARCH_GRID_X = 80
RESEARCH_GRID_Y = 54


class ResearchNodeItem(QGraphicsEllipseItem):
    def __init__(self, node: ResearchNode) -> None:
        super().__init__(0, 0, 120, 38)
        self.node = node
        self.setBrush(QBrush(QColor("#edf2f7")))
        self.setPen(QPen(QColor("#344054")))
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.setToolTip("Glissez ce noeud pour changer sa position exportee dans l'arbre de recherche.")
        self.setPos(node.x * RESEARCH_GRID_X, node.y * RESEARCH_GRID_Y)
        label = QGraphicsTextItem(node.unlock_id, self)
        label.setPos(8, 8)

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: object) -> object:
        if change == QGraphicsItem.ItemPositionHasChanged and isinstance(value, QPointF):
            self.node.x = round(value.x() / RESEARCH_GRID_X)
            self.node.y = round(value.y() / RESEARCH_GRID_Y)
        return super().itemChange(change, value)


def run() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.resize(1320, 820)
    window.show()
    return app.exec()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("GoH Faction Builder")
        self.project = FactionProject()
        self.app_settings = load_settings()
        apply_settings_to_sources(self.app_settings, self.project.sources)
        self.project_path: Path | None = None
        self.catalog: Catalog | None = None
        self.last_backup_dir: Path | None = None
        self.open_mod_origin_name = ""
        self.current_breed_index = -1
        self.current_squad_index = -1
        self.is_dirty = False
        self._undo_stack: list[dict] = []
        self._refreshing_ui = False
        self._build_menu()
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self._build_project_tab()
        self._build_faction_tab()
        self._build_weapon_pools_tab()
        self._build_catalog_tab()
        self._build_breeds_tab()
        self._build_squads_tab()
        self._build_multiplayer_tab()
        self._build_doctrines_tab()
        self._build_localization_tab()
        self._build_validation_tab()
        self._apply_tooltips()
        self._refresh_all()
        self._update_title()

    def _build_menu(self) -> None:
        menu = self.menuBar().addMenu("Fichier")
        actions = [
            ("Nouveau", self.new_project),
            ("Ouvrir", self.open_project),
            ("Enregistrer", self.save_project),
            ("Enregistrer sous", self.save_project_as),
            ("Annuler", self.undo_last_change),
            ("Fermer", self.close_project),
            ("Exporter", self.export_current_project),
        ]
        for text, callback in actions:
            action = QAction(text, self)
            action.setStatusTip(_menu_tip(text))
            action.triggered.connect(callback)
            menu.addAction(action)

    def _apply_tooltips(self) -> None:
        tips: list[tuple[QWidget, str]] = [
            (self.tabs, "Passez la souris sur un champ ou un bouton pour voir ce qu'il fait."),
            (self.goh_root_edit, "Dossier racine de Gates of Hell, par exemple ...\\Call to Arms - Gates of Hell."),
            (self.vanilla_extract_edit, "Optionnel: dossier Vanilla deja extrait si la lecture directe des .pak ne suffit pas."),
            (self.mods_root_edit, "Dossier contenant vos mods personnels. Sert de point de depart pour ajouter des sources."),
            (self.project_resource_edit, "Dossier de ressources creees dans ce projet. Ces ressources ont la priorite la plus forte."),
            (self.output_path_edit, "Dossier du nouveau mod ou du mod existant ou les fichiers seront exportes."),
            (self.output_mode_combo, "Choisissez si l'export cree un nouveau mod ou ajoute la faction a un mod existant."),
            (self.mod_list, "Liste des mods personnels utilises comme bibliotheques. Decochez un mod pour l'ignorer au prochain scan."),
            (self.scan_progress, "Passe en mode actif pendant l'analyse puis confirme que le catalogue est reconstruit."),
            (self.project_log, "Journal technique de l'analyse, des sauvegardes et des exports."),
            (self.faction_id_edit, "Identifiant technique de la faction. Utilisez seulement lettres minuscules, chiffres et underscores."),
            (self.faction_tag_edit, "Code court affiche dans vos fichiers ou pour reperer rapidement la faction."),
            (self.faction_name_edit, "Nom lisible de la faction, utilise pour les localisations et le mod.info."),
            (self.nationality_edit, "Nationalite employee dans les fichiers breed, par exemple ger, rus, eng, usa ou fin."),
            (self.side_edit, "Cote reconnu par les fichiers GoH. Il sert aux entrees Multiplayer et doctrines."),
            (self.bulk_period_combo, "Periode a appliquer en masse au projet courant."),
            (self.description_edit, "Description libre exportee dans mod.info et conservee dans le projet JSON."),
            (self.color_edit, "Couleur de reference du projet. Elle est sauvegardee meme si tous les fichiers GoH ne l'utilisent pas."),
            (self.icon_edit, "Chemin ou identifiant d'icone de faction. Laissez vide pour utiliser l'icone de la faction reference."),
            (self.portraits_edit, "Portraits de faction separes par des virgules. Les portraits manquants seront signales par validation."),
            (self.reference_faction_edit, "Faction Vanilla dont la structure sert de modele, par exemple ger, rus, eng, usa ou fin."),
            (self.mod_faction_combo, "Factions detectees dans le mod existant choisi. Ouvrir ici conserve les identifiants pour continuer la meme faction."),
            (self.import_faction_combo, "Faction source detectee dans le catalogue. Sert a importer automatiquement ses breeds, squads et entrees Multiplayer."),
            (self.import_period_combo, "Limite l'import a une periode precise, ou laisse toutes les periodes disponibles."),
            (self.catalog_search, "Filtre instantane du catalogue par identifiant, nom de source ou chemin."),
            (self.catalog_type, "Filtre le catalogue par type de ressource: weapon, ammo, breed, vehicle, etc."),
            (self.catalog_origin, "Filtre le catalogue par origine: Vanilla, mod personnel ou projet actuel."),
            (self.catalog_category_override_combo, "Categorie manuelle a appliquer a la ressource selectionnee si le scan ne peut pas la classer correctement."),
            (self.catalog_table, "Cliquez une ressource pour voir son origine, son chemin, ses dependances et sa definition brute."),
            (self.catalog_details, "Detail en lecture seule de la ressource selectionnee dans le catalogue."),
            (self.breed_list, "Selectionnez un breed du projet pour le modifier ou en creer un nouveau."),
            (self.breed_id_edit, "Nom technique du breed, sans espace. Exemple: ager_rifleman."),
            (self.breed_path_edit, "Chemin relatif sous resource/set/breed, sans extension .set."),
            (self.breed_period_combo, "Periode de ce breed. La selection met a jour le chemin mp/<faction>/<periode>/<breed>."),
            (self.breed_behavior_edit, "Comportement GoH du breed. Gardez soldier pour un fantassin standard."),
            (self.breed_skin_edit, "Skin utilise par le soldat. Choisissez une ressource du catalogue si possible."),
            (self.breed_portrait_edit, "Portrait affiche pour le soldat. La validation signale les portraits absents."),
            (self.breed_icon_edit, "Icone tactique du breed, par exemple rifle, mg, smg ou officer."),
            (self.breed_icon_priority, "Priorite d'affichage de l'icone tactique exportee dans icon_priority."),
            (self.breed_tags_edit, "Tags du breed separes par des espaces, par exemple soldier rifleman elite."),
            (self.breed_nationality_edit, "Nationalite du breed. Par defaut, utilisez celle de la faction."),
            (self.breed_helmet_edit, "Casque ou protection de tete a exporter dans le bloc armors/head."),
            (self.helmet_combo, "Liste des casques detectes dans set/stuff/head. Choisissez un casque puis appliquez-le au breed."),
            (self.breed_armor_edit, "Armure corporelle optionnelle a exporter dans le bloc armors/body."),
            (self.breed_perks_edit, "Perks supplementaires separes par des espaces. ability.inc est inclus automatiquement a l'export."),
            (self.breed_veterancy_edit, "Niveaux de veterancy separes par des espaces. Laissez vide pour veterancy_lvl_0."),
            (self.breed_in_hands, "Index de l'objet tenu en main dans l'inventaire exporte."),
            (self.weapon_category_combo, "Filtre le selecteur d'arme principale par categorie infanterie: SMG, Rifle, AT, lance-flammes, etc."),
            (self.weapon_source_combo, "Filtre le selecteur d'arme principale par source: Vanilla, mod personnel ou projet actuel."),
            (self.weapon_combo, "Choisissez une arme principale d'infanterie. Les canons de chars et armes montees sont exclus."),
            (self.ammo_search_edit, "Recherche dans les munitions reellement compatibles avec l'arme selectionnee."),
            (self.compatible_ammo_table, "Cochez les munitions a ajouter au breed et ajustez la quantite avant l'ajout."),
            (self.manual_ammo_edit, "Ajout avance: entrez une munition non detectee pour creer un lien manuel avec l'arme selectionnee."),
            (self.inventory_table, "Inventaire actuel du breed. Les munitions ajoutees gardent le lien avec leur arme."),
            (self.breed_preview, "Apercu en lecture seule du fichier .set qui sera genere pour ce breed."),
            (self.vehicle_filter, "Filtre les vehicules et canons par identifiant ou chemin."),
            (self.vehicle_show_technical, "Affiche aussi les variantes techniques ou detruites x/xx. Elles restent masquees par defaut."),
            (self.vehicle_catalog_table, "Selectionnez un vehicule Vanilla ou mod personnel a rendre disponible pour la faction."),
            (self.project_vehicle_table, "Vehicules deja ajoutes au projet, avec leur origine et leur mode d'utilisation."),
            (self.squad_list, "Selectionnez une squad du projet pour modifier ses membres et ses parametres."),
            (self.squad_id_edit, "Identifiant technique de la squad, utilise dans Multiplayer, doctrines et localisation."),
            (self.squad_name_edit, "Nom lisible de la squad pour les localisations."),
            (self.squad_period_combo, "Periode principale de disponibilite de la squad."),
            (self.squad_category_edit, "Categorie GoH, par exemple inf1, inf2, vehicles, tanks, empl ou doctrine."),
            (self.squad_min_stage, "Compatibilite ancien projet uniquement. Ignore par l'export escarmouche."),
            (self.squad_max_stage, "Compatibilite ancien projet uniquement. Ignore par l'export escarmouche."),
            (self.squad_cost, "Cout manuel de la squad. Laissez 0 si vous voulez seulement preparer la structure."),
            (self.member_breed_combo, "Breed a ajouter dans la squad selectionnee."),
            (self.member_role_filter_combo, "Filtre la liste des breeds par role detecte ou role genere automatiquement."),
            (self.member_count, "Nombre de soldats de ce breed dans la squad."),
            (self.squad_members_table, "Composition actuelle de la squad. Le nombre de types determine squad_withXtypes."),
            (self.squad_total_label, "Nombre total de soldats dans la squad selectionnee."),
            (self.squad_vehicle_combo, "Vehicule du projet a ajouter dans la squad selectionnee."),
            (self.squad_vehicles_table, "Vehicules et canons rattaches a la squad; ils sont exportes dans l'entree squad."),
            (self.squad_preview, "Apercu en lecture seule de l'entree squad GoH generee."),
            (self.mp_squad_combo, "Squad du projet a enregistrer dans le roster Multiplayer."),
            (self.mp_period_combo, "Periode Multiplayer ou cette entree sera exportee."),
            (self.mp_cost, "Cout Multiplayer de cette entree."),
            (self.mp_table, "Squads deja ajoutees au Multiplayer. La validation signale celles qui manquent."),
            (self.loc_table, "Editez les textes anglais et francais. Les contextes msgctxt suivent la structure GoH."),
            (self.validation_table, "Liste des erreurs, avertissements et informations. Double-cliquez une ligne pour ouvrir l'onglet concerne."),
            (self.export_files_list, "Selectionnez un fichier pour afficher son contenu genere."),
            (self.export_preview, "Apercu en lecture seule du fichier genere selectionne."),
        ]
        for widget, text in tips:
            _set_tip(widget, text)
        for combo in (
            self.output_mode_combo,
            self.bulk_period_combo,
            self.mod_faction_combo,
            self.import_faction_combo,
            self.import_period_combo,
            self.catalog_type,
            self.catalog_origin,
            self.catalog_category_override_combo,
            self.breed_period_combo,
            self.helmet_combo,
            self.weapon_category_combo,
            self.weapon_source_combo,
            self.weapon_combo,
            self.squad_period_combo,
            self.member_role_filter_combo,
            self.member_breed_combo,
            self.squad_vehicle_combo,
            self.mp_squad_combo,
            self.mp_period_combo,
        ):
            _make_searchable_combo(combo)
        for period, check in self.period_checks.items():
            _set_tip(check, f"Active la periode {period} pour les fichiers Multiplayer exportes.")
        _set_header_tips(
            self.compatible_ammo_table,
            [
                "Cochez pour ajouter cette munition au breed.",
                "Munition detectee compatible avec l'arme selectionnee.",
                "Source de la munition: Vanilla, mod personnel ou projet.",
                "Quantite a ajouter dans l'inventaire du breed.",
            ],
        )
        _set_header_tips(
            self.catalog_table,
            [
                "Identifiant technique de la ressource.",
                "Type detecte par le catalogue.",
                "Categorie stricte detectee ou corrigee manuellement.",
                "Origine et mod source.",
                "Nom de la source prioritaire.",
                "Chemin dans le dossier ou l'archive .pak.",
            ],
        )

    def _build_project_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        form = QFormLayout()
        self.goh_root_edit = QLineEdit()
        self.vanilla_extract_edit = QLineEdit()
        self.mods_root_edit = QLineEdit()
        self.project_resource_edit = QLineEdit()
        self.output_path_edit = QLineEdit()
        self.output_mode_combo = QComboBox()
        self.output_mode_combo.addItem("Creer un nouveau mod", "new_mod")
        self.output_mode_combo.addItem("Ajouter a un mod existant", "existing_mod")
        form.addRow("Dossier Gates of Hell", _with_browse(self.goh_root_edit, self._browse_goh_root))
        form.addRow("Vanilla extrait (optionnel)", _with_browse(self.vanilla_extract_edit, self._browse_vanilla_extract))
        form.addRow("Dossier des mods", _with_browse(self.mods_root_edit, self._browse_mods_root))
        form.addRow("Ressources du projet", _with_browse(self.project_resource_edit, self._browse_project_resource))
        form.addRow("Mode de sortie", self.output_mode_combo)
        form.addRow("Dossier de sortie", _with_browse(self.output_path_edit, self._browse_output))
        layout.addLayout(form)

        row = QHBoxLayout()
        self.mod_list = QListWidget()
        buttons = QVBoxLayout()
        add_mod = QPushButton("Ajouter un mod")
        add_mod.setToolTip("Ajoute un mod personnel comme bibliotheque de ressources.")
        add_mod.clicked.connect(self.add_mod_source)
        remove_mod = QPushButton("Retirer")
        remove_mod.setToolTip("Retire le mod selectionne de la liste des sources du projet.")
        remove_mod.clicked.connect(self.remove_mod_source)
        resume_mod = QPushButton("Reprendre mod sortie")
        resume_mod.setToolTip("Utilise le dossier de sortie comme mod existant: l'export ecrira dedans et le catalogue pourra importer ses factions deja presentes.")
        resume_mod.clicked.connect(self.use_output_as_mod_source)
        detect_steam = QPushButton("Detecter Steam")
        detect_steam.setToolTip("Recherche les installations Steam courantes de Gates of Hell et remplit le chemin trouve.")
        detect_steam.clicked.connect(self.detect_steam_installation)
        rescan = QPushButton("Reanalyser les ressources")
        rescan.setToolTip("Reconstruit le catalogue apres changement de dossier ou modification d'un mod.")
        rescan.clicked.connect(self.rescan_catalog)
        buttons.addWidget(add_mod)
        buttons.addWidget(remove_mod)
        buttons.addWidget(resume_mod)
        buttons.addWidget(detect_steam)
        buttons.addWidget(rescan)
        buttons.addStretch(1)
        row.addWidget(self.mod_list, 3)
        row.addLayout(buttons, 1)
        layout.addLayout(row)
        self.project_log = QTextEdit()
        self.project_log.setReadOnly(True)
        self.project_log.setPlaceholderText("Journal technique")
        self.scan_progress = QProgressBar()
        self.scan_progress.setRange(0, 1)
        self.scan_progress.setValue(0)
        self.scan_progress.setTextVisible(True)
        self.scan_progress.setFormat("Analyse inactive")
        self.scan_progress.setToolTip("Indique l'avancement de la reconstruction du catalogue de ressources.")
        layout.addWidget(self.scan_progress)
        layout.addWidget(self.project_log, 2)
        self.tabs.addTab(tab, "Projet")

    def _build_faction_tab(self) -> None:
        tab = QWidget()
        layout = QFormLayout(tab)
        self.faction_id_edit = QLineEdit()
        self.faction_tag_edit = QLineEdit()
        self.faction_name_edit = QLineEdit()
        self.nationality_edit = QLineEdit()
        self.side_edit = QLineEdit()
        self.description_edit = QTextEdit()
        self.color_edit = QLineEdit()
        color_button = QPushButton("Couleur")
        color_button.setToolTip("Ouvre un selecteur de couleur pour la faction.")
        color_button.clicked.connect(self._choose_color)
        self.icon_edit = QLineEdit()
        self.portraits_edit = QLineEdit()
        self.reference_faction_edit = QLineEdit()
        self.mod_faction_combo = QComboBox()
        self.mod_faction_combo.setEditable(True)
        choose_mod_button = QPushButton("Choisir mod existant")
        choose_mod_button.setToolTip("Selectionne un dossier de mod deja cree, l'ajoute comme source et cherche les factions qu'il contient.")
        choose_mod_button.clicked.connect(self.choose_existing_mod_for_faction)
        open_mod_faction_button = QPushButton("Ouvrir faction du mod")
        open_mod_faction_button.setToolTip("Remplace le projet courant par la faction choisie dans le mod, en gardant ses identifiants pour reexporter au meme endroit.")
        open_mod_faction_button.clicked.connect(self.open_selected_mod_faction)
        open_mod_row = QHBoxLayout()
        open_mod_row.addWidget(self.mod_faction_combo, 2)
        open_mod_row.addWidget(choose_mod_button)
        open_mod_row.addWidget(open_mod_faction_button)
        open_mod_widget = QWidget()
        open_mod_widget.setLayout(open_mod_row)
        self.import_faction_combo = QComboBox()
        self.import_faction_combo.setEditable(True)
        self.import_period_combo = QComboBox()
        self.import_period_combo.addItem("Toutes periodes", "")
        import_button = QPushButton("Importer faction du catalogue")
        import_button.setToolTip("Importe automatiquement les breeds et squads de la faction source detectee dans le catalogue.")
        import_button.clicked.connect(self.import_catalog_faction)
        self.import_faction_combo.currentTextChanged.connect(self._refresh_import_period_combo)
        import_row = QHBoxLayout()
        import_row.addWidget(self.import_faction_combo, 2)
        import_row.addWidget(self.import_period_combo, 1)
        import_row.addWidget(import_button)
        import_widget = QWidget()
        import_widget.setLayout(import_row)
        self.period_checks = {p: QCheckBox(p) for p in ("early", "mid", "late")}
        period_row = QHBoxLayout()
        for check in self.period_checks.values():
            period_row.addWidget(check)
        self.bulk_period_combo = QComboBox()
        self.bulk_period_combo.addItems(["early", "mid", "late"])
        apply_period = QPushButton("Appliquer periode a tout")
        apply_period.setToolTip("Applique la periode choisie a tous les breeds, vehicules, squads et entrees Multiplayer.")
        apply_period.clicked.connect(self.apply_period_to_all)
        period_row.addWidget(self.bulk_period_combo)
        period_row.addWidget(apply_period)
        period_widget = QWidget()
        period_widget.setLayout(period_row)
        layout.addRow("Identifiant interne *", self.faction_id_edit)
        layout.addRow("Tag court", self.faction_tag_edit)
        layout.addRow("Nom affiche *", self.faction_name_edit)
        layout.addRow("Nationalite", self.nationality_edit)
        layout.addRow("Cote jeu *", self.side_edit)
        layout.addRow("Periodes", period_widget)
        layout.addRow("Description", self.description_edit)
        layout.addRow("Couleur", _with_button(self.color_edit, color_button))
        layout.addRow("Icone", self.icon_edit)
        layout.addRow("Portraits", self.portraits_edit)
        layout.addRow("Faction Vanilla reference", self.reference_faction_edit)
        layout.addRow("Ouvrir faction existante", open_mod_widget)
        layout.addRow("Import catalogue", import_widget)
        save = QPushButton("Appliquer les champs faction")
        save.setToolTip("Copie les champs visibles dans le projet courant.")
        save.clicked.connect(self._sync_faction_from_ui)
        layout.addRow(save)
        self.tabs.addTab(tab, "Faction")

    def _build_weapon_pools_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        actions = QHBoxLayout()
        autofill = QPushButton("Auto remplir depuis la reference")
        autofill.setToolTip("Remplit les listes d'armes Early/Mid/Late avec des armes d'infanterie valides de la faction Vanilla de reference.")
        autofill.clicked.connect(self.autofill_weapon_pools)
        copy_early_mid = QPushButton("Copier Early vers Mid")
        copy_early_mid.setToolTip("Copie toutes les armes Early dans Mid pour accelerer une faction progressive.")
        copy_early_mid.clicked.connect(lambda: self.copy_weapon_pool("early", "mid"))
        copy_mid_late = QPushButton("Copier Mid vers Late")
        copy_mid_late.setToolTip("Copie toutes les armes Mid dans Late pour accelerer une faction progressive.")
        copy_mid_late.clicked.connect(lambda: self.copy_weapon_pool("mid", "late"))
        self.skirmish_recalc_costs = QCheckBox("Recalculer couts")
        self.skirmish_recalc_costs.setToolTip("Si coche, les couts automatiques remplacent aussi les anciens couts. Sinon les couts deja modifies sont conserves.")
        generate = QPushButton("Generer faction escarmouche")
        generate.setToolTip("Cree automatiquement breeds, squads, vehicules, doctrines, entrees Multiplayer et localisations depuis les armes selectionnees.")
        generate.clicked.connect(self.generate_skirmish_from_weapons)
        actions.addWidget(autofill)
        actions.addWidget(copy_early_mid)
        actions.addWidget(copy_mid_late)
        actions.addWidget(self.skirmish_recalc_costs)
        actions.addWidget(generate)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.weapon_pool_tabs = QTabWidget()
        self.weapon_pool_search: dict[str, QLineEdit] = {}
        self.weapon_pool_category: dict[str, QComboBox] = {}
        self.weapon_pool_available: dict[str, QTableWidget] = {}
        self.weapon_pool_selected: dict[str, QTableWidget] = {}
        for period in ("early", "mid", "late"):
            self.weapon_pool_tabs.addTab(self._build_weapon_pool_period_widget(period), period.capitalize())
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.weapon_pool_tabs)
        split.addWidget(self._build_vehicle_selection_widget())
        self.weapon_pool_preview = QTextEdit()
        self.weapon_pool_preview.setReadOnly(True)
        self.weapon_pool_preview.setToolTip("Resume des breeds, squads, vehicules et entrees Multiplayer qui seront generes par l'unique generateur escarmouche.")
        split.addWidget(self.weapon_pool_preview)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setStretchFactor(2, 1)
        layout.addWidget(split, 2)
        self.tabs.addTab(tab, "Escarmouche")

    def _build_weapon_pool_period_widget(self, period: str) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        filters = QHBoxLayout()
        search = QLineEdit()
        search.setPlaceholderText("Rechercher une arme")
        search.setToolTip("Filtre les armes disponibles par identifiant, categorie, periode, faction ou source.")
        category = QComboBox()
        for field_name in WEAPON_POOL_FIELDS:
            category.addItem(WEAPON_POOL_LABELS[field_name], field_name)
        category.setToolTip("Type d'arme a afficher et a ajouter dans la liste de la periode.")
        filters.addWidget(search, 2)
        filters.addWidget(category, 1)
        layout.addLayout(filters)
        tables = QSplitter(Qt.Horizontal)
        available = QTableWidget(0, 5)
        available.setHorizontalHeaderLabels(["Arme", "Categorie", "Periode", "Faction", "Source"])
        available.setSelectionBehavior(QAbstractItemView.SelectRows)
        available.setSelectionMode(QAbstractItemView.ExtendedSelection)
        available.setToolTip("Selectionnez une ou plusieurs armes puis cliquez Ajouter.")
        selected = QTableWidget(0, 2)
        selected.setHorizontalHeaderLabels(["Type", "Arme"])
        selected.setSelectionBehavior(QAbstractItemView.SelectRows)
        selected.setSelectionMode(QAbstractItemView.ExtendedSelection)
        selected.setToolTip("Armes deja retenues pour cette periode. Elles seront utilisees pour generer les breeds.")
        tables.addWidget(available)
        tables.addWidget(selected)
        tables.setStretchFactor(0, 2)
        tables.setStretchFactor(1, 1)
        layout.addWidget(tables)
        buttons = QHBoxLayout()
        add = QPushButton("Ajouter")
        add.setToolTip("Ajoute les armes selectionnees dans la categorie courante de cette periode.")
        add.clicked.connect(lambda: self.add_selected_weapons_to_pool(period))
        remove = QPushButton("Retirer")
        remove.setToolTip("Retire les lignes selectionnees de la liste d'armes de cette periode.")
        remove.clicked.connect(lambda: self.remove_selected_weapons_from_pool(period))
        buttons.addWidget(add)
        buttons.addWidget(remove)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        search.textChanged.connect(lambda _text: self._refresh_weapon_pool_tables())
        category.currentIndexChanged.connect(lambda _index: self._refresh_weapon_pool_tables())
        self.weapon_pool_search[period] = search
        self.weapon_pool_category[period] = category
        self.weapon_pool_available[period] = available
        self.weapon_pool_selected[period] = selected
        return widget

    def _build_catalog_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        filters = QHBoxLayout()
        self.catalog_search = QLineEdit()
        self.catalog_search.setPlaceholderText("Recherche nom, identifiant ou chemin")
        self.catalog_type = QComboBox()
        self.catalog_origin = QComboBox()
        self.catalog_category_override_combo = QComboBox()
        self.catalog_type.addItem("Tous les types", "")
        self.catalog_origin.addItem("Toutes origines", "")
        self.catalog_category_override_combo.addItems(
            ["Unknown/Unclassified", *INFANTRY_WEAPON_CATEGORIES, *EQUIPMENT_CATEGORIES]
        )
        for origin in ("Vanilla", "Mod personnel", "Cree dans le projet"):
            self.catalog_origin.addItem(origin, origin)
        self.catalog_search.textChanged.connect(self._refresh_catalog_table)
        self.catalog_type.currentIndexChanged.connect(self._refresh_catalog_table)
        self.catalog_origin.currentIndexChanged.connect(self._refresh_catalog_table)
        filters.addWidget(self.catalog_search, 3)
        filters.addWidget(self.catalog_type, 1)
        filters.addWidget(self.catalog_origin, 1)
        layout.addLayout(filters)
        category_row = QHBoxLayout()
        apply_category = QPushButton("Appliquer categorie")
        apply_category.setToolTip("Sauvegarde une correction manuelle de categorie pour la ressource catalogue selectionnee.")
        apply_category.clicked.connect(self.apply_catalog_category_override)
        category_row.addWidget(QLabel("Correction categorie"))
        category_row.addWidget(self.catalog_category_override_combo, 2)
        category_row.addWidget(apply_category)
        category_row.addStretch(1)
        layout.addLayout(category_row)
        split = QSplitter(Qt.Horizontal)
        self.catalog_table = QTableWidget(0, 6)
        self.catalog_table.setHorizontalHeaderLabels(["Identifiant", "Type", "Categorie", "Origine", "Source", "Chemin"])
        self.catalog_table.itemSelectionChanged.connect(self._show_catalog_details)
        self.catalog_details = QTextEdit()
        self.catalog_details.setReadOnly(True)
        split.addWidget(self.catalog_table)
        split.addWidget(self.catalog_details)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        layout.addWidget(split)
        self.tabs.addTab(tab, "Catalogue")

    def _build_breeds_tab(self) -> None:
        tab = QWidget()
        outer = QHBoxLayout(tab)
        left = QVBoxLayout()
        self.breed_list = QListWidget()
        self.breed_list.currentRowChanged.connect(self._load_breed_row)
        add = QPushButton("Nouveau breed")
        add.setToolTip("Cree un breed vide avec des valeurs par defaut basees sur la faction.")
        add.clicked.connect(self.add_breed)
        remove_breed = QPushButton("Retirer breed")
        remove_breed.setToolTip("Retire le breed selectionne du projet et des squads qui l'utilisent.")
        remove_breed.clicked.connect(self.remove_current_breed)
        duplicate = QPushButton("Dupliquer depuis catalogue")
        duplicate.setToolTip("Copie le breed selectionne dans le catalogue sans modifier la ressource originale.")
        duplicate.clicked.connect(self.duplicate_catalog_breed)
        left.addWidget(self.breed_list)
        left.addWidget(add)
        left.addWidget(remove_breed)
        left.addWidget(duplicate)
        outer.addLayout(left, 1)

        right = QVBoxLayout()
        form = QFormLayout()
        self.breed_id_edit = QLineEdit()
        self.breed_path_edit = QLineEdit()
        self.breed_period_combo = QComboBox()
        self.breed_behavior_edit = QLineEdit()
        self.breed_skin_edit = QLineEdit()
        self.breed_portrait_edit = QLineEdit()
        self.breed_icon_edit = QLineEdit()
        self.breed_icon_priority = QSpinBox()
        self.breed_icon_priority.setRange(-99, 999)
        self.breed_tags_edit = QLineEdit()
        self.breed_nationality_edit = QLineEdit()
        self.breed_helmet_edit = QLineEdit()
        self.helmet_combo = QComboBox()
        apply_helmet = QPushButton("Appliquer casque")
        apply_helmet.setToolTip("Copie le casque selectionne dans le champ Casque du breed courant.")
        apply_helmet.clicked.connect(self.apply_selected_helmet)
        self.breed_armor_edit = QLineEdit()
        self.breed_perks_edit = QLineEdit()
        self.breed_veterancy_edit = QLineEdit()
        self.breed_in_hands = QSpinBox()
        self.breed_in_hands.setRange(0, 99)
        form.addRow("Identifiant *", self.breed_id_edit)
        form.addRow("Chemin set/breed *", self.breed_path_edit)
        form.addRow("Periode breed", self.breed_period_combo)
        form.addRow("Comportement", self.breed_behavior_edit)
        form.addRow("Skin", self.breed_skin_edit)
        form.addRow("Portrait", self.breed_portrait_edit)
        form.addRow("Icone", self.breed_icon_edit)
        form.addRow("Priorite icone", self.breed_icon_priority)
        form.addRow("Tags", self.breed_tags_edit)
        form.addRow("Nationalite", self.breed_nationality_edit)
        form.addRow("Casque", self.breed_helmet_edit)
        form.addRow("Liste casques", _with_button(self.helmet_combo, apply_helmet))
        form.addRow("Armure", self.breed_armor_edit)
        form.addRow("Perks", self.breed_perks_edit)
        form.addRow("Veterancy", self.breed_veterancy_edit)
        form.addRow("Objet en main", self.breed_in_hands)
        right.addLayout(form)
        weapon_filter_row = QHBoxLayout()
        self.weapon_category_combo = QComboBox()
        self.weapon_source_combo = QComboBox()
        self.weapon_category_combo.addItem("Toutes armes infanterie", "")
        for category in INFANTRY_WEAPON_CATEGORIES:
            if category != "Unknown/Unclassified":
                self.weapon_category_combo.addItem(category, category)
        self.weapon_source_combo.addItem("Toutes sources", "")
        for origin in ("Vanilla", "Mod personnel", "Cree dans le projet"):
            self.weapon_source_combo.addItem(origin, origin)
        self.weapon_category_combo.currentIndexChanged.connect(self._refresh_resource_combos)
        self.weapon_source_combo.currentIndexChanged.connect(self._refresh_resource_combos)
        weapon_filter_row.addWidget(QLabel("Categorie arme"))
        weapon_filter_row.addWidget(self.weapon_category_combo, 2)
        weapon_filter_row.addWidget(QLabel("Source"))
        weapon_filter_row.addWidget(self.weapon_source_combo, 1)
        right.addLayout(weapon_filter_row)
        weapon_row = QHBoxLayout()
        self.weapon_combo = QComboBox()
        self.weapon_combo.currentIndexChanged.connect(self._refresh_ammo_for_weapon)
        add_weapon = QPushButton("Ajouter l'arme")
        add_weapon.setToolTip("Ajoute l'arme selectionnee a l'inventaire du breed courant.")
        add_weapon.clicked.connect(self.add_weapon_to_breed)
        weapon_row.addWidget(QLabel("Arme"))
        weapon_row.addWidget(self.weapon_combo, 3)
        weapon_row.addWidget(add_weapon)
        right.addLayout(weapon_row)
        self.ammo_search_edit = QLineEdit()
        self.ammo_search_edit.setPlaceholderText("Rechercher dans les munitions compatibles")
        self.ammo_search_edit.textChanged.connect(self._refresh_ammo_for_weapon)
        right.addWidget(self.ammo_search_edit)
        self.compatible_ammo_table = QTableWidget(0, 4)
        self.compatible_ammo_table.setHorizontalHeaderLabels(["Choix", "Munition compatible", "Origine", "Quantite"])
        add_ammo = QPushButton("Ajouter les munitions cochees")
        add_ammo.setToolTip("Ajoute au breed les munitions cochees avec les quantites indiquees.")
        add_ammo.clicked.connect(self.add_checked_ammo_to_breed)
        right.addWidget(self.compatible_ammo_table)
        right.addWidget(add_ammo)
        manual_row = QHBoxLayout()
        self.manual_ammo_edit = QLineEdit()
        self.manual_ammo_edit.setPlaceholderText("Lien manuel avance: identifiant de munition")
        manual_button = QPushButton("Ajouter lien manuel")
        manual_button.setToolTip("Cree un lien arme-munition manuel quand la compatibilite n'est pas detectee.")
        manual_button.clicked.connect(self.add_manual_ammo_link)
        manual_row.addWidget(self.manual_ammo_edit)
        manual_row.addWidget(manual_button)
        right.addLayout(manual_row)
        self.inventory_table = QTableWidget(0, 4)
        self.inventory_table.setHorizontalHeaderLabels(["Objet", "Type", "Quantite", "Compatible avec"])
        right.addWidget(QLabel("Inventaire du breed"))
        right.addWidget(self.inventory_table)
        add_catalog_item = QPushButton("Ajouter selection catalogue")
        add_catalog_item.setToolTip("Ajoute au breed courant la ressource selectionnee dans l'onglet Catalogue.")
        add_catalog_item.clicked.connect(self.add_catalog_resource_to_breed)
        apply_catalog_field = QPushButton("Utiliser selection comme champ")
        apply_catalog_field.setToolTip("Applique la ressource catalogue selectionnee au champ adapte: skin, portrait, icone, casque, armure ou perk.")
        apply_catalog_field.clicked.connect(self.apply_catalog_resource_to_breed_fields)
        remove_inventory = QPushButton("Retirer ligne inventaire")
        remove_inventory.setToolTip("Retire l'objet selectionne de l'inventaire du breed courant.")
        remove_inventory.clicked.connect(self.remove_inventory_row)
        right.addWidget(add_catalog_item)
        right.addWidget(apply_catalog_field)
        right.addWidget(remove_inventory)
        save = QPushButton("Enregistrer le breed")
        save.setToolTip("Enregistre les champs visibles dans le breed selectionne.")
        save.clicked.connect(self.save_current_breed)
        right.addWidget(save)
        self.breed_preview = QTextEdit()
        self.breed_preview.setReadOnly(True)
        right.addWidget(self.breed_preview, 2)
        outer.addLayout(right, 3)
        self.tabs.addTab(tab, "Breeds")

    def _build_vehicle_selection_widget(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        row = QHBoxLayout()
        self.vehicle_filter = QLineEdit()
        self.vehicle_filter.setPlaceholderText("Filtrer vehicules et canons")
        self.vehicle_filter.textChanged.connect(self._refresh_vehicle_tables)
        self.vehicle_show_technical = QCheckBox("Afficher variantes techniques/detruites")
        self.vehicle_show_technical.stateChanged.connect(self._refresh_vehicle_tables)
        add = QPushButton("Ajouter a la faction")
        add.setToolTip("Ajoute le vehicule selectionne au projet de faction.")
        add.clicked.connect(self.add_vehicle_selection)
        dependency_mode = QPushButton("Mode dependance")
        dependency_mode.setToolTip("Le vehicule reste une dependance externe: le mod source doit rester actif dans GoH.")
        dependency_mode.clicked.connect(lambda: self.set_selected_vehicle_mode("dependency"))
        integrate_mode = QPushButton("Mode integrer")
        integrate_mode.setToolTip("Copie le dossier du vehicule et ses dependances detectees dans le mod exporte.")
        integrate_mode.clicked.connect(lambda: self.set_selected_vehicle_mode("integrate"))
        save_vehicles = QPushButton("Enregistrer lignes")
        save_vehicles.setToolTip("Sauvegarde les champs edites dans la table des vehicules du projet.")
        save_vehicles.clicked.connect(self.sync_vehicle_table)
        remove_vehicle = QPushButton("Retirer")
        remove_vehicle.setToolTip("Retire le vehicule selectionne de la faction.")
        remove_vehicle.clicked.connect(self.remove_vehicle_selection)
        row.addWidget(self.vehicle_filter)
        row.addWidget(self.vehicle_show_technical)
        row.addWidget(add)
        row.addWidget(dependency_mode)
        row.addWidget(integrate_mode)
        row.addWidget(save_vehicles)
        row.addWidget(remove_vehicle)
        layout.addLayout(row)
        split = QSplitter(Qt.Vertical)
        self.vehicle_catalog_table = QTableWidget(0, 6)
        self.vehicle_catalog_table.setHorizontalHeaderLabels(["Identifiant", "Origine", "Categorie", "Equipage", "Jouable", "Chemin"])
        self.project_vehicle_table = QTableWidget(0, 11)
        self.project_vehicle_table.setHorizontalHeaderLabels(["Identifiant", "Source", "Mode", "Categorie", "Periode", "Role", "Cout", "Niveau", "Equipage", "Commandant", "Passagers"])
        split.addWidget(self.vehicle_catalog_table)
        split.addWidget(self.project_vehicle_table)
        layout.addWidget(split)
        return tab

    def _build_vehicles_tab(self) -> None:
        self.tabs.addTab(self._build_vehicle_selection_widget(), "Vehicules et canons")

    def _build_squads_tab(self) -> None:
        tab = QWidget()
        outer = QHBoxLayout(tab)
        left = QVBoxLayout()
        self.squad_list = QListWidget()
        self.squad_list.currentRowChanged.connect(self._load_squad_row)
        add = QPushButton("Nouvelle squad")
        add.setToolTip("Cree une squad vide dans le projet.")
        add.clicked.connect(self.add_squad)
        duplicate = QPushButton("Dupliquer squad")
        duplicate.setToolTip("Cree une copie editable de la squad selectionnee.")
        duplicate.clicked.connect(self.duplicate_current_squad)
        remove = QPushButton("Retirer squad")
        remove.setToolTip("Retire la squad selectionnee du projet, du roster et de la recherche.")
        remove.clicked.connect(self.remove_current_squad)
        left.addWidget(self.squad_list)
        left.addWidget(add)
        left.addWidget(duplicate)
        left.addWidget(remove)
        outer.addLayout(left, 1)
        right = QVBoxLayout()
        form = QFormLayout()
        self.squad_id_edit = QLineEdit()
        self.squad_name_edit = QLineEdit()
        self.squad_period_combo = QComboBox()
        self.squad_period_combo.addItems(["early", "mid", "late"])
        self.squad_category_edit = QLineEdit("inf1")
        self.squad_min_stage = QSpinBox()
        self.squad_min_stage.setRange(1, 99)
        self.squad_max_stage = QSpinBox()
        self.squad_max_stage.setRange(1, 99)
        self.squad_cost = QSpinBox()
        self.squad_cost.setRange(0, 99999)
        form.addRow("Identifiant *", self.squad_id_edit)
        form.addRow("Nom affiche", self.squad_name_edit)
        form.addRow("Periode", self.squad_period_combo)
        form.addRow("Categorie", self.squad_category_edit)
        form.addRow("Stage min", self.squad_min_stage)
        form.addRow("Stage max", self.squad_max_stage)
        form.addRow("Cout", self.squad_cost)
        right.addLayout(form)
        member_row = QHBoxLayout()
        self.member_breed_combo = QComboBox()
        self.member_role_filter_combo = QComboBox()
        self.member_role_filter_combo.addItem("Tous roles", "")
        self.member_role_filter_combo.currentIndexChanged.connect(self._refresh_resource_combos)
        self.member_count = QSpinBox()
        self.member_count.setRange(1, 30)
        add_member = QPushButton("Ajouter breed")
        add_member.setToolTip("Ajoute le breed choisi a la squad avec le nombre indique.")
        add_member.clicked.connect(self.add_member_to_squad)
        remove_member = QPushButton("Retirer breed")
        remove_member.setToolTip("Retire de la squad le breed selectionne dans la table.")
        remove_member.clicked.connect(self.remove_member_from_squad)
        duplicate_member = QPushButton("Dupliquer ligne")
        duplicate_member.setToolTip("Duplique le membre selectionne pour avoir deux lignes du meme role avec des quantites differentes.")
        duplicate_member.clicked.connect(self.duplicate_selected_squad_member)
        move_up = QPushButton("Monter")
        move_up.setToolTip("Remonte la ligne selectionnee dans l'ordre exporte.")
        move_up.clicked.connect(lambda: self.move_selected_squad_member(-1))
        move_down = QPushButton("Descendre")
        move_down.setToolTip("Descend la ligne selectionnee dans l'ordre exporte.")
        move_down.clicked.connect(lambda: self.move_selected_squad_member(1))
        member_row.addWidget(self.member_role_filter_combo)
        member_row.addWidget(self.member_breed_combo, 2)
        member_row.addWidget(self.member_count)
        member_row.addWidget(add_member)
        member_row.addWidget(remove_member)
        member_row.addWidget(duplicate_member)
        member_row.addWidget(move_up)
        member_row.addWidget(move_down)
        right.addLayout(member_row)
        self.squad_members_table = QTableWidget(0, 2)
        self.squad_members_table.setHorizontalHeaderLabels(["Breed", "Nombre"])
        right.addWidget(self.squad_members_table)
        self.squad_total_label = QLabel("Total soldats: 0")
        right.addWidget(self.squad_total_label)
        vehicle_row = QHBoxLayout()
        self.squad_vehicle_combo = QComboBox()
        add_vehicle = QPushButton("Ajouter vehicule")
        add_vehicle.setToolTip("Ajoute un vehicule du projet a la squad selectionnee.")
        add_vehicle.clicked.connect(self.add_vehicle_to_squad)
        remove_vehicle = QPushButton("Retirer vehicule")
        remove_vehicle.setToolTip("Retire de la squad le vehicule selectionne dans la table.")
        remove_vehicle.clicked.connect(self.remove_vehicle_from_squad)
        vehicle_row.addWidget(self.squad_vehicle_combo, 3)
        vehicle_row.addWidget(add_vehicle)
        vehicle_row.addWidget(remove_vehicle)
        right.addLayout(vehicle_row)
        self.squad_vehicles_table = QTableWidget(0, 1)
        self.squad_vehicles_table.setHorizontalHeaderLabels(["Vehicule"])
        right.addWidget(self.squad_vehicles_table)
        save = QPushButton("Enregistrer la squad")
        save.setToolTip("Enregistre les champs visibles dans la squad selectionnee.")
        save.clicked.connect(self.save_current_squad)
        right.addWidget(save)
        self.squad_preview = QTextEdit()
        self.squad_preview.setReadOnly(True)
        right.addWidget(self.squad_preview, 2)
        outer.addLayout(right, 3)
        self.tabs.addTab(tab, "Squads")

    def _build_multiplayer_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        row = QHBoxLayout()
        self.mp_squad_combo = QComboBox()
        self.mp_period_combo = QComboBox()
        self.mp_period_combo.addItems(["early", "mid", "late"])
        self.mp_cost = QSpinBox()
        self.mp_cost.setRange(0, 99999)
        add = QPushButton("Ajouter au Multiplayer")
        add.setToolTip("Inscrit la squad selectionnee dans les fichiers Multiplayer exportes.")
        add.clicked.connect(self.add_mp_entry)
        save = QPushButton("Enregistrer lignes")
        save.setToolTip("Sauvegarde les champs edites dans la table Multiplayer.")
        save.clicked.connect(self.sync_mp_table)
        remove = QPushButton("Retirer entree")
        remove.setToolTip("Retire l'entree Multiplayer selectionnee.")
        remove.clicked.connect(self.remove_mp_entry)
        row.addWidget(self.mp_squad_combo)
        row.addWidget(self.mp_period_combo)
        row.addWidget(QLabel("Cout"))
        row.addWidget(self.mp_cost)
        row.addWidget(add)
        row.addWidget(save)
        row.addWidget(remove)
        layout.addLayout(row)
        self.mp_table = QTableWidget(0, 5)
        self.mp_table.setHorizontalHeaderLabels(["Squad", "Categorie", "Periode", "Cout", "Niveau"])
        layout.addWidget(self.mp_table)
        self.tabs.addTab(tab, "Multiplayer")

    def _build_doctrines_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        row = QHBoxLayout()
        add = QPushButton("Ajouter doctrine")
        add.setToolTip("Ajoute une doctrine editable pour le lobby escarmouche.")
        add.clicked.connect(self.add_doctrine)
        duplicate = QPushButton("Dupliquer doctrine")
        duplicate.setToolTip("Copie la doctrine selectionnee pour partir d'une base existante.")
        duplicate.clicked.connect(self.duplicate_doctrine)
        save = QPushButton("Enregistrer doctrines")
        save.setToolTip("Sauvegarde la table des doctrines dans le projet.")
        save.clicked.connect(self.sync_doctrine_table)
        remove = QPushButton("Retirer doctrine")
        remove.setToolTip("Retire la doctrine selectionnee. Les squads ne sont pas supprimees.")
        remove.clicked.connect(self.remove_doctrine)
        row.addWidget(add)
        row.addWidget(duplicate)
        row.addWidget(save)
        row.addWidget(remove)
        row.addStretch(1)
        layout.addLayout(row)
        self.doctrine_table = QTableWidget(0, 8)
        self.doctrine_table.setHorizontalHeaderLabels(["Id", "Nom", "Description", "Icone", "Periodes", "Categories", "Squads", "Exclusives"])
        self.doctrine_table.setToolTip("Separez les periodes, categories et squads par des espaces. Les squads references sont validees avant export.")
        layout.addWidget(self.doctrine_table)
        self.tabs.addTab(tab, "Doctrines")

    def _build_conquest_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        row = QHBoxLayout()
        self.cq_squad_combo = QComboBox()
        self.cq_period_combo = QComboBox()
        self.cq_period_combo.addItems(["early", "mid", "late"])
        self.cq_min_stage = QSpinBox()
        self.cq_min_stage.setRange(1, 99)
        self.cq_max_stage = QSpinBox()
        self.cq_max_stage.setRange(1, 99)
        self.cq_max_stage.setValue(99)
        add = QPushButton("Ajouter au Conquest")
        add.setToolTip("Inscrit la squad selectionnee dans les fichiers Conquest exportes.")
        add.clicked.connect(self.add_cq_entry)
        save = QPushButton("Enregistrer lignes")
        save.setToolTip("Sauvegarde les champs edites dans la table Conquest.")
        save.clicked.connect(self.sync_cq_table)
        remove = QPushButton("Retirer entree")
        remove.setToolTip("Retire l'entree Conquest selectionnee.")
        remove.clicked.connect(self.remove_cq_entry)
        row.addWidget(self.cq_squad_combo)
        row.addWidget(self.cq_period_combo)
        row.addWidget(QLabel("Stages"))
        row.addWidget(self.cq_min_stage)
        row.addWidget(self.cq_max_stage)
        row.addWidget(add)
        row.addWidget(save)
        row.addWidget(remove)
        layout.addLayout(row)
        self.cq_table = QTableWidget(0, 5)
        self.cq_table.setHorizontalHeaderLabels(["Squad", "Categorie", "Periode", "Min", "Max"])
        layout.addWidget(self.cq_table)
        self.tabs.addTab(tab, "Conquest")

    def _build_research_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        form = QHBoxLayout()
        self.research_unlock_combo = QComboBox()
        self.research_cost = QSpinBox()
        self.research_cost.setRange(0, 99)
        self.research_cost.setValue(1)
        self.research_prereq_edit = QLineEdit()
        self.research_prereq_edit.setPlaceholderText("Prerequis separes par des espaces")
        add = QPushButton("Ajouter noeud")
        add.setToolTip("Ajoute un noeud dans l'arbre de recherche pour debloquer l'unite choisie.")
        add.clicked.connect(self.add_research_node)
        save = QPushButton("Enregistrer arbre")
        save.setToolTip("Sauvegarde les couts, prerequis et positions edites dans la table de recherche.")
        save.clicked.connect(self.sync_research_table)
        remove = QPushButton("Retirer noeud")
        remove.setToolTip("Retire le noeud selectionne dans la scene ou dans la table.")
        remove.clicked.connect(self.remove_research_node)
        link = QPushButton("Lier selection")
        link.setToolTip("Selectionnez deux noeuds dans la scene: le plus a gauche devient le prerequis du plus a droite.")
        link.clicked.connect(self.link_selected_research_nodes)
        unlink = QPushButton("Retirer lien")
        unlink.setToolTip("Selectionnez deux noeuds dans la scene pour retirer le lien qui existe entre eux.")
        unlink.clicked.connect(self.unlink_selected_research_nodes)
        form.addWidget(self.research_unlock_combo)
        form.addWidget(QLabel("Cout"))
        form.addWidget(self.research_cost)
        form.addWidget(self.research_prereq_edit, 2)
        form.addWidget(add)
        form.addWidget(save)
        form.addWidget(remove)
        form.addWidget(link)
        form.addWidget(unlink)
        layout.addLayout(form)
        self.research_scene = QGraphicsScene()
        self.research_view = QGraphicsView(self.research_scene)
        self.research_table = QTableWidget(0, 6)
        self.research_table.setHorizontalHeaderLabels(["Noeud", "Unlock", "Cout", "Prerequis", "X", "Y"])
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.research_view)
        split.addWidget(self.research_table)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        layout.addWidget(split)
        self.tabs.addTab(tab, "Arbre de recherche")

    def _build_localization_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        buttons = QHBoxLayout()
        regen = QPushButton("Generer les entrees manquantes")
        regen.setToolTip("Ajoute automatiquement les contextes de localisation manquants pour faction, breeds et squads.")
        regen.clicked.connect(self.regenerate_localization)
        save = QPushButton("Enregistrer les localisations")
        save.setToolTip("Copie les textes du tableau dans le projet courant.")
        save.clicked.connect(self.save_localization_table)
        buttons.addWidget(regen)
        buttons.addWidget(save)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.loc_table = QTableWidget(0, 3)
        self.loc_table.setHorizontalHeaderLabels(["msgctxt", "Anglais", "Francais"])
        layout.addWidget(self.loc_table)
        self.tabs.addTab(tab, "Localisation")

    def _build_validation_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        row = QHBoxLayout()
        validate = QPushButton("Valider")
        validate.setToolTip("Analyse le projet et affiche les erreurs bloquantes, avertissements et informations.")
        validate.clicked.connect(self.run_validation)
        preview = QPushButton("Apercu des fichiers")
        preview.setToolTip("Genere un apercu en lecture seule des fichiers qui seront exportes.")
        preview.clicked.connect(self.refresh_export_preview)
        export = QPushButton("Exporter")
        export.setToolTip("Ecrit les fichiers dans le dossier de sortie apres validation.")
        export.clicked.connect(self.export_current_project)
        open_backup = QPushButton("Ouvrir sauvegarde")
        open_backup.setToolTip("Ouvre le dernier dossier de sauvegarde cree lors d'un export.")
        open_backup.clicked.connect(self.open_last_backup)
        row.addWidget(validate)
        row.addWidget(preview)
        row.addWidget(export)
        row.addWidget(open_backup)
        row.addStretch(1)
        layout.addLayout(row)
        self.validation_table = QTableWidget(0, 4)
        self.validation_table.setHorizontalHeaderLabels(["Severite", "Code", "Message", "Onglet"])
        self.validation_table.cellDoubleClicked.connect(self.open_validation_issue)
        layout.addWidget(self.validation_table, 2)
        self.export_files_list = QListWidget()
        self.export_files_list.currentRowChanged.connect(self._show_export_file)
        self.export_preview = QTextEdit()
        self.export_preview.setReadOnly(True)
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.export_files_list)
        split.addWidget(self.export_preview)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 3)
        layout.addWidget(split, 3)
        self.tabs.addTab(tab, "Validation et export")

    def new_project(self) -> None:
        self.project = FactionProject()
        apply_settings_to_sources(self.app_settings, self.project.sources)
        self.project_path = None
        self.catalog = None
        self.last_backup_dir = None
        self._undo_stack.clear()
        self.is_dirty = False
        self._refresh_all()
        self._update_title()

    def open_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Ouvrir un projet", "", "GoH Faction (*.gohfaction.json);;JSON (*.json)")
        if not path:
            return
        self.project = load_project(path)
        apply_settings_to_sources(self.app_settings, self.project.sources)
        self.project_path = Path(path)
        self.last_backup_dir = None
        self._undo_stack.clear()
        self.is_dirty = False
        self._remember_settings()
        self._refresh_all()
        self._update_title()

    def close_project(self) -> None:
        self.project = FactionProject()
        apply_settings_to_sources(self.app_settings, self.project.sources)
        self.project_path = None
        self.catalog = None
        self.last_backup_dir = None
        self._undo_stack.clear()
        self.is_dirty = False
        self._refresh_all()
        self._update_title()
        self._log("Projet ferme.")

    def save_project(self) -> None:
        self._sync_all_from_ui()
        if not self.project_path:
            self.save_project_as()
            return
        save_project(self.project, self.project_path)
        self._remember_settings()
        self.is_dirty = False
        self._update_title()
        self._log(f"Projet enregistre: {self.project_path}")

    def save_project_as(self) -> None:
        self._sync_all_from_ui()
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer sous", f"{self.project.faction.faction_id}.gohfaction.json", "GoH Faction (*.gohfaction.json)")
        if not path:
            return
        self.project_path = Path(path)
        save_project(self.project, self.project_path)
        self._remember_settings()
        self.is_dirty = False
        self._update_title()
        self._log(f"Projet enregistre: {self.project_path}")

    def rescan_catalog(self) -> None:
        self._sync_all_from_ui()
        self.scan_progress.setRange(0, 0)
        self.scan_progress.setFormat("Analyse en cours...")
        QApplication.processEvents()
        mods = self.project.sources.personal_mods
        completed = False
        try:
            resolver = SourceResolver.from_roots(
                goh_root=self.project.sources.goh_root,
                vanilla_extracted_root=self.project.sources.vanilla_extracted_root,
                personal_mods=mods,
                project_root=self.project.sources.project_resource_root,
                progress=self._log,
            )
            self.catalog = build_catalog(resolver, self.project, include_raw=False)
            self._remember_settings()
            self._log(f"Catalogue reconstruit: {self.catalog.source_count} fichiers, {len(self.catalog.all_items())} ressources.")
            self._refresh_catalog_table()
            self._refresh_resource_combos()
            self._refresh_vehicle_tables()
            self._refresh_open_mod_faction_combo()
            self.scan_progress.setFormat("Analyse terminee")
            completed = True
        finally:
            self.scan_progress.setRange(0, 1)
            self.scan_progress.setValue(1 if completed else 0)

    def export_current_project(self) -> None:
        self._sync_all_from_ui()
        output = self.project.sources.output_path or self.output_path_edit.text().strip()
        if not output:
            output = QFileDialog.getExistingDirectory(self, "Dossier de sortie")
            if not output:
                return
            self.project.sources.output_path = output
            self.output_path_edit.setText(output)
        issues = validate_project(self.project, self.catalog)
        blocking = [i for i in issues if i.severity == "erreur"]
        if blocking:
            self.run_validation()
            QMessageBox.warning(self, "Export bloque", "Corrigez les erreurs bloquantes avant l'export.")
            return
        result = export_project(self.project, output, self.catalog)
        self._remember_settings()
        self.last_backup_dir = result.backup_dir
        backup_text = f"\nSauvegarde: {result.backup_dir}" if result.backup_dir else ""
        QMessageBox.information(self, "Export termine", f"{len(result.files_written)} fichiers ecrits.{backup_text}")
        self._log(f"Export termine vers {output}")

    def open_last_backup(self) -> None:
        if not self.last_backup_dir or not self.last_backup_dir.exists():
            QMessageBox.information(self, "Sauvegarde", "Aucun dossier de sauvegarde disponible pour le dernier export.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last_backup_dir)))

    def _sync_all_from_ui(self, mark_dirty: bool = False) -> None:
        self._sync_sources_from_ui()
        self._sync_faction_from_ui()
        self._sync_weapon_pool_tables()
        self.save_current_breed(silent=True)
        self._sync_vehicle_table()
        self.save_current_squad(silent=True)
        self._sync_mp_table()
        self._sync_doctrine_table()
        if hasattr(self, "cq_table"):
            self._sync_cq_table()
        self._sync_research_positions_from_scene()
        self._sync_research_table()
        self.save_localization_table()
        if mark_dirty:
            self._project_changed("Modifications synchronisees depuis l'interface.")

    def _sync_sources_from_ui(self) -> None:
        src = self.project.sources
        src.goh_root = self.goh_root_edit.text().strip()
        src.vanilla_extracted_root = self.vanilla_extract_edit.text().strip()
        src.mods_root = self.mods_root_edit.text().strip()
        src.project_resource_root = self.project_resource_edit.text().strip()
        src.output_path = self.output_path_edit.text().strip()
        src.output_mode = self.output_mode_combo.currentData()
        for row, mod in enumerate(src.personal_mods):
            item = self.mod_list.item(row)
            if item:
                mod.enabled = item.checkState() == Qt.Checked

    def _sync_faction_from_ui(self) -> None:
        faction = self.project.faction
        faction.faction_id = self.faction_id_edit.text().strip()
        faction.tag = self.faction_tag_edit.text().strip()
        faction.display_name = self.faction_name_edit.text().strip()
        faction.nationality = self.nationality_edit.text().strip()
        faction.side = self.side_edit.text().strip()
        faction.periods = [p for p, cb in self.period_checks.items() if cb.isChecked()]
        faction.description = self.description_edit.toPlainText()
        faction.color = self.color_edit.text().strip()
        faction.icon = self.icon_edit.text().strip()
        faction.portraits = [p.strip() for p in self.portraits_edit.text().split(",") if p.strip()]
        faction.reference_faction = self.reference_faction_edit.text().strip()
        self._refresh_resource_combos()

    def _sync_weapon_pool_tables(self) -> None:
        if not hasattr(self, "weapon_pool_selected"):
            return
        pools = {pool.period: pool for pool in ensure_weapon_pools(self.project)}
        for period, table in self.weapon_pool_selected.items():
            pool = pools.get(period)
            if not pool:
                continue
            values = {field_name: [] for field_name in WEAPON_POOL_FIELDS}
            for row in range(table.rowCount()):
                field_item = table.item(row, 0)
                weapon_item = table.item(row, 1)
                if not field_item or not weapon_item:
                    continue
                field_name = field_item.data(Qt.UserRole) or field_item.text()
                weapon_id = weapon_item.text().strip()
                if field_name in values and weapon_id and weapon_id not in values[field_name]:
                    values[field_name].append(weapon_id)
            for field_name, field_values in values.items():
                setattr(pool, field_name, field_values)

    def apply_period_to_all(self) -> None:
        self._sync_all_from_ui(mark_dirty=False)
        period = self.bulk_period_combo.currentText().strip()
        if not period:
            return
        self._push_undo()
        apply_period_to_project(self.project, period)
        self._refresh_all()
        self._project_changed(f"Periode appliquee a tout le projet: {period}")

    def import_catalog_faction(self) -> None:
        if not self.catalog:
            QMessageBox.information(self, "Import catalogue", "Reanalysez les ressources avant d'importer une faction.")
            return
        source_faction = _combo_filter_value(self.import_faction_combo, {"Selectionner faction"})
        selected_period = _combo_filter_value(self.import_period_combo, {"Toutes periodes"})
        self._sync_faction_from_ui()
        if not source_faction:
            source_faction = self.project.faction.reference_faction or self.project.faction.side
        if not source_faction:
            QMessageBox.information(self, "Import catalogue", "Choisissez une faction source a importer.")
            return
        periods = [selected_period] if selected_period else None
        self._push_undo()
        result = import_faction_from_catalog(self.project, self.catalog, source_faction, periods)
        derive_weapon_pools_from_breeds(self.project, self.catalog, clear=False)
        if result.total_created == 0:
            QMessageBox.information(
                self,
                "Import catalogue",
                "Aucun nouvel element importe. La faction est peut-etre deja presente ou absente du catalogue.",
            )
            return
        self._refresh_breed_list()
        self._refresh_squad_list()
        self._refresh_weapon_pool_tables()
        self._refresh_vehicle_tables()
        self._refresh_squad_vehicles_table()
        self._refresh_mp_table()
        self._refresh_doctrine_table()
        if hasattr(self, "cq_table"):
            self._refresh_cq_table()
        if hasattr(self, "research_scene"):
            self._refresh_research_scene()
        self.regenerate_localization()
        self._refresh_resource_combos()
        message = (
            f"Import {source_faction}: {len(result.breeds)} breeds, {len(result.squads)} squads, "
            f"{len(result.multiplayer)} MP, "
            f"{len(result.vehicles)} vehicules, {len(result.doctrines)} doctrines."
        )
        self._log(message)
        for warning in result.warnings[:10]:
            self._log(f"Import catalogue: {warning}")
        QMessageBox.information(self, "Import catalogue", message)
        self._project_changed()

    def choose_existing_mod_for_faction(self) -> None:
        self._sync_sources_from_ui()
        path = QFileDialog.getExistingDirectory(self, "Choisir le mod existant a ouvrir", self.project.sources.output_path or self.mods_root_edit.text())
        if not path:
            return
        self._push_undo()
        self._configure_existing_mod_source(path)
        self._refresh_all()
        self._project_changed(f"Mod existant selectionne pour ouverture: {path}")
        self.rescan_catalog()
        mod_factions = self._mod_factions_from_catalog()
        if mod_factions:
            self.mod_faction_combo.setCurrentText(mod_factions[0])
            self.import_faction_combo.setCurrentText(mod_factions[0])
        else:
            QMessageBox.information(self, "Ouvrir faction", "Aucune faction Multiplayer detectee dans ce mod.")

    def open_selected_mod_faction(self, confirm: bool = True) -> None:
        if not self.catalog:
            QMessageBox.information(self, "Ouvrir faction", "Choisissez d'abord un mod existant ou reanalysez les ressources.")
            return
        source_faction = _combo_filter_value(self.mod_faction_combo, {"Selectionner faction du mod"})
        if not source_faction:
            source_faction = _combo_filter_value(self.import_faction_combo, {"Selectionner faction"})
        if not source_faction:
            QMessageBox.information(self, "Ouvrir faction", "Selectionnez une faction detectee dans le mod.")
            return
        if confirm and self._project_has_editable_content():
            reply = QMessageBox.question(
                self,
                "Ouvrir faction",
                "Le projet courant sera remplace par la faction du mod selectionnee. Continuer ?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return

        self._sync_sources_from_ui()
        self._push_undo()
        old_sources = self.project.sources
        old_export_options = self.project.export_options
        old_manual_links = {weapon_id: list(ammo_ids) for weapon_id, ammo_ids in self.project.manual_weapon_ammo_links.items()}
        old_category_overrides = dict(self.project.resource_category_overrides)
        periods = catalog_periods_for_faction(self.catalog, source_faction) or ["mid"]
        display_name = catalog_faction_display_name(self.catalog, source_faction) or source_faction.upper()

        opened = FactionProject()
        opened.sources = old_sources
        opened.export_options = old_export_options
        opened.manual_weapon_ammo_links = old_manual_links
        opened.resource_category_overrides = old_category_overrides
        opened.faction.faction_id = source_faction
        opened.faction.tag = source_faction.upper()[:8]
        opened.faction.display_name = display_name
        opened.faction.nationality = source_faction
        opened.faction.side = source_faction
        opened.faction.reference_faction = source_faction
        opened.faction.periods = periods

        result = import_faction_from_catalog(opened, self.catalog, source_faction, periods, preserve_ids=True)
        derive_weapon_pools_from_breeds(opened, self.catalog, clear=True)

        self.project = opened
        self.project_path = None
        self.last_backup_dir = None
        self.current_breed_index = -1
        self.current_squad_index = -1
        self.is_dirty = False
        self._remember_settings()
        self._refresh_all()
        message = (
            f"Faction ouverte depuis le mod: {source_faction}. "
            f"{len(result.breeds)} breeds, {len(result.squads)} squads, "
            f"{len(result.multiplayer)} MP, {len(result.vehicles)} vehicules, {len(result.doctrines)} doctrines."
        )
        self._log(message)
        for warning in result.warnings[:10]:
            self._log(f"Ouvrir faction: {warning}")
        QMessageBox.information(self, "Faction ouverte", message)

    def autofill_weapon_pools(self) -> None:
        self._sync_faction_from_ui()
        self._push_undo()
        pools = autofill_weapon_pools(self.project, self.catalog)
        self._refresh_weapon_pool_tables()
        self._project_changed(f"Listes d'armes auto remplies: {len(pools)} periodes.")

    def copy_weapon_pool(self, source_period: str, target_period: str) -> None:
        self._sync_weapon_pool_tables()
        pools = {pool.period: pool for pool in ensure_weapon_pools(self.project)}
        source = pools.get(source_period)
        target = pools.get(target_period)
        if not source or not target:
            return
        self._push_undo()
        for field_name in WEAPON_POOL_FIELDS:
            setattr(target, field_name, list(getattr(source, field_name)))
        self._refresh_weapon_pool_tables()
        self._project_changed(f"Armes copiees: {source_period} -> {target_period}")

    def add_selected_weapons_to_pool(self, period: str) -> None:
        self._sync_weapon_pool_tables()
        table = self.weapon_pool_available[period]
        rows = sorted({index.row() for index in table.selectedIndexes()})
        if not rows:
            return
        category = self.weapon_pool_category[period].currentData() or "other_weapons"
        pools = {pool.period: pool for pool in ensure_weapon_pools(self.project)}
        pool = pools[period]
        values: list[str] = getattr(pool, category)
        self._push_undo()
        for row in rows:
            item = table.item(row, 0)
            weapon_id = item.text().strip() if item else ""
            if weapon_id and weapon_id not in values:
                values.append(weapon_id)
        self._refresh_weapon_pool_tables()
        self._project_changed(f"Armes ajoutees a {period}.")

    def remove_selected_weapons_from_pool(self, period: str) -> None:
        self._sync_weapon_pool_tables()
        table = self.weapon_pool_selected[period]
        rows = sorted({index.row() for index in table.selectedIndexes()}, reverse=True)
        if not rows:
            return
        pools = {pool.period: pool for pool in ensure_weapon_pools(self.project)}
        pool = pools[period]
        self._push_undo()
        for row in rows:
            field_item = table.item(row, 0)
            weapon_item = table.item(row, 1)
            if not field_item or not weapon_item:
                continue
            field_name = field_item.data(Qt.UserRole) or field_item.text()
            values: list[str] = getattr(pool, field_name, [])
            weapon_id = weapon_item.text().strip()
            if weapon_id in values:
                values.remove(weapon_id)
        self._refresh_weapon_pool_tables()
        self._project_changed(f"Armes retirees de {period}.")

    def generate_skirmish_from_weapons(self) -> None:
        self._sync_all_from_ui()
        self._push_undo()
        result = generate_skirmish_from_weapon_pools(
            self.project,
            self.catalog,
            recalculate_costs=self.skirmish_recalc_costs.isChecked(),
        )
        self._refresh_all()
        total = len(result.breeds) + len(result.squads) + len(result.multiplayer) + len(result.doctrines)
        warning_text = "\n".join(result.warnings[:8])
        QMessageBox.information(
            self,
            "Escarmouche generee",
            f"Elements generes: {total}\nBreeds: {len(result.breeds)}\nSquads: {len(result.squads)}\nMultiplayer: {len(result.multiplayer)}\nDoctrines: {len(result.doctrines)}"
            + (f"\n\nAvertissements:\n{warning_text}" if warning_text else ""),
        )
        self._project_changed("Faction escarmouche generee depuis les armes.")

    def _sync_vehicle_table(self) -> None:
        vehicles: list[VehicleSelection] = []
        for row in range(self.project_vehicle_table.rowCount()):
            vehicle_id = self._table_text(self.project_vehicle_table, row, 0)
            if not vehicle_id:
                continue
            mode = self._table_text(self.project_vehicle_table, row, 2) or "dependency"
            if mode not in {"dependency", "integrate"}:
                mode = "dependency"
            try:
                cost = float(self._table_text(self.project_vehicle_table, row, 6) or "0")
            except ValueError:
                cost = 0.0
            try:
                crew_count = max(0, int(float(self._table_text(self.project_vehicle_table, row, 8) or "0")))
            except ValueError:
                crew_count = 0
            try:
                commander_count = max(0, int(float(self._table_text(self.project_vehicle_table, row, 9) or "0")))
            except ValueError:
                commander_count = 0
            try:
                passenger_count = max(0, int(float(self._table_text(self.project_vehicle_table, row, 10) or "0")))
            except ValueError:
                passenger_count = 0
            vehicles.append(
                VehicleSelection(
                    vehicle_id=vehicle_id,
                    source=self._table_text(self.project_vehicle_table, row, 1),
                    mode=mode,  # type: ignore[arg-type]
                    category=self._table_text(self.project_vehicle_table, row, 3),
                    period=self._table_text(self.project_vehicle_table, row, 4) or "mid",
                    role=self._table_text(self.project_vehicle_table, row, 5),
                    cost=cost,
                    level=self._table_text(self.project_vehicle_table, row, 7),
                    crew_count=crew_count,
                    commander_count=commander_count,
                    passenger_count=passenger_count,
                )
            )
        self.project.vehicles = vehicles

    def _sync_mp_table(self) -> None:
        entries: list[MultiplayerEntry] = []
        previous = {(entry.squad_id, entry.period): entry for entry in self.project.multiplayer}
        for row in range(self.mp_table.rowCount()):
            squad_id = self._table_text(self.mp_table, row, 0)
            if not squad_id:
                continue
            period = self._table_text(self.mp_table, row, 2) or "mid"
            try:
                cost = float(self._table_text(self.mp_table, row, 3) or "0")
            except ValueError:
                cost = 0.0
            old = previous.get((squad_id, period))
            entries.append(
                MultiplayerEntry(
                    squad_id,
                    category=self._table_text(self.mp_table, row, 1) or "inf1",
                    period=period,
                    cost=cost,
                    level=self._table_text(self.mp_table, row, 4) or "lvl1",
                    cooldown=old.cooldown if old else 180,
                    raw_options=old.raw_options if old else "",
                    raw_entry=old.raw_entry if old else "",
                )
            )
        self.project.multiplayer = entries

    def _sync_cq_table(self) -> None:
        if not hasattr(self, "cq_table"):
            return
        entries: list[ConquestEntry] = []
        previous = {(entry.squad_id, entry.period): entry for entry in self.project.conquest}
        for row in range(self.cq_table.rowCount()):
            squad_id = self._table_text(self.cq_table, row, 0)
            if not squad_id:
                continue
            period = self._table_text(self.cq_table, row, 2) or "mid"
            try:
                min_stage = max(1, int(float(self._table_text(self.cq_table, row, 3) or "1")))
            except ValueError:
                min_stage = 1
            try:
                max_stage = max(min_stage, int(float(self._table_text(self.cq_table, row, 4) or "99")))
            except ValueError:
                max_stage = 99
            old = previous.get((squad_id, period))
            entries.append(
                ConquestEntry(
                    squad_id,
                    category=self._table_text(self.cq_table, row, 1) or "inf1",
                    period=period,
                    min_stage=min_stage,
                    max_stage=max_stage,
                    cost=old.cost if old else 0.0,
                    raw_options=old.raw_options if old else "",
                    raw_entry=old.raw_entry if old else "",
                )
            )
        self.project.conquest = entries

    def _sync_research_table(self) -> None:
        if not hasattr(self, "research_table"):
            return
        nodes: list[ResearchNode] = []
        for row in range(self.research_table.rowCount()):
            node_id = self._table_text(self.research_table, row, 0)
            unlock_id = self._table_text(self.research_table, row, 1)
            if not node_id or not unlock_id:
                continue
            try:
                costs = max(0, int(float(self._table_text(self.research_table, row, 2) or "1")))
            except ValueError:
                costs = 1
            prereqs = [part for part in self._table_text(self.research_table, row, 3).split() if part]
            try:
                x = int(float(self._table_text(self.research_table, row, 4) or "0"))
            except ValueError:
                x = 0
            try:
                y = int(float(self._table_text(self.research_table, row, 5) or "0"))
            except ValueError:
                y = 0
            nodes.append(ResearchNode(node_id, unlock_id, costs, prereqs, x, y))
        self.project.research = nodes

    def _sync_doctrine_table(self) -> None:
        if not hasattr(self, "doctrine_table"):
            return
        doctrines: list[Doctrine] = []
        for row in range(self.doctrine_table.rowCount()):
            doctrine_id = self._table_text(self.doctrine_table, row, 0)
            if not doctrine_id:
                continue
            doctrines.append(
                Doctrine(
                    doctrine_id,
                    name=self._table_text(self.doctrine_table, row, 1),
                    description=self._table_text(self.doctrine_table, row, 2),
                    icon=self._table_text(self.doctrine_table, row, 3),
                    periods=[part for part in self._table_text(self.doctrine_table, row, 4).split() if part],
                    categories=[part for part in self._table_text(self.doctrine_table, row, 5).split() if part],
                    squad_ids=[part for part in self._table_text(self.doctrine_table, row, 6).split() if part],
                    exclusive_squad_ids=[part for part in self._table_text(self.doctrine_table, row, 7).split() if part],
                )
            )
        self.project.doctrines = doctrines

    def _table_text(self, table: QTableWidget, row: int, column: int) -> str:
        item = table.item(row, column)
        return item.text().strip() if item else ""

    def _refresh_all(self) -> None:
        self._refreshing_ui = True
        self.goh_root_edit.setText(self.project.sources.goh_root)
        self.vanilla_extract_edit.setText(self.project.sources.vanilla_extracted_root)
        self.mods_root_edit.setText(self.project.sources.mods_root)
        self.project_resource_edit.setText(self.project.sources.project_resource_root)
        self.output_path_edit.setText(self.project.sources.output_path)
        self.output_mode_combo.setCurrentIndex(0 if self.project.sources.output_mode == "new_mod" else 1)
        self.mod_list.clear()
        for mod in self.project.sources.personal_mods:
            item = QListWidgetItem(f"{mod.name} - {mod.path}")
            item.setCheckState(Qt.Checked if mod.enabled else Qt.Unchecked)
            self.mod_list.addItem(item)
        faction = self.project.faction
        self.faction_id_edit.setText(faction.faction_id)
        self.faction_tag_edit.setText(faction.tag)
        self.faction_name_edit.setText(faction.display_name)
        self.nationality_edit.setText(faction.nationality)
        self.side_edit.setText(faction.side)
        for p, cb in self.period_checks.items():
            cb.setChecked(p in faction.periods)
        self.bulk_period_combo.setCurrentText(faction.periods[0] if faction.periods else "mid")
        self.description_edit.setPlainText(faction.description)
        self.color_edit.setText(faction.color)
        self.icon_edit.setText(faction.icon)
        self.portraits_edit.setText(", ".join(faction.portraits))
        self.reference_faction_edit.setText(faction.reference_faction)
        if hasattr(self, "import_faction_combo") and not self.import_faction_combo.currentText().strip():
            self.import_faction_combo.setCurrentText(faction.reference_faction)
        self._refresh_breed_list()
        self._refresh_squad_list()
        self._refresh_vehicle_tables()
        self._refresh_squad_vehicles_table()
        self._refresh_resource_combos()
        self._refresh_mp_table()
        if hasattr(self, "cq_table"):
            self._refresh_cq_table()
        if hasattr(self, "research_scene"):
            self._refresh_research_scene()
        self.regenerate_localization()
        self.refresh_export_preview()
        self._refreshing_ui = False

    def add_mod_source(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Ajouter un mod personnel", self.mods_root_edit.text())
        if not path:
            return
        self._push_undo()
        self.project.sources.personal_mods.append(ModSource(Path(path).name, path, True))
        self._refresh_all()
        self._project_changed(f"Mod source ajoute: {path}")

    def use_output_as_mod_source(self) -> None:
        self._sync_sources_from_ui()
        path = self.project.sources.output_path
        if not path:
            path = QFileDialog.getExistingDirectory(self, "Choisir le mod existant a reprendre", self.mods_root_edit.text())
            if not path:
                return
        self._push_undo()
        self._configure_existing_mod_source(path)
        self._refresh_all()
        self._project_changed(f"Mod existant repris comme source et sortie: {path}")
        self.rescan_catalog()

    def _configure_existing_mod_source(self, path: str) -> None:
        self.project.sources.output_path = path
        self.project.sources.output_mode = "existing_mod"
        mod_path = Path(path)
        if not self.project.sources.mods_root and mod_path.parent.exists():
            self.project.sources.mods_root = str(mod_path.parent)
        self.open_mod_origin_name = mod_path.name
        output_key = _path_key(path)
        existing = next((mod for mod in self.project.sources.personal_mods if _path_key(mod.path) == output_key), None)
        if existing:
            existing.enabled = True
            self.open_mod_origin_name = existing.name
        else:
            self.project.sources.personal_mods.append(ModSource(mod_path.name, path, True))

    def _project_has_editable_content(self) -> bool:
        return bool(
            self.project.breeds
            or self.project.vehicles
            or self.project.squads
            or self.project.multiplayer
            or self.project.doctrines
            or self.project.localization
        )

    def detect_steam_installation(self) -> None:
        roots = detect_steam_goh_roots()
        if not roots:
            QMessageBox.information(self, "Detection Steam", "Aucune installation Gates of Hell trouvee dans les chemins Steam courants.")
            return
        root = roots[0]
        self.goh_root_edit.setText(str(root))
        mods_root = root.parent.parent / "workshop" / "content" / "400750"
        if mods_root.exists():
            self.mods_root_edit.setText(str(mods_root))
        self._sync_sources_from_ui()
        self._remember_settings()
        self._log(f"Installation Steam detectee: {root}")

    def _remember_settings(self) -> None:
        self._sync_sources_from_ui()
        self.app_settings = settings_from_sources(self.project.sources, str(self.project_path or ""))
        try:
            save_settings(self.app_settings)
        except OSError as exc:
            self._log(f"Parametres non sauvegardes: {exc}")

    def _push_undo(self) -> None:
        self._undo_stack.append(project_to_dict(self.project))
        if len(self._undo_stack) > 30:
            self._undo_stack.pop(0)

    def undo_last_change(self) -> None:
        if not self._undo_stack:
            QMessageBox.information(self, "Annuler", "Aucune modification a annuler.")
            return
        self.project = project_from_dict(self._undo_stack.pop())
        self._refresh_all()
        self._project_changed("Derniere modification annulee.")

    def _project_changed(self, message: str = "") -> None:
        if self._refreshing_ui:
            return
        self.is_dirty = True
        self._update_title()
        self._autosave_project()
        if message:
            self._log(message)

    def _update_title(self) -> None:
        marker = "*" if self.is_dirty else ""
        path = f" - {self.project_path}" if self.project_path else ""
        self.setWindowTitle(f"{marker}GoH Faction Builder{path}")

    def _autosave_project(self) -> None:
        try:
            target = self._autosave_path()
            save_project(self.project, target)
        except OSError as exc:
            self._log(f"Autosauvegarde impossible: {exc}")

    def _autosave_path(self) -> Path:
        if self.project_path:
            return self.project_path.with_name(f"{self.project_path.stem}.autosave.gohfaction.json")
        return settings_path().parent / "autosave.gohfaction.json"

    def remove_mod_source(self) -> None:
        row = self.mod_list.currentRow()
        if row >= 0:
            self._push_undo()
            del self.project.sources.personal_mods[row]
            self._refresh_all()
            self._project_changed("Mod source retire.")

    def add_breed(self) -> None:
        self._sync_faction_from_ui()
        self._push_undo()
        base = "new_soldier"
        existing = {b.breed_id for b in self.project.breeds}
        index = 1
        breed_id = base
        while breed_id in existing:
            index += 1
            breed_id = f"{base}_{index}"
        period = self.project.faction.periods[0] if self.project.faction.periods else "mid"
        breed = Breed(
            breed_id=breed_id,
            path=f"mp/{self.project.faction.faction_id}/{period}/{breed_id}",
            nationality=self.project.faction.nationality,
            skin=select_default_skin("rifleman", self.project.faction.reference_faction or self.project.faction.side, self.catalog),
            portrait=select_default_portrait(self.project.faction.reference_faction or self.project.faction.side, self.catalog),
            inventory=[],
        )
        self.project.breeds.append(breed)
        self._refresh_breed_list()
        self.breed_list.setCurrentRow(len(self.project.breeds) - 1)
        self._project_changed(f"Breed cree: {breed_id}")

    def duplicate_catalog_breed(self) -> None:
        if not self.catalog:
            QMessageBox.information(self, "Catalogue", "Reanalysez les ressources avant de dupliquer un breed Vanilla ou mod.")
            return
        row = self.catalog_table.currentRow()
        if row < 0:
            return
        resource_id = self.catalog_table.item(row, 0).text()
        item = self.catalog.get("breed", resource_id)
        if not item:
            QMessageBox.information(self, "Catalogue", "Selectionnez un breed dans le catalogue.")
            return
        self._push_undo()
        breed = clone_breed_from_catalog_item(item, self.project, self.catalog)
        self.project.breeds.append(breed)
        self._refresh_breed_list()
        self._refresh_resource_combos()
        self.breed_list.setCurrentRow(len(self.project.breeds) - 1)
        self._log(f"Breed duplique depuis le catalogue: {resource_id} -> {breed.breed_id} ({len(breed.inventory)} objets).")
        self._project_changed()

    def remove_current_breed(self) -> None:
        row = self.breed_list.currentRow()
        if row < 0 or row >= len(self.project.breeds):
            return
        self._push_undo()
        removed = self.project.breeds[row].breed_id
        del self.project.breeds[row]
        for squad in self.project.squads:
            squad.members = [member for member in squad.members if member.breed_id != removed]
        self.current_breed_index = -1
        self._refresh_breed_list()
        self._refresh_resource_combos()
        self._refresh_squad_members_table()
        self._refresh_squad_preview()
        self.regenerate_localization()
        self._project_changed(f"Breed retire: {removed}")

    def generate_default_role_breeds(self) -> None:
        self._sync_faction_from_ui()
        self._push_undo()
        created = create_default_role_breeds(self.project, self.catalog)
        self._refresh_breed_list()
        self._refresh_resource_combos()
        self.regenerate_localization()
        if created:
            self.breed_list.setCurrentRow(max(0, len(self.project.breeds) - len(created)))
            names = ", ".join(breed.breed_id for breed in created)
            QMessageBox.information(self, "Roles par defaut", f"{len(created)} breeds crees: {names}")
            self._log(f"Breeds de roles par defaut crees: {names}")
            self._project_changed()
        else:
            QMessageBox.information(self, "Roles par defaut", "Tous les breeds de roles par defaut existent deja.")

    def _load_breed_row(self, row: int) -> None:
        self.current_breed_index = row
        if row < 0 or row >= len(self.project.breeds):
            return
        breed = self.project.breeds[row]
        self.breed_id_edit.setText(breed.breed_id)
        self.breed_path_edit.setText(breed.path)
        self.breed_period_combo.setCurrentText(_period_from_breed_path(breed.path) or (self.project.faction.periods[0] if self.project.faction.periods else "mid"))
        self.breed_behavior_edit.setText(breed.behaviour)
        self.breed_skin_edit.setText(breed.skin)
        self.breed_portrait_edit.setText(breed.portrait)
        self.breed_icon_edit.setText(breed.icon)
        self.breed_icon_priority.setValue(breed.icon_priority)
        self.breed_tags_edit.setText(" ".join(breed.tags))
        self.breed_nationality_edit.setText(breed.nationality)
        self.breed_helmet_edit.setText(breed.helmet)
        self.breed_armor_edit.setText(breed.armor)
        self.breed_perks_edit.setText(" ".join(breed.perks))
        self.breed_veterancy_edit.setText(" ".join(breed.veterancy))
        self.breed_in_hands.setValue(breed.in_hands)
        self._refresh_inventory_table()
        self._refresh_breed_preview()

    def save_current_breed(self, silent: bool = False) -> None:
        row = self.current_breed_index
        if row < 0 or row >= len(self.project.breeds):
            return
        if not silent:
            self._push_undo()
        breed = self.project.breeds[row]
        breed.breed_id = self.breed_id_edit.text().strip()
        breed.path = self.breed_path_edit.text().strip()
        breed.path = _set_breed_path_period(breed.path, self.breed_period_combo.currentText().strip(), self.project.faction.faction_id, breed.breed_id)
        breed.behaviour = self.breed_behavior_edit.text().strip() or "soldier"
        breed.skin = self.breed_skin_edit.text().strip()
        breed.portrait = self.breed_portrait_edit.text().strip()
        breed.icon = self.breed_icon_edit.text().strip() or "rifle"
        breed.icon_priority = self.breed_icon_priority.value()
        breed.tags = _split_words(self.breed_tags_edit.text()) or ["soldier"]
        breed.nationality = self.breed_nationality_edit.text().strip()
        breed.helmet = self.breed_helmet_edit.text().strip()
        breed.armor = self.breed_armor_edit.text().strip()
        breed.perks = _split_words(self.breed_perks_edit.text())
        breed.veterancy = _split_words(self.breed_veterancy_edit.text())
        breed.in_hands = self.breed_in_hands.value()
        if breed.advanced.get("preserve_source_raw"):
            breed.advanced["preserve_source_raw"] = False
        self._sync_inventory_table(breed)
        self._refresh_breed_preview()
        self._refresh_breed_list()
        self._refresh_resource_combos()
        if not silent:
            self._log(f"Breed enregistre: {breed.breed_id}")
            self._project_changed()

    def _sync_inventory_table(self, breed: Breed) -> None:
        inventory: list[InventoryItem] = []
        for row in range(self.inventory_table.rowCount()):
            item_id = self._table_text(self.inventory_table, row, 0)
            if not item_id:
                continue
            item_type = self._table_text(self.inventory_table, row, 1) or "equipment"
            try:
                quantity = float(self._table_text(self.inventory_table, row, 2) or "1")
            except ValueError:
                quantity = 1.0
            previous = breed.inventory[row] if row < len(breed.inventory) else None
            inventory.append(
                InventoryItem(
                    item_id,
                    item_type,
                    quantity,
                    secondary_quantity=previous.secondary_quantity if previous else None,
                    filled=previous.filled if previous else item_type == "weapon",
                    compatible_with=self._table_text(self.inventory_table, row, 3),
                    manual=previous.manual if previous else False,
                )
            )
        breed.inventory = inventory

    def remove_inventory_row(self) -> None:
        breed = self._current_breed()
        row = self.inventory_table.currentRow()
        if not breed or row < 0 or row >= len(breed.inventory):
            return
        self._push_undo()
        del breed.inventory[row]
        self._refresh_inventory_table()
        self._refresh_breed_preview()
        self._project_changed(f"Objet retire de {breed.breed_id}.")

    def add_weapon_to_breed(self) -> None:
        breed = self._current_breed()
        weapon_id = self.weapon_combo.currentData()
        if not breed or not weapon_id:
            return
        self._push_undo()
        if not any(i.item_id == weapon_id and i.item_type == "weapon" for i in breed.inventory):
            breed.inventory.append(InventoryItem(weapon_id, "weapon", 1, filled=True))
        self._refresh_inventory_table()
        self._refresh_breed_preview()
        self._project_changed(f"Arme ajoutee a {breed.breed_id}: {weapon_id}")

    def add_checked_ammo_to_breed(self) -> None:
        breed = self._current_breed()
        weapon_id = self.weapon_combo.currentData()
        if not breed or not weapon_id:
            return
        self._push_undo()
        added = 0
        for row in range(self.compatible_ammo_table.rowCount()):
            item = self.compatible_ammo_table.item(row, 0)
            if item and item.checkState() == Qt.Checked:
                ammo_id = self.compatible_ammo_table.item(row, 1).text()
                qty = int(self.compatible_ammo_table.item(row, 3).text() or "60")
                breed.inventory.append(InventoryItem(ammo_id, "ammo", qty, compatible_with=weapon_id))
                added += 1
        self._refresh_inventory_table()
        self._refresh_breed_preview()
        if added:
            self._project_changed(f"Munitions ajoutees a {breed.breed_id}: {added}")

    def add_manual_ammo_link(self) -> None:
        weapon_id = self.weapon_combo.currentData()
        ammo_id = self.manual_ammo_edit.text().strip()
        breed = self._current_breed()
        if not weapon_id or not ammo_id or not breed:
            return
        self._push_undo()
        self.project.manual_weapon_ammo_links.setdefault(weapon_id, [])
        if ammo_id not in self.project.manual_weapon_ammo_links[weapon_id]:
            self.project.manual_weapon_ammo_links[weapon_id].append(ammo_id)
        breed.inventory.append(InventoryItem(ammo_id, "ammo", 60, compatible_with=weapon_id, manual=True))
        if self.catalog:
            self.catalog.weapon_ammo_index.setdefault(weapon_id, [])
            self.catalog.weapon_ammo_index[weapon_id] = sorted(set(self.catalog.weapon_ammo_index[weapon_id]) | {ammo_id})
        self.manual_ammo_edit.clear()
        self._refresh_ammo_for_weapon()
        self._refresh_inventory_table()
        self._project_changed(f"Lien manuel ajoute: {weapon_id} -> {ammo_id}")

    def add_catalog_resource_to_breed(self) -> None:
        breed = self._current_breed()
        row = self.catalog_table.currentRow()
        items = getattr(self, "_catalog_table_items", [])
        if not breed or row < 0 or row >= len(items):
            return
        item = items[row]
        if item.resource_type == "weapon" and not is_infantry_weapon(item):
            QMessageBox.warning(self, "Arme non infanterie", "Cette arme est classee comme arme de vehicule ou non classee. Utilisez un selecteur de vehicule/canon adapte.")
            return
        type_map = {
            "weapon": "weapon",
            "ammo": "ammo",
            "ammunition": "ammo",
            "equipment": "equipment",
            "entity": "equipment",
            "weapon_entity": "equipment",
            "ammo_entity": "equipment",
        }
        item_type = type_map.get(item.resource_type)
        if not item_type:
            QMessageBox.information(self, "Catalogue", "Cette ressource n'est pas ajoutable directement a l'inventaire d'un breed.")
            return
        self._push_undo()
        quantity = 60 if item_type == "ammo" else 1
        compatible_with = ""
        if item_type == "ammo":
            selected_weapon = self.weapon_combo.currentData()
            if selected_weapon and self.catalog:
                compatible = set(self.catalog.weapon_ammo_index.get(selected_weapon, []))
                manual = set(self.project.manual_weapon_ammo_links.get(selected_weapon, []))
                if compatible and item.resource_id not in compatible | manual:
                    QMessageBox.warning(self, "Munition incompatible", f"{item.resource_id} n'est pas detectee compatible avec {selected_weapon}. Utilisez le lien manuel si la definition du mod est incomplete.")
                    return
                if item.resource_id in compatible | manual:
                    compatible_with = selected_weapon
        inventory = InventoryItem(item.resource_id, item_type, quantity, filled=item_type == "weapon", compatible_with=compatible_with)
        breed.inventory.append(inventory)
        self._refresh_inventory_table()
        self._refresh_breed_preview()
        self._project_changed(f"Ressource ajoutee a {breed.breed_id}: {item.resource_id}")

    def apply_catalog_resource_to_breed_fields(self) -> None:
        breed = self._current_breed()
        row = self.catalog_table.currentRow()
        items = getattr(self, "_catalog_table_items", [])
        if not breed or row < 0 or row >= len(items):
            return
        item = items[row]
        applied = True
        if item.resource_type == "skin":
            self.breed_skin_edit.setText(item.resource_id)
        elif item.resource_type == "portrait":
            self.breed_portrait_edit.setText(item.resource_id)
        elif item.resource_type == "icon":
            self.breed_icon_edit.setText(item.resource_id)
        elif item.resource_type == "perk":
            self.breed_perks_edit.setText(_append_word(self.breed_perks_edit.text(), item.resource_id))
        elif item.resource_type == "equipment" and item.metadata.get("category") == "head":
            self.breed_helmet_edit.setText(item.resource_id)
        elif item.resource_type == "equipment" and item.metadata.get("category") == "body":
            self.breed_armor_edit.setText(item.resource_id)
        elif item.resource_type == "asset":
            self._apply_visual_asset_to_breed(item.resource_id)
        else:
            applied = False
        if not applied:
            QMessageBox.information(self, "Catalogue", "Cette ressource ne correspond pas a un champ direct de breed.")
            return
        self._push_undo()
        self.save_current_breed(silent=True)
        self._refresh_breed_preview()
        self._project_changed(f"Champ breed applique depuis le catalogue: {item.resource_id}")

    def apply_catalog_category_override(self) -> None:
        row = self.catalog_table.currentRow()
        items = getattr(self, "_catalog_table_items", [])
        if row < 0 or row >= len(items):
            return
        item = items[row]
        category = self.catalog_category_override_combo.currentText().strip()
        if not category:
            return
        self._push_undo()
        key = resource_override_key(item.resource_type, item.resource_id)
        self.project.resource_category_overrides[key] = category
        item.metadata["resource_category"] = category
        item.metadata["manual_category"] = True
        self._refresh_catalog_table()
        self._refresh_resource_combos()
        self._project_changed(f"Categorie corrigee: {key} -> {category}")

    def apply_selected_helmet(self) -> None:
        helmet_id = self.helmet_combo.currentData()
        if not helmet_id:
            return
        self._push_undo()
        self.breed_helmet_edit.setText(helmet_id)
        self.save_current_breed(silent=True)
        self._refresh_breed_preview()
        self._project_changed(f"Casque applique: {helmet_id}")

    def _apply_visual_asset_to_breed(self, resource_id: str) -> None:
        target = self.breed_icon_edit
        lowered = resource_id.lower()
        if "portrait" in lowered or not self.breed_portrait_edit.text().strip():
            target = self.breed_portrait_edit
        target.setText("/" + resource_id.lstrip("/"))

    def add_vehicle_selection(self) -> None:
        row = self.vehicle_catalog_table.currentRow()
        if row < 0:
            return
        items = getattr(self, "_vehicle_catalog_items", [])
        if row >= len(items):
            return
        item = items[row]
        vehicle_id = item.resource_id
        source = item.origin_name
        category = str(item.metadata.get("category", ""))
        for index, vehicle in enumerate(self.project.vehicles):
            if vehicle.vehicle_id == vehicle_id and vehicle.source == source:
                self.project_vehicle_table.selectRow(index)
                return
        period = self.project.faction.periods[0] if self.project.faction.periods else "mid"
        self._push_undo()
        crew_count = int(item.metadata.get("crew_count") or 0)
        passenger_count = int(item.metadata.get("passenger_count") or 0)
        self.project.vehicles.append(
            VehicleSelection(
                vehicle_id,
                source=source,
                category=category,
                period=period,
                level="lvl1",
                crew_count=crew_count,
                commander_count=1 if crew_count else 0,
                passenger_count=passenger_count,
            )
        )
        self._refresh_all()
        self._project_changed(f"Vehicule ajoute: {vehicle_id}. Lancez Generer faction escarmouche pour regenerer les squads.")

    def set_selected_vehicle_mode(self, mode: str) -> None:
        self._sync_vehicle_table()
        row = self.project_vehicle_table.currentRow()
        if row < 0 or row >= len(self.project.vehicles):
            return
        if mode not in {"dependency", "integrate"}:
            return
        self._push_undo()
        self.project.vehicles[row].mode = mode  # type: ignore[assignment]
        self._refresh_vehicle_tables()
        self.project_vehicle_table.selectRow(row)
        self._project_changed(f"Mode vehicule change: {mode}")

    def sync_vehicle_table(self) -> None:
        self._push_undo()
        self._sync_vehicle_table()
        self._refresh_vehicle_tables()
        self._refresh_resource_combos()
        self._project_changed("Table vehicules synchronisee.")

    def remove_vehicle_selection(self) -> None:
        self._sync_vehicle_table()
        row = self.project_vehicle_table.currentRow()
        if row < 0 or row >= len(self.project.vehicles):
            return
        self._push_undo()
        removed = self.project.vehicles[row].vehicle_id
        del self.project.vehicles[row]
        auto_squads = [
            squad.squad_id
            for squad in self.project.squads
            if removed in squad.vehicles and "auto_vehicle" in squad.tags and "generated_skirmish" in squad.tags
        ]
        remove_auto = False
        if auto_squads:
            remove_auto = QMessageBox.question(
                self,
                "Supprimer squad auto",
                "Supprimer aussi les squads automatiques liees a ce vehicule ?\n" + "\n".join(auto_squads),
            ) == QMessageBox.Yes
        if remove_auto:
            self.project.squads = [squad for squad in self.project.squads if squad.squad_id not in set(auto_squads)]
            self.project.multiplayer = [entry for entry in self.project.multiplayer if entry.squad_id not in set(auto_squads)]
        else:
            for squad in self.project.squads:
                squad.vehicles = [vehicle for vehicle in squad.vehicles if vehicle != removed]
        self._refresh_vehicle_tables()
        self._refresh_squad_list()
        self._refresh_mp_table()
        self._refresh_resource_combos()
        self._refresh_squad_vehicles_table()
        self._refresh_squad_preview()
        self._project_changed(f"Vehicule retire: {removed}")

    def add_squad(self) -> None:
        self._push_undo()
        base = "new_squad"
        existing = {s.squad_id for s in self.project.squads}
        index = 1
        squad_id = base
        while squad_id in existing:
            index += 1
            squad_id = f"{base}_{index}"
        self.project.squads.append(Squad(squad_id=squad_id, display_name="Nouvelle squad"))
        self._refresh_squad_list()
        self.squad_list.setCurrentRow(len(self.project.squads) - 1)
        self._project_changed(f"Squad creee: {squad_id}")

    def duplicate_current_squad(self) -> None:
        row = self.squad_list.currentRow()
        if row < 0 or row >= len(self.project.squads):
            return
        self.save_current_squad(silent=True)
        self._push_undo()
        source = self.project.squads[row]
        base = f"{source.squad_id}_copy"
        existing = {s.squad_id for s in self.project.squads}
        squad_id = base
        index = 1
        while squad_id in existing:
            index += 1
            squad_id = f"{base}_{index}"
        squad = Squad(
            squad_id=squad_id,
            display_name=f"{source.display_name or source.squad_id} copie",
            period=source.period,
            category=source.category,
            min_stage=source.min_stage,
            max_stage=source.max_stage,
            cost=source.cost,
            manual_cost=source.manual_cost,
            members=[SquadMember(member.breed_id, member.count) for member in source.members],
            vehicles=list(source.vehicles),
            tags=list(source.tags),
        )
        self.project.squads.append(squad)
        self._refresh_squad_list()
        self._refresh_resource_combos()
        self.squad_list.setCurrentRow(len(self.project.squads) - 1)
        self._project_changed(f"Squad dupliquee: {squad_id}")

    def remove_current_squad(self) -> None:
        row = self.squad_list.currentRow()
        if row < 0 or row >= len(self.project.squads):
            return
        self._push_undo()
        removed = self.project.squads[row].squad_id
        unlock = f"{removed}({self.project.faction.side})"
        del self.project.squads[row]
        self.project.multiplayer = [entry for entry in self.project.multiplayer if entry.squad_id != removed]
        self.project.conquest = [entry for entry in self.project.conquest if entry.squad_id != removed]
        self.project.research = [node for node in self.project.research if node.unlock_id != unlock]
        for node in self.project.research:
            node.prerequisites = [prereq for prereq in node.prerequisites if prereq != unlock]
        self.current_squad_index = -1
        self._refresh_squad_list()
        self._refresh_resource_combos()
        self._refresh_mp_table()
        if hasattr(self, "cq_table"):
            self._refresh_cq_table()
        if hasattr(self, "research_scene"):
            self._refresh_research_scene()
        self.regenerate_localization()
        self._project_changed(f"Squad retiree: {removed}")

    def _load_squad_row(self, row: int) -> None:
        self.current_squad_index = row
        if row < 0 or row >= len(self.project.squads):
            return
        squad = self.project.squads[row]
        self.squad_id_edit.setText(squad.squad_id)
        self.squad_name_edit.setText(squad.display_name)
        self.squad_period_combo.setCurrentText(squad.period)
        self.squad_category_edit.setText(squad.category)
        self.squad_min_stage.setValue(squad.min_stage)
        self.squad_max_stage.setValue(squad.max_stage)
        self.squad_cost.setValue(int(squad.cost))
        self._refresh_squad_members_table()
        self._refresh_squad_vehicles_table()
        self._refresh_squad_preview()

    def add_member_to_squad(self) -> None:
        squad = self._current_squad()
        breed_id = self.member_breed_combo.currentData()
        if not squad or not breed_id:
            return
        self._push_undo()
        squad.members.append(SquadMember(breed_id, self.member_count.value()))
        self._refresh_squad_members_table()
        self._refresh_squad_preview()
        self._project_changed(f"Membre ajoute a {squad.squad_id}: {breed_id}")

    def remove_member_from_squad(self) -> None:
        squad = self._current_squad()
        row = self.squad_members_table.currentRow()
        if not squad or row < 0 or row >= len(squad.members):
            return
        self._push_undo()
        del squad.members[row]
        self._refresh_squad_members_table()
        self._refresh_squad_preview()
        self._project_changed(f"Membre retire de {squad.squad_id}.")

    def duplicate_selected_squad_member(self) -> None:
        squad = self._current_squad()
        row = self.squad_members_table.currentRow()
        if not squad or row < 0 or row >= len(squad.members):
            return
        self._push_undo()
        member = squad.members[row]
        squad.members.insert(row + 1, SquadMember(member.breed_id, member.count))
        self._refresh_squad_members_table()
        self.squad_members_table.selectRow(row + 1)
        self._refresh_squad_preview()
        self._project_changed(f"Membre duplique dans {squad.squad_id}: {member.breed_id}")

    def move_selected_squad_member(self, direction: int) -> None:
        squad = self._current_squad()
        row = self.squad_members_table.currentRow()
        if not squad or row < 0 or row >= len(squad.members):
            return
        target = row + direction
        if target < 0 or target >= len(squad.members):
            return
        self._push_undo()
        squad.members[row], squad.members[target] = squad.members[target], squad.members[row]
        self._refresh_squad_members_table()
        self.squad_members_table.selectRow(target)
        self._refresh_squad_preview()
        self._project_changed(f"Ordre des membres change dans {squad.squad_id}.")

    def add_vehicle_to_squad(self) -> None:
        squad = self._current_squad()
        vehicle_id = self.squad_vehicle_combo.currentData()
        if not squad or not vehicle_id:
            return
        self._push_undo()
        if vehicle_id not in squad.vehicles:
            squad.vehicles.append(vehicle_id)
        self._ensure_vehicle_crew_members(squad, vehicle_id)
        self._refresh_squad_vehicles_table()
        self._refresh_squad_members_table()
        self._refresh_squad_preview()
        self._project_changed(f"Vehicule ajoute a {squad.squad_id}: {vehicle_id}")

    def remove_vehicle_from_squad(self) -> None:
        squad = self._current_squad()
        row = self.squad_vehicles_table.currentRow()
        if not squad or row < 0 or row >= len(squad.vehicles):
            return
        self._push_undo()
        removed = squad.vehicles[row]
        del squad.vehicles[row]
        self._refresh_squad_vehicles_table()
        self._refresh_squad_preview()
        self._project_changed(f"Vehicule retire de {squad.squad_id}: {removed}")

    def _ensure_vehicle_crew_members(self, squad: Squad, vehicle_id: str) -> None:
        vehicle = next((v for v in self.project.vehicles if v.vehicle_id == vehicle_id), None)
        if not vehicle or vehicle.crew_count <= 0:
            return
        role_map = self._role_breed_map()
        existing_crew = sum(
            member.count
            for member in squad.members
            if member.breed_id in {role_map.get("leader"), role_map.get("tankman"), role_map.get("crew")}
        )
        missing = max(0, vehicle.crew_count - existing_crew)
        if missing <= 0:
            return
        commander_id = role_map.get("leader") or role_map.get("tankman") or role_map.get("crew")
        tankman_id = role_map.get("tankman") or role_map.get("crew") or commander_id
        if not commander_id:
            return
        if vehicle.commander_count and not any(member.breed_id == commander_id for member in squad.members):
            squad.members.append(SquadMember(commander_id, min(vehicle.commander_count, missing)))
            missing -= min(vehicle.commander_count, missing)
        if missing > 0 and tankman_id:
            squad.members.append(SquadMember(tankman_id, missing))

    def _role_breed_map(self) -> dict[str, str]:
        result: dict[str, str] = {}
        for breed in self.project.breeds:
            role = breed.advanced.get("role")
            if isinstance(role, str) and role:
                result.setdefault(role, breed.breed_id)
        for breed in self.project.breeds:
            lowered = breed.breed_id.lower()
            for role in ("leader", "tankman", "crew"):
                if role in lowered:
                    result.setdefault(role, breed.breed_id)
        return result

    def save_current_squad(self, silent: bool = False) -> None:
        row = self.current_squad_index
        if row < 0 or row >= len(self.project.squads):
            return
        if not silent:
            self._push_undo()
        squad = self.project.squads[row]
        squad.squad_id = self.squad_id_edit.text().strip()
        squad.display_name = self.squad_name_edit.text().strip()
        squad.period = self.squad_period_combo.currentText()
        squad.category = self.squad_category_edit.text().strip() or "inf1"
        squad.min_stage = self.squad_min_stage.value()
        squad.max_stage = self.squad_max_stage.value()
        squad.cost = float(self.squad_cost.value())
        members: list[SquadMember] = []
        for member_row in range(self.squad_members_table.rowCount()):
            breed_item = self.squad_members_table.item(member_row, 0)
            count_item = self.squad_members_table.item(member_row, 1)
            breed_id = breed_item.text().strip() if breed_item else ""
            if not breed_id:
                continue
            try:
                count = max(1, int(float(count_item.text()))) if count_item else 1
            except ValueError:
                count = 1
            members.append(SquadMember(breed_id, count))
        squad.members = members
        vehicles: list[str] = []
        for vehicle_row in range(self.squad_vehicles_table.rowCount()):
            vehicle_item = self.squad_vehicles_table.item(vehicle_row, 0)
            vehicle_id = vehicle_item.text().strip() if vehicle_item else ""
            if vehicle_id:
                vehicles.append(vehicle_id)
        squad.vehicles = vehicles
        if not silent:
            for entry in self.project.multiplayer:
                if entry.squad_id == squad.squad_id:
                    entry.raw_entry = ""
            for entry in self.project.conquest:
                if entry.squad_id == squad.squad_id:
                    entry.raw_entry = ""
        self._refresh_squad_preview()
        self._refresh_squad_list()
        self._refresh_resource_combos()
        if not silent:
            self._log(f"Squad enregistree: {squad.squad_id}")
            self._project_changed()

    def add_mp_entry(self) -> None:
        self._sync_mp_table()
        squad_id = self.mp_squad_combo.currentData()
        if squad_id:
            self._push_undo()
            existing = next((entry for entry in self.project.multiplayer if entry.squad_id == squad_id), None)
            if existing:
                existing.period = self.mp_period_combo.currentText()
                existing.cost = float(self.mp_cost.value())
            else:
                self.project.multiplayer.append(MultiplayerEntry(squad_id, period=self.mp_period_combo.currentText(), cost=float(self.mp_cost.value())))
            self._refresh_mp_table()
            self._project_changed(f"Entree Multiplayer ajoutee/mise a jour: {squad_id}")

    def sync_mp_table(self) -> None:
        self._push_undo()
        self._sync_mp_table()
        self._refresh_mp_table()
        self._project_changed("Table Multiplayer synchronisee.")

    def remove_mp_entry(self) -> None:
        self._sync_mp_table()
        row = self.mp_table.currentRow()
        if row < 0 or row >= len(self.project.multiplayer):
            return
        self._push_undo()
        removed = self.project.multiplayer[row].squad_id
        del self.project.multiplayer[row]
        self._refresh_mp_table()
        self._project_changed(f"Entree Multiplayer retiree: {removed}")

    def add_cq_entry(self) -> None:
        if not hasattr(self, "cq_table"):
            return
        self._sync_cq_table()
        squad_id = self.cq_squad_combo.currentData()
        if squad_id:
            self._push_undo()
            existing = next((entry for entry in self.project.conquest if entry.squad_id == squad_id), None)
            if existing:
                existing.period = self.cq_period_combo.currentText()
                existing.min_stage = self.cq_min_stage.value()
                existing.max_stage = self.cq_max_stage.value()
            else:
                self.project.conquest.append(
                    ConquestEntry(
                        squad_id,
                        period=self.cq_period_combo.currentText(),
                        min_stage=self.cq_min_stage.value(),
                        max_stage=self.cq_max_stage.value(),
                    )
                )
            self._refresh_cq_table()
            self._project_changed(f"Entree Conquest ajoutee/mise a jour: {squad_id}")

    def sync_cq_table(self) -> None:
        if not hasattr(self, "cq_table"):
            return
        self._push_undo()
        self._sync_cq_table()
        self._refresh_cq_table()
        self._project_changed("Table Conquest synchronisee.")

    def remove_cq_entry(self) -> None:
        if not hasattr(self, "cq_table"):
            return
        self._sync_cq_table()
        row = self.cq_table.currentRow()
        if row < 0 or row >= len(self.project.conquest):
            return
        self._push_undo()
        removed = self.project.conquest[row].squad_id
        del self.project.conquest[row]
        self._refresh_cq_table()
        self._project_changed(f"Entree Conquest retiree: {removed}")

    def add_doctrine(self) -> None:
        self._sync_doctrine_table()
        self._push_undo()
        existing = {doctrine.doctrine_id for doctrine in self.project.doctrines}
        base = "new_doctrine"
        doctrine_id = base
        index = 1
        while doctrine_id in existing:
            index += 1
            doctrine_id = f"{base}_{index}"
        self.project.doctrines.append(Doctrine(doctrine_id, doctrine_id.replace("_", " ").title(), periods=list(self.project.faction.periods or ["mid"])))
        self._refresh_doctrine_table()
        self._project_changed(f"Doctrine ajoutee: {doctrine_id}")

    def duplicate_doctrine(self) -> None:
        self._sync_doctrine_table()
        row = self.doctrine_table.currentRow()
        if row < 0 or row >= len(self.project.doctrines):
            return
        source = self.project.doctrines[row]
        self._push_undo()
        existing = {doctrine.doctrine_id for doctrine in self.project.doctrines}
        base = f"{source.doctrine_id}_copy"
        doctrine_id = base
        index = 1
        while doctrine_id in existing:
            index += 1
            doctrine_id = f"{base}_{index}"
        self.project.doctrines.append(
            Doctrine(
                doctrine_id,
                f"{source.name or source.doctrine_id} copie",
                source.description,
                source.icon,
                list(source.periods),
                list(source.categories),
                list(source.squad_ids),
                list(source.exclusive_squad_ids),
                list(source.raw_entries),
            )
        )
        self._refresh_doctrine_table()
        self._project_changed(f"Doctrine dupliquee: {doctrine_id}")

    def sync_doctrine_table(self) -> None:
        self._push_undo()
        self._sync_doctrine_table()
        self._refresh_doctrine_table()
        self._project_changed("Doctrines enregistrees.")

    def remove_doctrine(self) -> None:
        self._sync_doctrine_table()
        row = self.doctrine_table.currentRow()
        if row < 0 or row >= len(self.project.doctrines):
            return
        self._push_undo()
        removed = self.project.doctrines[row].doctrine_id
        del self.project.doctrines[row]
        self._refresh_doctrine_table()
        self._project_changed(f"Doctrine retiree: {removed}")

    def add_research_node(self) -> None:
        if not hasattr(self, "research_unlock_combo"):
            return
        self._sync_research_positions_from_scene()
        self._sync_research_table()
        unlock = self.research_unlock_combo.currentData()
        if not unlock:
            return
        self._push_undo()
        existing = next((node for node in self.project.research if node.unlock_id == unlock), None)
        node_id = unlock.replace("(", "_").replace(")", "")
        prereq = [p for p in self.research_prereq_edit.text().split() if p]
        if existing:
            existing.costs = self.research_cost.value()
            existing.prerequisites = prereq
        else:
            x = len(self.project.research) * 2
            y = 2
            self.project.research.append(ResearchNode(node_id, unlock, self.research_cost.value(), prereq, x, y))
        self._refresh_research_scene()
        self._project_changed(f"Noeud de recherche ajoute/mis a jour: {unlock}")

    def sync_research_table(self) -> None:
        if not hasattr(self, "research_table"):
            return
        self._push_undo()
        self._sync_research_table()
        self._refresh_research_scene()
        self._project_changed("Arbre de recherche synchronise.")

    def remove_research_node(self) -> None:
        if not hasattr(self, "research_scene") or not hasattr(self, "research_table"):
            return
        selected_unlock = ""
        for item in self.research_scene.selectedItems():
            if isinstance(item, ResearchNodeItem):
                selected_unlock = item.node.unlock_id
                break
        if not selected_unlock:
            row = self.research_table.currentRow()
            if row >= 0:
                selected_unlock = self._table_text(self.research_table, row, 1)
        if not selected_unlock:
            return
        self._push_undo()
        self.project.research = [node for node in self.project.research if node.unlock_id != selected_unlock]
        for node in self.project.research:
            node.prerequisites = [prereq for prereq in node.prerequisites if prereq != selected_unlock]
        self._refresh_research_scene()
        self._project_changed(f"Noeud de recherche retire: {selected_unlock}")

    def link_selected_research_nodes(self) -> None:
        pair = self._selected_research_node_pair()
        if not pair:
            QMessageBox.information(self, "Arbre de recherche", "Selectionnez exactement deux noeuds dans la scene.")
            return
        self._push_undo()
        source, target = pair
        if source.unlock_id not in target.prerequisites:
            target.prerequisites.append(source.unlock_id)
        self._refresh_research_scene()
        self._project_changed(f"Lien de recherche ajoute: {source.unlock_id} -> {target.unlock_id}")

    def unlink_selected_research_nodes(self) -> None:
        pair = self._selected_research_node_pair()
        if not pair:
            QMessageBox.information(self, "Arbre de recherche", "Selectionnez exactement deux noeuds dans la scene.")
            return
        self._push_undo()
        first, second = pair
        first.prerequisites = [prereq for prereq in first.prerequisites if prereq != second.unlock_id]
        second.prerequisites = [prereq for prereq in second.prerequisites if prereq != first.unlock_id]
        self._refresh_research_scene()
        self._project_changed(f"Lien de recherche retire entre {first.unlock_id} et {second.unlock_id}")

    def regenerate_localization(self) -> None:
        if not self._refreshing_ui:
            self._push_undo()
        existing = {entry.context: entry for entry in self.project.localization}
        from ..generation import localization_with_defaults

        self.project.localization = list({e.context: e for e in localization_with_defaults(self.project)}.values())
        for entry in self.project.localization:
            old = existing.get(entry.context)
            if old:
                entry.english = old.english or entry.english
                entry.french = old.french or entry.french
        self._refresh_loc_table()
        if not self._refreshing_ui:
            self._project_changed("Localisations regenerees.")

    def save_localization_table(self) -> None:
        if not self._refreshing_ui:
            self._push_undo()
        entries: list[LocalizationEntry] = []
        for row in range(self.loc_table.rowCount()):
            context = self.loc_table.item(row, 0).text() if self.loc_table.item(row, 0) else ""
            english = self.loc_table.item(row, 1).text() if self.loc_table.item(row, 1) else ""
            french = self.loc_table.item(row, 2).text() if self.loc_table.item(row, 2) else ""
            if context:
                entries.append(LocalizationEntry(context, english, french))
        self.project.localization = entries
        if not self._refreshing_ui:
            self._project_changed("Localisations enregistrees.")

    def run_validation(self) -> None:
        self._sync_all_from_ui()
        issues = validate_project(self.project, self.catalog)
        self._validation_issues = issues
        self.validation_table.setRowCount(len(issues))
        colors = {"erreur": QColor("#f8d7da"), "avertissement": QColor("#fff3cd"), "info": QColor("#d1ecf1")}
        for row, issue in enumerate(issues):
            values = [issue.severity, issue.code, issue.message, issue.tab]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setBackground(QBrush(colors.get(issue.severity, QColor("white"))))
                self.validation_table.setItem(row, col, item)

    def open_validation_issue(self, row: int, _column: int) -> None:
        issues = getattr(self, "_validation_issues", [])
        if row < 0 or row >= len(issues):
            return
        issue = issues[row]
        if issue.tab:
            self._open_tab(issue.tab)
        project_focus = {
            "goh_root": self.goh_root_edit,
            "vanilla_extracted_root": self.vanilla_extract_edit,
            "mods_root": self.mods_root_edit,
            "project_resource_root": self.project_resource_edit,
            "personal_mods": self.mod_list,
            "output_path": self.output_path_edit,
        }.get(issue.field)
        focus = project_focus or {
            "catalog_missing": self.goh_root_edit,
            "catalog_empty": self.goh_root_edit,
            "faction_id": self.faction_id_edit,
            "faction_name": self.faction_name_edit,
            "faction_side": self.side_edit,
            "breed_id": self.breed_id_edit,
            "breed_path": self.breed_path_edit,
            "skin_missing": self.breed_skin_edit,
            "portrait_missing": self.breed_portrait_edit,
            "weapon_missing": self.inventory_table,
            "weapon_not_infantry": self.inventory_table,
            "ammo_missing": self.inventory_table,
            "ammo_incompatible": self.inventory_table,
            "helmet_not_headgear": self.breed_helmet_edit,
            "squad_id": self.squad_id_edit,
            "squad_empty": self.squad_members_table,
            "member_count": self.squad_members_table,
            "breed_missing": self.squad_members_table,
            "vehicle_crew_mismatch": self.squad_members_table,
            "missing_mp": self.mp_table,
            "loc_en_missing": self.loc_table,
            "loc_fr_missing": self.loc_table,
            "vehicle_missing": self.project_vehicle_table,
            "vehicle_destroyed_variant": self.project_vehicle_table,
            "custom_dependency_missing": self.project_vehicle_table,
        }.get(issue.code)
        if focus:
            focus.setFocus()

    def _open_tab(self, tab_name: str) -> None:
        aliases = {
            "Armes E/M/L": "Escarmouche",
            "Vehicules et canons": "Escarmouche",
            "Arbre de recherche": "Validation et export",
        }
        tab_name = aliases.get(tab_name, tab_name)
        for index in range(self.tabs.count()):
            if self.tabs.tabText(index) == tab_name:
                self.tabs.setCurrentIndex(index)
                return

    def refresh_export_preview(self) -> None:
        self._sync_sources_from_ui()
        plan = build_export_plan(self.project, self.catalog)
        self._export_plan_cache = plan
        self.export_files_list.clear()
        for rel in sorted(plan.files):
            self.export_files_list.addItem(rel)
        for rel in sorted(plan.binary_files):
            item = QListWidgetItem(rel)
            item.setToolTip("Ressource copiee depuis un mod ou depuis le dossier projet.")
            self.export_files_list.addItem(item)
        if plan.files or plan.binary_files:
            self.export_files_list.setCurrentRow(0)

    def _show_export_file(self, row: int) -> None:
        plan = getattr(self, "_export_plan_cache", None)
        if not plan or row < 0:
            return
        rel = self.export_files_list.item(row).text()
        if rel in plan.files:
            text = plan.files[rel]
            target = Path(self.project.sources.output_path) / rel if self.project.sources.output_path else None
            if target and target.exists():
                try:
                    existing = target.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    existing = target.read_text(encoding="utf-8", errors="replace")
                diff = preview_diff(existing, text, fromfile=f"existant/{rel}", tofile=f"nouveau/{rel}")
                text = text + "\n\n; --- Comparaison avec le fichier existant ---\n" + (diff or "; Aucun changement detecte.")
            self.export_preview.setPlainText(text)
            return
        if rel in plan.binary_files:
            size = len(plan.binary_files[rel])
            self.export_preview.setPlainText(f"Ressource copiee octet pour octet.\n\nChemin exporte: {rel}\nTaille: {size} octets")

    def _refresh_catalog_table(self) -> None:
        if not self.catalog:
            self.catalog_table.setRowCount(0)
            return
        current_types = [""] + sorted(self.catalog.resources)
        selected = self.catalog_type.currentData()
        self.catalog_type.blockSignals(True)
        self.catalog_type.clear()
        self.catalog_type.addItem("Tous les types", "")
        for t in current_types[1:]:
            self.catalog_type.addItem(t, t)
        if selected:
            index = self.catalog_type.findData(selected)
            if index >= 0:
                self.catalog_type.setCurrentIndex(index)
        self.catalog_type.blockSignals(False)
        text = normalize_search_text(self.catalog_search.text())
        typ = self.catalog_type.currentData() or ""
        origin = self.catalog_origin.currentData() or ""
        items = []
        for item in self.catalog.all_items():
            if typ and item.resource_type != typ:
                continue
            if origin and item.origin_kind != origin:
                continue
            haystack = normalize_search_text(
                f"{item.resource_id} {item.path} {item.origin_name} {item.origin_kind} {item.metadata.get('resource_category', '')}"
            )
            if text and text not in haystack:
                continue
            items.append(item)
        self.catalog_table.setRowCount(len(items))
        for row, item in enumerate(items):
            self.catalog_table.setItem(row, 0, QTableWidgetItem(item.resource_id))
            self.catalog_table.setItem(row, 1, QTableWidgetItem(item.resource_type))
            self.catalog_table.setItem(row, 2, QTableWidgetItem(str(item.metadata.get("resource_category", ""))))
            self.catalog_table.setItem(row, 3, QTableWidgetItem(f"{item.origin_kind} [{item.origin_name}]"))
            self.catalog_table.setItem(row, 4, QTableWidgetItem(item.origin_name))
            self.catalog_table.setItem(row, 5, QTableWidgetItem(item.path))
        self._catalog_table_items = items

    def _show_catalog_details(self) -> None:
        row = self.catalog_table.currentRow()
        items = getattr(self, "_catalog_table_items", [])
        if row < 0 or row >= len(items):
            return
        item = items[row]
        category = item.metadata.get("resource_category", "")
        if category:
            index = self.catalog_category_override_combo.findText(str(category))
            if index >= 0:
                self.catalog_category_override_combo.setCurrentIndex(index)
        meta = "\n".join(f"{k}: {v}" for k, v in item.metadata.items())
        deps = "\n".join(item.dependencies)
        self.catalog_details.setPlainText(
            f"Identifiant: {item.resource_id}\nType: {item.resource_type}\nCategorie: {category}\nOrigine: {item.origin_kind} [{item.origin_name}]\nChemin: {item.path}\nSource: {item.source_path}\n\nMetadonnees:\n{meta}\n\nDependances:\n{deps}\n\nDefinition brute:\n{item.raw}"
        )

    def _refresh_resource_combos(self) -> None:
        self._refresh_period_combos()
        self._refresh_open_mod_faction_combo()
        self._refresh_import_faction_combo()
        self._refresh_weapon_pool_tables()
        current_weapon = self.weapon_combo.currentData() if hasattr(self, "weapon_combo") else ""
        weapon_category = _combo_filter_value(self.weapon_category_combo, {"Toutes armes infanterie"}) if hasattr(self, "weapon_category_combo") else ""
        weapon_origin = _combo_filter_value(self.weapon_source_combo, {"Toutes sources"}) if hasattr(self, "weapon_source_combo") else ""
        self.weapon_combo.clear()
        self.weapon_combo.addItem("Selectionner une arme", "")
        if self.catalog:
            weapons = [
                item
                for item in self.catalog.resources.get("weapon", {}).values()
                if is_infantry_weapon(item)
                and (not weapon_category or item.metadata.get("resource_category") == weapon_category)
                and (not weapon_origin or item.origin_kind == weapon_origin)
            ]
            for item in sorted(weapons, key=lambda i: (str(i.metadata.get("resource_category", "")), i.origin_name, i.resource_id)):
                label = _resource_combo_label(item)
                self.weapon_combo.addItem(label, item.resource_id)
                self.weapon_combo.setItemData(self.weapon_combo.count() - 1, item.path, Qt.ToolTipRole)
        if current_weapon:
            index = self.weapon_combo.findData(current_weapon)
            if index >= 0:
                self.weapon_combo.setCurrentIndex(index)
        self.helmet_combo.clear()
        self.helmet_combo.addItem("Selectionner un casque", "")
        if self.catalog:
            helmets = [
                item
                for item in self.catalog.resources.get("equipment", {}).values()
                if is_headgear(item)
            ]
            for item in sorted(helmets, key=lambda i: (i.origin_name, i.resource_id)):
                self.helmet_combo.addItem(_resource_combo_label(item), item.resource_id)
        breed_ids = [b.breed_id for b in self.project.breeds]
        role_filter = _combo_filter_value(self.member_role_filter_combo, {"Tous roles"}) if hasattr(self, "member_role_filter_combo") else ""
        roles = sorted(
            {
                str(breed.advanced.get("role", ""))
                for breed in self.project.breeds
                if breed.advanced.get("role")
            }
        )
        self.member_role_filter_combo.blockSignals(True)
        current_role = self.member_role_filter_combo.currentData()
        self.member_role_filter_combo.clear()
        self.member_role_filter_combo.addItem("Tous roles", "")
        for role in roles:
            self.member_role_filter_combo.addItem(role, role)
        if current_role:
            index = self.member_role_filter_combo.findData(current_role)
            if index >= 0:
                self.member_role_filter_combo.setCurrentIndex(index)
        self.member_role_filter_combo.blockSignals(False)
        self.member_breed_combo.clear()
        for breed in self.project.breeds:
            role = str(breed.advanced.get("role", ""))
            if role_filter and role != role_filter:
                continue
            label = f"{breed.breed_id} | {role or 'role manuel'}"
            self.member_breed_combo.addItem(label, breed.breed_id)
        self.squad_vehicle_combo.clear()
        for vehicle in self.project.vehicles:
            crew = f" | crew {vehicle.crew_count}" if vehicle.crew_count else ""
            label = vehicle.vehicle_id if not vehicle.source else f"{vehicle.vehicle_id} [{vehicle.source}]{crew}"
            self.squad_vehicle_combo.addItem(label, vehicle.vehicle_id)
        squad_ids = [s.squad_id for s in self.project.squads]
        combos = [self.mp_squad_combo]
        if hasattr(self, "cq_squad_combo"):
            combos.append(self.cq_squad_combo)
        for combo in combos:
            combo.clear()
            for squad_id in squad_ids:
                combo.addItem(squad_id, squad_id)
        if hasattr(self, "research_unlock_combo"):
            self.research_unlock_combo.clear()
            for squad_id in squad_ids:
                unlock = f"{squad_id}({self.project.faction.side})"
                self.research_unlock_combo.addItem(unlock, unlock)

    def _refresh_weapon_pool_tables(self) -> None:
        if not hasattr(self, "weapon_pool_selected"):
            return
        pools = {pool.period: pool for pool in ensure_weapon_pools(self.project)}
        for period, selected in self.weapon_pool_selected.items():
            pool = pools.get(period)
            if not pool:
                continue
            selected_rows: list[tuple[str, str]] = []
            for field_name in WEAPON_POOL_FIELDS:
                for weapon_id in getattr(pool, field_name):
                    selected_rows.append((field_name, weapon_id))
            selected.setRowCount(len(selected_rows))
            for row, (field_name, weapon_id) in enumerate(selected_rows):
                label_item = QTableWidgetItem(WEAPON_POOL_LABELS.get(field_name, field_name))
                label_item.setData(Qt.UserRole, field_name)
                selected.setItem(row, 0, label_item)
                selected.setItem(row, 1, QTableWidgetItem(weapon_id))

            available = self.weapon_pool_available[period]
            field_name = self.weapon_pool_category[period].currentData() or "other_weapons"
            search = normalize_search_text(self.weapon_pool_search[period].text())
            selected_ids = {weapon_id for _field, weapon_id in selected_rows}
            weapons = [
                item
                for item in weapons_for_pool_field(self.catalog, field_name)
                if item.resource_id not in selected_ids
                and (
                    not search
                    or search
                    in normalize_search_text(
                        f"{item.resource_id} {item.path} {item.origin_name} {item.metadata.get('resource_category', '')} {item.metadata.get('period', '')} {item.metadata.get('faction', '')}"
                    )
                )
            ]
            available.setRowCount(len(weapons))
            for row, item in enumerate(sorted(weapons, key=lambda i: (str(i.metadata.get("period", "")), i.origin_name, i.resource_id))):
                available.setItem(row, 0, QTableWidgetItem(item.resource_id))
                available.setItem(row, 1, QTableWidgetItem(str(item.metadata.get("resource_category", ""))))
                available.setItem(row, 2, QTableWidgetItem(str(item.metadata.get("period", ""))))
                available.setItem(row, 3, QTableWidgetItem(str(item.metadata.get("faction", ""))))
                available.setItem(row, 4, QTableWidgetItem(f"{item.origin_kind}:{item.origin_name}"))
        if hasattr(self, "weapon_pool_preview"):
            lines: list[str] = []
            for pool in self.project.weapon_pools:
                count = sum(len(getattr(pool, field_name)) for field_name in WEAPON_POOL_FIELDS)
                lines.append(f"{pool.period}: {count} armes selectionnees")
                for field_name in WEAPON_POOL_FIELDS:
                    values = getattr(pool, field_name)
                    if values:
                        lines.append(f"- {WEAPON_POOL_LABELS[field_name]}: {', '.join(values[:8])}" + ("..." if len(values) > 8 else ""))
            self.weapon_pool_preview.setPlainText("\n".join(lines))

    def _refresh_import_faction_combo(self) -> None:
        if not hasattr(self, "import_faction_combo"):
            return
        current = self.import_faction_combo.currentText().strip()
        fallback = self.project.faction.reference_faction or self.project.faction.side
        factions = catalog_factions(self.catalog) if self.catalog else []
        self.import_faction_combo.blockSignals(True)
        self.import_faction_combo.clear()
        self.import_faction_combo.addItem("Selectionner faction", "")
        for faction_id in factions:
            self.import_faction_combo.addItem(faction_id, faction_id)
        target = current if current and current != "Selectionner faction" else fallback
        if target:
            index = self.import_faction_combo.findText(target)
            if index >= 0:
                self.import_faction_combo.setCurrentIndex(index)
            else:
                self.import_faction_combo.setEditText(target)
        self.import_faction_combo.blockSignals(False)
        self._refresh_import_period_combo()

    def _refresh_open_mod_faction_combo(self) -> None:
        if not hasattr(self, "mod_faction_combo"):
            return
        current = self.mod_faction_combo.currentText().strip()
        factions = self._mod_factions_from_catalog()
        self.mod_faction_combo.blockSignals(True)
        self.mod_faction_combo.clear()
        self.mod_faction_combo.addItem("Selectionner faction du mod", "")
        for faction_id in factions:
            self.mod_faction_combo.addItem(faction_id, faction_id)
        target = current if current and current != "Selectionner faction du mod" else (self.project.faction.faction_id if self.project.faction.faction_id in factions else "")
        if target:
            index = self.mod_faction_combo.findText(target)
            if index >= 0:
                self.mod_faction_combo.setCurrentIndex(index)
            else:
                self.mod_faction_combo.setEditText(target)
        self.mod_faction_combo.blockSignals(False)

    def _mod_factions_from_catalog(self) -> list[str]:
        if not self.catalog:
            return []
        if self.open_mod_origin_name:
            factions = catalog_factions_for_source(self.catalog, self.open_mod_origin_name)
            if factions:
                return factions
        configured_names = {mod.name for mod in self.project.sources.personal_mods if mod.enabled}
        factions: set[str] = set()
        for origin_name in configured_names:
            factions.update(catalog_factions_for_source(self.catalog, origin_name))
        return sorted(factions)

    def _refresh_import_period_combo(self) -> None:
        if not hasattr(self, "import_period_combo"):
            return
        current = self.import_period_combo.currentData() or self.import_period_combo.currentText().strip()
        source_faction = _combo_filter_value(self.import_faction_combo, {"Selectionner faction"}) if hasattr(self, "import_faction_combo") else ""
        periods = catalog_periods_for_faction(self.catalog, source_faction) if self.catalog and source_faction else self._known_periods()
        self.import_period_combo.blockSignals(True)
        self.import_period_combo.clear()
        self.import_period_combo.addItem("Toutes periodes", "")
        for period in periods:
            self.import_period_combo.addItem(period, period)
        if current:
            index = self.import_period_combo.findData(current)
            if index >= 0:
                self.import_period_combo.setCurrentIndex(index)
            elif current != "Toutes periodes":
                self.import_period_combo.setEditText(str(current))
        self.import_period_combo.blockSignals(False)

    def _refresh_period_combos(self) -> None:
        periods = self._known_periods()
        combos = [
            getattr(self, "breed_period_combo", None),
            getattr(self, "bulk_period_combo", None),
            getattr(self, "squad_period_combo", None),
            getattr(self, "mp_period_combo", None),
            getattr(self, "cq_period_combo", None),
        ]
        for combo in combos:
            if combo is None:
                continue
            current = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(periods)
            if current:
                index = combo.findText(current)
                if index >= 0:
                    combo.setCurrentIndex(index)
                else:
                    combo.setEditText(current)
            combo.blockSignals(False)

    def _known_periods(self) -> list[str]:
        periods = set(KNOWN_PERIODS) | set(self.project.faction.periods)
        if self.catalog:
            for item in self.catalog.all_items():
                period = item.metadata.get("period")
                if isinstance(period, str) and period:
                    periods.add(period)
        return sorted(periods, key=lambda p: (p not in KNOWN_PERIODS, p))

    def _refresh_ammo_for_weapon(self) -> None:
        weapon_id = self.weapon_combo.currentData()
        ammo_ids = self.catalog.weapon_ammo_index.get(weapon_id, []) if self.catalog and weapon_id else []
        search = normalize_search_text(self.ammo_search_edit.text()) if hasattr(self, "ammo_search_edit") else ""
        if search and self.catalog:
            ammo_ids = [
                ammo_id
                for ammo_id in ammo_ids
                if search
                in normalize_search_text(
                    f"{ammo_id} {self.catalog.get('ammo', ammo_id).origin_name if self.catalog.get('ammo', ammo_id) else ''} {self.catalog.get('ammo', ammo_id).metadata.get('resource_category', '') if self.catalog.get('ammo', ammo_id) else ''}"
                )
            ]
        if not ammo_ids and weapon_id:
            self.compatible_ammo_table.setRowCount(1)
            self.compatible_ammo_table.setItem(0, 0, QTableWidgetItem(""))
            self.compatible_ammo_table.setItem(0, 1, QTableWidgetItem("Compatibilite non determinee"))
            refs = ", ".join(self.catalog.unresolved_weapon_refs.get(weapon_id, [])) if self.catalog else ""
            self.compatible_ammo_table.setItem(0, 2, QTableWidgetItem(refs))
            self.compatible_ammo_table.setItem(0, 3, QTableWidgetItem(""))
            return
        self.compatible_ammo_table.setRowCount(len(ammo_ids))
        for row, ammo_id in enumerate(ammo_ids):
            check = QTableWidgetItem("")
            check.setFlags(check.flags() | Qt.ItemIsUserCheckable)
            check.setCheckState(Qt.Checked if row == 0 else Qt.Unchecked)
            item = self.catalog.get("ammo", ammo_id) if self.catalog else None
            category = item.metadata.get("resource_category", "") if item else ""
            qty = "60" if "rifle" in ammo_id or "mgun" not in ammo_id else "200"
            self.compatible_ammo_table.setItem(row, 0, check)
            self.compatible_ammo_table.setItem(row, 1, QTableWidgetItem(ammo_id))
            self.compatible_ammo_table.setItem(row, 2, QTableWidgetItem(f"{category} [{item.origin_name}]" if item else ""))
            self.compatible_ammo_table.setItem(row, 3, QTableWidgetItem(qty))

    def _refresh_breed_list(self) -> None:
        row = self.breed_list.currentRow()
        self.breed_list.clear()
        for breed in self.project.breeds:
            self.breed_list.addItem(breed.breed_id)
        if self.project.breeds:
            self.breed_list.setCurrentRow(max(0, min(row, len(self.project.breeds) - 1)))

    def _refresh_inventory_table(self) -> None:
        breed = self._current_breed()
        items = breed.inventory if breed else []
        self.inventory_table.setRowCount(len(items))
        for row, item in enumerate(items):
            self.inventory_table.setItem(row, 0, QTableWidgetItem(item.item_id))
            self.inventory_table.setItem(row, 1, QTableWidgetItem(item.item_type))
            self.inventory_table.setItem(row, 2, QTableWidgetItem(str(item.quantity)))
            self.inventory_table.setItem(row, 3, QTableWidgetItem(item.compatible_with))

    def _refresh_breed_preview(self) -> None:
        breed = self._current_breed()
        self.breed_preview.setPlainText(generate_breed_file(breed) if breed else "")

    def _refresh_vehicle_tables(self) -> None:
        text = normalize_search_text(self.vehicle_filter.text())
        vehicles = list(self.catalog.resources.get("vehicle", {}).values()) if self.catalog else []
        show_technical = self.vehicle_show_technical.isChecked() if hasattr(self, "vehicle_show_technical") else False
        vehicles = [
            v
            for v in vehicles
            if (show_technical or is_playable_vehicle(v))
            and (
                not text
                or text
                in normalize_search_text(
                    f"{v.resource_id} {v.path} {v.origin_name} {v.metadata.get('category', '')}"
                )
            )
        ]
        self.vehicle_catalog_table.setRowCount(len(vehicles))
        for row, vehicle in enumerate(vehicles):
            self.vehicle_catalog_table.setItem(row, 0, QTableWidgetItem(vehicle.resource_id))
            self.vehicle_catalog_table.setItem(row, 1, QTableWidgetItem(vehicle.origin_name))
            self.vehicle_catalog_table.setItem(row, 2, QTableWidgetItem(vehicle.metadata.get("category", "")))
            self.vehicle_catalog_table.setItem(row, 3, QTableWidgetItem(str(vehicle.metadata.get("crew_count", "") or "")))
            self.vehicle_catalog_table.setItem(row, 4, QTableWidgetItem("oui" if vehicle.metadata.get("playable", True) else "non"))
            self.vehicle_catalog_table.setItem(row, 5, QTableWidgetItem(vehicle.path))
        self._vehicle_catalog_items = vehicles
        self.project_vehicle_table.setRowCount(len(self.project.vehicles))
        for row, vehicle in enumerate(self.project.vehicles):
            self.project_vehicle_table.setItem(row, 0, QTableWidgetItem(vehicle.vehicle_id))
            self.project_vehicle_table.setItem(row, 1, QTableWidgetItem(vehicle.source))
            self.project_vehicle_table.setItem(row, 2, QTableWidgetItem(vehicle.mode))
            self.project_vehicle_table.setItem(row, 3, QTableWidgetItem(vehicle.category))
            self.project_vehicle_table.setItem(row, 4, QTableWidgetItem(vehicle.period))
            self.project_vehicle_table.setItem(row, 5, QTableWidgetItem(vehicle.role))
            self.project_vehicle_table.setItem(row, 6, QTableWidgetItem(str(vehicle.cost)))
            self.project_vehicle_table.setItem(row, 7, QTableWidgetItem(vehicle.level))
            self.project_vehicle_table.setItem(row, 8, QTableWidgetItem(str(vehicle.crew_count)))
            self.project_vehicle_table.setItem(row, 9, QTableWidgetItem(str(vehicle.commander_count)))
            self.project_vehicle_table.setItem(row, 10, QTableWidgetItem(str(vehicle.passenger_count)))

    def _refresh_squad_list(self) -> None:
        row = self.squad_list.currentRow()
        self.squad_list.clear()
        for squad in self.project.squads:
            self.squad_list.addItem(squad.squad_id)
        if self.project.squads:
            self.squad_list.setCurrentRow(max(0, min(row, len(self.project.squads) - 1)))

    def _refresh_squad_members_table(self) -> None:
        squad = self._current_squad()
        members = squad.members if squad else []
        self.squad_members_table.setRowCount(len(members))
        for row, member in enumerate(members):
            self.squad_members_table.setItem(row, 0, QTableWidgetItem(member.breed_id))
            self.squad_members_table.setItem(row, 1, QTableWidgetItem(str(member.count)))
        if hasattr(self, "squad_total_label"):
            self.squad_total_label.setText(f"Total soldats: {sum(member.count for member in members)}")

    def _refresh_squad_vehicles_table(self) -> None:
        squad = self._current_squad()
        vehicles = squad.vehicles if squad else []
        self.squad_vehicles_table.setRowCount(len(vehicles))
        for row, vehicle_id in enumerate(vehicles):
            self.squad_vehicles_table.setItem(row, 0, QTableWidgetItem(vehicle_id))

    def _refresh_squad_preview(self) -> None:
        squad = self._current_squad()
        if squad:
            mp_entry = next((entry for entry in self.project.multiplayer if entry.squad_id == squad.squad_id), None)
            if mp_entry:
                self.squad_preview.setPlainText(generate_squad_entry(self.project, squad, conquest=False, multiplayer_entry=mp_entry))
            else:
                self.squad_preview.setPlainText(generate_squad_entry(self.project, squad, conquest=False, multiplayer_entry=MultiplayerEntry(squad.squad_id, period=squad.period, cost=squad.cost)))

    def _refresh_mp_table(self) -> None:
        self.mp_table.setRowCount(len(self.project.multiplayer))
        for row, entry in enumerate(self.project.multiplayer):
            self.mp_table.setItem(row, 0, QTableWidgetItem(entry.squad_id))
            self.mp_table.setItem(row, 1, QTableWidgetItem(entry.category))
            self.mp_table.setItem(row, 2, QTableWidgetItem(entry.period))
            self.mp_table.setItem(row, 3, QTableWidgetItem(str(entry.cost)))
            self.mp_table.setItem(row, 4, QTableWidgetItem(entry.level))

    def _refresh_cq_table(self) -> None:
        if not hasattr(self, "cq_table"):
            return
        self.cq_table.setRowCount(len(self.project.conquest))
        for row, entry in enumerate(self.project.conquest):
            self.cq_table.setItem(row, 0, QTableWidgetItem(entry.squad_id))
            self.cq_table.setItem(row, 1, QTableWidgetItem(entry.category))
            self.cq_table.setItem(row, 2, QTableWidgetItem(entry.period))
            self.cq_table.setItem(row, 3, QTableWidgetItem(str(entry.min_stage)))
            self.cq_table.setItem(row, 4, QTableWidgetItem(str(entry.max_stage)))

    def _refresh_research_scene(self) -> None:
        if not hasattr(self, "research_scene"):
            return
        self.research_scene.clear()
        self._research_items: list[ResearchNodeItem] = []
        by_unlock: dict[str, ResearchNodeItem] = {}
        for node in self.project.research:
            item = ResearchNodeItem(node)
            self._research_items.append(item)
            by_unlock[node.unlock_id] = item
            self.research_scene.addItem(item)
        for node in self.project.research:
            target = by_unlock.get(node.unlock_id)
            if not target:
                continue
            target_center = target.pos() + QPointF(60, 19)
            for prereq in node.prerequisites:
                source = by_unlock.get(prereq)
                if not source:
                    continue
                source_center = source.pos() + QPointF(60, 19)
                line = QGraphicsLineItem(source_center.x(), source_center.y(), target_center.x(), target_center.y())
                line.setPen(QPen(QColor("#667085"), 2))
                line.setZValue(-1)
                self.research_scene.addItem(line)
        self._refresh_research_table()

    def _sync_research_positions_from_scene(self) -> None:
        row_by_unlock = {}
        if hasattr(self, "research_table"):
            row_by_unlock = {
                self._table_text(self.research_table, row, 1): row
                for row in range(self.research_table.rowCount())
            }
        for item in getattr(self, "_research_items", []):
            pos = item.pos()
            item.node.x = round(pos.x() / RESEARCH_GRID_X)
            item.node.y = round(pos.y() / RESEARCH_GRID_Y)
            row = row_by_unlock.get(item.node.unlock_id)
            if row is not None:
                self.research_table.setItem(row, 4, QTableWidgetItem(str(item.node.x)))
                self.research_table.setItem(row, 5, QTableWidgetItem(str(item.node.y)))

    def _selected_research_node_pair(self) -> tuple[ResearchNode, ResearchNode] | None:
        if not hasattr(self, "research_scene"):
            return None
        self._sync_research_positions_from_scene()
        items = [
            item
            for item in self.research_scene.selectedItems()
            if isinstance(item, ResearchNodeItem)
        ]
        if len(items) != 2:
            return None
        items.sort(key=lambda item: (item.node.x, item.node.y, item.node.unlock_id))
        return items[0].node, items[1].node

    def _refresh_research_table(self) -> None:
        if not hasattr(self, "research_table"):
            return
        self.research_table.setRowCount(len(self.project.research))
        for row, node in enumerate(self.project.research):
            self.research_table.setItem(row, 0, QTableWidgetItem(node.node_id))
            self.research_table.setItem(row, 1, QTableWidgetItem(node.unlock_id))
            self.research_table.setItem(row, 2, QTableWidgetItem(str(node.costs)))
            self.research_table.setItem(row, 3, QTableWidgetItem(" ".join(node.prerequisites)))
            self.research_table.setItem(row, 4, QTableWidgetItem(str(node.x)))
            self.research_table.setItem(row, 5, QTableWidgetItem(str(node.y)))

    def _refresh_doctrine_table(self) -> None:
        if not hasattr(self, "doctrine_table"):
            return
        self.doctrine_table.setRowCount(len(self.project.doctrines))
        for row, doctrine in enumerate(self.project.doctrines):
            self.doctrine_table.setItem(row, 0, QTableWidgetItem(doctrine.doctrine_id))
            self.doctrine_table.setItem(row, 1, QTableWidgetItem(doctrine.name))
            self.doctrine_table.setItem(row, 2, QTableWidgetItem(doctrine.description))
            self.doctrine_table.setItem(row, 3, QTableWidgetItem(doctrine.icon))
            self.doctrine_table.setItem(row, 4, QTableWidgetItem(" ".join(doctrine.periods)))
            self.doctrine_table.setItem(row, 5, QTableWidgetItem(" ".join(doctrine.categories)))
            self.doctrine_table.setItem(row, 6, QTableWidgetItem(" ".join(doctrine.squad_ids)))
            self.doctrine_table.setItem(row, 7, QTableWidgetItem(" ".join(doctrine.exclusive_squad_ids)))

    def _refresh_loc_table(self) -> None:
        self.loc_table.setRowCount(len(self.project.localization))
        for row, entry in enumerate(self.project.localization):
            self.loc_table.setItem(row, 0, QTableWidgetItem(entry.context))
            self.loc_table.setItem(row, 1, QTableWidgetItem(entry.english))
            self.loc_table.setItem(row, 2, QTableWidgetItem(entry.french))

    def _current_breed(self) -> Breed | None:
        if 0 <= self.current_breed_index < len(self.project.breeds):
            return self.project.breeds[self.current_breed_index]
        return None

    def _current_squad(self) -> Squad | None:
        if 0 <= self.current_squad_index < len(self.project.squads):
            return self.project.squads[self.current_squad_index]
        return None

    def _browse_goh_root(self) -> None:
        self._browse_into(self.goh_root_edit, "Dossier Gates of Hell")

    def _browse_vanilla_extract(self) -> None:
        self._browse_into(self.vanilla_extract_edit, "Dossier Vanilla extrait")

    def _browse_mods_root(self) -> None:
        self._browse_into(self.mods_root_edit, "Dossier des mods")

    def _browse_project_resource(self) -> None:
        self._browse_into(self.project_resource_edit, "Ressources du projet")

    def _browse_output(self) -> None:
        self._browse_into(self.output_path_edit, "Dossier de sortie")

    def _browse_into(self, edit: QLineEdit, title: str) -> None:
        path = QFileDialog.getExistingDirectory(self, title, edit.text())
        if path:
            edit.setText(path)

    def _choose_color(self) -> None:
        color = QColorDialog.getColor(QColor(self.color_edit.text() or "#506070"), self, "Couleur de faction")
        if color.isValid():
            self.color_edit.setText(color.name())

    def _log(self, message: str) -> None:
        self.project_log.append(message)


def _with_browse(edit: QLineEdit, callback) -> QWidget:
    button = QPushButton("Parcourir")
    button.setToolTip("Ouvre une fenetre pour choisir un dossier sur le disque.")
    button.clicked.connect(callback)
    return _with_button(edit, button)


def _path_key(path: str) -> str:
    try:
        return str(Path(path).resolve()).casefold()
    except OSError:
        return str(Path(path)).casefold()


def _with_button(edit: QLineEdit, button: QPushButton) -> QWidget:
    widget = QWidget()
    layout = QHBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(edit)
    layout.addWidget(button)
    return widget


def _set_tip(widget: QWidget, text: str) -> None:
    widget.setToolTip(text)
    widget.setStatusTip(text)


def _set_header_tips(table: QTableWidget, tips: list[str]) -> None:
    for column, text in enumerate(tips):
        item = table.horizontalHeaderItem(column)
        if item is not None:
            item.setToolTip(text)


def _make_searchable_combo(combo: QComboBox) -> None:
    combo.setEditable(True)
    combo.setInsertPolicy(QComboBox.NoInsert)
    completer = QCompleter(combo.model(), combo)
    completer.setCaseSensitivity(Qt.CaseInsensitive)
    completer.setFilterMode(Qt.MatchContains)
    combo.setCompleter(completer)


def _resource_combo_label(item) -> str:
    category = item.metadata.get("resource_category") or item.metadata.get("category") or "sans categorie"
    faction = item.metadata.get("faction", "")
    period = item.metadata.get("period", "")
    context = " ".join(part for part in (category, faction, period) if part)
    return f"{item.resource_id} | {context} | {item.origin_kind}:{item.origin_name}"


def _combo_filter_value(combo: QComboBox, empty_labels: set[str]) -> str:
    data = combo.currentData()
    if isinstance(data, str) and data:
        return data
    text = combo.currentText().strip()
    return "" if not text or text in empty_labels else text


def _period_from_breed_path(path: str) -> str:
    parts = Path(path.replace("\\", "/")).parts
    for period in KNOWN_PERIODS:
        if period in parts:
            return period
    return ""


def _set_breed_path_period(path: str, period: str, faction_id: str, breed_id: str) -> str:
    clean = path.replace("\\", "/").strip("/")
    parts = list(Path(clean).parts)
    if not period:
        return clean
    if len(parts) >= 4 and parts[0] == "mp":
        parts[2] = period
        return "/".join(parts)
    return f"mp/{faction_id}/{period}/{breed_id}"


def _split_words(text: str) -> list[str]:
    return [part for part in text.split() if part]


def _append_word(text: str, word: str) -> str:
    words = _split_words(text)
    if word not in words:
        words.append(word)
    return " ".join(words)


def _menu_tip(text: str) -> str:
    return {
        "Nouveau": "Cree un projet de faction vide.",
        "Ouvrir": "Ouvre un fichier .gohfaction.json existant.",
        "Enregistrer": "Enregistre le projet courant.",
        "Enregistrer sous": "Enregistre une copie du projet dans un nouveau fichier.",
        "Fermer": "Ferme le projet courant et revient a un projet vide.",
        "Exporter": "Genere les fichiers du mod dans le dossier de sortie.",
    }.get(text, "")
