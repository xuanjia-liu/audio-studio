"""Draw the Audio Studio dock icon and pack it into an icns file."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

WALL = (227, 232, 238, 255)
INK = (46, 54, 66, 255)
SIGNAL = (203, 71, 61, 255)

SIZES = {
    "icon_16x16.png": 16,
    "icon_16x16@2x.png": 32,
    "icon_32x32.png": 32,
    "icon_32x32@2x.png": 64,
    "icon_128x128.png": 128,
    "icon_128x128@2x.png": 256,
    "icon_256x256.png": 256,
    "icon_256x256@2x.png": 512,
    "icon_512x512.png": 512,
    "icon_512x512@2x.png": 1024,
}


def draw(size: int) -> Image.Image:
    """Pale tile, red generate dot, five ink waveform bars."""
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    margin = max(1, round(size * 0.08))
    pen.rounded_rectangle(
        [margin, margin, size - margin - 1, size - margin - 1],
        radius=max(2, round(size * 0.22)),
        fill=WALL,
    )

    tiny = size <= 24
    heights = (0.55, 1.0, 0.42) if tiny else (0.40, 0.72, 1.0, 0.58, 0.36)
    bar_w = max(1, round(size * (0.07 if tiny else 0.034)))
    gap = max(1, round(size * (0.045 if tiny else 0.02)))
    dot = max(bar_w + 1, round(size * (0.2 if tiny else 0.155)))
    between = max(gap, round(size * 0.048))
    tallest = round(size * (0.36 if tiny else 0.44))
    count = len(heights)
    bars = count * bar_w + (count - 1) * gap
    total = dot + between + bars
    room = size - 2 * margin - round(size * 0.06)
    if total > room and total:
        scale = room / total
        bar_w = max(1, round(bar_w * scale))
        gap = max(1, round(gap * scale))
        dot = max(2, round(dot * scale))
        between = max(1, round(between * scale))
        bars = count * bar_w + (count - 1) * gap
        total = dot + between + bars

    mid = size / 2
    left = (size - total) / 2
    pen.ellipse([left, mid - dot / 2, left + dot, mid + dot / 2], fill=SIGNAL)
    x = left + dot + between
    for factor in heights:
        height = max(bar_w, round(tallest * factor))
        y = mid - height / 2
        pen.rounded_rectangle([x, y, x + bar_w, y + height], radius=bar_w / 2, fill=INK)
        x += bar_w + gap
    return image


def main() -> None:
    destination = Path(sys.argv[1])
    iconset = destination.with_suffix(".iconset")
    if iconset.exists():
        for child in iconset.iterdir():
            child.unlink()
    else:
        iconset.mkdir(parents=True)
    for name, size in SIZES.items():
        draw(size).save(iconset / name)
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(destination)], check=True)
    for child in iconset.iterdir():
        child.unlink()
    iconset.rmdir()


if __name__ == "__main__":
    main()
