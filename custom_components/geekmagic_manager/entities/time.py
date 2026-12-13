"""Time entities for GeekMagic night mode."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ..const import DOMAIN
from .base import GeekMagicEntity

if TYPE_CHECKING:
    from datetime import time

    from ..coordinator import GeekMagicCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up GeekMagic time entities."""
    coordinator: GeekMagicCoordinator = hass.data[DOMAIN][entry.entry_id]
    if coordinator.night_mode is None:
        return
    async_add_entities(
        [
            GeekMagicNightTime(coordinator, "start"),
            GeekMagicNightTime(coordinator, "end"),
        ]
    )


class GeekMagicNightTime(GeekMagicEntity, TimeEntity):
    """Start or end time of night mode."""

    _attr_icon = "mdi:clock-outline"

    def __init__(self, coordinator: GeekMagicCoordinator, which: str) -> None:
        """Initialize a night mode time (``start`` or ``end``)."""
        super().__init__(coordinator, f"night_{which}")
        self._which = which
        self._attr_name = "Night mode start" if which == "start" else "Night mode end"

    @property
    def native_value(self) -> time:
        """Return the configured time of day."""
        night = self.coordinator.night_mode
        return night.start if self._which == "start" else night.end

    async def async_set_value(self, value: time) -> None:
        """Set the time of day (applied at once if it changes the schedule)."""
        await self.coordinator.night_mode.async_update(**{self._which: value})
        self.async_write_ha_state()
