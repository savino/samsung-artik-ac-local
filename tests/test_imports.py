"""Smoke-import every platform when Home Assistant is available.

This catches dataclass/EntityDescription API drift (for example an unknown
``enabled_default`` keyword) before a config entry reaches Home Assistant.
It is skipped in a bare checkout without Home Assistant.
"""

import importlib

import pytest

pytest.importorskip("homeassistant")
pytest.importorskip("smartthings_local")

MODULES = (
    "custom_components.samsung_artik_ac",
    "custom_components.samsung_artik_ac.climate",
    "custom_components.samsung_artik_ac.sensor",
    "custom_components.samsung_artik_ac.binary_sensor",
    "custom_components.samsung_artik_ac.switch",
    "custom_components.samsung_artik_ac.number",
    "custom_components.samsung_artik_ac.select",
    "custom_components.samsung_artik_ac.button",
    "custom_components.samsung_artik_ac.config_flow",
    "custom_components.samsung_artik_ac.coordinator",
    "custom_components.samsung_artik_ac.diagnostics",
    "custom_components.samsung_artik_ac.provision",
    "custom_components.samsung_artik_ac.ocf",
)


def test_platform_modules_import() -> None:
    for module in MODULES:
        importlib.import_module(module)
