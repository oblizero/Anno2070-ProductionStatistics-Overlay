"""Unit tests for config loading, hotkey parsing, and memory reader fallback."""

from core.config import load_config
from core.reader.memory_reader import AnnoMemoryReader
from ui.overlay.hotkey import MOD_CONTROL, MOD_NOREPEAT, MOD_SHIFT, parse_hotkey


def test_parse_hotkey_ctrl_q() -> None:
    mods, vk = parse_hotkey("Ctrl+Q")
    assert mods == (MOD_NOREPEAT | MOD_CONTROL)
    assert vk == ord("Q")


def test_parse_hotkey_ctrl_shift_f9() -> None:
    mods, vk = parse_hotkey("Ctrl+Shift+F9")
    assert mods == (MOD_NOREPEAT | MOD_CONTROL | MOD_SHIFT)
    assert vk == 0x70 + 8


def test_parse_single_key_and_save_config(tmp_path) -> None:
    from core.config import AppConfig, save_config

    mods_f9, vk_f9 = parse_hotkey("F9")
    assert mods_f9 == MOD_NOREPEAT
    assert vk_f9 == 0x70 + 8

    mods_ins, vk_ins = parse_hotkey("Insert")
    assert mods_ins == MOD_NOREPEAT
    assert vk_ins == 0x2D

    cfg_path = tmp_path / "config.json"
    save_config(AppConfig(hotkey="F9", opacity=0.92, refresh_interval_ms=1500), path=cfg_path)
    loaded = load_config(path=cfg_path)
    assert loaded.hotkey == "F9"
    assert loaded.opacity == 0.92
    assert loaded.refresh_interval_ms == 1500


def test_load_config_defaults() -> None:
    cfg = load_config()
    assert cfg.target_process == "Anno5.exe"
    assert cfg.hotkey == "Ctrl+Q"


def test_memory_reader_uncalibrated_returns_unavailable(tmp_path) -> None:
    uncal = tmp_path / "offsets.json"
    uncal.write_text('{"calibrated": false}', encoding="utf-8")
    reader = AnnoMemoryReader(offsets_path=uncal)
    assert reader.is_available() is False


def test_single_instance_mutex_blocks_second_launch() -> None:
    from main import acquire_single_instance_mutex, release_single_instance_mutex

    test_name = "Local\\Anno2070Overlay_UnitTest_SingleInstance"
    h1 = acquire_single_instance_mutex(test_name)
    assert h1 is not None
    try:
        h2 = acquire_single_instance_mutex(test_name)
        assert h2 is None
    finally:
        release_single_instance_mutex(h1)

    h3 = acquire_single_instance_mutex(test_name)
    assert h3 is not None
    release_single_instance_mutex(h3)
