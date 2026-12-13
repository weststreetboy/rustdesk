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
    import re
    # 按常量名替换，不依赖原来的字面值 —— 否则第二次构建（颜色已改过）会静默失效
    targets = [("grayBg", light, "FF"), ("accent", accent, "FF"), ("accent50", accent, "77"),
               ("accent80", accent, "AA"), ("cmIdColor", me, "FF"), ("canvasColor", dark, "FF")]
    hit = 0
    for name, color, alpha in targets:
        new = hex2rgba(color, alpha)
        txt, n = re.subn(r"(static const Color %s = Color\()0x[0-9a-fA-F]{8}(\);)" % name,
                         lambda m: m.group(1) + new + m.group(2), txt)
        hit += n
    if not hit:
        print("[i] 主题色替换没命中（源码常量可能已变），跳过")
        return
    open(path, "w", encoding="utf-8", newline="\n").write(txt)
    print(f"[+] common.dart 主题色 accent={accent} light={light} dark={dark} me={me}")

    # Android 自适应图标背景色跟着主色走（DSM 版模板里它可能在 colors.xml 或独立文件）
    import re
    for colors_xml in (p("flutter/android/app/src/main/res/values/colors.xml"),
                       p("flutter/android/app/src/main/res/values/ic_launcher_background.xml")):
        if not os.path.isfile(colors_xml):
            continue
        t = open(colors_xml, encoding="utf-8").read()
        t2 = re.sub(r'(<color name="ic_launcher_background">)[^<]*(</color>)',
                    lambda m: m.group(1) + accent + m.group(2), t)
        if t2 != t:
            open(colors_xml, "w", encoding="utf-8", newline="\n").write(t2)
            print("[+] android ic_launcher_background ->", accent)


def read_colors():
    src = os.path.join(BRAND, "colors.json")
    if os.path.isfile(src):
        try:
            return json.load(open(src, encoding="utf-8"))
        except Exception:
            pass
    return {}


def contain(img, box):
    """等比缩进 box，居中放透明画布。"""
    ratio = min(box[0] / img.size[0], box[1] / img.size[1])
    w, h = max(1, int(img.size[0] * ratio)), max(1, int(img.size[1] * ratio))
    out = Image.new("RGBA", box, (0, 0, 0, 0))
    out.paste(img.resize((w, h), Image.LANCZOS), ((box[0] - w) // 2, (box[1] - h) // 2))
    return out


LAUNCH_BG_XML = """<?xml version="1.0" encoding="utf-8"?>
<layer-list xmlns:android="http://schemas.android.com/apk/res/android">
    <item android:drawable="@color/launch_bg" />
    <item>
        <bitmap
            android:gravity="center"
            android:src="@mipmap/launch_image" />
    </item>
</layer-list>
"""


def do_splash():
    """启动图：iOS LaunchImage（1x/2x/3x）+ Android launch_background。

    优先用 branding/splash.png，没有就用 branding/icon.png。
    背景色取 colors.json 的 light / dark（深色模式走 values-night）。
    """
    icon = os.path.join(BRAND, "icon.png")
    splash = os.path.join(BRAND, "splash.png")
    src = splash if os.path.isfile(splash) else icon
    if not os.path.isfile(src):
        print("[i] 没有 splash.png / icon.png，跳过启动图")
        return
    base = Image.open(src).convert("RGBA")
    c = read_colors()
    light = c.get("light") or "#EFEFF2"
    dark = c.get("dark") or "#18191E"

    # iOS：storyboard 里 imageView 是 contentMode=center，按点尺寸出 1x/2x/3x
    ios = p("flutter/ios/Runner/Assets.xcassets/LaunchImage.imageset")
    for fn, px in (("LaunchImage.png", 128), ("LaunchImage@2x.png", 256), ("LaunchImage@3x.png", 384)):
        contain(base, (px, px)).save(os.path.join(ios, fn), "PNG", optimize=True)
    print(f"[+] ios LaunchImage 128/256/384pt-image（源 {os.path.basename(src)}）")

    # Android：mipmap 五档 128dp 居中图 + 两个 launch_background + 背景色
    res = p("flutter/android/app/src/main/res")
    for d, s in (("mdpi", 128), ("hdpi", 192), ("xhdpi", 256), ("xxhdpi", 384), ("xxxhdpi", 512)):
        d_dir = os.path.join(res, "mipmap-" + d)
        os.makedirs(d_dir, exist_ok=True)
        contain(base, (s, s)).save(os.path.join(d_dir, "launch_image.png"), "PNG", optimize=True)
    for d in ("drawable", "drawable-v21"):
        path = os.path.join(res, d, "launch_background.xml")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w", encoding="utf-8", newline="\n").write(LAUNCH_BG_XML)
    for d, color in (("values", light), ("values-night", dark)):
        path = os.path.join(res, d, "colors.xml")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.isfile(path):
            t = open(path, encoding="utf-8").read()
        else:
            t = '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n</resources>\n'
        import re
        t2 = re.sub(r'\s*<color name="launch_bg">[^<]*</color>\n?', "", t)
        t2 = t2.replace("</resources>", f'    <color name="launch_bg">{color}</color>\n</resources>')
        if not t2.endswith("\n"):
            t2 += "\n"
        open(path, "w", encoding="utf-8", newline="\n").write(t2)
    print(f"[+] android launch_image + launch_background（light={light} dark={dark}）")


LAUNCH_THEME_V31 = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <!-- Android 12+：系统 SplashScreen 接管第一帧，这里指定品牌底色与图标 -->
    <style name="LaunchTheme" parent="@android:style/Theme.%s.NoTitleBar">
        <item name="android:windowSplashScreenBackground">@color/launch_bg</item>
        <item name="android:windowSplashScreenAnimatedIcon">@mipmap/ic_launcher_foreground</item>
        <item name="android:windowSplashScreenIconBackgroundColor">@color/launch_bg</item>
        <item name="android:windowBackground">@drawable/launch_background</item>
    </style>
</resources>
"""


def hex_components(h):
    h = h.lstrip("#")
    return f'{{"alpha":"1.000","blue":"0x{h[4:6].upper()}","green":"0x{h[2:4].upper()}","red":"0x{h[0:2].upper()}"}}'


def do_launch_theme():
    """Android 12+ SplashScreen 与 iOS LaunchScreen 背景色统一成品牌色（带深色变体）。"""
    c = read_colors()
    light = c.get("light") or "#EFEFF2"
    dark = c.get("dark") or "#18191E"
    res = p("flutter/android/app/src/main/res")

    for d, parent in (("values-v31", "Light"), ("values-night-v31", "Black")):
        d_dir = os.path.join(res, d)
        os.makedirs(d_dir, exist_ok=True)
        path = os.path.join(d_dir, "styles.xml")
        open(path, "w", encoding="utf-8", newline="\n").write(LAUNCH_THEME_V31 % parent)
    print("[+] android values-v31/values-night-v31 SplashScreen 主题")

    # iOS：LaunchBackground colorset（universal + dark），storyboard 引用这个命名色
    cs_dir = p("flutter/ios/Runner/Assets.xcassets/LaunchBackground.colorset")
    os.makedirs(cs_dir, exist_ok=True)
    colorset = {
        "colors": [
            {"color": {"color-space": "srgb", "components": json.loads(hex_components(light))},
             "idiom": "universal"},
            {"appearances": [{"appearance": "luminosity", "value": "dark"}],
             "color": {"color-space": "srgb", "components": json.loads(hex_components(dark))},
             "idiom": "universal"},
        ],
        "info": {"author": "xcode", "version": 1},
    }
    open(os.path.join(cs_dir, "Contents.json"), "w", encoding="utf-8", newline="\n").write(
        json.dumps(colorset, indent=2, ensure_ascii=False) + "\n")

    sb = p("flutter/ios/Runner/Base.lproj/LaunchScreen.storyboard")
    if not os.path.isfile(sb):
        print("[i] 没有 LaunchScreen.storyboard，跳过 iOS 背景色")
        return
    txt = open(sb, encoding="utf-8").read()
    orig = txt
    txt = txt.replace('<color key="backgroundColor" systemColor="systemBackgroundColor"/>',
                      '<color key="backgroundColor" name="LaunchBackground"/>')
    import re
    r, g, b = (int(light.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    txt = re.sub(
        r'<systemColor name="systemBackgroundColor">[\s\S]*?</systemColor>',
        '<namedColor name="LaunchBackground">\n'
        f'            <color red="{r:.3f}" green="{g:.3f}" blue="{b:.3f}" alpha="1" '
        'colorSpace="custom" customColorSpace="sRGB"/>\n'
        '        </namedColor>',
        txt, count=1)
    if txt != orig:
        open(sb, "w", encoding="utf-8", newline="\n").write(txt)
        print(f"[+] ios LaunchScreen 背景 -> LaunchBackground ({light} / {dark})")
    else:
        print("[i] LaunchScreen 已经是 LaunchBackground，跳过")


if __name__ == "__main__":
    do_icons()
    do_logo()
    do_colors()
    do_splash()
    do_launch_theme()
    print("[xustdesk] 资源定制完成")