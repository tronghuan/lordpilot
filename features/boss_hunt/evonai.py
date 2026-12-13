"""
evonai.py
=========
(Không bắt buộc) Đọc danh sách boss từ tab https://evonai.app/dashboard đang mở trong Chrome,
qua Chrome DevTools Protocol. Chrome phải mở với cổng remote debugging + profile riêng
(Chrome 136+ không cho debug profile mặc định) -> nút "Mở Chrome" trong app làm việc này.

KHÔNG tải lại trang (danh sách tự cập nhật; tải lại làm trang về tab DASHBOARD).
Trang chỉ liệt kê boss của các level đang BẬT trong bộ lọc -> set_filter() bật đúng level cần.
"""

import json
import os
import re
import subprocess
import time
from html.parser import HTMLParser

import requests
from websockets.sync.client import connect

from features.boss_hunt.bosses import LEVEL_RE, Boss, _clean_name

DASHBOARD_URL = "https://evonai.app/dashboard"
PROFILE_DIR = os.path.join(os.environ.get("LOCALAPPDATA", "."), "LordPilot", "EvonAIChrome")
CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
COORD_RE = re.compile(r"X\s*:\s*(\d+)\s*Y\s*:\s*(\d+)", re.IGNORECASE)


class EvonaiError(Exception):
    """code: no_chrome (không kết nối được cổng debug) / no_tab (chưa mở trang dashboard)."""

    def __init__(self, code, detail=""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


def _tabs(port):
    try:
        r = requests.get(f"http://127.0.0.1:{port}/json", timeout=3)
        r.raise_for_status()
    except requests.RequestException as e:
        raise EvonaiError("no_chrome", str(e))
    return [t for t in r.json() if t.get("type") == "page"]


def _dashboard(port):
    for t in _tabs(port):
        if "evonai.app/dashboard" in t.get("url", ""):
            return t
    raise EvonaiError("no_tab")


def _eval(ws, msg_id, expr):
    ws.send(json.dumps({"id": msg_id, "method": "Runtime.evaluate",
                        "params": {"expression": expr, "returnByValue": True}}))
    while True:
        msg = json.loads(ws.recv(timeout=15))
        if msg.get("id") == msg_id:
            break
    if "error" in msg:
        raise RuntimeError(f"CDP: {msg['error']}")
    res = msg["result"]
    if "exceptionDetails" in res:
        raise RuntimeError(f"JS: {res['exceptionDetails']}")
    return res["result"].get("value")


# danh sách boss nằm ở tab "WORLD MAP" của trang; chưa có -> bấm nút WORLD MAP
_SHOW_LIST_JS = r"""(() => {
  if (document.readyState !== 'complete') return 0;
  const n = document.querySelectorAll('.bosslist-row').length;
  if (n) return n;
  const btn = [...document.querySelectorAll('button')].find(b => b.innerText.trim().toUpperCase() === 'WORLD MAP');
  if (btn) btn.click();
  return 0;
})()"""

# bộ lọc: mỗi dòng 1 loại (span.truncate), nút level button.lvpip (data-on="true" = đang bật)
_FILTER_JS = r"""((wanted, apply) => {
  const state = {};
  let todo = null, mismatched = 0;
  for (const pip of document.querySelectorAll('button.lvpip')) {
    const row = pip.parentElement && pip.parentElement.parentElement;
    const label = row && row.querySelector('span.truncate');
    if (!label) continue;
    const name = (label.childNodes[0] ? label.childNodes[0].textContent : label.innerText).trim();
    const level = parseInt(pip.innerText.trim(), 10);
    const on = pip.dataset.on === 'true';
    state[name] = state[name] || [];
    if (on) state[name].push(level);
    if (wanted === null) continue;
    const want = (wanted[name] || []).includes(level);
    if (want !== on) { mismatched++; if (!todo) todo = pip; }
  }
  if (apply && todo) todo.click();
  return {state: state, mismatched: mismatched};
})(%s, %s)"""


class _RowParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self._row, self._depth, self._field = [], None, 0, None

    def handle_starttag(self, tag, attrs):
        classes = (dict(attrs).get("class") or "").split()
        if tag == "div":
            if self._row is not None:
                self._depth += 1
            elif "bosslist-row" in classes:
                self._row, self._depth = {"name": "", "coord": ""}, 0
        elif tag == "span" and self._row is not None:
            self._field = "coord" if "coord" in classes else ("name" if "truncate" in classes else self._field)

    def handle_endtag(self, tag):
        if tag == "span":
            self._field = None
        elif tag == "div" and self._row is not None:
            if self._depth:
                self._depth -= 1
            else:
                self.rows.append(self._row)
                self._row, self._field = None, None

    def handle_data(self, data):
        if self._row is not None and self._field:
            self._row[self._field] += data


def parse_html(html):
    p = _RowParser()
    p.feed(html)
    out, seen = [], set()
    for r in p.rows:
        m = COORD_RE.search(r["coord"])
        if not m:
            continue
        x, y = int(m.group(1)), int(m.group(2))
        if (x, y) in seen:
            continue
        seen.add((x, y))
        label, level = r["name"], None
        lm = LEVEL_RE.search(label)
        if lm:
            level = int(lm.group(1))
            label = label[:lm.start()] + " " + label[lm.end():]
        out.append(Boss(_clean_name(label) or "?", level, x, y, "evonai", time.time()))
    return out


def fetch(port, wait=20):
    """[Boss] đang hiện trên trang (chờ tối đa `wait` giây cho danh sách hiện ra)."""
    tab = _dashboard(port)
    with connect(tab["webSocketDebuggerUrl"], max_size=None, open_timeout=5) as ws:
        msg_id, deadline = 1, time.time() + wait
        while time.time() < deadline:
            msg_id += 1
            try:
                if _eval(ws, msg_id, _SHOW_LIST_JS):
                    time.sleep(1)
                    break
            except RuntimeError:
                pass
            time.sleep(1)
        msg_id += 1
        html = _eval(ws, msg_id, "document.documentElement.outerHTML")
    return parse_html(html or "")


def set_filter(port, wanted=None, apply=False, max_clicks=300):
    """
    wanted = {loại: [level]}. apply=True -> bật đúng các level này, tắt level khác.
    Trả về (số lần bấm, {loại: [level đang bật]}, số level còn lệch).
    """
    tab = _dashboard(port)
    arg = json.dumps(wanted, ensure_ascii=False) if wanted is not None else "null"
    clicks, res = 0, {"state": {}, "mismatched": 0}
    with connect(tab["webSocketDebuggerUrl"], max_size=None, open_timeout=5) as ws:
        for msg_id in range(2, max_clicks + 3):
            res = _eval(ws, msg_id, _FILTER_JS % (arg, "true" if apply else "false"))
            if not apply or not res["mismatched"] or clicks >= max_clicks:
                break
            clicks += 1
            time.sleep(0.15)
    return clicks, res["state"], res["mismatched"]


def status(port):
    """'ok' / 'no_tab' / 'no_chrome'."""
    try:
        _dashboard(port)
        return "ok"
    except EvonaiError as e:
        return e.code


def find_browser():
    return next((p for p in CHROME_PATHS if p and os.path.isfile(p)), None)


def launch_browser(port):
    """Mở Chrome (hoặc Edge) với cổng debug + profile riêng, mở sẵn trang dashboard."""
    exe = find_browser()
    if not exe:
        raise FileNotFoundError("chrome.exe")
    os.makedirs(PROFILE_DIR, exist_ok=True)
    subprocess.Popen([exe, f"--remote-debugging-port={port}", f"--user-data-dir={PROFILE_DIR}", DASHBOARD_URL])
    return exe
