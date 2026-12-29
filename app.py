"""Local Web UI: py app.py  |  py app.py --once  (หรือไฟล์ .exe ที่ build จาก build.bat)"""
import base64, json, os, secrets, shutil, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import core

FROZEN = getattr(sys, "frozen", False)  # รันจาก .exe ไฟล์เดียว
ROOT = Path(__file__).resolve().parent
DATA = ROOT
if FROZEN:  # ใน .exe โฟลเดอร์ ROOT เป็นที่ชั่วคราว จึงเก็บค่าไว้ที่ AppData แทน
    import ctypes
    ctypes.windll.kernel32.SetDllDirectoryW(None)  # ไม่ให้โปรแกรมอื่นที่เราเปิดไปใช้ DLL ของเรา
    DATA = Path(os.environ["LOCALAPPDATA"]) / "PoE2SoundPatcher"
    DATA.mkdir(parents=True, exist_ok=True)
    beside = Path(sys.executable).with_name("config.json")
    if beside.is_file() and not (DATA / "config.json").exists():
        shutil.copy2(beside, DATA / "config.json")  # ย้ายค่าจากรุ่นโฟลเดอร์
CFG_PATH, RUN_PATH = DATA / "config.json", DATA / ".running"
GAME_URL = "steam://rungameid/2694490"
PORT, TOKEN, DEST = 8765, secrets.token_hex(16), core.game_dir()
LOCK = threading.RLock()
cfg = {"old_filter": "", "strictness": 1, "auto_on": False, "interval": "6h", "last_run": 0, "last_message": "", "base": "mine", "source": "github"}
try:
    cfg.update(json.loads(CFG_PATH.read_text("utf-8")))
except (OSError, ValueError):
    pass

def save():
    with LOCK:
        CFG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), "utf-8")

def files():
    """ไฟล์ NeverSink ทุกระดับที่ใช้ได้ จาก GitHub หรือตัวที่ follow ในเกม"""
    return core.followed(DEST) if cfg["source"] == "follow" else core.repo_files()

def chosen():
    f = files().get(cfg["strictness"])
    if not f and cfg["source"] == "follow":
        raise ValueError(f"ยังไม่พบ NeverSink ระดับ {cfg['strictness']} ที่ follow ไว้ ให้ follow บนเว็บ PoE แล้วเปิดเกมหนึ่งครั้ง หรือเปลี่ยนไปใช้ GitHub")
    if not f:
        raise ValueError("ไม่พบไฟล์ของ strictness นี้ใน repo")
    return f

def follow_tiers(text):
    """ให้ค่าที่ตั้งไว้ตามไปกับ tier เดิมเมื่อ NeverSink เปลี่ยนรายชื่อในบล็อก"""
    before = cfg.get("styles", {}), cfg.get("marks", {})
    after = core.rekey(*before, text)
    if after != before:
        cfg["styles"], cfg["marks"] = after
        save()

def make(f):
    build = core.by_name if cfg["base"] == "neversink" else core.build
    text, report = build(cfg["old_filter"], core.load(f), DEST)
    return core.split_names(text, cfg.get("split", [])), report

def preview_text():
    """เนื้อหาที่ใช้แสดงรายการในส่วนหน้าตาของไอเทม"""
    if cfg["base"] != "neversink":
        core.read_old(cfg["old_filter"])
        text = Path(cfg["old_filter"]).read_text("utf-8-sig", errors="replace")
        return core.split_names(text, cfg.get("split", []))
    text = make(chosen())[0]
    follow_tiers(text)
    return text

def run(write):
    with LOCK:
        f = chosen()
        text, report = make(f)
        if cfg["base"] == "neversink":
            follow_tiers(text)
        have, styles = core.find_sounds(cfg["old_filter"], DEST), {}
        for key, s in cfg.get("styles", {}).items():
            if s.get("sound") and s["sound"] not in have:  # ไฟล์ถูกลบไปแล้ว ใช้เสียงเดิมแทน ไม่ให้เงียบ
                report["skipped"] = sorted({*report["skipped"], s["sound"]})
                s = {k: v for k, v in s.items() if k != "sound"}
            styles[key] = s
        text = core.apply_styles(text, styles)
        report["source"] = f["name"] + (f" รุ่น {f['day']}" if f.get("day") else "")
        if write:
            if not report["matched"] and report.get("mode") != "plain":
                raise ValueError("ไม่มีบล็อกที่ match เลย จึงยังไม่เขียนไฟล์")
            report["message"] = core.export(cfg["old_filter"], text, DEST)
            cfg.update(sha=f["sha"], last_run=time.time(), last_message=time.strftime("%d/%m %H:%M ") + report["message"])
            save()
        return report

def game_running():
    if os.name != "nt":
        return False
    out = subprocess.run(["tasklist"], capture_output=True, text=True, errors="ignore",
                         creationflags=subprocess.CREATE_NO_WINDOW).stdout
    return "PathOfExile" in out

def scheduler():
    was_running, retry_at, next_check = False, 0, 0
    while True:
        try:
            running = cfg["auto_on"] and cfg["interval"] == "game" and game_running()
            started, was_running = running and not was_running, running
            if cfg["auto_on"] and time.time() >= retry_at:
                if cfg["interval"] == "watch" and time.time() >= next_check:
                    local = cfg["source"] == "follow"  # ไฟล์ในเครื่อง เช็กถี่ได้ แต่รอให้เกมเขียนเสร็จก่อน
                    next_check = time.time() + (60 if local else 3600)
                    f = files().get(cfg["strictness"])
                    if f and f["sha"] != cfg.get("sha") and time.time() - f.get("mtime", 0) > 10:
                        run(True)
                        if TRAY:
                            TRAY.notify("NeverSink มีรุ่นใหม่ เขียน filter ให้แล้ว ถ้าเปิดเกมอยู่ ให้กดโหลด filter ใหม่ใน Options")
                every = {"6h": 21600, "daily": 86400}.get(cfg["interval"])
                if (every and time.time() - cfg["last_run"] >= every) or (cfg["interval"] == "game" and started):
                    run(True)
        except Exception as e:
            retry_at = time.time() + 900
            cfg["last_message"] = f"Auto-sync ผิดพลาด: {e}"
        time.sleep(15)

def ask_file():
    import tkinter as tk
    from tkinter import filedialog
    r = tk.Tk()
    r.withdraw()
    r.attributes("-topmost", True)
    return filedialog.askopenfilename(filetypes=[("PoE filter", "*.filter")])

def pick():
    if FROZEN:  # .exe ไม่มี python แยก จึงเปิดตัวเองเฉพาะหน้าต่างเลือกไฟล์
        fd, name = tempfile.mkstemp(dir=DATA)
        os.close(fd)
        try:
            subprocess.run([sys.executable, "--pick", name])
            return Path(name).read_text("utf-8").strip()
        finally:
            os.unlink(name)
    code = ("import tkinter as tk\nfrom tkinter import filedialog as f\nr=tk.Tk();r.withdraw();r.attributes('-topmost',True)\n"
            "print(f.askopenfilename(filetypes=[('PoE filter','*.filter')]))")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, "-c", code], capture_output=True, encoding="utf-8", env=env).stdout.strip()

TRAY = None

def start_tray():
    """ไอคอนข้างนาฬิกา บอกว่าโปรแกรมยังทำงานอยู่แม้ปิดหน้าต่างไปแล้ว"""
    global TRAY
    import ctypes, tray

    def tip():
        return "PoE 2 Filter Sound Patcher\n" + ("Auto-Sync เปิดอยู่" if cfg["auto_on"] else "Auto-Sync ปิดอยู่") + (
            f"\n{cfg['last_message']}" if cfg["last_message"] else "")

    def sync():
        try:
            TRAY.notify(run(True)["message"])
        except Exception as e:
            TRAY.notify(f"Sync ไม่สำเร็จ: {e}")

    def leave():
        text = "ปิดโปรแกรม? Auto-Sync จะหยุดจนกว่าจะเปิดโปรแกรมอีกครั้ง"
        if ctypes.windll.user32.MessageBoxW(0, text, "PoE 2 Filter Sound Patcher", 0x10124) == 6:
            stop()

    TRAY = tray.Tray(ROOT / "icon.ico", [("เปิดหน้าต่าง", show_ui), ("Sync ตอนนี้", sync), ("ปิดโปรแกรม", leave)], tip)
    if not cfg.get("tray_seen"):  # บอกครั้งแรกครั้งเดียว
        cfg["tray_seen"] = True
        save()
        TRAY.notify("ปิดหน้าต่างแล้วโปรแกรมยังทำงานต่อ กดไอคอนนี้เพื่อเปิดกลับมา")

def stop():
    with LOCK:  # รอให้เขียนไฟล์เสร็จก่อน
        if TRAY:
            TRAY.remove()
        os._exit(0)

def alert(text):
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, "PoE 2 Filter Sound Patcher", 0x10040)

def show_ui():
    url = f"http://127.0.0.1:{PORT}/"
    if FROZEN:  # เปิดเป็นหน้าต่างของตัวเอง ถ้าไม่มี Edge ใช้เบราว์เซอร์ปกติ
        for base in ("ProgramFiles(x86)", "ProgramFiles"):
            edge = Path(os.environ.get(base, "")) / "Microsoft/Edge/Application/msedge.exe"
            if edge.is_file():
                try:
                    subprocess.Popen([str(edge), f"--app={url}", "--window-size=1366,900"], cwd=DATA)
                    return
                except OSError:
                    pass
    webbrowser.open(url)

def replace_old():
    """สั่งตัวเก่าปิด (ใช้ token ที่ตัวเก่าบันทึกไว้) แล้วรอให้พอร์ตว่าง"""
    try:
        token = RUN_PATH.read_text() if RUN_PATH.is_file() else ""
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/quit", b"{}", {"X-Token": token})
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5)
    except urllib.error.HTTPError:  # มีตัวที่เปิดจากที่อื่นอยู่ เช่นรุ่นโฟลเดอร์
        alert("มีโปรแกรมนี้อีกตัวเปิดอยู่ กด \"ปิดโปรแกรม\" ในตัวนั้นก่อน แล้วเปิดใหม่อีกครั้ง")
        sys.exit(1)
    except OSError:
        pass  # ไม่มีตัวเก่าเปิดอยู่
    for _ in range(60):
        try:
            return ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
        except OSError:
            time.sleep(1)
    alert(f"เปิดไม่ได้ เพราะมีโปรแกรมอื่นใช้พอร์ต {PORT} อยู่")
    sys.exit(1)

def api(name, body):
    if name == "state":
        return {**cfg, "dest": str(DEST), "names": core.NAMES}
    if name == "repo":
        return files()
    if name == "followed":
        return core.followed(DEST)
    if name == "config":
        if body.get("strictness", 0) not in range(7) or body.get("interval", "6h") not in ("watch", "6h", "daily", "game"):
            raise ValueError("ค่าไม่ถูกต้อง")
        if body.get("base", "mine") not in ("mine", "neversink"):
            raise ValueError("ค่าไม่ถูกต้อง")
        if body.get("source", "github") not in ("github", "follow"):
            raise ValueError("ค่าไม่ถูกต้อง")
        if body.get("source") == "follow":
            mine = core.followed(DEST)
            if not mine:
                raise ValueError("ยังไม่พบ NeverSink ที่ follow ไว้ในเครื่องนี้ ให้ follow บนเว็บ PoE แล้วเปิดเกมหนึ่งครั้ง")
            if cfg["strictness"] not in mine:
                cfg["strictness"] = min(mine)
        cfg.update({k: body[k] for k in ("strictness", "auto_on", "interval", "base", "source") if k in body})
        save()
    elif name == "split":
        names = set(cfg.get("split", []))
        (names.add if body["on"] else names.discard)(str(body["name"]))
        cfg["split"] = sorted(names)
        save()
    elif name == "clear":
        cfg["old_filter"] = ""
        save()
    elif name == "pick":
        path = pick()
        if path:
            cfg["old_filter"] = path
            save()
    elif name == "items":
        text = preview_text()  # ต้องมาก่อน เพราะอาจย้าย styles ตาม tier
        return {"items": core.list_styles(text), "styles": cfg.get("styles", {})}
    elif name == "styles":
        cfg["styles"] = core.clean_styles(body)
        save()
    elif name == "sounds":
        return sorted(core.find_sounds(cfg["old_filter"], DEST))
    elif name in ("play", "usesound"):
        f = core.find_sounds(cfg["old_filter"], DEST).get(body.get("name"))
        if not f:
            raise ValueError("ไม่พบไฟล์เสียง")
        if name == "play":
            return {"data": base64.b64encode(f.read_bytes()).decode(), "type": "audio/wav" if f.suffix.lower() == ".wav" else "audio/mpeg"}
        target = DEST / body["name"]
        if not target.is_file():  # คัดลอกเข้าโฟลเดอร์เกม
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
    elif name == "upload":
        return {"name": core.add_sound(body["name"], base64.b64decode(body["data"]), DEST)}
    elif name == "audio":
        return core.audio_status(cfg["old_filter"], DEST)
    elif name in ("preview", "patch"):
        return run(name == "patch")
    elif name == "launch":  # เหมือน PlayPoE2.bat: sync ก่อน ถ้าไม่สำเร็จก็ยังเปิดเกม
        try:
            run(True)
        except Exception as e:
            cfg["last_message"] = f"Sync ไม่สำเร็จ: {e}"
            save()
        os.startfile(GAME_URL)
    elif name == "quit":
        threading.Timer(0.5, stop).start()
    elif name == "open":
        DEST.mkdir(parents=True, exist_ok=True)
        os.startfile(DEST)
    else:
        raise ValueError("ไม่รู้จักคำสั่ง")
    return cfg

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, data, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(data.encode("utf-8"))

    def local(self):  # กันเว็บอื่นยิงเข้ามา (DNS rebinding)
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def do_GET(self):
        if not self.local() or self.path != "/":
            return self.send(404, "{}")
        self.send(200, (ROOT / "index.html").read_text("utf-8").replace("__TOKEN__", TOKEN), "text/html")

    def do_POST(self):
        if not self.local() or self.headers.get("X-Token") != TOKEN:
            return self.send(403, json.dumps({"error": "รีเฟรชหน้านี้แล้วลองใหม่"}))
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
            self.send(200, json.dumps(api(self.path.strip("/"), body)))
        except Exception as e:
            self.send(400, json.dumps({"error": str(e)}))

if __name__ == "__main__":
    if "--pick" in sys.argv:
        Path(sys.argv[-1]).write_text(ask_file(), "utf-8")
    elif "--once" in sys.argv:
        try:
            print(run(True)["message"])
        except Exception as e:
            cfg["last_message"] = f"Sync ไม่สำเร็จ: {e}"
            save()
            sys.exit(1)
    else:
        ThreadingHTTPServer.allow_reuse_address = False  # กันเปิดซ้อนบน Windows
        server = replace_old()
        RUN_PATH.write_text(TOKEN)
        threading.Thread(target=scheduler, daemon=True).start()
        if os.name == "nt":
            try:
                start_tray()
            except Exception as e:  # ไม่มีไอคอนก็ยังใช้งานส่วนอื่นได้
                cfg["last_message"] = f"ใส่ไอคอนข้างนาฬิกาไม่ได้: {e}"
        if "--background" not in sys.argv:
            show_ui()
        server.serve_forever()
