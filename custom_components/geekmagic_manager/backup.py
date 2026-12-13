"""Backup and restore of a display's GeekMagic Manager setup.

This is NOT a backup of the display's firmware: nothing is read from or written
to the device's flash. A backup is one JSON file in
``<config>/geekmagic_manager_backups/``. It holds what the display itself reports
(kept as a record), plus the settings this integration manages for it: its
options (views, layout, ...) and night mode.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .const import CONF_FIRMWARE_VERSION, CONF_HOST, DOMAIN
from .night_mode import SETTING_KEYS

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import GeekMagicCoordinator

_LOGGER = logging.getLogger(__name__)

BACKUP_FORMAT = 1
BACKUP_DIR = "geekmagic_manager_backups"

# Read-only endpoints of the stock firmware. Each one is optional: a firmware
# that does not have it is recorded as null.
DEVICE_ENDPOINTS = ("/app.json", "/brt.json", "/album.json")


def backup_dir(hass: HomeAssistant) -> Path:
    """Return the folder backups are kept in."""
    return Path(hass.config.path(BACKUP_DIR))


async def async_create_backup(
    hass: HomeAssistant, coordinator: GeekMagicCoordinator, label: str | None = None
) -> Path:
    """Write a backup of one display's settings and return its path.

    ``label`` tags safety copies (``pre_restore``, ``pre_firmware``).
    """
    entry = coordinator.entry
    device = coordinator.device

    device_settings: dict[str, Any] = {}
    for path in DEVICE_ENDPOINTS:
        try:
            device_settings[path] = await device.transport.get_json(path)
        except Exception as err:  # not every firmware has every endpoint
            _LOGGER.debug("Backup: %s not available on %s: %s", path, device.host, err)
            device_settings[path] = None

    try:
        version = (await async_get_integration(hass, DOMAIN)).version
    except Exception:  # version is informational only
        version = None

    night_mode = getattr(coordinator, "night_mode", None)
    now = dt_util.now()
    payload = {
        "format": BACKUP_FORMAT,
        "created": now.isoformat(),
        "integration_version": str(version) if version else None,
        "device": {
            "host": entry.data.get(CONF_HOST),
            "model": device.model_name,
            "firmware_version": device.firmware_version or entry.data.get(CONF_FIRMWARE_VERSION),
        },
        "device_settings": device_settings,
        "integration": {
            "options": dict(entry.options),
            "night_mode": night_mode.settings if night_mode else None,
        },
    }

    folder = backup_dir(hass)
    suffix = f"_{slugify(label)}" if label else ""
    filename = f"{slugify(entry.title) or 'display'}_{now:%Y%m%d_%H%M%S}{suffix}.json"
    target = folder / filename

    def _write() -> None:
        folder.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    await hass.async_add_executor_job(_write)
    _LOGGER.info("Saved setup backup of %s to %s", device.host, target)
    if label is None:
        coordinator.last_backup_time = now
        coordinator.last_backup_file = filename
        coordinator.async_update_listeners()
    return target


async def async_list_backups(hass: HomeAssistant) -> list[str]:
    """Return the backup file names, newest first."""
    folder = backup_dir(hass)

    def _list() -> list[str]:
        if not folder.is_dir():
            return []
        return [p.name for p in sorted(folder.glob("*.json"), reverse=True)]

    return await hass.async_add_executor_job(_list)


async def async_latest_backup(hass: HomeAssistant, coordinator: GeekMagicCoordinator) -> str | None:
    """Return the newest regular backup of this display (safety copies skipped)."""
    prefix = f"{slugify(coordinator.entry.title) or 'display'}_"
    for name in await async_list_backups(hass):
        stem = name.removesuffix(".json")
        if name.startswith(prefix) and stem[len(prefix) :].replace("_", "").isdigit():
            return name
    return None


def _time_from_name(name: str) -> datetime | None:
    """Read the moment a backup was made from its file name."""
    match = re.search(r"_(\d{8})_(\d{6})(?:_[a-z_]+)?\.json$", name)
    if match is None:
        return None
    try:
        made = datetime.strptime(f"{match[1]}{match[2]}", "%Y%m%d%H%M%S")  # noqa: DTZ007
    except ValueError:
        return None
    return made.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)


async def async_load_last_backup(hass: HomeAssistant, coordinator: GeekMagicCoordinator) -> None:
    """Remember the newest backup already on disk (after a restart)."""
    name = await async_latest_backup(hass, coordinator)
    if name is not None:
        coordinator.last_backup_file = name
        coordinator.last_backup_time = _time_from_name(name)


async def async_restore_backup(
    hass: HomeAssistant, coordinator: GeekMagicCoordinator, filename: str | None = None
) -> tuple[list[str], str]:
    """Restore a display from a backup file (the newest if none is named).

    A safety backup of the current state is written first. Returns what was
    restored and the safety backup's file name.
    """
    if not filename or filename == "latest":
        filename = await async_latest_backup(hass, coordinator)
        if filename is None:
            raise HomeAssistantError("This display has no backups yet")
    folder = backup_dir(hass)
    if Path(filename).name != filename:
        raise HomeAssistantError("Give only the backup file name, not a path")
    source = folder / filename

    def _read() -> dict[str, Any]:
        if not source.is_file():
            raise HomeAssistantError(f"Backup {filename} was not found in {folder}")
        data = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("format") != BACKUP_FORMAT:
            raise HomeAssistantError(f"{filename} is not a supported backup file")
        return data

    data = await hass.async_add_executor_job(_read)
    safety = await async_create_backup(hass, coordinator, label="pre_restore")
    restored: list[str] = []

    brightness = (data.get("device_settings") or {}).get("/brt.json")
    raw = brightness.get("brt") if isinstance(brightness, dict) else None
    if isinstance(raw, int):
        await coordinator.async_set_raw_brightness(raw)
        restored.append("brightness")

    integration = data.get("integration") or {}
    night = integration.get("night_mode")
    if isinstance(night, dict) and getattr(coordinator, "night_mode", None):
        await coordinator.night_mode.async_update(
            **{k: v for k, v in night.items() if k in SETTING_KEYS and v is not None}
        )
        restored.append("night mode")

    options = integration.get("options")
    if isinstance(options, dict):
        # Last: updating options refreshes the display with the restored views.
        hass.config_entries.async_update_entry(coordinator.entry, options=options)
        restored.append("options")

    return restored, safety.name


def describe(created: str | None) -> str:
    """Return a short human-readable timestamp for a backup."""
    if not created:
        return "unknown date"
    try:
        return datetime.fromisoformat(created).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return created
