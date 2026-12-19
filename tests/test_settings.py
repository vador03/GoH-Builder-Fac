from __future__ import annotations

from goh_faction_builder.models import SourceConfig
from goh_faction_builder.settings import AppSettings, apply_settings_to_sources, load_settings, save_settings


def test_app_settings_save_load_and_apply_to_empty_sources(tmp_path) -> None:
    path = tmp_path / "settings.json"
    settings = AppSettings(
        goh_root="E:/SteamLibrary/steamapps/common/Call to Arms - Gates of Hell",
        mods_root="E:/SteamLibrary/steamapps/workshop/content/400750",
        output_path="E:/mods/ager",
    )
    save_settings(settings, path)

    loaded = load_settings(path)
    sources = SourceConfig()
    apply_settings_to_sources(loaded, sources)

    assert sources.goh_root.endswith("Call to Arms - Gates of Hell")
    assert sources.mods_root.endswith("400750")
    assert sources.output_path.endswith("ager")
