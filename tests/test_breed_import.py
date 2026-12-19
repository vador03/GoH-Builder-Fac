from __future__ import annotations

from goh_faction_builder.breed_import import breed_from_raw, clone_breed_from_catalog_item
from goh_faction_builder.catalog import build_catalog
from goh_faction_builder.generation import generate_breed_file
from goh_faction_builder.models import FactionProject


def test_breed_from_raw_imports_editable_fields(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    catalog = build_catalog(resolver)
    raw = catalog.get("breed", "mp/ger/mid/rifleman_1").raw  # type: ignore[union-attr]

    breed = breed_from_raw(raw, "ager_imported", "mp/ager/mid/ager_imported", catalog)

    assert breed.behaviour == "soldier"
    assert breed.skin == "ger_heer_43"
    assert breed.portrait == "ger_regular"
    assert breed.icon == "rifle"
    assert breed.icon_priority == 2
    assert breed.tags == ["soldier", "rifleman"]
    assert breed.nationality == "ger"
    assert breed.helmet == "helmet_ger_heer"
    assert breed.armor == "armor_light"
    assert breed.perks == ["grenadier"]
    assert breed.veterancy == ["veterancy_lvl_1"]
    assert [(item.item_id, item.item_type, item.quantity, item.secondary_quantity, item.filled) for item in breed.inventory] == [
        ("k98", "weapon", 1.0, None, True),
        ("rifle_ger clip ammo", "ammo", 60.0, 5.0, False),
    ]


def test_clone_breed_from_catalog_item_reads_raw_lazily(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    catalog = build_catalog(resolver, include_raw=False)
    item = catalog.get("breed", "mp/ger/mid/rifleman_1")
    assert item is not None
    assert item.raw == ""
    project = FactionProject()
    project.faction.faction_id = "ager"
    project.faction.periods = ["mid"]

    breed = clone_breed_from_catalog_item(item, project, catalog)

    assert breed.breed_id == "rifleman_1_copy"
    assert breed.path == "mp/ager/mid/rifleman_1_copy"
    assert [entry.item_id for entry in breed.inventory] == ["k98", "rifle_ger clip ammo"]
    assert breed.advanced["source_breed"] == "mp/ger/mid/rifleman_1"
    assert breed.advanced["preserve_source_raw"] is True


def test_cloned_breed_can_be_reexported_without_raw_loss(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    catalog = build_catalog(resolver, include_raw=False)
    item = catalog.get("breed", "mp/ger/mid/rifleman_1")
    project = FactionProject()
    project.faction.faction_id = "ager"
    breed = clone_breed_from_catalog_item(item, project, catalog)  # type: ignore[arg-type]

    text = generate_breed_file(breed)

    assert "{icon_priority 2}" in text
    assert '(include "ability.inc")' in text
    assert '("grenadier")' in text
