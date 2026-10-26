"""Streamlit の試作を動かす(標準ライブラリだけ)。 python run.py <window|headless>
streamlit サーバーを 127.0.0.1 で起動し、Edge で開き、結果ファイルができたら両方を止める。
ブラウザ側の画像の差し替え回数は、Edge のコンソールログ(STIMG 行)から拾って結果に足す。"""
import json, os, re, socket, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
TRIAL = os.path.dirname(HERE)
mode = sys.argv[1] if len(sys.argv) > 1 else "window"
label = f"streamlit_{mode}"
res = os.path.join(TRIAL, "results", label + ".json")
if os.path.exists(res):
    os.remove(res)
PORT = 8932
py = os.path.join(HERE, "venv", "Scripts", "python.exe")
srv = subprocess.Popen([py, "-m", "streamlit", "run", os.path.join(HERE, "app.py"), "--server.address", "127.0.0.1",
                        "--server.port", str(PORT), "--server.headless", "true", "--browser.gatherUsageStats", "false"],
                       stdout=open(os.path.join(TRIAL, "logs", "streamlit_server.txt"), "w"), stderr=subprocess.STDOUT)
for _ in range(120):
    try:
        socket.create_connection(("127.0.0.1", PORT), 0.5).close(); break
    except OSError:
        time.sleep(0.5)
edge_log = os.path.join(TRIAL, "logs", f"edge_{label}.txt")
args = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", f"--user-data-dir={os.path.join(TRIAL, '_edge_profile')}",
        "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--window-size=840,760", "--new-window",
        "--enable-logging=stderr", "--v=0", f"http://127.0.0.1:{PORT}/?label={label}"]
if mode == "headless":
    args.insert(1, "--headless=new")
edge = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=open(edge_log, "w", encoding="utf-8", errors="replace"))
t_end = time.time() + 180
while time.time() < t_end and not os.path.exists(res):
    time.sleep(0.5)
time.sleep(1)
ok = os.path.exists(res)
subprocess.run(["powershell", "-NoProfile", "-Command",
                "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | Where-Object { $_.CommandLine -like '*_edge_profile*' } | "
                "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], check=False)
subprocess.run(["taskkill", "/PID", str(srv.pid), "/T", "/F"], capture_output=True)
if ok:
    stim = [json.loads(m) for m in re.findall(r"STIMG (\{.*?\})", open(edge_log, encoding="utf-8", errors="replace").read())]
    d = json.load(open(res, encoding="utf-8"))
    d["browser_image_changes"] = stim[-1] if stim else None
    d["browser_image_series"] = stim
    json.dump(d, open(res, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("result" if ok else "TIMEOUT", label)
