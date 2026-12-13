"""Night mode logic, tested against stand-in objects (no Home Assistant instance)."""

from __future__ import annotations

from datetime import UTC, datetime, time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.geekmagic_manager import night_mode as nm


class _Store:
    def __init__(self, *args, **kwargs) -> None:
        pass

    async def async_load(self):
        return None

    async def async_save(self, data) -> None:
        pass


def _coordinator(brightness=80, active=True):
    c = SimpleNamespace(
        entry=SimpleNamespace(entry_id="abc"),
        is_active=active,
        device=SimpleNamespace(host="192.0.2.1"),
        device_brightness_percent=brightness,
        async_update_listeners=MagicMock(),
    )

    async def set_brightness(value):
        c.device_brightness_percent = value

    c.async_set_brightness = AsyncMock(side_effect=set_brightness)
    c.night_view_id = None

    async def hold(view_id):
        c.night_view_id = view_id

    async def release():
        c.night_view_id = None

    c.async_hold_night_view = AsyncMock(side_effect=hold)
    c.async_release_night_view = AsyncMock(side_effect=release)
    return c


async def _night(coordinator):
    with (
        patch.object(nm, "Store", _Store),
        patch.object(nm, "async_track_time_interval", return_value=lambda: None),
    ):
        night = nm.NightMode(MagicMock(), coordinator)
        await night.async_setup()
    return night


async def test_window_crosses_midnight_and_handles_equal_times() -> None:
    night = await _night(_coordinator())
    assert night.in_window(time(23)) and night.in_window(time(3))
    assert not night.in_window(time(12)) and not night.in_window(time(7))
    night._data["start"] = night._data["end"] = "08:00:00"
    assert not night.in_window(time(8))


async def test_dims_at_night_and_restores_in_the_morning() -> None:
    c = _coordinator(80)
    night = await _night(c)
    night._data.update(enabled=True, brightness=5)
    with patch.object(nm.dt_util, "now", return_value=datetime(2026, 12, 12, 23, 0, tzinfo=UTC)):
        await night.async_evaluate()
    assert c.device_brightness_percent == 5
    with patch.object(nm.dt_util, "now", return_value=datetime(2026, 12, 13, 8, 0, tzinfo=UTC)):
        await night.async_evaluate()
    assert c.device_brightness_percent == 80


async def test_paused_display_and_offline_device_are_left_alone() -> None:
    paused = _coordinator(active=False)
    night = await _night(paused)
    night._data["enabled"] = True
    with patch.object(nm.dt_util, "now", return_value=datetime(2026, 12, 12, 23, 0, tzinfo=UTC)):
        await night.async_evaluate()
    paused.async_set_brightness.assert_not_called()

    offline = _coordinator()
    offline.async_set_brightness = AsyncMock(side_effect=OSError("down"))
    night = await _night(offline)
    night._data["enabled"] = True
    with patch.object(nm.dt_util, "now", return_value=datetime(2026, 12, 12, 23, 0, tzinfo=UTC)):
        await night.async_evaluate()
    assert night._data["applied"] is False


async def test_pins_the_chosen_view_at_night_and_frees_it_in_the_morning() -> None:
    c = _coordinator(80)
    night = await _night(c)
    night._data.update(enabled=True, brightness=5, view="view_b")
    with patch.object(nm.dt_util, "now", return_value=datetime(2026, 12, 12, 23, 0, tzinfo=UTC)):
        await night.async_evaluate()
    assert c.night_view_id == "view_b"
    with patch.object(nm.dt_util, "now", return_value=datetime(2026, 12, 13, 8, 0, tzinfo=UTC)):
        await night.async_evaluate()
    assert c.night_view_id is None
    assert c.device_brightness_percent == 80


async def test_view_follows_a_change_during_the_night_and_survives_a_restart() -> None:
    c = _coordinator(80)
    night = await _night(c)
    night._data.update(enabled=True, brightness=5, view=None)
    with patch.object(nm.dt_util, "now", return_value=datetime(2026, 12, 12, 23, 0, tzinfo=UTC)):
        await night.async_evaluate()
        assert c.night_view_id is None  # "keep rotating"
        await night.async_update(view="view_a")
        assert c.night_view_id == "view_a"
        await night.async_update(view="view_c")
        assert c.night_view_id == "view_c"
        await night.async_update(view=None)
        assert c.night_view_id is None
        # Home Assistant restarted while night mode was on: the pin comes back.
        night._data["view"] = "view_a"
        await night.async_evaluate()
        assert c.night_view_id == "view_a"
    # The view failing must not undo the dimming or loop on the brightness.
    broken = _coordinator(80)
    broken.async_hold_night_view = AsyncMock(side_effect=ValueError("gone"))
    night = await _night(broken)
    night._data.update(enabled=True, brightness=5, view="view_a")
    with patch.object(nm.dt_util, "now", return_value=datetime(2026, 12, 12, 23, 0, tzinfo=UTC)):
        await night.async_evaluate()
        await night.async_evaluate()
    assert broken.device_brightness_percent == 5
    assert night._data["day_brightness"] == 80
    broken.async_set_brightness.assert_awaited_once()
