"""EXPERIMENTAL firmware upload for SmallTV Ultra with stock firmware.

The stock Ultra serves an upload form at ``/update`` (``POST /update``,
multipart, field ``update``). That route has been seen in a captured Ultra
but not exercised by this integration, so this is opt-in:

- the display's "Experimental firmware update armed" switch (hidden by default) must be on,
  and the call must say it knows the feature is experimental,
  and any attempt, successful or not, switches it off again;
- the file must look like an ESP firmware image and come from a folder Home
  Assistant may read;
- a safety backup of the display's settings is saved before the upload.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from homeassistant.components import persistent_notification
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .backup import async_create_backup
from .const import DOMAIN, MODEL_ULTRA

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import GeekMagicCoordinator

_LOGGER = logging.getLogger(__name__)

UPDATE_PATH = "/update"
UPDATE_FIELD = "update"
MIN_FIRMWARE_BYTES = 64 * 1024
MAX_FIRMWARE_BYTES = 4 * 1024 * 1024
ESP_IMAGE_MAGIC = 0xE9
# Flashing and the first boot take longer than a plain reboot.
FLASH_GRACE_SECONDS = 240


def validate_firmware(data: bytes) -> None:
    """Raise if ``data`` cannot be an ESP firmware image."""
    if not MIN_FIRMWARE_BYTES <= len(data) <= MAX_FIRMWARE_BYTES:
        raise ServiceValidationError(
            f"The file is {len(data)} bytes; a firmware is between "
            f"{MIN_FIRMWARE_BYTES} and {MAX_FIRMWARE_BYTES} bytes"
        )
    if data[0] != ESP_IMAGE_MAGIC:
        raise ServiceValidationError("The file is not an ESP firmware image (.bin)")


async def async_upload_firmware(
    hass: HomeAssistant,
    coordinator: GeekMagicCoordinator,
    file: str,
    *,
    experimental_confirmed: bool = False,
) -> None:
    """Flash ``file`` onto the display, after every safety check."""
    armed = coordinator.firmware_update_armed
    # One shot: whatever happens next, the display has to be armed again.
    coordinator.firmware_update_armed = False
    coordinator.async_update_listeners()

    if not experimental_confirmed:
        raise ServiceValidationError(
            "Firmware upload is experimental. Tick 'I understand this is experimental' to go ahead."
        )
    if not armed:
        raise ServiceValidationError(
            "Experimental firmware update is not armed. Turn on this display's "
            "'Experimental firmware update armed' switch (enable the entity first), then retry."
        )
    if coordinator.device.model != MODEL_ULTRA:
        raise ServiceValidationError(
            "Firmware upload is only available for SmallTV Ultra with stock firmware"
        )

    path = Path(file)
    if not path.is_absolute():
        path = Path(hass.config.path(file))
    if not hass.config.is_allowed_path(str(path)):
        raise ServiceValidationError(
            f"{path} is not in a folder Home Assistant may read (see allowlist_external_dirs)"
        )

    def _read() -> bytes:
        if not path.is_file():
            raise ServiceValidationError(f"Firmware file {path} was not found")
        return path.read_bytes()

    data = await hass.async_add_executor_job(_read)
    validate_firmware(data)

    backup = await async_create_backup(hass, coordinator, label="pre_firmware")
    previous = coordinator.device.firmware_version
    _LOGGER.warning(
        "EXPERIMENTAL firmware upload: flashing %s (%d bytes) onto %s, now on %s; setup backup: %s",
        path.name,
        len(data),
        coordinator.device.host,
        previous,
        backup,
    )
    coordinator.expect_restart(FLASH_GRACE_SECONDS)
    try:
        await coordinator.device.transport.post_file(
            UPDATE_PATH, UPDATE_FIELD, data, path.name, "application/octet-stream"
        )
    except Exception as err:
        coordinator.cancel_expected_restart()
        raise HomeAssistantError(
            f"Firmware upload to {coordinator.device.host} failed: {err}"
        ) from err

    persistent_notification.async_create(
        hass,
        f"{path.name} was sent to {coordinator.entry.title} (was {previous or 'unknown'}). "
        "The display restarts by itself; its Firmware version sensor updates within "
        "a few minutes of it coming back. Settings backup: "
        f"`{backup.name}`.",
        title="GeekMagic firmware upload (experimental)",
        notification_id=f"{DOMAIN}_firmware_{coordinator.entry.entry_id}",
    )
