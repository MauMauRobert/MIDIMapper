"""Extracts an app's icon (desktop .exe or Microsoft Store app) and its main colour."""
import base64
import colorsys
import ctypes
import io
import os
from ctypes import POINTER, Structure, byref, c_int, c_void_p, sizeof, wintypes

import comtypes
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
from PIL import Image

gdi32 = ctypes.WinDLL("gdi32")
shell32 = ctypes.WinDLL("shell32")
gdi32.GetObjectW.argtypes = (wintypes.HANDLE, c_int, c_void_p)
gdi32.GetDIBits.argtypes = (wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, c_void_p, c_void_p, wintypes.UINT)
gdi32.DeleteObject.argtypes = (wintypes.HANDLE,)
gdi32.CreateCompatibleDC.argtypes = (wintypes.HDC,)
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.DeleteDC.argtypes = (wintypes.HDC,)


class SIZE(Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


class IShellItemImageFactory(IUnknown):
    _iid_ = GUID("{bcc18b79-ba16-442f-80c4-8a59c30c463b}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetImage",
                  (["in"], SIZE, "size"), (["in"], c_int, "flags"),
                  (["out"], POINTER(wintypes.HBITMAP), "phbm")),
    ]


shell32.SHCreateItemFromParsingName.argtypes = (wintypes.LPCWSTR, c_void_p, POINTER(GUID), POINTER(c_void_p))
shell32.SHCreateItemFromParsingName.restype = HRESULT


class BITMAP(Structure):
    _fields_ = [("bmType", wintypes.LONG), ("bmWidth", wintypes.LONG), ("bmHeight", wintypes.LONG),
                ("bmWidthBytes", wintypes.LONG), ("bmPlanes", wintypes.WORD),
                ("bmBitsPixel", wintypes.WORD), ("bmBits", c_void_p)]


class BITMAPINFOHEADER(Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


SIIGBF_BIGGERSIZEOK = 0x1
SIIGBF_ICONONLY = 0x4


def _parsing_name(target):
    t = os.path.expandvars(target.strip().strip('"'))
    if t.lower().startswith("shell:appsfolder\\"):
        return t  # Store / Start-menu app
    return os.path.abspath(t)


def _hbitmap_to_image(hbm):
    bm = BITMAP()
    gdi32.GetObjectW(hbm, sizeof(bm), byref(bm))
    w, h = bm.bmWidth, bm.bmHeight
    bih = BITMAPINFOHEADER(sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    hdc = gdi32.CreateCompatibleDC(None)
    try:
        gdi32.GetDIBits(hdc, hbm, 0, h, buf, byref(bih), 0)
    finally:
        gdi32.DeleteDC(hdc)
    return Image.frombuffer("RGBA", (w, h), buf.raw, "raw", "BGRA", 0, 1)


def app_icon(target, size=64):
    """PIL RGBA image of the icon for an .exe/file path or 'shell:AppsFolder\\<AppID>'."""
    comtypes.CoInitialize()
    ptr = c_void_p()
    hr = shell32.SHCreateItemFromParsingName(_parsing_name(target), None,
                                             byref(IShellItemImageFactory._iid_), byref(ptr))
    if hr != 0 or not ptr:
        raise FileNotFoundError("Não foi possível encontrar o app")
    factory = ctypes.cast(ptr, POINTER(IShellItemImageFactory))
    hbm = factory.GetImage(SIZE(size, size), SIIGBF_ICONONLY | SIIGBF_BIGGERSIZEOK)
    try:
        img = _hbitmap_to_image(hbm)
    finally:
        gdi32.DeleteObject(hbm)
    factory.Release()
    # some icons come without alpha: treat everything as opaque then
    if img.getextrema()[3] == (0, 0):
        img.putalpha(255)
    return _remove_plate(img)


def _remove_plate(img):
    """Store apps are rendered on a solid accent-colour tile: make that tile transparent and crop."""
    w, h = img.size
    px = img.load()
    corners = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
    if any(c[3] < 250 for c in corners):
        return img
    ref = corners[0]
    near = lambda c, d=36: abs(c[0] - ref[0]) + abs(c[1] - ref[1]) + abs(c[2] - ref[2]) <= d
    if not all(near(c) for c in corners):
        return img
    out = img.copy()
    op = out.load()
    for y in range(h):
        for x in range(w):
            if near(op[x, y], 48):
                op[x, y] = (0, 0, 0, 0)
    box = out.getbbox()
    if not box:
        return img
    out = out.crop(box)
    side = max(out.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(out, ((side - out.size[0]) // 2, (side - out.size[1]) // 2))
    return sq.resize((64, 64), Image.LANCZOS)


def main_color(img):
    """Most common vivid colour of the icon, brightened for an LED. Falls back to white."""
    small = img.convert("RGBA").resize((48, 48))
    buckets = {}
    for r, g, b, a in small.getdata():
        if a < 140:
            continue
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if s < 0.30 or v < 0.25:
            continue  # greys, whites, blacks and shadows don't make a useful pad colour
        key = int(h * 24) % 24
        e = buckets.setdefault(key, [0.0, 0.0, 0.0, 0.0])
        wgt = s * v
        e[0] += wgt
        e[1] += r * wgt
        e[2] += g * wgt
        e[3] += b * wgt
    if not buckets:
        return (255, 255, 255)
    w, r, g, b = max(buckets.values(), key=lambda e: e[0])
    r, g, b = r / w, g / w, b / w
    # full brightness and a bit more saturation so it reads well on the pad
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    r, g, b = colorsys.hsv_to_rgb(h, min(1.0, s * 1.15), 1.0)
    return (round(r * 255), round(g * 255), round(b * 255))


def icon_info(target):
    img = app_icon(target, 256)
    if img.size[0] > 64:
        img = img.resize((64, 64), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    rgb = main_color(img)
    return {
        "color": "#%02x%02x%02x" % rgb,
        "icon": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"),
    }
