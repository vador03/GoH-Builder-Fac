from __future__ import annotations

from dataclasses import dataclass

from .export_rules import export_side
from .models import Breed, Catalog, ConquestEntry, FactionProject, InventoryItem, LocalizationEntry, MultiplayerEntry, ResearchNode, Squad, SquadMember


@dataclass(frozen=True)
class DefaultBreedRole:
    role_id: str
    label: str
    suffix: str
    icon: str
    tags: tuple[str, ...]
    ammo_quantity: float
    weapon_candidates: dict[str, tuple[str, ...]]
    fallback_candidates: tuple[str, ...]
    search_tokens: tuple[str, ...]


@dataclass(frozen=True)
class DefaultSquadTemplate:
    squad_suffix: str
    display_name: str
    category: str
    cost: float
    min_stage: int
    max_stage: int
    members: tuple[tuple[str, int], ...]
    prerequisites: tuple[str, ...] = ()
    research_cost: int = 1


@dataclass
class DefaultPlayableResult:
    breeds: list[Breed]
    squads: list[Squad]
    multiplayer: list[MultiplayerEntry]
    conquest: list[ConquestEntry]
    research: list[ResearchNode]
    localization: list[LocalizationEntry]


DEFAULT_BREED_ROLES: tuple[DefaultBreedRole, ...] = (
    DefaultBreedRole(
        "rifleman",
        "Fusilier",
        "rifleman",
        "rifle",
        ("soldier", "rifleman"),
        60,
        {
            "ger": ("k98", "g43"),
            "rus": ("mosin", "svt_40"),
            "usa": ("m1_garand", "m1_carbine"),
            "eng": ("lee_enfield", "sten"),
            "fin": ("mosin", "m39"),
        },
        ("k98", "mosin", "m1_garand", "lee_enfield"),
        ("rifle", "k98", "mosin", "garand", "enfield"),
    ),
    DefaultBreedRole(
        "leader",
        "Chef de squad",
        "leader",
        "officer",
        ("soldier", "leader"),
        60,
        {
            "ger": ("mp40", "k98"),
            "rus": ("ppsh", "mosin"),
            "usa": ("thompson", "m1_carbine"),
            "eng": ("sten", "lee_enfield"),
            "fin": ("suomi", "mosin"),
        },
        ("mp40", "k98", "ppsh", "thompson", "sten"),
        ("mp40", "ppsh", "thompson", "sten", "smg", "rifle"),
    ),
    DefaultBreedRole(
        "assault",
        "Assaut",
        "assault",
        "smg",
        ("soldier", "assault"),
        120,
        {
            "ger": ("mp40", "stg44"),
            "rus": ("ppsh", "pps"),
            "usa": ("thompson", "greasegun"),
            "eng": ("sten",),
            "fin": ("suomi",),
        },
        ("mp40", "ppsh", "thompson", "sten", "stg44"),
        ("mp40", "ppsh", "thompson", "sten", "smg", "stg"),
    ),
    DefaultBreedRole(
        "machinegunner",
        "Mitrailleur",
        "machinegunner",
        "mg",
        ("soldier", "machinegunner"),
        200,
        {
            "ger": ("mg34_belt", "mg42_belt", "mg34_drum", "mg42_drum", "mg34", "mg42"),
            "rus": ("dp", "maxim"),
            "usa": ("bar", "browning"),
            "eng": ("bren", "vickers"),
            "fin": ("dp", "lahti"),
        },
        ("mg34", "mg42", "dp", "bar", "bren"),
        ("mg", "mgun", "mg34", "mg42", "bren", "bar", "dp"),
    ),
    DefaultBreedRole(
        "anti_tank",
        "Antichar",
        "anti_tank",
        "at",
        ("soldier", "anti_tank"),
        6,
        {
            "ger": ("panzerfaust_60", "panzerschreck", "panzerfaust_30"),
            "rus": ("ptrd", "rpg_43"),
            "usa": ("bazooka",),
            "eng": ("piat",),
            "fin": ("panzerfaust_60", "lahti_l39"),
        },
        ("panzerfaust_60", "panzerschreck", "bazooka", "piat", "ptrd"),
        ("panzerfaust", "panzerschreck", "bazooka", "piat", "ptrd", "at"),
    ),
    DefaultBreedRole(
        "sniper",
        "Tireur de precision",
        "sniper",
        "rifle",
        ("soldier", "sniper"),
        40,
        {
            "ger": ("k98_scope", "g43_scope", "fg42_scope"),
            "rus": ("mosin_scope", "mosin_m27_scope"),
            "usa": ("m1903a4", "m1903a3", "m1_garand"),
            "eng": ("lee_enfield_scope", "lee_enfield", "enfield_no4_mk1"),
            "fin": ("mosin_m27_scope", "mosin_scope", "mosin"),
        },
        ("k98_scope", "mosin_scope", "g43_scope", "m1_garand", "lee_enfield"),
        ("scope", "sniper", "marksman", "rifle", "k98", "mosin"),
    ),
    DefaultBreedRole(
        "grenadier",
        "Grenadier",
        "grenadier",
        "grenade",
        ("soldier", "grenadier"),
        12,
        {
            "ger": ("k98_grenade_launcher",),
            "rus": ("mosin_grenade_launcher",),
            "usa": ("garand_grenade_launcher", "m1_carbine_grenade_launcher"),
            "eng": ("enfield_no4_mk1_grenade_launcher", "enfield_no1_mk3_grenade_launcher"),
            "fin": ("mosin_grenade_launcher", "k98_grenade_launcher"),
        },
        ("k98_grenade_launcher", "mosin_grenade_launcher", "garand_grenade_launcher"),
        ("grenade", "launcher", "rifle"),
    ),
    DefaultBreedRole(
        "radio_operator",
        "Operateur radio",
        "radio_operator",
        "radio",
        ("soldier", "radio"),
        60,
        {
            "ger": ("k98", "mp40"),
            "rus": ("mosin", "ppsh"),
            "usa": ("m1_carbine", "m1_garand"),
            "eng": ("lee_enfield", "sten"),
            "fin": ("mosin", "suomi"),
        },
        ("k98", "mosin", "m1_carbine", "lee_enfield"),
        ("rifle", "carbine", "k98", "mosin", "enfield"),
    ),
    DefaultBreedRole(
        "flamethrower",
        "Lance-flammes",
        "flamethrower",
        "flame",
        ("soldier", "flamethrower", "assault"),
        120,
        {
            "ger": ("fmw_35_flame_thrower", "fmw_41_flame_thrower"),
            "rus": ("roks_2_flame_thrower", "roks_3_flame_thrower", "ks_24_flame_thrower"),
            "usa": ("m2_flame_thrower", "m1a1_flame_thrower", "m1_flame_thrower"),
            "eng": ("no2_flame_thrower", "wasp_flame_thrower"),
            "fin": ("ks_25_flame_thrower_fin", "ks_25_flame_thrower"),
        },
        ("fmw_35_flame_thrower", "fmw_41_flame_thrower", "roks_2_flame_thrower", "m2_flame_thrower"),
        ("flame", "flammen", "thrower"),
    ),
    DefaultBreedRole(
        "at_miner",
        "Mineur antichar",
        "at_miner",
        "engineer",
        ("soldier", "engineer", "anti_tank", "miner"),
        60,
        {
            "ger": ("k98", "mp40"),
            "rus": ("mosin", "ppsh"),
            "usa": ("m1_carbine", "m1_garand"),
            "eng": ("lee_enfield", "sten"),
            "fin": ("mosin", "suomi"),
        },
        ("k98", "mosin", "m1_carbine", "lee_enfield"),
        ("rifle", "carbine", "k98", "mosin", "enfield"),
    ),
    DefaultBreedRole(
        "engineer",
        "Ingenieur",
        "engineer",
        "engineer",
        ("soldier", "engineer"),
        60,
        {
            "ger": ("k98", "mp40"),
            "rus": ("mosin", "ppsh"),
            "usa": ("m1_carbine", "m1_garand"),
            "eng": ("lee_enfield", "sten"),
            "fin": ("mosin", "suomi"),
        },
        ("k98", "mosin", "m1_carbine", "lee_enfield"),
        ("rifle", "carbine", "k98", "mosin", "enfield"),
    ),
    DefaultBreedRole(
        "medic",
        "Medecin",
        "medic",
        "medic",
        ("soldier", "medic"),
        60,
        {
            "ger": ("k98",),
            "rus": ("mosin",),
            "usa": ("m1_carbine",),
            "eng": ("lee_enfield",),
            "fin": ("mosin",),
        },
        ("k98", "mosin", "m1_carbine", "lee_enfield"),
        ("rifle", "carbine", "k98", "mosin", "enfield"),
    ),
    DefaultBreedRole(
        "tankman",
        "Tankiste",
        "tankman",
        "crew",
        ("soldier", "crew", "tankman"),
        30,
        {
            "ger": ("luger", "p38", "mp38_folded", "mp40", "k98"),
            "rus": ("tt33", "ppsh", "mosin"),
            "usa": ("m1911", "m1_carbine"),
            "eng": ("webley_mk4", "webley_mk6", "sten"),
            "fin": ("lahti_l35", "suomi", "mosin"),
        },
        ("luger", "p38", "tt33", "m1911", "m1_carbine", "k98"),
        ("pistol", "luger", "p38", "tt", "m1911", "carbine", "smg"),
    ),
    DefaultBreedRole(
        "crew",
        "Equipage",
        "crew",
        "crew",
        ("soldier", "crew"),
        30,
        {
            "ger": ("luger", "p38", "k98"),
            "rus": ("tt33", "mosin"),
            "usa": ("m1911", "m1_carbine"),
            "eng": ("webley_mk4", "webley_mk6", "sten"),
            "fin": ("lahti_l35", "mosin"),
        },
        ("luger", "p38", "tt33", "m1911", "m1_carbine", "k98"),
        ("pistol", "luger", "p38", "tt", "m1911", "carbine", "rifle"),
    ),
)


DEFAULT_SQUAD_TEMPLATES: tuple[DefaultSquadTemplate, ...] = (
    DefaultSquadTemplate(
        "rifle_squad",
        "Groupe de fusiliers",
        "inf1",
        110,
        1,
        99,
        (("leader", 1), ("rifleman", 6), ("machinegunner", 1)),
    ),
    DefaultSquadTemplate(
        "engineer_team",
        "Equipe d'ingenieurs",
        "inf2",
        75,
        1,
        99,
        (("engineer", 3), ("rifleman", 2)),
        ("rifle_squad",),
    ),
    DefaultSquadTemplate(
        "support_squad",
        "Groupe de soutien",
        "inf2",
        100,
        1,
        99,
        (("leader", 1), ("rifleman", 4), ("machinegunner", 1), ("medic", 1)),
        ("rifle_squad",),
    ),
    DefaultSquadTemplate(
        "assault_squad",
        "Groupe d'assaut",
        "inf2",
        130,
        2,
        99,
        (("leader", 1), ("assault", 5), ("rifleman", 2)),
        ("rifle_squad",),
        2,
    ),
    DefaultSquadTemplate(
        "at_team",
        "Equipe antichar",
        "inf2",
        90,
        2,
        99,
        (("anti_tank", 2), ("rifleman", 3)),
        ("rifle_squad",),
        2,
    ),
    DefaultSquadTemplate(
        "at_miner_team",
        "Equipe de mines antichar",
        "inf2",
        95,
        2,
        99,
        (("at_miner", 2), ("engineer", 1), ("rifleman", 2)),
        ("engineer_team",),
        2,
    ),
    DefaultSquadTemplate(
        "sniper_team",
        "Equipe de tireurs de precision",
        "inf2",
        85,
        2,
        99,
        (("sniper", 2), ("rifleman", 2)),
        ("rifle_squad",),
        2,
    ),
    DefaultSquadTemplate(
        "grenadier_team",
        "Equipe de grenadiers",
        "inf2",
        105,
        2,
        99,
        (("grenadier", 2), ("rifleman", 3)),
        ("rifle_squad",),
        2,
    ),
    DefaultSquadTemplate(
        "radio_team",
        "Equipe de commandement radio",
        "inf2",
        100,
        2,
        99,
        (("leader", 1), ("radio_operator", 1), ("rifleman", 2)),
        ("support_squad",),
        2,
    ),
    DefaultSquadTemplate(
        "flamethrower_team",
        "Equipe lance-flammes",
        "inf2",
        130,
        3,
        99,
        (("flamethrower", 1), ("assault", 2), ("rifleman", 2)),
        ("assault_squad",),
        3,
    ),
    DefaultSquadTemplate(
        "crew_team",
        "Equipage de vehicule",
        "vehicle",
        45,
        1,
        99,
        (("crew", 4),),
        ("rifle_squad",),
    ),
    DefaultSquadTemplate(
        "tank_crew",
        "Equipage de char",
        "vehicle",
        60,
        1,
        99,
        (("tankman", 5),),
        ("crew_team",),
    ),
)

GLOBAL_FALLBACK_WEAPON_CANDIDATES = ("k98", "mosin", "m1_garand", "lee_enfield", "m1_carbine")
GLOBAL_FALLBACK_SEARCH_TOKENS = ("rifle", "carbine", "k98", "mosin", "garand", "enfield")
SIDE_BANDAGE_CANDIDATES = {
    "ger": ("bandage_ger", "bandage"),
    "rus": ("bandage_rus", "bandage"),
    "usa": ("bandage_usa", "bandage"),
    "eng": ("bandage_eng", "bandage"),
    "fin": ("bandage_fin", "bandage"),
}
ROLE_EXTRA_EQUIPMENT_CANDIDATES = {
    "at_miner": (
        (("mine_detector",), 1.0),
        (("dynamite_ger_x3", "satchel_charge_rus", "satchel_charge_usa", "satchel_charge_eng", "tnt_eng"), 2.0),
    ),
    "engineer": ((("repair_kit",), 1.0),),
}
ROLE_SIDE_EXTRA_EQUIPMENT_CANDIDATES = {
    "radio_operator": {
        "ger": ((("german_radio",), 1.0),),
        "rus": ((("soviet_radio", "rus_radio"), 1.0),),
        "usa": ((("usa_radio",), 1.0),),
        "eng": ((("eng_radio", "uk_radio"), 1.0),),
        "fin": ((("fin_radio",), 1.0),),
    },
    "assault": {
        "ger": ((("knife_ger",), 1.0),),
        "rus": ((("knife_rus",), 1.0),),
        "usa": ((("knife_usa",), 1.0),),
        "eng": ((("knife_eng",), 1.0),),
        "fin": ((("knife_fin",), 1.0),),
    },
}
SIDE_HELMET_CANDIDATES = {
    "ger": ("ger_m40_helmet", "ger_m43_cap_tank", "ger_m34_sidecap_tank", "helmet_ger_heer"),
    "rus": ("sov_helm_ssh39", "soviet_tankovy_helmet", "sov_cap_pilotka_tank_var1"),
    "usa": ("us_m1", "us_m38_tank"),
    "eng": ("uk_helmet_mk2", "uk_beret_tank", "uk_beret_para_eng"),
    "fin": ("fin_helm_m40", "fin_tank_helmet", "fin_helm_tank"),
}
SIDE_SKIN_CANDIDATES = {
    "ger": ("ger_heer_43_rfl_2", "ger_heer_43", "ger_heer_43_gj_rfl_1", "ger_heer_39_nco_rfl_2"),
    "rus": ("sov_43_rfl_1", "sov_41_rkka_rfl_2", "sov_42_rkka_pio_1"),
    "usa": ("us_m41_hs2_rfl", "us_m41_crb", "us_m41_hs2_rfl2_band"),
    "eng": ("uk_inf_ms_gen", "uk_inf_gen", "uk_inf2_ms_rfl"),
    "fin": ("fin_m36s_inf_ws_s_rfl", "fin_m36_inf_ws_rfl", "fin_m36s_inf_ws_s_rfl_bag"),
}
SIDE_ROLE_SKIN_CANDIDATES = {
    "ger": {
        "leader": ("ger_heer_39_nco_rfl_2", "ger_heer_43_gj_recon_nco_rfl"),
        "assault": ("ger_heer_43_gj_recon_smg_1", "ger_heer_43_pio_pack_smg"),
        "machinegunner": ("ger_heer_43_mg_1", "ger_luft_43_fj_mg"),
        "anti_tank": ("ger_heer_43_at_rfl_gren_1", "ger_heer_43_pio_pack_rfl_1"),
        "grenadier": ("ger_heer_43_at_rfl_gren_1", "ger_heer_43_rfl_2"),
        "flamethrower": ("ger_heer_43_pio_pack_smg", "ger_heer_43_pio_pack_rfl_1"),
        "at_miner": ("ger_heer_43_pio_pack_smg", "ger_heer_43_pio_pack_rfl_1"),
        "engineer": ("ger_heer_43_pio_pack_rfl_1", "ger_heer_43_pio_pack_smg"),
        "tankman": ("ger_heer_43_pzwaffe_1", "ger_heer_43_pzwaffe_stug"),
        "crew": ("ger_heer_43_pzwaffe_1", "ger_heer_43_pzwaffe_stug"),
    },
    "rus": {
        "assault": ("sov_41_rkka_rec_smg_drum_2", "sov_43_inf_smgs_bag_1"),
        "machinegunner": ("sov_41_rkka_mt_mg_1", "sov_41_navy_rfl"),
        "engineer": ("sov_42_rkka_pio_1", "sov_42_rkka_pio_2"),
        "at_miner": ("sov_43_sap_bss_rfl_bag_1", "sov_42_rkka_pio_1"),
        "tankman": ("sov_tankman_1", "sov_41_navy_rfl"),
        "crew": ("sov_tankman_1", "sov_41_navy_rfl"),
    },
    "usa": {
        "leader": ("us_m41_hs2_rfl_sgt", "us_m41_rfl2_sgt"),
        "assault": ("us_m43_hs1_smg5c_ssgt", "us_m41_crb"),
        "machinegunner": ("us_m41_hs2_rfl2_band", "us_m41_hs2_rfl"),
        "engineer": ("us_m41_hs2_rfl_eng", "us_m41_hs2_rfl2_bag"),
        "tankman": ("us_m41_arm2_jacket_pistol", "us_m41_jacket_smg3c_pistol_sgt"),
        "crew": ("us_m41_arm2_jacket_pistol", "us_m41_jacket_pistol"),
    },
    "eng": {
        "leader": ("uk_inf_ms_gen_cpl", "uk_inf_gen_cpl"),
        "assault": ("uk_7ad_ms_gen", "uk_inf_ms_gen"),
        "machinegunner": ("uk_para2_ms_bren", "uk_inf_ms_gen"),
        "tankman": ("uk_7ad_gen", "uk_vehicle_crew_pistol"),
        "crew": ("uk_7ad_gen", "uk_vehicle_crew_pistol"),
    },
    "fin": {
        "leader": ("fin_m36s_inf_ws_s_rfl_em2", "fin_m36s_inf_ws_s_smgd_em3"),
        "assault": ("fin_m36s_inf_ws_s_smg_em1", "fin_m36s_inf_ws_s_smgd_em1"),
        "machinegunner": ("fin_m36s_inf_ws_s_mg", "fin_m36_inf_s_mg"),
        "engineer": ("fin_m36s_pio_wcs_s_rfl", "fin_m36_pio_wc_s_rfl"),
        "at_miner": ("fin_m36s_pio_wcs_s_rfl_em1", "fin_m36_pio_wcs_s_rfl"),
        "tankman": ("fin_tank_com_of2", "fin_tank_com_of3"),
        "crew": ("fin_tank_com_of2", "fin_tank_com_of3"),
    },
}
ROLE_SKIN_TOKENS = {
    "rifleman": ("rfl", "rifle", "inf"),
    "leader": ("nco", "sgt", "sl", "cpl", "co"),
    "assault": ("smg", "assault", "sturm"),
    "machinegunner": ("mg", "mgun", "bren", "bar", "dp"),
    "anti_tank": ("at", "ptrd", "rfl"),
    "sniper": ("sniper", "scope", "marksman"),
    "grenadier": ("gren", "rfl"),
    "radio_operator": ("radio", "signal", "rfl"),
    "flamethrower": ("flame", "pio", "smg"),
    "at_miner": ("mine", "miner", "pio", "sap"),
    "engineer": ("pio", "engineer", "sap"),
    "medic": ("medic", "san", "rfl"),
    "tankman": ("tank", "pzwaffe", "vehicle", "crew"),
    "crew": ("crew", "tank", "vehicle"),
}
SIDE_PORTRAIT_CANDIDATES = {
    "ger": ("ger_regular",),
    "rus": ("rus_regular", "sov_regular"),
    "usa": ("usa_regular", "us_regular"),
    "eng": ("eng_regular", "uk_regular"),
    "fin": ("fin_regular",),
}
ROLE_HELMET_TOKENS = {
    "tankman": ("tank", "tankovy", "m38"),
    "crew": ("tank", "crew", "sidecap"),
    "leader": ("officer", "cap", "crusher"),
    "medic": ("medic", "helmet"),
}


def create_default_role_breeds(project: FactionProject, catalog: Catalog | None = None) -> list[Breed]:
    period = project.faction.periods[0] if project.faction.periods else "mid"
    faction_id = project.faction.faction_id
    side = (project.faction.reference_faction or project.faction.side or project.faction.nationality).lower()
    existing = {breed.breed_id for breed in project.breeds}
    created: list[Breed] = []

    for role in DEFAULT_BREED_ROLES:
        breed_id = f"{faction_id}_{role.suffix}"
        if breed_id in existing:
            continue
        weapon_id = _select_weapon(role, side, catalog)
        inventory: list[InventoryItem] = []
        if weapon_id:
            inventory.append(InventoryItem(weapon_id, "weapon", 1, filled=True))
            ammo_id = _select_ammo(weapon_id, catalog)
            if ammo_id:
                inventory.append(InventoryItem(ammo_id, "ammo", role.ammo_quantity, compatible_with=weapon_id))
        _add_default_bandage(inventory, role.role_id, side, catalog)
        _add_role_equipment(inventory, role.role_id, side, catalog)
        breed = Breed(
            breed_id=breed_id,
            path=f"mp/{faction_id}/{period}/{breed_id}",
            skin=select_default_skin(role.role_id, side, catalog),
            portrait=select_default_portrait(side, catalog),
            icon=role.icon,
            tags=list(role.tags),
            nationality=project.faction.nationality or side,
            helmet=_select_helmet(role.role_id, side, catalog),
            inventory=inventory,
            advanced={"role": role.role_id, "role_label": role.label, "generated_default": True},
        )
        project.breeds.append(breed)
        existing.add(breed_id)
        created.append(breed)
    return created


def select_default_skin(role_id: str, side: str, catalog: Catalog | None = None) -> str:
    side = (side or "ger").lower()
    role_candidates = SIDE_ROLE_SKIN_CANDIDATES.get(side, {}).get(role_id, ())
    side_candidates = SIDE_SKIN_CANDIDATES.get(side, ()) or SIDE_SKIN_CANDIDATES["ger"]
    fallback_candidates = role_candidates + side_candidates + SIDE_SKIN_CANDIDATES["ger"]
    if not catalog:
        return fallback_candidates[0] if fallback_candidates else ""
    skin_ids = set(catalog.ids("skin"))
    for candidate in fallback_candidates:
        if candidate in skin_ids:
            return candidate
    for token in ROLE_SKIN_TOKENS.get(role_id, ()):
        skin = _first_skin_with_token(skin_ids, side, token)
        if skin:
            return skin
    for token in ("rfl", "rifle", "inf", "gen"):
        skin = _first_skin_with_token(skin_ids, side, token)
        if skin:
            return skin
    for skin in sorted(skin_ids):
        if _side_matches(skin, side):
            return skin
    for candidate in SIDE_SKIN_CANDIDATES["ger"]:
        if candidate in skin_ids:
            return candidate
    return fallback_candidates[0] if fallback_candidates else ""


def select_default_portrait(side: str, catalog: Catalog | None = None) -> str:
    side = (side or "ger").lower()
    candidates = SIDE_PORTRAIT_CANDIDATES.get(side, (f"{side}_regular",)) + SIDE_PORTRAIT_CANDIDATES["ger"]
    if not catalog:
        return candidates[0] if candidates else ""
    portrait_ids = set(catalog.ids("portrait"))
    for candidate in candidates:
        if candidate in portrait_ids:
            return candidate
    for portrait in sorted(portrait_ids):
        if _side_matches(portrait, side) or portrait.lower().startswith(f"{side}_"):
            return portrait
    return candidates[0] if candidates else ""


def create_default_playable_roster(project: FactionProject, catalog: Catalog | None = None) -> DefaultPlayableResult:
    created_breeds = create_default_role_breeds(project, catalog)
    faction_id = project.faction.faction_id
    period = project.faction.periods[0] if project.faction.periods else "mid"
    role_breeds = _role_breed_ids(project)
    existing_squads = {squad.squad_id for squad in project.squads}
    existing_mp = {entry.squad_id for entry in project.multiplayer}
    created_squads: list[Squad] = []
    created_mp: list[MultiplayerEntry] = []
    created_cq: list[ConquestEntry] = []
    created_research: list[ResearchNode] = []
    created_localization: list[LocalizationEntry] = []

    for index, template in enumerate(DEFAULT_SQUAD_TEMPLATES):
        squad_id = f"{faction_id}_{template.squad_suffix}"
        member_rows = [
            SquadMember(role_breeds[role_id], count)
            for role_id, count in template.members
            if role_id in role_breeds
        ]
        if squad_id not in existing_squads:
            squad = Squad(
                squad_id=squad_id,
                display_name=template.display_name,
                period=period,
                category=template.category,
                min_stage=template.min_stage,
                max_stage=template.max_stage,
                cost=template.cost,
                members=member_rows,
                tags=["generated_default"],
            )
            project.squads.append(squad)
            existing_squads.add(squad_id)
            created_squads.append(squad)
        if squad_id not in existing_mp:
            mp = MultiplayerEntry(
                squad_id,
                category=template.category,
                period=period,
                cost=template.cost,
                level=f"lvl{max(1, template.min_stage)}",
            )
            project.multiplayer.append(mp)
            existing_mp.add(squad_id)
            created_mp.append(mp)

    created_localization.extend(_add_default_localization(project))
    return DefaultPlayableResult(created_breeds, created_squads, created_mp, created_cq, created_research, created_localization)


def _select_weapon(role: DefaultBreedRole, side: str, catalog: Catalog | None) -> str:
    side_candidates = role.weapon_candidates.get(side, ())
    candidates = side_candidates + role.fallback_candidates
    if not catalog:
        return candidates[0] if candidates else ""
    weapon_ids = set(catalog.ids("weapon"))
    for candidate in side_candidates:
        if candidate in weapon_ids:
            return candidate
    for weapon_id in sorted(weapon_ids):
        haystack = weapon_id.replace("_", " ").lower()
        if any(token in haystack for token in role.search_tokens):
            return weapon_id
    for candidate in role.fallback_candidates:
        if candidate in weapon_ids:
            return candidate
    for candidate in GLOBAL_FALLBACK_WEAPON_CANDIDATES:
        if candidate in weapon_ids:
            return candidate
    for weapon_id in sorted(weapon_ids):
        haystack = weapon_id.replace("_", " ").lower()
        if any(token in haystack for token in GLOBAL_FALLBACK_SEARCH_TOKENS):
            return weapon_id
    return ""


def _select_ammo(weapon_id: str, catalog: Catalog | None) -> str:
    if not catalog:
        return ""
    ammo_ids = catalog.weapon_ammo_index.get(weapon_id, [])
    return ammo_ids[0] if ammo_ids else ""


def _add_default_bandage(inventory: list[InventoryItem], role_id: str, side: str, catalog: Catalog | None) -> None:
    bandage_id = _select_equipment(SIDE_BANDAGE_CANDIDATES.get(side, ("bandage",)), catalog)
    if not bandage_id:
        return
    quantity = 6 if role_id == "medic" else 2
    inventory.append(InventoryItem(bandage_id, "equipment", quantity))


def _add_role_equipment(inventory: list[InventoryItem], role_id: str, side: str, catalog: Catalog | None) -> None:
    added: set[str] = {item.item_id for item in inventory}
    equipment_groups = list(ROLE_EXTRA_EQUIPMENT_CANDIDATES.get(role_id, ()))
    equipment_groups.extend(ROLE_SIDE_EXTRA_EQUIPMENT_CANDIDATES.get(role_id, {}).get(side, ()))
    for candidates, quantity in equipment_groups:
        equipment_id = _select_equipment(candidates, catalog)
        if equipment_id and equipment_id not in added:
            inventory.append(InventoryItem(equipment_id, "equipment", quantity))
            added.add(equipment_id)


def _select_equipment(candidates: tuple[str, ...], catalog: Catalog | None) -> str:
    if not catalog:
        return candidates[0] if candidates else ""
    equipment_ids = set(catalog.ids("equipment"))
    for candidate in candidates:
        if candidate in equipment_ids:
            return candidate
    return ""


def _select_helmet(role_id: str, side: str, catalog: Catalog | None) -> str:
    candidates = SIDE_HELMET_CANDIDATES.get(side, ())
    if not catalog:
        return candidates[0] if candidates else ""
    equipment = catalog.resources.get("equipment", {})
    head_ids = {
        item_id
        for item_id, item in equipment.items()
        if item.metadata.get("category") == "head"
    }
    for token in ROLE_HELMET_TOKENS.get(role_id, ()):
        for item_id in sorted(head_ids):
            if _side_matches(item_id, side) and token in item_id.lower():
                return item_id
    for candidate in candidates:
        if candidate in head_ids:
            return candidate
    for item_id in sorted(head_ids):
        if _side_matches(item_id, side) and any(token in item_id.lower() for token in ("helmet", "helm", "cap")):
            return item_id
    return ""


def _first_skin_with_token(skin_ids: set[str], side: str, token: str) -> str:
    token = token.lower()
    for skin in sorted(skin_ids):
        lowered = skin.lower()
        if _side_matches(lowered, side) and token in lowered:
            return skin
    return ""


def _side_matches(item_id: str, side: str) -> bool:
    lowered = item_id.lower()
    aliases = {
        "ger": ("ger_",),
        "rus": ("sov_", "rus_"),
        "usa": ("us_", "usa_"),
        "eng": ("uk_", "eng_"),
        "fin": ("fin_",),
    }.get(side, (f"{side}_",))
    return lowered.startswith(aliases)


def _role_breed_ids(project: FactionProject) -> dict[str, str]:
    by_role: dict[str, str] = {}
    suffix_to_role = {role.suffix: role.role_id for role in DEFAULT_BREED_ROLES}
    for breed in project.breeds:
        role = breed.advanced.get("role")
        if isinstance(role, str) and role:
            by_role.setdefault(role, breed.breed_id)
            continue
        suffix = breed.breed_id.removeprefix(f"{project.faction.faction_id}_")
        role_from_suffix = suffix_to_role.get(suffix)
        if role_from_suffix:
            by_role.setdefault(role_from_suffix, breed.breed_id)
    return by_role


def _add_default_localization(project: FactionProject) -> list[LocalizationEntry]:
    existing = {entry.context for entry in project.localization}
    created: list[LocalizationEntry] = []
    role_labels = {role.role_id: role.label for role in DEFAULT_BREED_ROLES}
    for breed in project.breeds:
        role = breed.advanced.get("role")
        label = role_labels.get(role, breed.breed_id.replace("_", " ").title()) if isinstance(role, str) else breed.breed_id.replace("_", " ").title()
        context = f"desc/human/{breed.path}"
        if context not in existing:
            entry = LocalizationEntry(context, label, label)
            project.localization.append(entry)
            existing.add(context)
            created.append(entry)
    for squad in project.squads:
        context = f"desc/squad/{squad.squad_id}({export_side(project)})"
        label = squad.display_name or squad.squad_id.replace("_", " ").title()
        if context not in existing:
            entry = LocalizationEntry(context, label, label)
            project.localization.append(entry)
            existing.add(context)
            created.append(entry)
    faction_context = f"mp/army/{project.faction.faction_id}"
    if faction_context not in existing:
        entry = LocalizationEntry(faction_context, project.faction.display_name, project.faction.display_name)
        project.localization.append(entry)
        created.append(entry)
    return created
