"""Night mode pins one view: View Cycling pauses, then resumes where it was."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.geekmagic_manager.const import (
    CONF_REFRESH_INTERVAL,
    CONF_SCREEN_CYCLE_INTERVAL,
    CONF_WIDGETS,
    DOMAIN,
)
from custom_components.geekmagic_manager.coordinator import GeekMagicCoordinator

VIEWS = ["view_a", "view_b", "view_c"]
INTERVAL = 30


@pytest.fixture
def store(hass):
    views = {view_id: {"name": view_id[-1].upper(), CONF_WIDGETS: []} for view_id in VIEWS}
    store = MagicMock()
    store.get_view = MagicMock(side_effect=views.get)
    hass.data.setdefault(DOMAIN, {})["store"] = store
    return store


@pytest.fixture
def device():
    device = MagicMock()
    device.host = "192.168.1.100"
    device.display_rendered_dashboard = AsyncMock()
    device.get_brightness = AsyncMock(return_value=50)
    device.get_state = AsyncMock(return_value=None)
    device.get_space = AsyncMock(return_value=None)
    device.set_theme_custom = AsyncMock()
    device.set_theme = AsyncMock()
    device.is_builtin_theme = MagicMock(return_value=False)
    return device


@pytest.fixture
def coordinator(hass, store, device) -> GeekMagicCoordinator:
    coordinator = GeekMagicCoordinator(
        hass,
        device,
        {
            "assigned_views": list(VIEWS),
            CONF_SCREEN_CYCLE_INTERVAL: INTERVAL,
            CONF_REFRESH_INTERVAL: 10,
        },
    )
    coordinator.async_request_refresh = AsyncMock()
    return coordinator


async def _cycle(coordinator) -> str | None:
    """Run one update after a full cycle interval; the view then on screen."""
    coordinator._last_screen_change -= INTERVAL + 1
    with patch.object(
        coordinator, "_render_display", return_value=(b"jpeg", b"png", "dashboard.jpg")
    ):
        await coordinator._async_update_data()
    return coordinator.current_view_id


async def test_cycling_waits_while_a_view_is_pinned(coordinator) -> None:
    await coordinator.async_hold_night_view("view_c")
    assert coordinator.current_view_id == "view_c"
    assert coordinator.night_view_id == "view_c"
    for _ in range(3):
        assert await _cycle(coordinator) == "view_c"


async def test_release_goes_back_and_cycling_resumes(coordinator) -> None:
    assert coordinator.current_view_id == "view_a"
    await coordinator.async_hold_night_view("view_c")
    await coordinator.async_release_night_view()
    assert coordinator.night_view_id is None
    assert coordinator.current_view_id == "view_a"
    assert await _cycle(coordinator) == "view_b"


async def test_release_keeps_a_view_the_user_chose_meanwhile(coordinator) -> None:
    await coordinator.async_hold_night_view("view_c")
    await coordinator.async_show_view("view_b")
    await coordinator.async_release_night_view()
    assert coordinator.current_view_id == "view_b"


async def test_holding_twice_remembers_the_first_view(coordinator) -> None:
    await coordinator.async_hold_night_view("view_b")
    await coordinator.async_hold_night_view("view_c")
    await coordinator.async_release_night_view()
    assert coordinator.current_view_id == "view_a"


async def test_hold_refuses_a_view_that_is_not_assigned(coordinator) -> None:
    with pytest.raises(ValueError, match="not assigned"):
        await coordinator.async_hold_night_view("nope")
    assert coordinator.night_view_id is None
    assert await _cycle(coordinator) == "view_b"
