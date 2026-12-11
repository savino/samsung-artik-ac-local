"""Pure mapping tests for Samsung ARTIK AC Local."""

import importlib.util
from pathlib import Path

_PATH = (
    Path(__file__).parents[1] / "custom_components" / "samsung_artik_ac" / "const.py"
)
_SPEC = importlib.util.spec_from_file_location("samsung_artik_const", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
const = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(const)

DEFAULT_PRESETS = const.DEFAULT_PRESETS
DEVICE_FAN_NAME_TO_HA = const.DEVICE_FAN_NAME_TO_HA
DEVICE_MODE_TO_HA = const.DEVICE_MODE_TO_HA
DEVICE_PRESET_TO_HA = const.DEVICE_PRESET_TO_HA
DEVICE_SWING_TO_HA = const.DEVICE_SWING_TO_HA
FILTER_THRESHOLDS = const.FILTER_THRESHOLDS
HA_FAN_MODES = const.HA_FAN_MODES
HA_MODE_TO_DEVICE = const.HA_MODE_TO_DEVICE
HA_PRESET_TO_DEVICE = const.HA_PRESET_TO_DEVICE
HA_SWING_TO_DEVICE = const.HA_SWING_TO_DEVICE
PRESET_NONE = const.PRESET_NONE


def test_mode_round_trip() -> None:
    for ha in DEVICE_MODE_TO_HA.values():
        assert DEVICE_MODE_TO_HA[HA_MODE_TO_DEVICE[ha]] == ha
        assert ha in ("cool", "dry", "fan_only", "auto", "heat")


def test_fan_names_map_to_ha() -> None:
    assert DEVICE_FAN_NAME_TO_HA["mid"] == "medium"
    assert DEVICE_FAN_NAME_TO_HA["turbo"] == "turbo"
    assert set(DEVICE_FAN_NAME_TO_HA.values()) <= set(HA_FAN_MODES)


def test_swing_round_trip() -> None:
    for device, ha in DEVICE_SWING_TO_HA.items():
        assert HA_SWING_TO_DEVICE[ha] == device


def test_presets_round_trip() -> None:
    assert DEVICE_PRESET_TO_HA["Off"] == PRESET_NONE
    assert HA_PRESET_TO_DEVICE[PRESET_NONE] == "Off"
    assert DEVICE_PRESET_TO_HA["Nano"] == "wind_free"
    assert DEVICE_PRESET_TO_HA["NanoSleep"] == "wind_free_sleep"
    assert "quiet" in DEFAULT_PRESETS


def test_filter_thresholds() -> None:
    assert FILTER_THRESHOLDS == ("180", "300", "500", "700")
