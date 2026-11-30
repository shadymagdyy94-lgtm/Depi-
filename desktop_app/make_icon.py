"""Draws the app icon (desktop_app/fintech360.ico): a blue -> purple gradient disc with a white "360" ring."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent / "fintech360.ico"
S = 512


def main():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = Image.new("RGBA", (S, S))
    for y in range(S):
        k = y / (S - 1)
        c = tuple(int(a + (b - a) * k) for a, b in zip((21, 101, 192), (139, 92, 246))) + (255,)
        ImageDraw.Draw(grad).line([(0, y), (S, y)], fill=c)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([16, 16, S - 16, S - 16], radius=112, fill=255)
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)
    d.arc([92, 92, S - 92, S - 92], start=-60, end=250, fill=(255, 255, 255, 235), width=30)
    d.polygon([(380, 118), (440, 150), (372, 182)], fill=(255, 255, 255, 235))
    try:
        font = ImageFont.truetype("segoeuib.ttf", 150)
    except OSError:
        font = ImageFont.load_default()
    d.text((S / 2, S / 2 + 6), "360", font=font, fill="white", anchor="mm")
    img.save(OUT, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    img.resize((256, 256)).save(OUT.with_suffix(".png"))
    print(OUT)


if __name__ == "__main__":
    main()
