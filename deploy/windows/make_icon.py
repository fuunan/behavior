"""Generate the multi-size Windows icon from the approved MouseTrack logo."""

from pathlib import Path

from PIL import Image, ImageFilter


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "assets" / "mousetrack.ico"


OUTPUT.parent.mkdir(parents=True, exist_ok=True)
logo = Image.open(ROOT.parent.parent / "web" / "public" / "behaviorapp-desktop-icon.png").convert("RGBA")
sizes = [16, 20, 24, 32, 48, 64, 128, 256]
logo = logo.resize((256, 256), Image.Resampling.LANCZOS)
logo = logo.filter(ImageFilter.UnsharpMask(radius=1.1, percent=180, threshold=2))
logo.save(OUTPUT, sizes=[(size, size) for size in sizes])
print(OUTPUT)
