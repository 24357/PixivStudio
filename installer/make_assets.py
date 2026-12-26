"""Generate the installer wizard artwork from the application icon."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
OUT = ROOT / "assets"
ICON = PROJECT / "assets" / "icon.png"

VERSION = "1.0.0"
PRODUCER = "夕莉和她大肥鱼"

SIDE_SIZES = {
    100: (202, 386),
    125: (269, 515),
    150: (336, 643),
    175: (403, 772),
    200: (430, 824),
    225: (498, 953),
    250: (534, 1022),
}

SMALL_SIZES = {
    100: 58,
    125: 77,
    150: 97,
    175: 116,
    200: 124,
    225: 143,
    250: 159,
}

FONT_LATIN = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_LATIN_REGULAR = r"C:\Windows\Fonts\segoeui.ttf"
FONT_CJK = r"C:\Windows\Fonts\msyh.ttc"
FONT_CJK_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"

BASE_W = 202
BASE_H = 386
SS = 4


def font(path: str, size: float) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, max(1, round(size * SS)))
    except OSError:
        return ImageFont.truetype(FONT_LATIN_REGULAR, max(1, round(size * SS)))


def gradient(width: int, height: int, top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    image = Image.new("RGB", (width, height), top)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line((0, y, width, y), fill=color)
    return image


def centered_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    *,
    fnt: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
) -> None:
    draw.text(
        (round(xy[0] * SS), round(xy[1] * SS)),
        text,
        font=fnt,
        fill=fill,
        anchor="mm",
    )


def draw_side(target: tuple[int, int], *, dark: bool) -> Image.Image:
    width = target[0] * SS
    height = target[1] * SS
    base_top = (5, 8, 15) if dark else (11, 18, 36)
    base_bottom = (13, 21, 43) if dark else (26, 39, 82)
    image = gradient(width, height, base_top, base_bottom).convert("RGBA")

    glow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse(
        (
            round(width * 0.55),
            round(-height * 0.24),
            round(width * 1.55),
            round(height * 0.48),
        ),
        fill=(77, 100, 238, 70 if dark else 58),
    )
    glow_draw.ellipse(
        (
            round(-width * 0.45),
            round(height * 0.66),
            round(width * 0.65),
            round(height * 1.35),
        ),
        fill=(129, 150, 255, 24),
    )
    image = Image.alpha_composite(image, glow)
    draw = ImageDraw.Draw(image)

    # A faint diagonal light sweep gives the panel depth without adding noise.
    sweep = Image.new("RGBA", image.size, (0, 0, 0, 0))
    sweep_draw = ImageDraw.Draw(sweep)
    sweep_draw.polygon(
        [
            (round(width * 0.52), 0),
            (round(width * 0.78), 0),
            (round(width * 0.32), height),
            (round(width * 0.06), height),
        ],
        fill=(255, 255, 255, 8),
    )
    image = Image.alpha_composite(image, sweep)
    draw = ImageDraw.Draw(image)

    icon = Image.open(ICON).convert("RGBA")
    icon_size = round(64 * SS)
    icon = icon.resize((icon_size, icon_size), Image.Resampling.LANCZOS)
    icon_x = (width - icon_size) // 2
    icon_y = round(42 * SS)
    image.alpha_composite(icon, (icon_x, icon_y))
    draw = ImageDraw.Draw(image)

    centered_text(
        draw,
        (BASE_W / 2, 126),
        "Pixiv Studio",
        fnt=font(FONT_LATIN, 19),
        fill=(255, 255, 255, 245),
    )
    centered_text(
        draw,
        (BASE_W / 2, 148),
        "P 站图片下载与整理",
        fnt=font(FONT_CJK, 9.5),
        fill=(166, 181, 255, 230),
    )
    draw.line(
        (
            round(32 * SS),
            round(174 * SS),
            round(170 * SS),
            round(174 * SS),
        ),
        fill=(154, 170, 255, 56),
        width=max(1, round(1 * SS)),
    )

    features = ["批量下载原图", "下载动图", "收藏与标签整理", "快捷浏览画师新作"]
    for index, feature in enumerate(features):
        y = 196 + index * 25
        draw.ellipse(
            (
                round(25 * SS),
                round((y - 2.3) * SS),
                round(30.5 * SS),
                round((y + 3.2) * SS),
            ),
            fill=(129, 150, 255, 235),
        )
        draw.text(
            (round(39 * SS), round(y * SS)),
            feature,
            font=font(FONT_CJK, 9.2),
            fill=(223, 229, 248, 230),
            anchor="lm",
        )

    draw.line(
        (
            round(32 * SS),
            round(316 * SS),
            round(170 * SS),
            round(316 * SS),
        ),
        fill=(154, 170, 255, 36),
        width=max(1, round(1 * SS)),
    )
    centered_text(
        draw,
        (BASE_W / 2, 337),
        PRODUCER,
        fnt=font(FONT_CJK, 9),
        fill=(187, 197, 224, 215),
    )
    centered_text(
        draw,
        (BASE_W / 2, 356),
        f"v{VERSION}",
        fnt=font(FONT_LATIN_REGULAR, 8.5),
        fill=(132, 147, 190, 220),
    )
    return image.resize(target, Image.Resampling.LANCZOS).convert("RGB")


def draw_small(target: int) -> Image.Image:
    icon = Image.open(ICON).convert("RGBA")
    icon = icon.resize((target, target), Image.Resampling.LANCZOS)
    return icon


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for dpi, size in SIDE_SIZES.items():
        draw_side(size, dark=False).save(OUT / f"wizard-image-{dpi}.png", optimize=True)
        draw_side(size, dark=True).save(OUT / f"wizard-image-dark-{dpi}.png", optimize=True)
    for dpi, size in SMALL_SIZES.items():
        draw_small(size).save(OUT / f"wizard-small-{dpi}.png", optimize=True)
    print(f"Generated {len(SIDE_SIZES) * 2 + len(SMALL_SIZES)} wizard images in {OUT}")


if __name__ == "__main__":
    main()
