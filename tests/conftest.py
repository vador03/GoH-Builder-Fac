from __future__ import annotations

from pathlib import Path

import pytest

from goh_faction_builder.models import ModSource
from goh_faction_builder.source_reader import SourceResolver


@pytest.fixture()
def mini_sources(tmp_path: Path) -> tuple[Path, Path, Path, SourceResolver]:
    vanilla = tmp_path / "vanilla"
    mod = tmp_path / "mod_ager"
    project = tmp_path / "project"
    for root in (vanilla, mod, project):
        root.mkdir()

    write(
        vanilla / "set/stuff/rifle/k98",
        """
{from "pattern rifle"
    {filling "ammo rifle_ger clip" 5}
    {entity "k98"}
}
""",
    )
    write(
        vanilla / "set/stuff/rifle/rifle_ger.clip.ammo",
        """
{bullet
    {tag "bullet small_arms stackable pierce"}
    {entity "rifle_clip_ger"}
}
""",
    )
    write(vanilla / "set/stuff/med/bandage_ger", '{item "bandage_ger"}\n')
    write(vanilla / "set/stuff/head/helmet_ger_heer", '{item "helmet_ger_heer"}\n')
    write(vanilla / "set/stuff/explosive/mine_detector", '{item "mine_detector"}\n')
    write(vanilla / "set/stuff/explosive/dynamite_ger_x3", '{item "dynamite_ger_x3"}\n')
    write(vanilla / "set/stuff/body/german_radio", '{item "german_radio"}\n')
    write(vanilla / "set/stuff/special/repair_kit", '{item "repair_kit"}\n')
    write(vanilla / "set/stuff/melee/knife_ger", '{item "knife_ger"}\n')
    write(
        vanilla / "set/stuff/rifle/k98_scope",
        """
{from "pattern rifle"
    {filling "ammo rifle_ger clip" 5}
    {entity "k98_scope"}
}
""",
    )
    write(
        vanilla / "set/stuff/rifle/k98_grenade_launcher",
        """
{from "pattern rifle"
    {filling "ammo k98_grenade he" 5}
    {entity "k98_grenade_launcher"}
}
""",
    )
    write(vanilla / "set/stuff/rifle/k98_grenade.he.ammo", '{bullet {entity "k98_grenade_he"}}\n')
    write(
        vanilla / "set/stuff/flame/fmw_35_flame_thrower",
        """
{from "pattern flame"
    ("filling" fuel(100))
    {entity "fmw_35_flame_thrower"}
}
""",
    )
    write(vanilla / "set/stuff/flame/flame_thrower.ammo", '{bullet {entity "flame_thrower_fuel"}}\n')
    write(
        vanilla / "set/stuff/cannon/kwk40",
        """
{from "pattern tank_gun"
    {tag "vehicle_weapon cannon"}
    {filling "ammo kwk40 ap" 12}
    {entity "kwk40"}
}
""",
    )
    write(vanilla / "set/stuff/cannon/kwk40.ap.ammo", '{bullet {entity "kwk40_ap"}}\n')
    write(
        vanilla / "set/breed/mp/ger/mid/rifleman_1.set",
        """
{breed
    {behaviour soldier}
    {skin "ger_heer_43"}
    {portrait "ger_regular"}
    {icon "rifle"}
    {icon_priority 2}
    {tags "soldier rifleman"}
    {nationality ger}
    {armors
        {head helmet_ger_heer}
        {body armor_light}
    }
    {perks
        (include "ability.inc")
        ("grenadier")
    }
    {veterancy
        (include "ability.inc")
        ("veterancy_lvl_1")
    }
    {inventory
        {item "k98" filled}
        {item "rifle_ger clip ammo" 60 5}
        {in_hands 0}
    }
}
""",
    )
    write(
        vanilla / "set/multiplayer/units/mid/units_ger.set",
        "\n".join(
            f'("squad_with{count}types" side(ger) period(mid) name(squad_preset_{count}) c1(rifleman_1:1))'
            for count in range(1, 5)
        ),
    )
    write(
        vanilla / "set/multiplayer/units/conquest/units_ger.set",
        "\n".join(
            f'("squad_with{count}types_conquest" side(ger) period(mid) name(squad_preset_{count}_conquest) c1(rifleman_1:1))'
            for count in range(1, 5)
        ),
    )
    write(
        vanilla / "set/dynamic_campaign/unit_research_ger.set",
        '{"single_rifleman(ger)" requires "" costs 1 position 0 1}\n',
    )
    write(vanilla / "set/ability/grenadier.set", '{ability {name "grenadier"}}\n')
    write(
        vanilla / "default/interface/text/desc/desc_breed_mp_ger.pot",
        'msgctxt "desc/human/mp/ger/mid/rifleman_1"\nmsgid "Rifleman"\nmsgstr ""\n',
    )

    write(
        mod / "set/stuff/rifle/k98",
        """
{from "pattern rifle"
    {filling "ammo ager_custom clip" 5}
    {entity "k98_modded"}
}
""",
    )
    write(
        mod / "set/stuff/rifle/ager_custom.clip.ammo",
        '{bullet {entity "ager_custom_clip"}}\n',
    )
    write(
        mod / "set/stuff/rifle/ager_custom_rifle",
        """
{from "pattern rifle"
    (include "rifle_common.inc")
    {filling "ager_custom" 5}
    {entity "ager_custom_rifle"}
}
""",
    )
    write(mod / "set/stuff/rifle/rifle_common.inc", "{common}\n")
    write(
        mod / "resource/entity/-vehicle/ager/tank/ager_tank/ager_tank.def",
        """
{actor
    (include "ager_vehicle.inc")
    {extension "ager_tank.mdl"}
    {view "/texture/ager/ager_tank.dds"}
    {crew 3}
}
""",
    )
    write(
        mod / "resource/entity/-vehicle/ager/tank/ager_tank_x/ager_tank_x.def",
        """
{actor
    {extension "ager_tank_x.mdl"}
    {destroyed "ager_tank"}
    {crew 3}
}
""",
    )
    write(mod / "resource/entity/-vehicle/ager/tank/ager_tank/ager_vehicle.inc", "{common_vehicle}\n")
    write(
        mod / "resource/entity/-vehicle/ager/tank/ager_tank/ager_tank.mdl",
        """
{model
    {mesh "ager_tank.ply"}
    {material "ager_tank.mtl"}
}
""",
    )
    write(mod / "resource/entity/-vehicle/ager/tank/ager_tank/ager_tank.mtl", '{texture "/texture/ager/ager_tank.dds"}\n')
    write(mod / "resource/entity/-vehicle/ager/tank/ager_tank/ager_tank.ply", "plydata\n")
    write(mod / "resource/texture/ager/ager_tank.dds", "ddsdata\n")

    resolver = SourceResolver.from_roots(
        goh_root=str(vanilla),
        personal_mods=[ModSource("AGER", str(mod))],
        project_root=str(project),
    )
    return vanilla, mod, project, resolver


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf-8")
