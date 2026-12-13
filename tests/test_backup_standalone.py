"""Backup and restore, tested against stand-in objects (no Home Assistant instance)."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from custom_components.geekmagic_manager import backup as bk


async def _main():
    tmp = tempfile.mkdtemp()
    hass = MagicMock()
    hass.config.path = lambda *p: str(Path(tmp, *p))

    async def run(fn, *a):
        return fn(*a)

    hass.async_add_executor_job = run
    entry = SimpleNamespace(
        title="Living room",
        data={"host": "192.168.1.200", "firmware_version": "Ultra-V9.0.55"},
        options={"layout": "grid_2x2", "n": [1, 2]},
    )
    responses = {"/app.json": {"theme": 3}, "/brt.json": {"brt": 70}}

    async def get_json(path):
        if path in responses:
            return responses[path]
        raise OSError("404")

    device = SimpleNamespace(
        host="192.168.1.200",
        model_name="SmallTV-Ultra",
        firmware_version="Ultra-V9.0.55",
        transport=SimpleNamespace(get_json=get_json),
    )
    night = SimpleNamespace(
        settings={"enabled": True, "start": "22:00:00", "end": "07:00:00", "brightness": 5},
        async_update=AsyncMock(),
    )
    coord = SimpleNamespace(
        last_backup_time=None,
        last_backup_file=None,
        async_update_listeners=MagicMock(),
        entry=entry,
        device=device,
        night_mode=night,
        async_set_raw_brightness=AsyncMock(),
    )

    path = await bk.async_create_backup(hass, coord)
    assert coord.last_backup_file == path.name and coord.last_backup_time is not None
    coord.async_update_listeners.assert_called()
    data = json.loads(path.read_text())
    assert data["format"] == 1 and data["device_settings"]["/brt.json"] == {"brt": 70}
    assert data["device_settings"]["/album.json"] is None
    assert data["integration"]["night_mode"]["brightness"] == 5
    assert "password" not in path.read_text().lower()
    assert await bk.async_list_backups(hass) == [path.name]

    restored, safety = await bk.async_restore_backup(hass, coord, path.name)
    assert restored == ["brightness", "night mode", "options"], restored
    assert safety.endswith("_pre_restore.json") and (Path(tmp) / bk.BACKUP_DIR / safety).is_file()
    coord.async_set_raw_brightness.assert_awaited_with(70)
    night.async_update.assert_awaited()
    hass.config_entries.async_update_entry.assert_called()

    # A safety copy does not count as "the last backup"; a restart finds it again.
    assert coord.last_backup_file == path.name
    coord.last_backup_file = coord.last_backup_time = None
    await bk.async_load_last_backup(hass, coord)
    assert coord.last_backup_file == path.name and coord.last_backup_time is not None

    # Without a file name the newest regular backup is used, never a safety copy.
    assert await bk.async_latest_backup(hass, coord) == path.name
    restored, _ = await bk.async_restore_backup(hass, coord, None)
    assert "options" in restored

    from homeassistant.exceptions import HomeAssistantError

    for bad in ("../x.json", "nope.json"):
        try:
            await bk.async_restore_backup(hass, coord, bad)
            raise SystemExit("should fail")
        except HomeAssistantError:
            pass


async def test_backup_roundtrip(monkeypatch) -> None:
    monkeypatch.setattr(
        bk, "async_get_integration", AsyncMock(return_value=SimpleNamespace(version="1.0.0"))
    )
    await _main()
