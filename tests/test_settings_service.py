from __future__ import annotations

import json

from src.services.settings_service import DEFAULT_SETTINGS, SettingsService


def test_creates_file_with_defaults(tmp_path):
    path = tmp_path / "settings.json"
    service = SettingsService(path)
    assert path.exists()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["label_width_mm"] == DEFAULT_SETTINGS["label_width_mm"]
    assert service.get_int("daily_dose_count") == 3


def test_broken_json_falls_back_to_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{ 이건 JSON 이 아님", encoding="utf-8")
    service = SettingsService(path)
    assert service.get_float("label_height_mm") == DEFAULT_SETTINGS["label_height_mm"]


def test_partial_settings_are_merged(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"label_width_mm": 100}), encoding="utf-8")
    service = SettingsService(path)
    assert service.get_float("label_width_mm") == 100.0
    assert service.get_int("daily_dose_count") == 3


def test_invalid_numbers_are_repaired(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps({"label_width_mm": -5, "copies": 0, "daily_dose_count": "abc"}),
        encoding="utf-8",
    )
    service = SettingsService(path)
    assert service.get_float("label_width_mm") == DEFAULT_SETTINGS["label_width_mm"]
    assert service.get_int("copies") == 1
    assert service.get_int("daily_dose_count") == 3


def test_lines_are_repaired_when_wrong_length(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"lines": [{"weight": 1.0}]}), encoding="utf-8")
    service = SettingsService(path)
    assert len(service.get("lines")) == 4


def test_daily_dose_count_is_configurable(tmp_path):
    path = tmp_path / "settings.json"
    service = SettingsService(path)
    service.update({"daily_dose_count": 2})
    assert service.save()
    reloaded = SettingsService(path)
    assert reloaded.get_int("daily_dose_count") == 2


def test_font_candidates_deduplicated(tmp_path):
    service = SettingsService(tmp_path / "settings.json")
    service.update({"font_family": "Malgun Gothic"})
    candidates = service.font_candidates()
    assert candidates[0] == "Malgun Gothic"
    assert len(candidates) == len(set(candidates))


def test_korean_path_with_spaces(tmp_path):
    folder = tmp_path / "한글 폴더 이름" / "설정"
    folder.mkdir(parents=True)
    service = SettingsService(folder / "settings.json")
    service.update({"label_width_mm": 45.5})
    assert service.save()
    assert SettingsService(folder / "settings.json").get_float("label_width_mm") == 45.5
