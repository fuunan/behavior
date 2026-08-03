"""Deterministically build the reusable icon library from the approved sheets."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "assets" / "brand-source"
LIBRARY_DIR = ROOT / "web" / "public" / "icon-library"
SHEET = SOURCE_DIR / "icon-design-sheet.png"
LOGO_SOURCE = SOURCE_DIR / "behaviorapp-logo-source.png"
LOGO_PATH = ROOT / "web" / "public" / "behaviorapp-logo.png"
DESKTOP_ICON_PATH = ROOT / "web" / "public" / "behaviorapp-desktop-icon.png"
INK = (30, 42, 58)


def transparent_ink(crop: Image.Image, padding: int = 4) -> Image.Image:
    rgba = crop.convert("RGBA")
    output = []
    for r, g, b, _ in rgba.getdata():
        luminance = (299 * r + 587 * g + 114 * b) // 1000
        alpha = max(0, min(255, int((249 - luminance) * 3.0)))
        output.append((*INK, alpha))
    rgba.putdata(output)
    bbox = rgba.getchannel("A").getbbox()
    if not bbox:
        return Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    left, top, right, bottom = bbox
    return rgba.crop((max(0, left - padding), max(0, top - padding),
                      min(rgba.width, right + padding), min(rgba.height, bottom + padding)))


def main() -> None:
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    sheet = Image.open(SHEET).convert("RGB")

    named = {
        "mouse-element": (334, 123, 451, 216),
        "trajectory-curve": (482, 123, 592, 216),
        "location-tracking": (629, 123, 740, 216),
        "data-analysis": (768, 123, 883, 216),
    }
    rows = {
        "navigation": (356, 412), "tools": (505, 557),
        "trajectory": (652, 710), "behavior": (788, 847),
        "data": (931, 990), "status": (1080, 1140),
    }
    centers = [234, 352, 469, 586, 704, 822, 939, 1057, 1177]
    manifest = {"source": "icon-design-sheet.png", "logo_source": "behaviorapp-logo-source.png",
                "ink": "#1E2A3A", "categories": {"design-language": list(named)}}

    def save(name: str, box: tuple[int, int, int, int]) -> None:
        transparent_ink(sheet.crop(box)).save(LIBRARY_DIR / f"{name}.png")

    for name, box in named.items():
        save(name, box)
    for category, (top, bottom) in rows.items():
        manifest["categories"][category] = []
        for index, center in enumerate(centers, start=1):
            name = f"{category}-{index:02d}"
            save(name, (center - 43, top, center + 43, bottom))
            manifest["categories"][category].append(name)

    # The supplied logo extends past the first crop's right edge; include the
    # complete mark before alpha extraction, then trim only empty margins.
    logo = transparent_ink(Image.open(LOGO_SOURCE).convert("RGB").crop((220, 230, 1035, 980)), padding=8)
    logo.thumbnail((512, 512), Image.Resampling.LANCZOS)
    logo.save(LOGO_PATH)
    # Desktop icon: the accepted bold-light preview, with enlarged white
    # rounded panel, transparent corners, and thicker dark linework.
    desktop_icon = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    ImageDraw.Draw(desktop_icon).rounded_rectangle(
        (12, 12, 500, 500), radius=100, fill=(255, 255, 255, 255)
    )
    mark = Image.open(LOGO_PATH).convert("RGBA")
    alpha = mark.getchannel("A").filter(ImageFilter.MaxFilter(5))
    mark.putdata([(18, 24, 35, a) for _, _, _, a in mark.getdata()])
    mark.putalpha(alpha)
    mark.thumbnail((390, 390), Image.Resampling.LANCZOS)
    desktop_icon.alpha_composite(mark, ((512 - mark.width) // 2, (512 - mark.height) // 2))
    desktop_icon.save(DESKTOP_ICON_PATH)
    (LIBRARY_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {len(list(LIBRARY_DIR.glob('*.png')))} icons and {LOGO_PATH}")


if __name__ == "__main__":
    main()
