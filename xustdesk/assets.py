#!/usr/bin/env python3
"""XustDesk 编译期资源定制：图标 / Logo / 主题色。

输入（都在 xustdesk/branding/ 下，可缺省）：
  icon.png    1024x1024 方形原图（透明或纯色底都行）
  logo.png    首页 Logo 原图，会等比缩进 300x60
  colors.json {"accent":"#0071FF","light":"#EFEFF2","dark":"#18191E","me":"#21790B"}

输出：各平台图标、flutter/assets/logo.png、common.dart 颜色常量。
依赖 Pillow；没装就跳过（不阻断构建）。
"""
import json
import os
import struct
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRAND = os.path.join(ROOT, "xustdesk", "branding")

try:
    from PIL import Image, ImageDraw
except ImportError:
    print("[i] 没有 Pillow，跳过图标生成")
    sys.exit(0)


def p(*parts):
    return os.path.join(ROOT, *parts)


def save_png(img, path, size):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.resize((size, size), Image.LANCZOS).save(path, "PNG", optimize=True)


def make_icns(pngs, out):
    """手工拼 ICNS：每种尺寸一个 PNG chunk，比 Pillow 的写入更可靠。"""
    types = {16: b"icp4", 32: b"icp5", 64: b"icp6", 128: b"ic07",
             256: b"ic08", 512: b"ic09", 1024: b"ic10"}
    chunks = b""
    for size, data in pngs.items():
        t = types.get(size)
        if not t:
            continue
        chunks += t + struct.pack(">I", len(data) + 8) + data
    body = b"icns" + struct.pack(">I", len(chunks) + 8) + chunks
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as f:
        f.write(body)
    print(f"[+] {os.path.relpath(out, ROOT)} {len(body)} 字节")


def circle(img):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, img.size[0] - 1, img.size[1] - 1), fill=255)
    out = img.copy()
    out.putalpha(mask)
    return out


def do_icons():
    src = os.path.join(BRAND, "icon.png")
    if not os.path.isfile(src):
        print("[i] 没有 xustdesk/branding/icon.png，跳过图标")
        return
    base = Image.open(src).convert("RGBA")
    if base.size[0] != base.size[1]:
        side = min(base.size)
        left = (base.size[0] - side) // 2
        top = (base.size[1] - side) // 2
        base = base.crop((left, top, left + side, top + side))

    # Windows：fluter runner + res 里的多尺寸 ico
    ico_sizes = [16, 24, 32, 48, 64, 128, 256]
    for path in (p("flutter/windows/runner/resources/app_icon.ico"), p("res/icon.ico")):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        base.resize((256, 256), Image.LANCZOS).save(path, "ICO", sizes=[(s, s) for s in ico_sizes])
        print(f"[+] {os.path.relpath(path, ROOT)}")
    tray = p("res/tray-icon.ico")
    base.resize((32, 32), Image.LANCZOS).save(tray, "ICO", sizes=[(16, 16), (20, 20), (24, 24), (32, 32)])
    print("[+] res/tray-icon.ico")

    # 各尺寸 PNG（res 下给 Linux/Electron 用）
    for name, size in (("icon.png", 1024), ("mac-icon.png", 1024), ("128x128.png", 128),
                       ("128x128@2x.png", 256), ("64x64.png", 64), ("32x32.png", 32)):
        save_png(base, p("res", name), size)
    print("[+] res/*.png")

    # macOS
    pngs = {}
    for s in (16, 32, 64, 128, 256, 512, 1024):
        buf = os.path.join(BRAND, f"_icns_{s}.png")
        base.resize((s, s), Image.LANCZOS).save(buf, "PNG", optimize=True)
        pngs[s] = open(buf, "rb").read()
        os.remove(buf)
    make_icns(pngs, p("flutter/macos/Runner/AppIcon.icns"))

    # Android
    dens = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
    for d, s in dens.items():
        d_dir = p("flutter/android/app/src/main/res", "mipmap-" + d)
        save_png(base, os.path.join(d_dir, "ic_launcher.png"), s)
        save_png(circle(base), os.path.join(d_dir, "ic_launcher_round.png"), s)
        # 自适应图标前景：内容放在中间 66% 安全区
        fg_size = int(s * 108 / 48)
        fg = Image.new("RGBA", (fg_size, fg_size), (0, 0, 0, 0))
        inner = int(fg_size * 0.66)
        fg.paste(base.resize((inner, inner), Image.LANCZOS), ((fg_size - inner) // 2,) * 2)
        fg.save(os.path.join(d_dir, "ic_launcher_foreground.png"), "PNG", optimize=True)
    print("[+] android mipmap-*")

    # iOS：按 Contents.json 里的 size/scale 逐个生成
    ios_dir = p("flutter/ios/Runner/Assets.xcassets/AppIcon.appiconset")
    manifest = os.path.join(ios_dir, "Contents.json")
    if os.path.isfile(manifest):
        for item in json.load(open(manifest, encoding="utf-8")).get("images", []):
            fn = item.get("filename")
            size = item.get("size")
            if not fn or not size:
                continue
            px = int(round(float(size.split("x")[0]) * int(item.get("scale", "1").rstrip("x"))))
            save_png(base, os.path.join(ios_dir, fn), px)
        print("[+] ios AppIcon.appiconset")


def do_logo():
    src = os.path.join(BRAND, "logo.png")
    if not os.path.isfile(src):
        print("[i] 没有 xustdesk/branding/logo.png，跳过 Logo")
        return
    img = Image.open(src).convert("RGBA")
    box = (300, 60)
    ratio = min(box[0] / img.size[0], box[1] / img.size[1])
    w, h = max(1, int(img.size[0] * ratio)), max(1, int(img.size[1] * ratio))
    out = Image.new("RGBA", box, (0, 0, 0, 0))
    out.paste(img.resize((w, h), Image.LANCZOS), ((box[0] - w) // 2, (box[1] - h) // 2))
    path = p("flutter/assets/logo.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    out.save(path, "PNG", optimize=True)
    print(f"[+] flutter/assets/logo.png 300x60（原图 {img.size[0]}x{img.size[1]}）")


def hex2rgba(h, alpha):
    h = h.lstrip("#")
    if len(h) == 6:
        h += "FF"
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"0x{alpha}{r:02X}{g:02X}{b:02X}"


def do_colors():
    src = os.path.join(BRAND, "colors.json")
    if not os.path.isfile(src):
        print("[i] 没有 colors.json，跳过主题色")
        return
    c = json.load(open(src, encoding="utf-8"))
    accent = c.get("accent") or "#0071FF"
    light = c.get("light") or "#EFEFF2"
    dark = c.get("dark") or "#18191E"
    me = c.get("me") or "#21790B"
    path = p("flutter/lib/common.dart")
    txt = open(path, encoding="utf-8").read()
    orig = txt
    txt = txt.replace("static const Color grayBg = Color(0xFFEFEFF2);",
                      f"static const Color grayBg = Color({hex2rgba(light, 'FF')});")
    txt = txt.replace("static const Color accent = Color(0xFF0071FF);",
                      f"static const Color accent = Color({hex2rgba(accent, 'FF')});")
    txt = txt.replace("static const Color accent50 = Color(0x770071FF);",
                      f"static const Color accent50 = Color({hex2rgba(accent, '77')});")
    txt = txt.replace("static const Color accent80 = Color(0xAA0071FF);",
                      f"static const Color accent80 = Color({hex2rgba(accent, 'AA')});")
    txt = txt.replace("static const Color cmIdColor = Color(0xFF21790B);",
                      f"static const Color cmIdColor = Color({hex2rgba(me, 'FF')});")
    # 深色背景：MyTheme 里用 canvasColor，另有 dark 主题的 scaffold 背景
    txt = txt.replace("static const Color canvasColor = Color(0xFF212121);",
                      f"static const Color canvasColor = Color({hex2rgba(dark, 'FF')});")
    if txt == orig:
        print("[i] 主题色替换没命中（源码常量可能已变），跳过")
        return
    open(path, "w", encoding="utf-8", newline="\n").write(txt)
    print(f"[+] common.dart 主题色 accent={accent} light={light} dark={dark} me={me}")

    # Android 自适应图标背景色跟着主色走
    colors_xml = p("flutter/android/app/src/main/res/values/colors.xml")
    if os.path.isfile(colors_xml):
        t = open(colors_xml, encoding="utf-8").read()
        import re
        t2 = re.sub(r'(<color name="ic_launcher_background">)[^<]*(</color>)',
                    lambda m: m.group(1) + accent + m.group(2), t)
        if t2 != t:
            open(colors_xml, "w", encoding="utf-8", newline="\n").write(t2)
            print("[+] android ic_launcher_background ->", accent)


if __name__ == "__main__":
    do_icons()
    do_logo()
    do_colors()
    print("[xustdesk] 资源定制完成")