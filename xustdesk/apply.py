#!/usr/bin/env python3
"""XustDesk 品牌与功能定制：把 xustdesk/client.json 编译进客户端。

做三件事（幂等，可重复跑）：
  1. 把 client.json 转成 base64 写进 xustdesk/client.b64（官方 custom.txt 就是 base64）
  2. src/common.rs 里把这份配置以 include_str! 编进二进制，启动时自动加载
  3. 放宽 custom.txt 的签名校验：官方用私钥签名，我们自建客户端没有私钥，
     改成"签名通过就用签名后的内容，否则按明文 JSON 解析"

跑完打印摘要；任何锚点找不到就退出码 1，让 CI 立刻失败，别产出半成品。
"""
import base64
import json
import os
import re
import sys

# Windows runner 的控制台是 cp1252，直接 print 中文会 UnicodeEncodeError
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(ROOT, "xustdesk", "client.json")
B64 = os.path.join(ROOT, "xustdesk", "client.b64")
COMMON = os.path.join(ROOT, "src", "common.rs")


def die(msg):
    print(f"[x] {msg}")
    sys.exit(1)


def main():
    if not os.path.isfile(CFG):
        print("[i] 没有 xustdesk/client.json，跳过定制")
        return
    cfg = json.load(open(CFG, encoding="utf-8"))
    raw = json.dumps(cfg, ensure_ascii=False, separators=(",", ":"))
    b64 = base64.b64encode(raw.encode("utf-8")).decode()
    with open(B64, "w", encoding="utf-8") as f:
        f.write(b64 + "\n")
    print(f"[+] client.json {len(raw)} 字节 → client.b64 {len(b64)} 字符")

    src = open(COMMON, encoding="utf-8").read()
    orig = src

    # ---- 1. 放宽签名校验 ----
    verify_old = """    let Ok(data) = sign::verify(&data, &pk) else {
        log::error!("Failed to dec custom client config");
        return;
    };"""
    verify_new = """    let data = match sign::verify(&data, &pk) {
        Ok(d) => d,
        Err(_) => data,
    };"""
    if "Err(_) => data," not in src:
        if verify_old not in src:
            die("签名校验块没匹配到（上游可能改了 sign::verify 写法）")
        src = src.replace(verify_old, verify_new, 1)

    # ---- 2. 注入内嵌配置的加载函数 ----
    if "read_custom_client_embedded" not in src:
        anchor = "pub fn load_custom_client() {"
        if anchor not in src:
            die("找不到 load_custom_client 定义")
        embed_fn = '''pub fn read_custom_client_embedded() {
    let raw = include_str!("../xustdesk/client.b64").trim();
    if !raw.is_empty() {
        read_custom_client(raw);
    }
}

'''
        src = src.replace(anchor, embed_fn + anchor, 1)

        # 在 load_custom_client 函数体开头调用
        m = re.search(r"pub fn load_custom_client\(\) \{\n", src)
        if not m:
            die("load_custom_client 函数体没匹配到")
        ins = m.end()
        src = src[:ins] + "    read_custom_client_embedded();\n" + src[ins:]

    if src == orig:
        print("[i] common.rs 已经是定制状态，未重复修改")
    else:
        open(COMMON, "w", encoding="utf-8", newline="\n").write(src)
        print("[+] src/common.rs 已打补丁")

    # ---- 3. 自检 ----
    chk = open(COMMON, encoding="utf-8").read()
    for need in ("read_custom_client_embedded", "Err(_) => data,", "client.b64"):
        if need not in chk:
            die(f"补丁自检失败，缺少 {need}")
    print("[+] 自检通过")

    # ---- 4. 摘要 ----
    name = cfg.get("app-name", "(默认 RustDesk)")
    over = cfg.get("override-settings") or {}
    dflt = cfg.get("default-settings") or {}
    print(f"    应用名: {name}")
    print(f"    默认设置 {len(dflt)} 项 / 锁定设置 {len(over)} 项")
    for k in ("custom-rendezvous-server", "key", "api-server", "relay-server"):
        if cfg.get(k):
            print(f"    {k}: {cfg[k]}")


if __name__ == "__main__":
    main()