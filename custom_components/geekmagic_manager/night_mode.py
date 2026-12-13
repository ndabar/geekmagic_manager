"""Night mode: dims a display between two times of day and restores it after.

The settings (on/off, start, end, night brightness) live in Home Assistant's
storage, not in the config entry, so changing them never reloads the display.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import time, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import HomeAssistant

    from .coordinator import GeekMagicCoordinator

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
CHECK_INTERVAL = timedelta(seconds=60)

KEY_ENABLED = "enabled"
KEY_START = "start"
KEY_END = "end"
KEY_BRIGHTNESS = "brightness"
KEY_VIEW = "view"
KEY_APPLIED = "applied"
KEY_DAY_BRIGHTNESS = "day_brightness"

# Settings a backup carries and a restore may set (the rest is runtime state).
SETTING_KEYS = (KEY_ENABLED, KEY_START, KEY_END, KEY_BRIGHTNESS, KEY_VIEW)

DEFAULTS: dict[str, Any] = {
    KEY_ENABLED: False,
    KEY_START: "22:00:00",
    KEY_END: "07:00:00",
    KEY_BRIGHTNESS: 10,
    KEY_VIEW: None,
    KEY_APPLIED: False,
    KEY_DAY_BRIGHTNESS: None,
}


def _parse_time(value: Any, fallback: str) -> time:
    """Parse an ``HH:MM[:SS]`` string, falling back on anything else."""
    try:
        return time.fromisoformat(str(value))
    except ValueError:
        return time.fromisoformat(fallback)


class NightMode:
    """Dims one display on a daily schedule."""

    def __init__(self, hass: HomeAssistant, coordinator: GeekMagicCoordinator) -> None:
        """Initialize night mode for a display."""
        self._hass = hass
        self._coordinator = coordinator
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.night_mode.{coordinator.entry.entry_id}"
        )
        self._data: dict[str, Any] = dict(DEFAULTS)
        self._lock = asyncio.Lock()
        self._unsub: Callable[[], None] | None = None

    # -- settings ---------------------------------------------------------

    @property
    def enabled(self) -> bool:
        """Return whether the schedule is switched on."""
        return bool(self._data[KEY_ENABLED])

    @property
    def start(self) -> time:
        """Return the time of day the display dims."""
        return _parse_time(self._data[KEY_START], DEFAULTS[KEY_START])

    @property
    def end(self) -> time:
        """Return the time of day the display goes back to normal."""
        return _parse_time(self._data[KEY_END], DEFAULTS[KEY_END])

    @property
    def brightness(self) -> int:
        """Return the night brightness as a percentage."""
        return int(self._data[KEY_BRIGHTNESS])

    @property
    def view(self) -> str | None:
        """Return the id of the view pinned during night, or None to keep rotating."""
        return self._data[KEY_VIEW] or None

    @property
    def settings(self) -> dict[str, Any]:
        """Return the user-facing settings (what a backup keeps)."""
        return {key: self._data[key] for key in SETTING_KEYS}

    def in_window(self, now: time) -> bool:
        """Return whether ``now`` is inside the night window (may cross midnight)."""
        start, end = self.start, self.end
        if start == end:
            return False
        if start < end:
            return start <= now < end
        return now >= start or now < end

    # -- lifecycle --------------------------------------------------------

    async def async_setup(self) -> None:
        """Load the saved settings and start the schedule."""
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            self._data.update({k: v for k, v in stored.items() if k in DEFAULTS})
        self._unsub = async_track_time_interval(self._hass, self._async_tick, CHECK_INTERVAL)
        await self.async_evaluate()

    def async_shutdown(self) -> None:
        """Stop the schedule (the display keeps whatever brightness it has)."""
        if self._unsub is not None:
            self._unsub()
            self._unsub = None

    async def async_update(self, **changes: Any) -> None:
        """Change settings, save them and apply the schedule right away."""
        for key, raw in changes.items():
            if key not in SETTING_KEYS:
                raise ValueError(f"Unknown night mode setting: {key}")
            if key in (KEY_START, KEY_END) and isinstance(raw, time):
                self._data[key] = raw.isoformat()
            elif key == KEY_VIEW:
                self._data[key] = str(raw) if raw else None
            elif key == KEY_ENABLED:
                self._data[key] = bool(raw)
            elif key == KEY_BRIGHTNESS:
                self._data[key] = max(0, min(100, int(raw)))
            else:
                self._data[key] = raw
        await self._store.async_save(self._data)
        await self.async_evaluate()

    # -- schedule ---------------------------------------------------------

    async def _async_tick(self, _now: Any) -> None:
        await self.async_evaluate()

    async def async_evaluate(self) -> None:
        """Dim or restore the display, and pin or free its view, to match the schedule."""
        async with self._lock:
            coordinator = self._coordinator
            # A display the user put to sleep stays asleep.
            if not coordinator.is_active:
                return
            want_night = self.enabled and self.in_window(dt_util.now().time())
            applied = bool(self._data[KEY_APPLIED])
            changed = False
            try:
                if want_night and not applied:
                    day = coordinator.device_brightness_percent
                    await coordinator.async_set_brightness(self.brightness)
                    self._data[KEY_DAY_BRIGHTNESS] = day
                    self._data[KEY_APPLIED] = True
                    changed = True
                elif not want_night and applied:
                    day = self._data[KEY_DAY_BRIGHTNESS]
                    if day is not None:
                        await coordinator.async_set_brightness(day)
                    self._data[KEY_APPLIED] = False
                    self._data[KEY_DAY_BRIGHTNESS] = None
                    changed = True
            except Exception as err:  # device offline or rebooting: retry next tick
                _LOGGER.debug("Night mode could not reach %s: %s", coordinator.device.host, err)
                return
            if changed:
                await self._store.async_save(self._data)
            await self._async_sync_view()
            if changed:
                coordinator.async_update_listeners()

    async def _async_sync_view(self) -> None:
        """Pin the night view while it is night, free View Cycling otherwise.

        Runs every tick, so it also re-pins after a restart of Home Assistant
        and follows a change of the chosen view, without touching brightness.
        """
        coordinator = self._coordinator
        wanted = self.view if self._data[KEY_APPLIED] else None
        if wanted == coordinator.night_view_id:
            return
        try:
            if wanted is None:
                await coordinator.async_release_night_view()
            else:
                await coordinator.async_hold_night_view(wanted)
        except Exception as err:  # view removed, or display unreachable: night goes on without it
            _LOGGER.debug(
                "Night mode could not set the view on %s: %s", coordinator.device.host, err
            )
