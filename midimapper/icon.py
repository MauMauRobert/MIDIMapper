"""Generates the app icon (MIDI pad grid) with Pillow."""
from PIL import Image, ImageDraw


def make_icon(size=256):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = size // 6
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=r, fill=(22, 25, 34, 255))
    colors = [(124, 92, 255), (0, 200, 170), (255, 92, 138), (255, 184, 0)]
    pad = size * 0.14
    gap = size * 0.08
    cell = (size - 2 * pad - gap) / 2
    for i, c in enumerate(colors):
        x = pad + (i % 2) * (cell + gap)
        y = pad + (i // 2) * (cell + gap)
        d.rounded_rectangle((x, y, x + cell, y + cell), radius=int(cell * 0.22), fill=c + (255,))
    return img


def save_ico(path):
    img = make_icon(256)
    img.save(path, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


if __name__ == "__main__":
    import sys
    save_ico(sys.argv[1] if len(sys.argv) > 1 else "icon.ico")
