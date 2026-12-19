from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..generation import export_project
from ..models import Catalog, FactionProject
from ..quick_multiplayer import (
    QUICK_UNIT_CATEGORIES,
    QuickMultiplayerInstallResult,
    QuickMultiplayerSettings,
    build_quick_multiplayer_plan,
    default_quick_settings,
    filter_quick_unit_candidates,
    install_quick_multiplayer,
    list_quick_unit_candidates,
)


class QuickMultiplayerDialog(QDialog):
    def __init__(
        self,
        project: FactionProject,
        catalog: Catalog | None,
        parent=None,
        before_install: Callable[[], None] | None = None,
        on_installed: Callable[[QuickMultiplayerInstallResult], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.project = project
        self.catalog = catalog
        self.before_install = before_install
        self.on_installed = on_installed
        self.settings = default_quick_settings(project)
        self.selected_unit_ids: set[str] = set()
        self.setWindowTitle("Creer un Multiplayer rapide")
        self.resize(1120, 760)
        self._build_ui()
        self._load_templates()
        self._refresh_candidates()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs)
        self._build_setup_tab()
        self._build_units_tab()
        self._build_preview_tab()
        footer = QHBoxLayout()
        preview = QPushButton("Previsualiser")
        preview.setToolTip("Genere un apercu du roster Multiplayer rapide sans modifier le projet.")
        preview.clicked.connect(self.preview_plan)
        validate = QPushButton("Valider")
        validate.setToolTip("Controle les references, equipages, periodes, couts et identifiants critiques.")
        validate.clicked.connect(self.validate_plan)
        generate = QPushButton("Generer")
        generate.setToolTip("Installe les squads et entrees Multiplayer dans le projet ouvert.")
        generate.clicked.connect(lambda: self.generate(export=False))
        generate_export = QPushButton("Generer et installer dans le mod")
        generate_export.setToolTip("Installe le roster dans le projet puis exporte les fichiers vers le dossier de sortie.")
        generate_export.clicked.connect(lambda: self.generate(export=True))
        close = QPushButton("Fermer")
        close.clicked.connect(self.close)
        footer.addWidget(preview)
        footer.addWidget(validate)
        footer.addWidget(generate)
        footer.addWidget(generate_export)
        footer.addStretch(1)
        footer.addWidget(close)
        outer.addLayout(footer)

    def _build_setup_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        row = QHBoxLayout()
        self.faction_edit = QLineEdit(self.project.faction.faction_id)
        self.faction_edit.setToolTip("Faction cible du projet. Elle sera utilisee dans les noms de squads et fichiers MP.")
        self.period_combo = QComboBox()
        self.period_combo.addItems(["early", "mid", "late"])
        self.period_combo.setCurrentText(self.settings.period)
        self.period_combo.setToolTip("Periode Multiplayer cible. Elle filtre les unites proposees.")
        self.period_combo.currentIndexChanged.connect(self._refresh_candidates)
        self.roster_name_edit = QLineEdit(self.settings.roster_name)
        self.roster_name_edit.setToolTip("Nom interne sauvegarde avec le modele reutilisable.")
        row.addWidget(QLabel("Faction"))
        row.addWidget(self.faction_edit, 1)
        row.addWidget(QLabel("Periode"))
        row.addWidget(self.period_combo)
        row.addWidget(QLabel("Nom roster"))
        row.addWidget(self.roster_name_edit, 2)
        layout.addLayout(row)

        source_row = QHBoxLayout()
        self.vanilla_check = QCheckBox("Vanilla")
        self.vanilla_check.setChecked(True)
        self.mods_check = QCheckBox("Mods personnels")
        self.mods_check.setChecked(True)
        self.project_check = QCheckBox("Projet actuel")
        self.project_check.setChecked(True)
        for check in (self.vanilla_check, self.mods_check, self.project_check):
            check.setToolTip("Source autorisee pour les listes de vehicules, canons et supports.")
            check.stateChanged.connect(self._refresh_candidates)
            source_row.addWidget(check)
        source_row.addStretch(1)
        layout.addLayout(source_row)

        filter_row = QHBoxLayout()
        self.period_filter_combo = QComboBox()
        self.period_filter_combo.addItem("Periode exacte", "exact")
        self.period_filter_combo.addItem("Toutes periodes", "all")
        self.period_filter_combo.addItem("Periode minimale et maximale", "range")
        self.period_filter_combo.setToolTip("Mode de filtrage des periodes pour les unites proposees.")
        self.min_period_combo = QComboBox()
        self.min_period_combo.addItems(["early", "mid", "late"])
        self.max_period_combo = QComboBox()
        self.max_period_combo.addItems(["early", "mid", "late"])
        self.max_period_combo.setCurrentText("late")
        self.unknown_period_check = QCheckBox("Afficher sans periode")
        self.unknown_period_check.setChecked(True)
        self.unknown_period_check.setToolTip("Garde visibles les ressources dont la periode n'est pas detectee.")
        for combo in (self.period_filter_combo, self.min_period_combo, self.max_period_combo):
            combo.currentIndexChanged.connect(self._refresh_candidates)
        self.unknown_period_check.stateChanged.connect(self._refresh_candidates)
        filter_row.addWidget(self.period_filter_combo)
        filter_row.addWidget(QLabel("Min"))
        filter_row.addWidget(self.min_period_combo)
        filter_row.addWidget(QLabel("Max"))
        filter_row.addWidget(self.max_period_combo)
        filter_row.addWidget(self.unknown_period_check)
        filter_row.addStretch(1)
        layout.addLayout(filter_row)

        power_row = QHBoxLayout()
        self.power_spin = QSpinBox()
        self.power_spin.setRange(1, 5)
        self.power_spin.setValue(2)
        self.power_spin.setToolTip("Niveau general indicatif. Les niveaux MP restent ajustes par categorie.")
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Fusionner avec l'existant", "merge")
        self.mode_combo.addItem("Remplacer les entrees generees", "replace")
        self.mode_combo.addItem("Mettre a jour seulement les couts", "update_costs")
        self.mode_combo.setToolTip("Comportement si le Multiplayer existe deja. Les blocs inconnus ne sont pas supprimes.")
        self.template_combo = QComboBox()
        self.template_combo.setEditable(True)
        self.template_combo.setToolTip("Nom du modele de selection sauvegarde dans le fichier projet.")
        save_template = QPushButton("Sauvegarder modele")
        save_template.setToolTip("Sauvegarde la selection courante comme modele reutilisable dans le projet.")
        save_template.clicked.connect(self.save_template)
        power_row.addWidget(QLabel("Puissance"))
        power_row.addWidget(self.power_spin)
        power_row.addWidget(self.mode_combo)
        power_row.addWidget(QLabel("Modele"))
        power_row.addWidget(self.template_combo, 2)
        power_row.addWidget(save_template)
        layout.addLayout(power_row)
        layout.addWidget(QLabel("Breeds disponibles"))
        self.breed_list = QListWidget()
        self.breed_list.setToolTip("Cochez les breeds autorises pour composer les squads d'infanterie et les equipages.")
        for breed in self.project.breeds:
            breed_item = QListWidgetItem(breed.breed_id)
            breed_item.setFlags(breed_item.flags() | Qt.ItemIsUserCheckable)
            breed_item.setCheckState(Qt.Checked)
            breed_item.setToolTip(f"{breed.path} | role: {breed.advanced.get('role', '')}")
            self.breed_list.addItem(breed_item)
        layout.addWidget(self.breed_list, 2)
        layout.addStretch(1)
        self.tabs.addTab(tab, "1 Faction et periode")

    def _build_units_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        filters = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Recherche nom, identifiant, categorie, faction, source")
        self.search_edit.setToolTip("Filtre instantane par nom, identifiant, categorie, periode, faction, source ou armement detecte.")
        self.search_edit.textChanged.connect(self._refresh_candidates)
        self.category_combo = QComboBox()
        self.category_combo.addItem("Toutes categories", "")
        for category in QUICK_UNIT_CATEGORIES:
            self.category_combo.addItem(category, category)
        self.category_combo.currentIndexChanged.connect(self._refresh_candidates)
        filters.addWidget(self.search_edit, 3)
        filters.addWidget(self.category_combo, 1)
        layout.addLayout(filters)

        body = QHBoxLayout()
        self.units_table = QTableWidget(0, 8)
        self.units_table.setHorizontalHeaderLabels(["Sel", "Identifiant", "Categorie", "Periode", "Faction", "Source", "Crew", "Chemin"])
        self.units_table.itemChanged.connect(self._table_item_changed)
        self.units_table.setToolTip("Cochez les canons, transports, supports, chars et autres unites a incorporer.")
        body.addWidget(self.units_table, 3)
        side = QVBoxLayout()
        select_all = QPushButton("Tout selectionner")
        select_all.clicked.connect(self.select_all_visible)
        clear = QPushButton("Tout deselectionner")
        clear.clicked.connect(self.clear_selection)
        select_category = QPushButton("Selectionner categorie")
        select_category.clicked.connect(self.select_current_category)
        remove_selected = QPushButton("Supprimer selection")
        remove_selected.clicked.connect(self.remove_selected_visible)
        for button in (select_all, clear, select_category, remove_selected):
            button.setToolTip("Action rapide sur les unites visibles dans la table.")
            side.addWidget(button)
        side.addWidget(QLabel("Unites selectionnees"))
        self.selected_list = QListWidget()
        self.selected_list.setToolTip("Resume des unites qui seront ajoutees comme entrees Multiplayer.")
        side.addWidget(self.selected_list, 1)
        body.addLayout(side, 1)
        layout.addLayout(body)
        self.tabs.addTab(tab, "2 Selection des unites")

    def _build_preview_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.cost_table = QTableWidget(0, 5)
        self.cost_table.setHorizontalHeaderLabels(["Unite", "Cout", "Verrou", "Confiance", "References"])
        self.cost_table.setToolTip("Modifiez un cout puis cochez Verrou pour empecher le recalcul automatique.")
        layout.addWidget(self.cost_table, 1)
        self.preview_text = QTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setToolTip("Resume du plan genere: squads, couts, references Vanilla, avertissements et erreurs.")
        layout.addWidget(self.preview_text)
        self.tabs.addTab(tab, "3 Preview et validation")

    def _load_templates(self) -> None:
        self.template_combo.clear()
        names = sorted(self.project.quick_multiplayer_templates)
        if not names:
            self.template_combo.addItem(self.settings.template_name)
            return
        for name in names:
            self.template_combo.addItem(name)

    def _read_settings(self) -> QuickMultiplayerSettings:
        settings = QuickMultiplayerSettings(
            faction_id=self.faction_edit.text().strip() or self.project.faction.faction_id,
            period=self.period_combo.currentText().strip() or "mid",
            roster_name=self.roster_name_edit.text().strip(),
            allowed_origins=self._allowed_origins(),
            period_filter=str(self.period_filter_combo.currentData() or "exact"),
            min_period=self.min_period_combo.currentText(),
            max_period=self.max_period_combo.currentText(),
            include_unknown_period=self.unknown_period_check.isChecked(),
            selected_breed_ids=self._selected_breed_ids(),
            selected_unit_ids=sorted(self.selected_unit_ids),
            selected_categories=[self.category_combo.currentData()] if self.category_combo.currentData() else [],
            manual_costs=self._manual_costs(),
            locked_costs=self._locked_costs(),
            existing_roster_mode=str(self.mode_combo.currentData() or "merge"),
            template_name=self.template_combo.currentText().strip() or "default",
        )
        return settings

    def _selected_breed_ids(self) -> list[str]:
        if not hasattr(self, "breed_list"):
            return []
        selected: list[str] = []
        for row in range(self.breed_list.count()):
            item = self.breed_list.item(row)
            if item.checkState() == Qt.Checked:
                selected.append(item.text())
        return selected

    def _manual_costs(self) -> dict[str, float]:
        if not hasattr(self, "cost_table"):
            return {}
        costs: dict[str, float] = {}
        for row in range(self.cost_table.rowCount()):
            unit = self.cost_table.item(row, 0)
            cost = self.cost_table.item(row, 1)
            if not unit or not cost:
                continue
            try:
                value = float(cost.text())
            except ValueError:
                continue
            if value > 0:
                costs[unit.text()] = value
        return costs

    def _locked_costs(self) -> list[str]:
        if not hasattr(self, "cost_table"):
            return []
        locked: list[str] = []
        for row in range(self.cost_table.rowCount()):
            unit = self.cost_table.item(row, 0)
            lock = self.cost_table.item(row, 2)
            if unit and lock and lock.checkState() == Qt.Checked:
                locked.append(unit.text())
        return locked

    def _allowed_origins(self) -> list[str]:
        origins: list[str] = []
        if self.vanilla_check.isChecked():
            origins.append("Vanilla")
        if self.mods_check.isChecked():
            origins.append("Mod personnel")
        if self.project_check.isChecked():
            origins.append("Cree dans le projet")
        return origins

    def _refresh_candidates(self) -> None:
        settings = self._read_settings()
        candidates = list_quick_unit_candidates(self.project, self.catalog, settings)
        category = self.category_combo.currentData() if hasattr(self, "category_combo") else ""
        categories = [category] if category else []
        visible = filter_quick_unit_candidates(candidates, self.search_edit.text() if hasattr(self, "search_edit") else "", categories)
        self._visible_candidates = visible
        self.units_table.blockSignals(True)
        self.units_table.setRowCount(len(visible))
        for row, candidate in enumerate(visible):
            check = QTableWidgetItem("")
            check.setFlags(check.flags() | Qt.ItemIsUserCheckable)
            check.setCheckState(Qt.Checked if candidate.unit_id in self.selected_unit_ids else Qt.Unchecked)
            values = [
                check,
                QTableWidgetItem(candidate.unit_id),
                QTableWidgetItem(candidate.category),
                QTableWidgetItem(candidate.period or "?"),
                QTableWidgetItem(candidate.faction),
                QTableWidgetItem(f"{candidate.origin_kind} [{candidate.origin_name}]"),
                QTableWidgetItem(str(candidate.crew_count or "")),
                QTableWidgetItem(candidate.path),
            ]
            for col, item in enumerate(values):
                self.units_table.setItem(row, col, item)
        self.units_table.blockSignals(False)
        self._refresh_selected_list()

    def _table_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() != 0:
            return
        row = item.row()
        if row < 0 or row >= len(getattr(self, "_visible_candidates", [])):
            return
        unit_id = self._visible_candidates[row].unit_id
        if item.checkState() == Qt.Checked:
            self.selected_unit_ids.add(unit_id)
        else:
            self.selected_unit_ids.discard(unit_id)
        self._refresh_selected_list()

    def _refresh_selected_list(self) -> None:
        self.selected_list.clear()
        candidates = list_quick_unit_candidates(self.project, self.catalog, self._read_settings())
        by_id = {candidate.unit_id: candidate for candidate in candidates}
        for unit_id in sorted(self.selected_unit_ids):
            candidate = by_id.get(unit_id)
            self.selected_list.addItem(f"{unit_id} | {candidate.category if candidate else ''}")

    def select_all_visible(self) -> None:
        for candidate in getattr(self, "_visible_candidates", []):
            self.selected_unit_ids.add(candidate.unit_id)
        self._refresh_candidates()

    def clear_selection(self) -> None:
        self.selected_unit_ids.clear()
        self._refresh_candidates()

    def select_current_category(self) -> None:
        category = self.category_combo.currentData()
        if not category:
            return
        for candidate in getattr(self, "_visible_candidates", []):
            if candidate.category == category:
                self.selected_unit_ids.add(candidate.unit_id)
        self._refresh_candidates()

    def remove_selected_visible(self) -> None:
        for candidate in getattr(self, "_visible_candidates", []):
            self.selected_unit_ids.discard(candidate.unit_id)
        self._refresh_candidates()

    def save_template(self) -> None:
        settings = self._read_settings()
        self.project.quick_multiplayer_templates[settings.template_name] = settings.to_dict()
        self._load_templates()
        self.template_combo.setCurrentText(settings.template_name)
        QMessageBox.information(self, "Modele sauvegarde", f"Modele sauvegarde: {settings.template_name}")

    def preview_plan(self) -> None:
        plan = build_quick_multiplayer_plan(self.project, self.catalog, self._read_settings())
        self._populate_cost_table(plan)
        self.preview_text.setPlainText(self._plan_text(plan))
        self.tabs.setCurrentIndex(2)

    def validate_plan(self) -> bool:
        plan = build_quick_multiplayer_plan(self.project, self.catalog, self._read_settings())
        self._populate_cost_table(plan)
        self.preview_text.setPlainText(self._plan_text(plan))
        self.tabs.setCurrentIndex(2)
        if plan.errors:
            QMessageBox.warning(self, "Validation Multiplayer rapide", "\n".join(plan.errors[:10]))
            return False
        QMessageBox.information(self, "Validation Multiplayer rapide", "Aucune erreur bloquante.")
        return True

    def generate(self, export: bool = False) -> None:
        settings = self._read_settings()
        if self.before_install:
            self.before_install()
        result = install_quick_multiplayer(self.project, self.catalog, settings)
        self._populate_cost_table(result.plan)
        self.preview_text.setPlainText(self._plan_text(result.plan))
        self.tabs.setCurrentIndex(2)
        if result.plan.errors:
            QMessageBox.warning(self, "Generation bloquee", "\n".join(result.plan.errors[:10]))
            return
        if self.on_installed:
            self.on_installed(result)
        message = (
            f"Generation terminee: {result.squads_written} squads, "
            f"{result.multiplayer_written} entrees MP, {result.vehicles_written} vehicules."
        )
        if export:
            output = self.project.sources.output_path
            if not output:
                QMessageBox.warning(self, "Export impossible", "Choisissez un dossier de sortie dans l'onglet Projet.")
                return
            export_result = export_project(self.project, Path(output), self.catalog)
            message += f"\nExport: {len(export_result.files_written)} fichiers ecrits."
            if export_result.backup_dir:
                message += f"\nSauvegarde: {export_result.backup_dir}"
        QMessageBox.information(self, "Multiplayer rapide", message)

    def _populate_cost_table(self, plan) -> None:
        previous_locks = set(self._locked_costs())
        previous_costs = self._manual_costs()
        estimates = sorted(plan.cost_estimates.values(), key=lambda estimate: estimate.unit_id)
        self.cost_table.setRowCount(len(estimates))
        for row, estimate in enumerate(estimates):
            unit_id = estimate.unit_id
            cost_value = previous_costs.get(unit_id, estimate.cost)
            lock = QTableWidgetItem("")
            lock.setFlags(lock.flags() | Qt.ItemIsUserCheckable)
            lock.setCheckState(Qt.Checked if unit_id in previous_locks or estimate.locked else Qt.Unchecked)
            self.cost_table.setItem(row, 0, QTableWidgetItem(unit_id))
            self.cost_table.setItem(row, 1, QTableWidgetItem(f"{cost_value:g}"))
            self.cost_table.setItem(row, 2, lock)
            self.cost_table.setItem(row, 3, QTableWidgetItem(estimate.confidence))
            self.cost_table.setItem(row, 4, QTableWidgetItem(", ".join(estimate.references)))

    def _plan_text(self, plan) -> str:
        lines = [
            "Squads proposees:",
            *[f"- {squad.squad_id}: {squad.display_name} ({sum(member.count for member in squad.members)} hommes, {','.join(squad.vehicles) or 'infanterie'})" for squad in plan.squads],
            "",
            "Couts:",
        ]
        for unit_id, estimate in sorted(plan.cost_estimates.items()):
            refs = ", ".join(estimate.references) if estimate.references else "aucune reference"
            reasons = "; ".join(estimate.reasons)
            lines.append(f"- {unit_id}: {estimate.cost:g} [{estimate.confidence}] refs: {refs}; {reasons}")
        if plan.warnings:
            lines.extend(["", "Avertissements:", *[f"- {warning}" for warning in plan.warnings]])
        if plan.errors:
            lines.extend(["", "Erreurs bloquantes:", *[f"- {error}" for error in plan.errors]])
        return "\n".join(lines)
