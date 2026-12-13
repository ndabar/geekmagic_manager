"""Import of views from another GeekMagic integration's storage."""

from __future__ import annotations

import pytest
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.geekmagic_manager.const import DOMAIN
from custom_components.geekmagic_manager.import_views import async_import_views
from custom_components.geekmagic_manager.store import GeekMagicStore

SOURCE_VIEWS = {
    "v1": {"id": "v1", "name": "Weather", "layout": "grid_2x2", "widgets": []},
    "v2": {"id": "v2", "name": "Energy", "layout": "grid_2x2", "widgets": []},
    "bad": {"id": "bad", "widgets": []},  # no name: not a view
}


@pytest.fixture
async def store(hass, hass_storage):
    hass_storage["geekmagic.views"] = {
        "version": 1,
        "key": "geekmagic.views",
        "data": {"views": SOURCE_VIEWS},
    }
    store = GeekMagicStore(hass)
    await store.async_load()
    hass.data.setdefault(DOMAIN, {})["store"] = store
    return store


def _entry(hass, domain, host, options=None, title="Desk"):
    entry = MockConfigEntry(domain=domain, data={"host": host}, options=options or {}, title=title)
    entry.add_to_hass(hass)
    return entry


async def test_views_are_copied_with_their_ids(hass, store) -> None:
    result = await async_import_views(hass)
    assert result["views_imported"] == 2
    assert store.get_view("v1")["name"] == "Weather"
    assert store.get_view("bad") is None
    # Running it again changes nothing.
    again = await async_import_views(hass)
    assert again["views_imported"] == 0
    assert again["views_already_present"] == 2


async def test_a_view_already_here_is_not_overwritten(hass, store) -> None:
    await store.async_import_views({"v1": {"id": "v1", "name": "My own", "widgets": []}})
    await async_import_views(hass)
    assert store.get_view("v1")["name"] == "My own"


async def test_matching_display_gets_the_same_views(hass, store) -> None:
    _entry(
        hass,
        "geekmagic",
        "192.168.1.200",
        {
            "assigned_views": ["v2", "v1", "gone"],
            "skipped_views": ["v2"],
            "screen_cycle_interval": 45,
        },
    )
    ours = _entry(hass, DOMAIN, "192.168.1.200")
    other = _entry(hass, DOMAIN, "192.168.1.201", title="Other")

    result = await async_import_views(hass)

    assert result["displays_assigned"] == ["Desk"]
    assert ours.options["assigned_views"] == ["v2", "v1"]  # same order, unknown id dropped
    assert ours.options["skipped_views"] == ["v2"]
    assert ours.options["screen_cycle_interval"] == 45
    assert not other.options.get("assigned_views")


async def test_a_display_that_already_has_views_keeps_them(hass, store) -> None:
    _entry(hass, "geekmagic", "192.168.1.200", {"assigned_views": ["v1"]})
    ours = _entry(hass, DOMAIN, "192.168.1.200", {"assigned_views": ["mine"]})
    result = await async_import_views(hass)
    assert result["displays_assigned"] == []
    assert ours.options["assigned_views"] == ["mine"]


async def test_assignments_can_be_left_out(hass, store) -> None:
    _entry(hass, "geekmagic", "192.168.1.200", {"assigned_views": ["v1"]})
    ours = _entry(hass, DOMAIN, "192.168.1.200")
    await async_import_views(hass, copy_assignments=False)
    assert not ours.options.get("assigned_views")


async def test_missing_source_and_self_source_are_refused(hass, store, hass_storage) -> None:
    hass_storage.pop("geekmagic.views")
    with pytest.raises(ServiceValidationError, match="No views"):
        await async_import_views(hass)
    with pytest.raises(ServiceValidationError, match="itself"):
        await async_import_views(hass, DOMAIN)
