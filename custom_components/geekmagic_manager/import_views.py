"""Import views (and which display shows them) from another GeekMagic integration.

Both integrations keep their views in Home Assistant's own storage
(``.storage/<domain>.views``), in the same shape, so the views are copied as
they are, ids included. Nothing is changed or removed in the source.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components import persistent_notification
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.storage import Store

from .const import (
    CONF_HOST,
    CONF_SCREEN_CYCLE_INTERVAL,
    CONF_SKIPPED_VIEWS,
    DOMAIN,
)
from .coordinator import CONF_ASSIGNED_VIEWS

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

SOURCE_STORAGE_VERSION = 1
DEFAULT_SOURCE_DOMAIN = "geekmagic"


def _same_host(left: Any, right: Any) -> bool:
    return bool(left) and str(left).strip().lower() == str(right).strip().lower()


async def async_import_views(
    hass: HomeAssistant,
    source_domain: str = DEFAULT_SOURCE_DOMAIN,
    *,
    copy_assignments: bool = True,
) -> dict[str, Any]:
    """Copy the views of ``source_domain`` here; return what was done."""
    if source_domain == DOMAIN:
        raise ServiceValidationError("The source cannot be this integration itself")
    store = hass.data.get(DOMAIN, {}).get("store")
    if store is None:
        raise ServiceValidationError("GeekMagic Manager is not set up yet")

    source = await Store(hass, SOURCE_STORAGE_VERSION, f"{source_domain}.views").async_load()
    views = (source or {}).get("views")
    if not isinstance(views, dict) or not views:
        raise ServiceValidationError(
            f"No views were found for '{source_domain}' (looked in .storage/{source_domain}.views)"
        )
    valid = {
        view_id: view
        for view_id, view in views.items()
        if isinstance(view_id, str) and isinstance(view, dict) and view.get("name")
    }

    added, already_there = await store.async_import_views(valid)
    result: dict[str, Any] = {
        "views_imported": added,
        "views_already_present": already_there,
        "displays_assigned": [],
    }
    if copy_assignments:
        result["displays_assigned"] = _copy_assignments(hass, source_domain, store)

    lines = [f"Imported {added} view(s); {already_there} were already here."]
    if result["displays_assigned"]:
        lines.append("Views assigned to: " + ", ".join(result["displays_assigned"]) + ".")
    elif copy_assignments:
        lines.append(
            "No display was assigned: a display only receives its views when it has the same "
            "address as one of the other integration's displays and has no views yet. "
            "Assign the views to your displays in the GeekMagic Manager panel."
        )
    persistent_notification.async_create(
        hass,
        "\n\n".join(lines),
        title="GeekMagic Manager: views imported",
        notification_id=f"{DOMAIN}_import_views",
    )
    _LOGGER.info("Imported views from %s: %s", source_domain, result)
    return result


def _copy_assignments(hass: HomeAssistant, source_domain: str, store: Any) -> list[str]:
    """Give a display the views its twin (same address) showed, if it has none yet."""
    assigned_to: list[str] = []
    ours = hass.config_entries.async_entries(DOMAIN)
    for theirs in hass.config_entries.async_entries(source_domain):
        for entry in ours:
            if not _same_host(theirs.data.get(CONF_HOST), entry.data.get(CONF_HOST)):
                continue
            if entry.options.get(CONF_ASSIGNED_VIEWS):
                continue  # keep what the user already set up here
            views = [
                view_id
                for view_id in theirs.options.get(CONF_ASSIGNED_VIEWS, [])
                if store.get_view(view_id) is not None
            ]
            if not views:
                continue
            options = dict(entry.options)
            options[CONF_ASSIGNED_VIEWS] = views
            options[CONF_SKIPPED_VIEWS] = [
                view_id
                for view_id in theirs.options.get(CONF_SKIPPED_VIEWS, [])
                if view_id in views
            ]
            interval = theirs.options.get(CONF_SCREEN_CYCLE_INTERVAL)
            if interval and not options.get(CONF_SCREEN_CYCLE_INTERVAL):
                options[CONF_SCREEN_CYCLE_INTERVAL] = interval
            hass.config_entries.async_update_entry(entry, options=options)
            assigned_to.append(entry.title)
    return assigned_to
