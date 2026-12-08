#!/usr/bin/env python3
"""
Build the app icons from assets/icon.png.

    python3 tools/make_icon.py <output folder>

Writes:
  icon.png   1024x1024 with a transparent background, for the window/Dock
             icon while the app runs
  icon.icns  macOS app icon (needs macOS's iconutil)

The source image is a rounded square on a dark background. The background
is made transparent (flood-filled from the corners) and the artwork is
scaled to 824x824 in a 1024x1024 canvas, the size Apple's icon template
uses, so it lines up with other icons in the Dock.
"""

import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "assets" / "icon.png"
CANVAS = 1024
ARTWORK = 824
# How far a background pixel's colour may differ from the corner's
BACKGROUND_TOLERANCE = 60
ICNS_SIZES = [16, 32, 128, 256, 512]


def transparent_background(image: Image.Image) -> Image.Image:
    """Make the background around the rounded square transparent."""
    image = image.convert("RGBA")
    w, h = image.size
    # Flood fill a marker colour from each corner on a copy, then use it as a mask
    marked = image.convert("RGB")
    marker = (255, 0, 255)
    for corner in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
        if marked.getpixel(corner) != marker:
            ImageDraw.floodfill(marked, corner, marker, thresh=BACKGROUND_TOLERANCE)
    alpha = Image.new("L", (w, h), 255)
    alpha_px, marked_px = alpha.load(), marked.load()
    for y in range(h):
        for x in range(w):
            if marked_px[x, y] == marker:
                alpha_px[x, y] = 0
    # Shave off the edge pixels that were blended with the dark background,
    # then soften the edge so it stays smooth
    alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.7))
    image.putalpha(alpha)
    return image.crop(image.getbbox())


def app_icon(source: Path) -> Image.Image:
    artwork = transparent_background(Image.open(source))
    artwork = artwork.resize((ARTWORK, ARTWORK), Image.LANCZOS)
    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    offset = (CANVAS - ARTWORK) // 2
    canvas.paste(artwork, (offset, offset), artwork)
    return canvas


def write_icns(icon: Image.Image, destination: Path) -> None:
    iconset = destination.with_suffix(".iconset")
    shutil.rmtree(iconset, ignore_errors=True)
    iconset.mkdir(parents=True)
    for size in ICNS_SIZES:
        icon.resize((size, size), Image.LANCZOS).save(iconset / f"icon_{size}x{size}.png")
        icon.resize((size * 2, size * 2), Image.LANCZOS).save(
            iconset / f"icon_{size}x{size}@2x.png")
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(destination)], check=True)
    shutil.rmtree(iconset)


def main(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    icon = app_icon(SOURCE)
    icon.save(out_dir / "icon.png")
    if sys.platform == "darwin":
        write_icns(icon, out_dir / "icon.icns")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
