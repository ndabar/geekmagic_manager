"""Diagnostics download: what a display reports, with identifying data removed."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data

from .const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

# Read-only endpoints of the stock firmware; each is optional.
ENDPOINTS = ("/v.json", "/app.json", "/brt.json", "/album.json", "/space.json")

TO_REDACT = {
    "host",
    "ip",
    "ssid",
    "mac",
    "pwd",
    "pass",
    "password",
    "wifi_pass",
    "token",
    "api_key",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a display."""
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    report: dict[str, Any] = {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            # Only the names: values can hold entity ids and templates.
            "option_keys": sorted(entry.options),
        }
    }
    if coordinator is None:
        return report

    device = coordinator.device
    capabilities = getattr(device, "capabilities", None)
    report["device"] = {
        "model": device.model_name,
        "profile": device.profile_id,
        "firmware_version": device.firmware_version,
        "reboot_supported": getattr(capabilities, "supports_reboot", None),
        "brightness_range": list(getattr(capabilities, "brightness_range", ()) or ()),
        "last_update_success": coordinator.last_update_success,
    }

    endpoints: dict[str, Any] = {}
    for path in ENDPOINTS:
        try:
            endpoints[path] = async_redact_data(await device.transport.get_json(path), TO_REDACT)
        except Exception as err:  # not every firmware has every endpoint
            endpoints[path] = f"unavailable: {type(err).__name__}"
    report["endpoints"] = endpoints

    night_mode = coordinator.night_mode
    report["night_mode"] = night_mode.settings if night_mode else None
    return report
