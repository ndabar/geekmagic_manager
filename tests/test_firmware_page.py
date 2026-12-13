"""The official firmware update page is offered as a link; the integration flashes nothing."""

from unittest.mock import MagicMock, patch

from custom_components.geekmagic_manager.entities import button as button_module
from custom_components.geekmagic_manager.entities.button import GeekMagicFirmwarePageButton


def _coordinator() -> MagicMock:
    coordinator = MagicMock()
    coordinator.device.base_url = "http://192.0.2.1"
    coordinator.entry.title = "Desk"
    coordinator.entry.entry_id = "e1"
    return coordinator


async def test_button_posts_the_link_to_the_official_update_page() -> None:
    button = GeekMagicFirmwarePageButton(_coordinator())
    button.hass = MagicMock()
    with patch.object(button_module.persistent_notification, "async_create") as create:
        await button.async_press()
    message = create.call_args.args[1]
    assert "(http://192.0.2.1/update)" in message


def test_device_page_links_to_the_display() -> None:
    button = GeekMagicFirmwarePageButton(_coordinator())
    assert button.device_info["configuration_url"] == "http://192.0.2.1"
