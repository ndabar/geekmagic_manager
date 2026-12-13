"""Firmware upload safety checks, tested against stand-in objects."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.geekmagic_manager import firmware_update as fw
from custom_components.geekmagic_manager.const import MODEL_ULTRA

GOOD = bytes([0xE9]) + bytes(200_000)


def _setup(tmp_path: Path, *, armed=True, model=MODEL_ULTRA, content=GOOD, allowed=True):
    firmware = tmp_path / "fw.bin"
    firmware.write_bytes(content)
    hass = MagicMock()
    hass.config.path = lambda *p: str(Path(tmp_path, *p))
    hass.config.is_allowed_path = lambda _p: allowed

    async def run(fn, *a):
        return fn(*a)

    hass.async_add_executor_job = run
    transport = SimpleNamespace(post_file=AsyncMock())
    coordinator = SimpleNamespace(
        firmware_update_armed=armed,
        async_update_listeners=MagicMock(),
        entry=SimpleNamespace(title="Desk", entry_id="e1", data={}, options={}),
        device=SimpleNamespace(
            model=model,
            host="192.0.2.1",
            firmware_version="Ultra-V9.0.50",
            model_name="SmallTV-Ultra",
            transport=transport,
        ),
        expect_restart=MagicMock(),
        cancel_expected_restart=MagicMock(),
        night_mode=None,
    )
    return hass, coordinator, firmware


async def _run(hass, coordinator, file, monkeypatch, confirmed=True):
    monkeypatch.setattr(fw, "async_create_backup", AsyncMock(return_value=Path("b.json")))
    monkeypatch.setattr(fw.persistent_notification, "async_create", MagicMock())
    return await fw.async_upload_firmware(
        hass, coordinator, str(file), experimental_confirmed=confirmed
    )


async def test_upload_needs_the_switch_and_always_disarms(tmp_path, monkeypatch) -> None:
    hass, coordinator, firmware = _setup(tmp_path, armed=False)
    with pytest.raises(ServiceValidationError):
        await _run(hass, coordinator, firmware, monkeypatch)
    coordinator.device.transport.post_file.assert_not_called()

    hass, coordinator, firmware = _setup(tmp_path, armed=True, content=b"not a firmware")
    with pytest.raises(ServiceValidationError):
        await _run(hass, coordinator, firmware, monkeypatch)
    assert coordinator.firmware_update_armed is False


async def test_upload_refuses_other_models_and_unlisted_folders(tmp_path, monkeypatch) -> None:
    hass, coordinator, firmware = _setup(tmp_path, model="pro")
    with pytest.raises(ServiceValidationError):
        await _run(hass, coordinator, firmware, monkeypatch)
    hass, coordinator, firmware = _setup(tmp_path, allowed=False)
    with pytest.raises(ServiceValidationError):
        await _run(hass, coordinator, firmware, monkeypatch)


async def test_upload_posts_the_file_and_waits_for_the_restart(tmp_path, monkeypatch) -> None:
    hass, coordinator, firmware = _setup(tmp_path)
    await _run(hass, coordinator, firmware, monkeypatch)
    coordinator.device.transport.post_file.assert_awaited_once_with(
        "/update", "update", GOOD, "fw.bin", "application/octet-stream"
    )
    coordinator.expect_restart.assert_called_once_with(fw.FLASH_GRACE_SECONDS)
    assert coordinator.firmware_update_armed is False


async def test_failed_upload_closes_the_restart_window(tmp_path, monkeypatch) -> None:
    hass, coordinator, firmware = _setup(tmp_path)
    coordinator.device.transport.post_file = AsyncMock(side_effect=OSError("boom"))
    with pytest.raises(HomeAssistantError):
        await _run(hass, coordinator, firmware, monkeypatch)
    coordinator.cancel_expected_restart.assert_called_once()


async def test_upload_needs_the_experimental_confirmation(tmp_path, monkeypatch) -> None:
    hass, coordinator, firmware = _setup(tmp_path)
    with pytest.raises(ServiceValidationError, match="experimental"):
        await _run(hass, coordinator, firmware, monkeypatch, confirmed=False)
    coordinator.device.transport.post_file.assert_not_called()
    assert coordinator.firmware_update_armed is False
