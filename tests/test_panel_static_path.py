"""The panel's script must be served from the path that is registered for it."""

from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.geekmagic_manager import panel


async def test_module_url_is_under_the_registered_static_path(hass) -> None:
    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()
    register = AsyncMock()
    with patch("homeassistant.components.panel_custom.async_register_panel", register):
        assert await panel.async_register_panel(hass)

    registered = {
        config.url_path for config in hass.http.async_register_static_paths.await_args.args[0]
    }
    module_url = register.await_args.kwargs["module_url"]
    module_path = module_url.split("?")[0]

    assert any(module_path.startswith(f"{url}/") for url in registered), (module_path, registered)
    assert (panel.FRONTEND_DIR / module_path.rsplit("/", 1)[1]).is_file()
    assert register.await_args.kwargs["sidebar_title"] == "GeekMagic Manager"
