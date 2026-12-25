"""Generate the Keyboard Studio application icons using Pillow (build-time only)."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"


def lerp(a: int, b: int, amount: float) -> int:
    return round(a + (b - a) * amount)


def make_icon(size: int = 256) -> Image.Image:
    scale = 4
    n = size * scale
    tile = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (n * 0.055, n * 0.055, n * 0.945, n * 0.945), radius=n * 0.225, fill=255
    )

    # Warm, diagonal gradient tile.
    gradient = Image.new("RGB", (n, n))
    pixels = gradient.load()
    for y in range(n):
        for x in range(n):
            amount = max(0.0, min(1.0, (x + y) / (2.0 * n)))
            pixels[x, y] = (
                lerp(255, 255, amount),
                lerp(192, 122, amount),
                lerp(131, 56, amount),
            )
    tile.paste(gradient, (0, 0), mask)
    d = ImageDraw.Draw(tile)

    # A soft highlight along the upper-left edge.
    shine = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shine)
    sd.rounded_rectangle(
        (n * 0.075, n * 0.065, n * 0.925, n * 0.92),
        radius=n * 0.21,
        outline=(255, 241, 222, 80),
        width=max(1, round(n * 0.012)),
    )
    shine = shine.filter(ImageFilter.GaussianBlur(n * 0.006))
    tile.alpha_composite(Image.composite(shine, Image.new("RGBA", (n, n)), mask))
    d = ImageDraw.Draw(tile)

    # Bold Y monogram that echoes the header mark in the app.
    font_path = Path(r"C:\Windows\Fonts\seguibl.ttf")
    if not font_path.exists():
        font_path = Path(r"C:\Windows\Fonts\segoeuib.ttf")
    font = ImageFont.truetype(str(font_path), round(n * 0.69))
    box = d.textbbox((0, 0), "Y", font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    tx = (n - tw) / 2 - box[0] - n * 0.003
    ty = (n - th) / 2 - box[1] - n * 0.045
    d.text((tx, ty), "Y", font=font, fill=(28, 18, 11, 255))

    # A small LED-like glint on the upper-right corner.
    glint = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glint)
    cx, cy, r = n * 0.755, n * 0.245, n * 0.055
    gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 248, 229, 245))
    gd.ellipse((cx - r * 0.45, cy - r * 0.45, cx + r * 0.45, cy + r * 0.45), fill=(255, 255, 255, 255))
    glint = glint.filter(ImageFilter.GaussianBlur(n * 0.005))
    tile.alpha_composite(Image.composite(glint, Image.new("RGBA", (n, n)), mask))
    return tile.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    icon = make_icon(256)
    icon.save(ASSETS / "icon.png")
    icon.save(ASSETS / "icon.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    print("Wrote assets/icon.png and assets/icon.ico")


if __name__ == "__main__":
    main()
