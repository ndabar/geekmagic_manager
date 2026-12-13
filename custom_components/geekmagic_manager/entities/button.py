"""Button entities for GeekMagic integration."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from homeassistant.components import persistent_notification
from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ..backup import async_create_backup
from ..const import DOMAIN
from .base import GeekMagicEntity

if TYPE_CHECKING:
    from ..coordinator import GeekMagicCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up GeekMagic button entities."""
    coordinator: GeekMagicCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities: list[ButtonEntity] = [
        GeekMagicRefreshButton(coordinator),
        GeekMagicNextScreenButton(coordinator),
        GeekMagicPreviousScreenButton(coordinator),
    ]
    entities.append(GeekMagicBackupButton(coordinator))
    entities.append(GeekMagicFirmwarePageButton(coordinator))
    if coordinator.device.capabilities.supports_reboot:
        entities.append(GeekMagicRebootButton(coordinator))

    async_add_entities(entities)


class GeekMagicRefreshButton(GeekMagicEntity, ButtonEntity):
    """Button to force display refresh."""

    _attr_name = "Refresh Display"
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator: GeekMagicCoordinator) -> None:
        """Initialize refresh button."""
        super().__init__(coordinator, "refresh")

    async def async_press(self) -> None:
        """Handle button press."""
        await self.coordinator.async_refresh_display()


class GeekMagicNextScreenButton(GeekMagicEntity, ButtonEntity):
    """Button to switch to next screen."""

    _attr_name = "Next Screen"
    _attr_icon = "mdi:skip-next"

    def __init__(self, coordinator: GeekMagicCoordinator) -> None:
        """Initialize next screen button."""
        super().__init__(coordinator, "next_screen")

    async def async_press(self) -> None:
        """Handle button press."""
        await self.coordinator.async_next_screen()


class GeekMagicPreviousScreenButton(GeekMagicEntity, ButtonEntity):
    """Button to switch to previous screen."""

    _attr_name = "Previous Screen"
    _attr_icon = "mdi:skip-previous"

    def __init__(self, coordinator: GeekMagicCoordinator) -> None:
        """Initialize previous screen button."""
        super().__init__(coordinator, "previous_screen")

    async def async_press(self) -> None:
        """Handle button press."""
        await self.coordinator.async_previous_screen()


class GeekMagicRebootButton(GeekMagicEntity, ButtonEntity):
    """Button to reboot the device, e.g. from an automation when it hangs."""

    _attr_name = "Reboot"
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GeekMagicCoordinator) -> None:
        """Initialize reboot button."""
        super().__init__(coordinator, "reboot")

    @property
    def available(self) -> bool:
        """Stay pressable while updates fail.

        A device that stopped taking updates is the case this button is
        for, and HA skips unavailable entities on button.press.
        """
        return True

    async def async_press(self) -> None:
        """Handle button press."""
        await self.coordinator.async_reboot()


class GeekMagicBackupButton(GeekMagicEntity, ButtonEntity):
    """Button that saves a backup of the display's settings."""

    _attr_name = "Backup GeekMagic Manager setup"
    _attr_icon = "mdi:content-save-cog"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GeekMagicCoordinator) -> None:
        """Initialize backup button."""
        super().__init__(coordinator, "backup_settings")

    async def async_press(self) -> None:
        """Save a backup and tell the user where it went."""
        path = await async_create_backup(self.hass, self.coordinator)
        persistent_notification.async_create(
            self.hass,
            f"The GeekMagic Manager setup of {self.coordinator.entry.title} was saved to "
            f"`{path}`.\n\nThis is a copy of the settings this integration keeps for the "
            "display (views, options, night mode). It is not a backup of the display's firmware.",
            title="GeekMagic Manager setup backup",
            notification_id=f"{DOMAIN}_backup_{self.coordinator.entry.entry_id}",
        )


class GeekMagicFirmwarePageButton(GeekMagicEntity, ButtonEntity):
    """Shows the link to the display's own, official firmware update page."""

    _attr_name = "Show official firmware update page"
    _attr_icon = "mdi:update"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GeekMagicCoordinator) -> None:
        """Initialize firmware page button."""
        super().__init__(coordinator, "firmware_update_page")

    async def async_press(self) -> None:
        """Post a notification with the link (this integration does not flash anything)."""
        url = f"{self.coordinator.device.base_url}/update"
        persistent_notification.async_create(
            self.hass,
            f"[Open the official update page of {self.coordinator.entry.title}]({url})\n\n"
            "This is the display's own firmware page, from the manufacturer's firmware: "
            "choose the firmware file there and let the display restart by itself. "
            "Back up the GeekMagic Manager setup first if you want to keep your options.",
            title="GeekMagic firmware update page",
            notification_id=f"{DOMAIN}_update_page_{self.coordinator.entry.entry_id}",
        )
