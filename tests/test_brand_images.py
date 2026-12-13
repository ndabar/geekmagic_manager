"""The integration ships its own icon, which Home Assistant and the Marketplace show."""

from pathlib import Path

from PIL import Image

BRAND = Path(__file__).parent.parent / "custom_components" / "geekmagic_manager" / "brand"


def test_icons_have_the_required_names_and_sizes() -> None:
    for name, size in (("icon.png", 256), ("icon@2x.png", 512)):
        with Image.open(BRAND / name) as image:
            assert image.format == "PNG"
            assert image.size == (size, size)
            assert image.mode == "RGBA"
