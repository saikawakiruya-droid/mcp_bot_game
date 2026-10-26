"""人間の操作の代わりに、キーとマウスの入力を Windows の SendInput で送る(標準ライブラリだけ)。
python inject.py <窓のタイトルに含まれる文字> <出力 JSON> [keys=20] [clicks=20] [gap_ms=150] [wait_s=60]

安全のため:
- 対象の窓が手前(フォアグラウンド)でなければ、そこで送るのをやめる(他のアプリにキーが行かないように)
- クリックは、その点が対象の窓(またはその子)の上にあるときだけ送る
送った時刻は time.perf_counter()(QPC。プロセスをまたいで比べられる)と time.time() の両方で残す。
"""
import ctypes
import json
import sys
import time
from ctypes import wintypes

u32 = ctypes.windll.user32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # 画素の座標を実際の画素で扱う
except Exception:
    u32.SetProcessDPIAware()

title_part, out = sys.argv[1], sys.argv[2]
opt = dict(a.split("=") for a in sys.argv[3:])
KEYS, CLICKS = int(opt.get("keys", 20)), int(opt.get("clicks", 20))
GAP = int(opt.get("gap_ms", 150)) / 1000
WAIT = float(opt.get("wait_s", 60))
HOLD = int(opt.get("hold_ms", 30)) / 1000
DRY = opt.get("dry", "0") == "1"  # 1 ならクリックせず、ポインタを動かして位置を確かめるだけ


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def send(*inputs):
    arr = (INPUT * len(inputs))(*inputs)
    return u32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def key(vk, up=False):
    # 実際のキーボードと同じく scan code も付ける(GLFW やブラウザの SDL は scan code でキーを見分けるので、0 だと届かなかった)
    scan = u32.MapVirtualKeyW(vk, 0)
    ext = 0x0001 if vk in (0x25, 0x26, 0x27, 0x28) else 0  # 矢印キーは拡張キー
    i = INPUT(type=1)
    i.u.ki = KEYBDINPUT(vk, scan, ext | (2 if up else 0), 0, 0)
    return i


def mouse(flags, dx=0, dy=0):
    i = INPUT(type=0)
    i.u.mi = MOUSEINPUT(dx, dy, 0, flags, 0, 0)
    return i


def find_window():
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        if u32.IsWindowVisible(h):
            n = u32.GetWindowTextLengthW(h)
            buf = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(h, buf, n + 1)
            if title_part in buf.value:
                found.append(h)
        return True

    u32.EnumWindows(cb, 0)
    return found[0] if found else None


def is_ours(h, pt):
    w = u32.WindowFromPoint(pt)
    return w == h or u32.IsChild(h, w) or u32.GetAncestor(w, 2) == h


rec = {"title": title_part, "events": [], "aborted": None}
t_end = time.time() + WAIT
h = None
while time.time() < t_end and not h:
    h = find_window()
    time.sleep(0.2)
if not h:
    rec["aborted"] = "window not found"
else:
    time.sleep(1.5)  # 窓の準備を待つ
    # 手前に出す。すでに手前なら何もしない。頼んでも出ないときだけ Alt を一度押してから頼む
    # (Alt が対象の窓に届くと、Edge はツールバーへ、GLFW の窓はシステムメニューへ入り、→ キーを取られた)
    rec["focus"] = "already"
    if u32.GetForegroundWindow() != h:
        u32.ShowWindow(h, 9)
        u32.SetForegroundWindow(h)
        time.sleep(0.3)
        rec["focus"] = "set"
    if u32.GetForegroundWindow() != h:
        send(key(0x12), key(0x12, True))
        u32.SetForegroundWindow(h)
        rec["focus"] = "alt"
    time.sleep(0.5)
    rc = wintypes.RECT()
    u32.GetClientRect(h, ctypes.byref(rc))
    pt = wintypes.POINT(rc.right // 2, rc.bottom // 2)
    u32.ClientToScreen(h, ctypes.byref(pt))
    vx, vy, vw, vh = (u32.GetSystemMetrics(k) for k in (76, 77, 78, 79))  # 仮想画面の左上と大きさ
    rec["monitors"] = u32.GetSystemMetrics(80)
    rec["window_pt"] = [pt.x, pt.y]
    rec["client_px"] = [rc.right, rc.bottom]
    seq = ["key"] * KEYS + ["click"] * CLICKS
    for i, kind in enumerate(seq):
        fg = u32.GetForegroundWindow()
        if fg != h:
            buf, cls = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(256)
            u32.GetWindowTextW(fg, buf, 256); u32.GetClassNameW(fg, cls, 256)
            pid = wintypes.DWORD(); u32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
            hc = ctypes.create_unicode_buffer(256); u32.GetClassNameW(h, hc, 256)
            rec["aborted"] = f"lost foreground at {i}: fg={buf.value!r} class={cls.value} pid={pid.value}; target class={hc.value}"
            break
        if kind == "key":
            t = time.perf_counter(); tw = time.time()
            send(key(0x27))  # → キーを押す
            time.sleep(HOLD)  # 人が押している程度の長さ(押して離すのが同じフレームに入ると取りこぼす作りがある)
            send(key(0x27, True))
        else:
            # クリックする場所を少しずつずらす(中央付近、横に 20 画素ずつ)
            x, y = pt.x - 200 + (i - KEYS) * 20, pt.y
            if not is_ours(h, wintypes.POINT(x, y)):
                rec["aborted"] = f"click point not on target at {i}"
                break
            # 置いた直後に位置を確かめ、ずれていたら置き直す(実際のマウスが動いていることがある)。3 回だめならこのクリックは飛ばす
            ok = False
            for attempt in range(3):
                u32.SetCursorPos(x, y)
                cp = wintypes.POINT()
                u32.GetCursorPos(ctypes.byref(cp))
                if cp.x == x and cp.y == y and is_ours(h, cp) and u32.GetForegroundWindow() == h:
                    ok = True
                    break
                time.sleep(0.05)
            if not ok:
                rec.setdefault("skipped_clicks", []).append({"i": i, "pointer": [cp.x, cp.y], "target": [x, y]})
                continue
            if DRY:
                rec["events"].append({"i": i, "kind": "dry", "pos": [cp.x, cp.y]})
                continue
            t = time.perf_counter(); tw = time.time()
            send(mouse(0x0002))  # 左ボタンを押す
            time.sleep(HOLD)
            send(mouse(0x0004))
        rec["events"].append({"i": i, "kind": kind, "t_perf": t, "t_wall": tw})
        time.sleep(GAP)
json.dump(rec, open(out, "w", encoding="utf-8"), indent=1)
print(json.dumps({"sent": len(rec["events"]), "aborted": rec["aborted"]}))
