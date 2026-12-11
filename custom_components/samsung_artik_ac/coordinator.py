"""Data coordinator for the Samsung ARTIK AC Local integration."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .const import (
    CONF_DI,
    CONF_HOST,
    CONF_LEAF_CERT_PEM,
    CONF_LEAF_KEY_PEM,
    CONF_MODEL,
    CONF_SERIAL,
    CONF_SW_VERSION,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_PRESETS,
    DEVICE_FAN_CODE,
    DEVICE_FAN_NAME_TO_HA,
    DEVICE_MODE_TO_HA,
    DEVICE_PRESET_TO_HA,
    DEVICE_SWING_TO_HA,
    DOMAIN,
    EXTRA_PRESETS,
    HA_FAN_MODES,
    HA_MODE_TO_DEVICE,
    HA_PRESET_TO_DEVICE,
    HA_SWING_MODES,
    HA_SWING_TO_DEVICE,
    PRESET_NONE,
    SLOW_INTERVAL,
)
from .ocf import (
    COAP_2_04_CHANGED,
    COAP_2_05_CONTENT,
    OcfError,
    OcfTcpClient,
)

_LOGGER = logging.getLogger(__name__)


def _first(value: Any) -> Any:
    if isinstance(value, list):
        return value[0] if value else None
    return value


def _num(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _bool_power(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("on", "true", "1")
    return None


def _option_token(options: Any, prefix: str) -> str | None:
    if not isinstance(options, (list, tuple)):
        return None
    for option in options:
        if isinstance(option, str) and option.startswith(prefix + "_"):
            return option.split("_", 1)[1]
    return None


def _option_write(prefix: str, value: str) -> list[str]:
    return [f"{prefix}_{value}"]


def _sensor_item(items: Any, type_: str) -> str | None:
    if not isinstance(items, (list, tuple)):
        return None
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("x.com.samsung.da.type") != type_:
            continue
        value = item.get("x.com.samsung.da.value")
        if isinstance(value, (list, tuple)) and value:
            return str(value[0])
    return None


@dataclass
class DeviceState:
    online: bool = False
    power: bool = False
    raw_mode: str | None = None
    raw_fan: str | None = None
    raw_swing: str | None = None
    raw_preset: str | None = None
    current_temp: float | None = None
    desired_temp: float | None = None
    humidity: float | None = None
    power_w: float | None = None
    energy_wh: float | None = None
    supported_modes: list[str] = field(default_factory=list)
    fan_codes: list[str] = field(default_factory=list)
    fan_names: list[str] = field(default_factory=list)
    supported_swing: list[str] = field(default_factory=list)
    supported_presets: list[str] = field(default_factory=list)
    options: list[str] = field(default_factory=list)
    auto_clean_setting: str | None = None
    auto_clean_status: str | None = None
    auto_clean_progress: float | None = None
    filter_usage: float | None = None
    filter_status: str | None = None
    filter_desired: str | None = None
    filter_capacity: float | None = None
    filter_capacity_unit: str | None = None
    filter_alarm: bool | None = None
    filter_reset_supported: bool | None = None
    dust: float | None = None
    fine_dust: float | None = None
    super_fine_dust: float | None = None
    odor: float | None = None
    clean_level: float | None = None
    outdoor_temp: float | None = None
    serial_number: str | None = None
    software_version: str | None = None
    firmware_version: str | None = None
    last_update: float | None = None

    @property
    def ha_mode(self) -> str:
        if not self.power:
            return "off"
        return DEVICE_MODE_TO_HA.get(self.raw_mode or "", "auto")

    @property
    def ha_fan(self) -> str | None:
        raw = _first(self.raw_fan)
        if raw is None:
            return None
        if self.fan_codes and str(raw) in self.fan_codes:
            index = self.fan_codes.index(str(raw))
            if index < len(self.fan_names):
                return DEVICE_FAN_NAME_TO_HA.get(
                    self.fan_names[index].lower(), HA_FAN_MODES[0]
                )
        if isinstance(raw, str):
            lowered = raw.lower()
            if lowered in HA_FAN_MODES:
                return lowered
            if raw.isdigit():
                return HA_FAN_MODES[min(int(raw), 4)]
        return HA_FAN_MODES[0]

    @property
    def ha_swing(self) -> str:
        return DEVICE_SWING_TO_HA.get(
            str(_first(self.raw_swing) or ""), HA_SWING_MODES[0]
        )

    @property
    def ha_preset(self) -> str:
        return DEVICE_PRESET_TO_HA.get(str(_first(self.raw_preset) or ""), PRESET_NONE)

    @property
    def ha_presets(self) -> list[str]:
        mapped: list[str] = [PRESET_NONE]
        for raw in self.supported_presets:
            preset = DEVICE_PRESET_TO_HA.get(str(raw))
            if preset and preset not in mapped:
                mapped.append(preset)
        for preset in EXTRA_PRESETS:
            if preset not in mapped:
                mapped.append(preset)
        return mapped or [PRESET_NONE, *DEFAULT_PRESETS]

    @property
    def display_light_on(self) -> bool | None:
        token = _option_token(self.options, "Light")
        if token is None:
            return None
        # Inverted on this board: Light_Off means the panel light is lit.
        return token == "Off"

    @property
    def beep_on(self) -> bool | None:
        token = _option_token(self.options, "Volume")
        if token is None:
            return None
        return token != "Mute"

    @property
    def good_sleep_hours(self) -> float | None:
        token = _option_token(self.options, "Sleep")
        if token is None:
            return None
        try:
            return float(token) / 2.0
        except (TypeError, ValueError):
            return None

    @property
    def filter_usage_hours(self) -> float | None:
        if self.filter_usage is None or not self.filter_capacity:
            return None
        return round(self.filter_usage / 100.0 * self.filter_capacity, 1)


class SamsungArtikCoordinator(DataUpdateCoordinator[DeviceState]):
    """One appliance: local OCF TCP-TLS I/O plus polling."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.host = entry.data[CONF_HOST]
        self.di = entry.data[CONF_DI]
        self._state = DeviceState()
        self._io_lock = threading.Lock()
        self._last_slow = float("-inf")
        self._shutdown_done = False
        self._client = OcfTcpClient(
            self.host,
            cert_pem=entry.data[CONF_LEAF_CERT_PEM],
            key_pem=entry.data[CONF_LEAF_KEY_PEM],
        )
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {self.di}",
            config_entry=entry,
            update_interval=timedelta(seconds=DEFAULT_POLL_INTERVAL),
        )

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self.di)},
            name=self.entry.title,
            manufacturer="Samsung",
            model=self.entry.data.get(CONF_MODEL),
            sw_version=self.entry.data.get(CONF_SW_VERSION),
            serial_number=self.entry.data.get(CONF_SERIAL),
        )

    async def async_shutdown(self) -> None:
        if self._shutdown_done:
            return
        self._shutdown_done = True
        await self.hass.async_add_executor_job(self._client.shutdown)
        parent = getattr(super(), "async_shutdown", None)
        if parent is not None:
            await parent()

    async def _async_update_data(self) -> DeviceState:
        try:
            return await self.hass.async_add_executor_job(self._poll)
        except (OcfError, OSError, TimeoutError) as exc:
            raise UpdateFailed(str(exc)) from exc
        except Exception as exc:
            raise UpdateFailed(f"unexpected poll error: {exc}") from exc

    # ------------------------------------------------------------------ poll
    def _get(self, path: str) -> dict[str, Any] | None:
        code, body = self._client.get(path)
        if code not in (COAP_2_04_CHANGED, COAP_2_05_CONTENT):
            _LOGGER.debug("%s: %s CoAP %#04x", self.di, path, code)
            return None
        return body if isinstance(body, dict) else None

    def _poll(self) -> DeviceState:
        with self._io_lock:
            for attempt in (1, 2):
                try:
                    self._poll_once()
                    if time.monotonic() - self._last_slow > SLOW_INTERVAL:
                        try:
                            self._poll_slow_once()
                            self._last_slow = time.monotonic()
                        except Exception as exc:  # noqa: BLE001
                            _LOGGER.warning(
                                "%s: slow resource read failed: %s", self.di, exc
                            )
                            self._client.close()
                    self._state.online = True
                    self._state.last_update = time.time()
                    return self._state
                except Exception as exc:
                    self._client.close()
                    if attempt == 2:
                        self._state.online = False
                        raise
                    _LOGGER.debug("%s: poll retry after %s", self.di, exc)
            raise OcfError("poll failed")

    def _poll_once(self) -> None:
        power = self._get("/power/vs/0") or {}
        mode = self._get("/mode/vs/0") or {}
        current = self._get("/temperature/current/0") or {}
        desired = self._get("/temperature/desired/0") or {}
        wind = self._get("/wind/strength/vs/0") or {}
        direction = self._get("/wind/direction/vs/0") or {}
        convenient = self._get("/mode/convenient/vs/0") or {}
        humidity = self._get("/humidity/vs/0") or {}
        energy = self._get("/energy/consumption/vs/0") or {}

        state = self._state
        power_value = power.get("x.com.samsung.da.power")
        if power_value is not None:
            state.power = _bool_power(power_value) or False
        modes = mode.get("x.com.samsung.da.modes")
        state.raw_mode = str(_first(modes)) if _first(modes) is not None else None
        supported = mode.get("x.com.samsung.da.supportedModes")
        state.supported_modes = (
            [str(item) for item in supported] if isinstance(supported, list) else []
        )
        state.current_temp = _num(current.get("temperature"))
        state.desired_temp = _num(desired.get("temperature"))
        fan = wind.get("x.com.samsung.da.modes")
        state.raw_fan = None if fan is None else str(_first(fan))
        codes = wind.get("x.com.samsung.da.supportedModes")
        state.fan_codes = (
            [str(item) for item in codes] if isinstance(codes, list) else []
        )
        names = wind.get("x.com.samsung.da.modesName")
        state.fan_names = (
            [str(item) for item in names] if isinstance(names, list) else []
        )
        swing = direction.get("x.com.samsung.da.modes")
        state.raw_swing = None if swing is None else str(_first(swing))
        swing_supported = direction.get("x.com.samsung.da.supportedModes")
        state.supported_swing = (
            [str(item) for item in swing_supported]
            if isinstance(swing_supported, list)
            else []
        )
        preset = convenient.get("x.com.samsung.da.modes")
        state.raw_preset = None if preset is None else str(_first(preset))
        preset_supported = convenient.get("x.com.samsung.da.supportedModes")
        state.supported_presets = (
            [str(item) for item in preset_supported]
            if isinstance(preset_supported, list)
            else []
        )
        state.humidity = _num(
            humidity.get("x.com.samsung.da.fivepercentHumidity")
            or humidity.get("x.com.samsung.da.humidity")
        )
        state.power_w = _num(energy.get("x.com.samsung.da.instantaneousPower"))
        state.energy_wh = _num(energy.get("x.com.samsung.da.cumulativePower"))

        option_list = mode.get("x.com.samsung.da.options")
        state.options = (
            [str(item) for item in option_list] if isinstance(option_list, list) else []
        )
        outdoor = _option_token(state.options, "OutdoorTemp")
        state.outdoor_temp = None
        if outdoor is not None:
            try:
                state.outdoor_temp = float(outdoor) - 55.0
            except (TypeError, ValueError):
                state.outdoor_temp = None

    def _poll_slow_once(self) -> None:
        state = self._state
        auto = self._get("/option/autoclean/vs/0") or {}
        filt = self._get("/filter/airdustfilter/vs/0") or {}
        sensors = self._get("/sensors/vs/0") or {}
        info = self._get("/information/vs/0") or {}
        alarms = self._get("/alarms/vs/0") or {}

        setting = auto.get("x.com.samsung.da.settingStatus")
        state.auto_clean_setting = str(setting) if setting is not None else None
        status = auto.get("x.com.samsung.da.status")
        state.auto_clean_status = str(status) if status is not None else None
        state.auto_clean_progress = _num(auto.get("x.com.samsung.da.progress"))

        state.filter_usage = _num(filt.get("x.com.samsung.da.filterUsage"))
        status = filt.get("x.com.samsung.da.filterStatus")
        state.filter_status = str(status) if status is not None else None
        desired = filt.get("x.com.samsung.da.filterDesiredUsage")
        state.filter_desired = str(desired) if desired is not None else None
        state.filter_capacity = _num(filt.get("x.com.samsung.da.filterCapacity"))
        unit = filt.get("x.com.samsung.da.filterCapacityUnit")
        state.filter_capacity_unit = str(unit) if unit is not None else None
        reset_types = filt.get("x.com.samsung.da.filterResetType")
        state.filter_reset_supported = (
            bool({"replaceable", "washable"} & set(reset_types))
            if isinstance(reset_types, list)
            else None
        )

        items = sensors.get("x.com.samsung.da.items")
        state.dust = _num(_sensor_item(items, "Dust"))
        state.fine_dust = _num(_sensor_item(items, "FineDust"))
        state.super_fine_dust = _num(_sensor_item(items, "SuperFineDust"))
        state.odor = _num(_sensor_item(items, "Odor"))
        state.clean_level = _num(_sensor_item(items, "CleanLevel"))

        serial = info.get("x.com.samsung.da.serialNum")
        state.serial_number = str(serial) if serial is not None else None
        info_items = info.get("x.com.samsung.da.items")
        if isinstance(info_items, list):
            for item in info_items:
                if not isinstance(item, dict):
                    continue
                kind = item.get("x.com.samsung.da.type")
                number = item.get("x.com.samsung.da.number")
                if number is None:
                    continue
                if kind == "Software":
                    state.software_version = str(number)
                elif kind == "Firmware":
                    state.firmware_version = str(number)

        alarm_items = alarms.get("x.com.samsung.da.items")
        if isinstance(alarm_items, list):
            state.filter_alarm = any(
                isinstance(item, dict)
                and str(item.get("x.com.samsung.da.code") or "").startswith(
                    "FilterAlarm"
                )
                and not str(item.get("x.com.samsung.da.code") or "").endswith("_OFF")
                for item in alarm_items
            )

    # --------------------------------------------------------------- commands
    def _post(
        self, path: str, body: dict[str, Any], *, expected: tuple[int, ...] = ()
    ) -> int:
        code, _ = self._client.post(path, body)
        if code not in (COAP_2_04_CHANGED, COAP_2_05_CONTENT) and code not in expected:
            raise OcfError(f"{path} refused with CoAP {code:#04x}")
        return code

    async def async_send_command(self, action: str, value: Any) -> None:
        try:
            await self.hass.async_add_executor_job(self._send, action, value)
        except (OcfError, OSError, TimeoutError) as exc:
            _LOGGER.warning("%s: command %s failed: %s", self.di, action, exc)
            await self.hass.async_add_executor_job(self._client.close)
            raise HomeAssistantError(f"Command {action} failed: {exc}") from exc
        finally:
            await self.async_request_refresh()

    def _send(self, action: str, value: Any) -> None:
        with self._io_lock:
            self._last_slow = float("-inf")
            if action == "mode":
                self._set_mode(str(value))
            elif action == "temperature":
                self._set_temperature(float(value))
            elif action == "fan_mode":
                self._set_fan(str(value))
            elif action == "swing_mode":
                self._set_swing(str(value))
            elif action == "preset_mode":
                self._set_preset(str(value))
            elif action == "display_light":
                self._set_display_light(bool(value))
            elif action == "beep":
                self._set_beep(bool(value))
            elif action == "auto_clean":
                self._set_auto_clean(bool(value))
            elif action == "good_sleep":
                self._set_good_sleep(float(value))
            elif action == "filter_threshold":
                self._set_filter_threshold(str(value))
            elif action == "filter_reset":
                self._set_filter_reset()
            else:
                raise ValueError(f"unsupported command {action}")
            time.sleep(1.5)

    def _set_power(self, on: bool) -> None:
        self._post("/power/vs/0", {"x.com.samsung.da.power": "On" if on else "Off"})

    def _set_mode(self, ha_mode: str) -> None:
        if ha_mode == "off":
            self._post("/power/vs/0", {"x.com.samsung.da.power": "Off"})
            return
        device_mode = HA_MODE_TO_DEVICE.get(ha_mode)
        if device_mode is None:
            raise ValueError(f"unsupported mode: {ha_mode}")
        if not self._state.power:
            self._post("/power/vs/0", {"x.com.samsung.da.power": "On"})
            time.sleep(0.6)
        if self._state.raw_mode == device_mode:
            return
        self._post("/mode/vs/0", {"x.com.samsung.da.modes": [device_mode]})

    def _set_temperature(self, value: float) -> None:
        self._post("/temperature/desired/0", {"temperature": round(value)})

    def _set_fan(self, ha_fan: str) -> None:
        code = DEVICE_FAN_CODE.get(ha_fan)
        if code is None:
            raise ValueError(f"unsupported fan mode: {ha_fan}")
        self._post("/wind/strength/vs/0", {"x.com.samsung.da.modes": code})

    def _set_swing(self, ha_swing: str) -> None:
        device_swing = HA_SWING_TO_DEVICE.get(ha_swing)
        if device_swing is None:
            raise ValueError(f"unsupported swing mode: {ha_swing}")
        self._post("/wind/direction/vs/0", {"x.com.samsung.da.modes": device_swing})

    def _set_preset(self, ha_preset: str) -> None:
        device_preset = HA_PRESET_TO_DEVICE.get(ha_preset)
        if device_preset is None:
            raise ValueError(f"unsupported preset: {ha_preset}")
        if self._state.raw_preset == device_preset:
            return
        expected = (0x80,) if device_preset == "Quiet" else ()
        code = self._post(
            "/mode/convenient/vs/0",
            {"x.com.samsung.da.modes": device_preset},
            expected=expected,
        )
        if code == 0x80 and device_preset == "Quiet":
            _LOGGER.info("Quiet answered CoAP 4.00 but the state will confirm it")

    def _set_display_light(self, on: bool) -> None:
        if self._state.display_light_on == on:
            return
        # ARTIK051 merges a single-token options write; the other option
        # tokens survive (verified on hardware for Light and Volume).
        token = "Off" if on else "On"
        self._post(
            "/mode/vs/0", {"x.com.samsung.da.options": _option_write("Light", token)}
        )

    def _set_beep(self, on: bool) -> None:
        if self._state.beep_on == on:
            return
        if on:
            previous = _option_token(self._state.options, "Volume")
            token = previous if previous and previous != "Mute" else "100"
        else:
            token = "Mute"
        self._post(
            "/mode/vs/0", {"x.com.samsung.da.options": _option_write("Volume", token)}
        )

    def _set_auto_clean(self, on: bool) -> None:
        wanted = "On" if on else "Off"
        if self._state.auto_clean_setting == wanted:
            return
        self._post("/option/autoclean/vs/0", {"x.com.samsung.da.settingStatus": wanted})

    def _set_good_sleep(self, hours: float) -> None:
        current = self._state.good_sleep_hours
        if current is not None and abs(current - hours) < 0.01:
            return
        half_hours = round(hours * 2)
        nano = _option_token(self._state.options, "Comode") in ("Nano", "NanoSleep")
        if half_hours:
            comode = "Comode_NanoSleep" if nano else "Comode_Sleep"
        else:
            comode = "Comode_Nano" if nano else "Comode_Off"
        self._post(
            "/mode/vs/0",
            {"x.com.samsung.da.options": [comode, f"Sleep_{half_hours}"]},
        )

    def _set_filter_threshold(self, value: str) -> None:
        if self._state.filter_desired == str(value):
            return
        self._post(
            "/filter/airdustfilter/vs/0",
            {"x.com.samsung.da.filterDesiredUsage": str(value)},
        )

    def _set_filter_reset(self) -> None:
        """Reset the dust filter usage counter (case-sensitive "On")."""
        self._post(
            "/filter/airdustfilter/vs/0",
            {"x.com.samsung.da.filterReset": "On"},
        )
        self._last_slow = float("-inf")
