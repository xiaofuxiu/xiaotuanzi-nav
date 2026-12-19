#!/usr/bin/env python3
"""本地测试后台：存读链接 JSON，并给卡片找网站图标。

只用 Python 自带零件，不用装任何东西。
跑法：python3 server.py   然后打开 http://127.0.0.1:8765
这是本地测试后台，不是正式云端后台。
"""

import json
import mimetypes
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data.json"
PORT = 8765
LOCK = threading.Lock()
ICON_CACHE = {}

# 抓不到真图标时顶上的层叠书本：上面黄色一层，下面深色两层。
BOOK_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect x="10" y="38" width="44" height="10" rx="3" fill="#1f3a5f"/>
<rect x="10" y="27" width="44" height="10" rx="3" fill="#2e5a88"/>
<rect x="10" y="16" width="44" height="10" rx="3" fill="#f2b705"/>
<rect x="16" y="16" width="5" height="32" fill="#ffffff" opacity="0.35"/>
</svg>""".encode("utf-8")

DEFAULT_LINKS = [
    {"id": "google", "group": "常用工具", "title": "谷歌", "url": "https://www.google.com", "desc": "搜东西用它"},
    {"id": "github", "group": "常用工具", "title": "小黑猫 GitHub", "url": "https://github.com", "desc": "找开源好东西"},
    {"id": "youtube", "group": "常用工具", "title": "油管 YouTube", "url": "https://www.youtube.com", "desc": "看视频教程"},
    {"id": "wikipedia", "group": "学习收藏", "title": "维基百科", "url": "https://zh.wikipedia.org", "desc": "查知识先翻它"},
    {"id": "archive", "group": "学习收藏", "title": "互联网档案馆", "url": "https://archive.org", "desc": "老书老电影都在这"},
    {"id": "no-icon", "group": "学习收藏", "title": "没图标测试", "url": "https://example.invalid", "desc": "抓不到图标应显示书本"},
]


def load_links():
    """读链接清单；文件不在或坏了，就用默认样例。"""
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
    except (OSError, ValueError):
        pass
    return [dict(item) for item in DEFAULT_LINKS]


def save_links(links):
    """先写临时文件再换名，免得写一半断电把清单写坏。"""
    tmp = DATA_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(links, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, DATA_FILE)


def clean_link(raw, link_id=None):
    """把后台传来的链接收拾干净，不合格就报错。"""
    title = str(raw.get("title", "")).strip()
    url = str(raw.get("url", "")).strip()
    group = str(raw.get("group", "")).strip() or "未分组"
    desc = str(raw.get("desc", "")).strip()
    if not title:
        raise ValueError("标题不能为空")
    if not url:
        raise ValueError("网址不能为空")
    if "://" not in url:
        url = "https://" + url
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("网址要写对，比如 https://www.google.com")
    return {
        "id": link_id or uuid.uuid4().hex[:12],
        "group": group[:30],
        "title": title[:60],
        "url": url[:500],
        "desc": desc[:80],
    }


def fetch_icon(target_url):
    """去网站根目录找图标，找到真图就给真图，找不到给书本。"""
    host = urllib.parse.urlparse(target_url).netloc
    if not host:
        return BOOK_SVG, "image/svg+xml"
    if host in ICON_CACHE:
        return ICON_CACHE[host]
    result = (BOOK_SVG, "image/svg+xml")
    for path in ("/favicon.ico", "/favicon.png", "/apple-touch-icon.png"):
        try:
            req = urllib.request.Request(
                "https://" + host + path,
                headers={"User-Agent": "Mozilla/5.0 nav-test"},
            )
            with urllib.request.urlopen(req, timeout=3) as resp:
                body = resp.read(200_000)
                kind = resp.headers.get_content_type()
            if body and (kind.startswith("image/") or body[:4] in (b"\x00\x00\x01\x00", b"\x89PNG")):
                result = (body, kind if kind.startswith("image/") else "image/x-icon")
                break
        except (OSError, urllib.error.URLError, ValueError):
            continue
    ICON_CACHE[host] = result
    return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # 本地测试，保持安静

    def send_bytes(self, body, kind, status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_bytes(body, "application/json; charset=utf-8", status)

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 100_000:
            raise ValueError("没收到内容")
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/links":
            with LOCK:
                self.send_json(load_links())
            return
        if parsed.path == "/api/icon":
            target = urllib.parse.parse_qs(parsed.query).get("url", [""])[0]
            body, kind = fetch_icon(target)
            self.send_bytes(body, kind)
            return
        # 其它一律当文件给，只许拿本文件夹里的文件
        name = "index.html" if parsed.path in ("/", "") else parsed.path.lstrip("/")
        file_path = (ROOT / "public" / name).resolve()
        if (ROOT / "public") not in file_path.parents or not file_path.is_file():
            self.send_json({"error": "没这个文件"}, 404)
            return
        kind = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        if kind.startswith("text/"):
            kind += "; charset=utf-8"
        self.send_bytes(file_path.read_bytes(), kind)

    def do_POST(self):
        if urllib.parse.urlparse(self.path).path != "/api/links":
            self.send_json({"error": "路不对"}, 404)
            return
        try:
            item = clean_link(self.read_json())
        except (ValueError, json.JSONDecodeError) as err:
            self.send_json({"error": str(err)}, 400)
            return
        with LOCK:
            links = load_links()
            links.append(item)
            save_links(links)
        self.send_json(item, 201)

    def do_PUT(self):
        parsed = urllib.parse.urlparse(self.path)
        link_id = parsed.path.rsplit("/", 1)[-1]
        if not parsed.path.startswith("/api/links/"):
            self.send_json({"error": "路不对"}, 404)
            return
        try:
            item = clean_link(self.read_json(), link_id=link_id)
        except (ValueError, json.JSONDecodeError) as err:
            self.send_json({"error": str(err)}, 400)
            return
        with LOCK:
            links = load_links()
            for i, old in enumerate(links):
                if old.get("id") == link_id:
                    links[i] = item
                    save_links(links)
                    self.send_json(item)
                    return
        self.send_json({"error": "没找到这条链接"}, 404)

    def do_DELETE(self):
        parsed = urllib.parse.urlparse(self.path)
        link_id = parsed.path.rsplit("/", 1)[-1]
        if not parsed.path.startswith("/api/links/"):
            self.send_json({"error": "路不对"}, 404)
            return
        with LOCK:
            links = load_links()
            kept = [x for x in links if x.get("id") != link_id]
            if len(kept) == len(links):
                self.send_json({"error": "没找到这条链接"}, 404)
                return
            save_links(kept)
        self.send_json({"ok": True})


if __name__ == "__main__":
    if not DATA_FILE.exists():
        save_links(load_links())
    print(f"导航网站测试版已开：http://127.0.0.1:{PORT}（本地测试后台）")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
