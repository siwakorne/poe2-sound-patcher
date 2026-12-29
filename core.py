"""Parser, 3-tier sound map, conflict cleaner, .bak backup"""
import datetime, hashlib, json, os, re, shutil, urllib.request
from pathlib import Path

API = "https://api.github.com/repos/NeverSinkDev/NeverSink-Filter-for-PoE2/contents"
OUT_NAME = "NeverSink-Patched.filter"
NAMES = ["Soft", "Regular", "Semi-Strict", "Strict", "Very-Strict", "Uber-Strict", "Uber-Plus-Strict"]
SOUND = re.compile(r"^\s*(CustomAlertSoundOptional|CustomAlertSound|PlayAlertSoundPositional|PlayAlertSound)\b")
ACTION = re.compile(r"^(Set\w+|PlayAlertSound\w*|CustomAlertSound\w*|PlayEffect|MinimapIcon|(Disable|Enable)DropSound\w*|Continue)\b")

def game_dir():
    docs = Path.home() / "Documents"
    try:  # รองรับ Documents ที่ถูกย้ายไป OneDrive
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            docs = Path(os.path.expandvars(winreg.QueryValueEx(k, "Personal")[0]))
    except (ImportError, OSError):
        pass
    return docs / "My Games" / "Path of Exile 2"

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "poe2-sound-patcher"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8-sig")

def repo_files():
    found = {}
    for f in json.loads(fetch(API)):
        m = re.search(r"(\d)-[A-Z-]+\.filter$", f["name"])
        if m and f["type"] == "file":
            found[int(m[1])] = {"name": f["name"], "url": f["download_url"], "sha": f["sha"]}
    return found

def followed(dest):
    """filter ของ NeverSink ที่ follow ไว้ ซึ่งเกมโหลดมาเก็บใน OnlineFilters (ชื่อไฟล์เป็นรหัส จึงดูจากเนื้อหา)"""
    found, folder = {}, dest / "OnlineFilters"
    for p in (folder.iterdir() if folder.is_dir() else []):
        try:
            data, mtime = p.read_bytes(), p.stat().st_mtime
        except OSError:
            continue
        head = data[:6000].decode("utf-8-sig", errors="replace")
        kind = re.search(r"^#\s*TYPE:\s*((\d)-[A-Z-]+)", head, re.M)
        if "NeverSink's Indepth Loot Filter" not in head or not kind or int(kind[2]) >= len(NAMES):
            continue
        title = re.search(r"^#name:\s*(.+?)\s*$", head, re.M)
        version = re.search(r"^#\s*VERSION:\s*(\S+)", head, re.M)
        version, day = version[1] if version else "", ""
        m = re.search(r"\.(20\d\d)\.(\d{1,3})\.\d+$", version)  # เลขท้ายคือ ปี.วันที่เท่าไรของปี.ชั่วโมง
        if m:
            day = (datetime.date(int(m[1]), 1, 1) + datetime.timedelta(int(m[2]) - 1)).strftime("%d/%m/%Y")
        n = int(kind[2])
        if n not in found or mtime > found[n]["mtime"]:
            found[n] = {"name": f"{title[1] if title else 'NeverSink'} ({kind[1]})", "path": str(p), "version": version,
                        "day": day, "mtime": mtime, "sha": hashlib.sha1(data).hexdigest()}
    return found

def load(f):
    return Path(f["path"]).read_text("utf-8-sig", errors="replace") if "path" in f else fetch(f["url"])

def parse(text):
    preamble, blocks = [], []
    for line in text.splitlines():
        if re.match(r"\s*(Show|Hide|Minimal)\b", line):
            blocks.append([line])
        elif blocks:
            blocks[-1].append(line)
        else:
            preamble.append(line)
    return preamble, blocks

def keys(block):
    """คีย์ 3 ระดับ: เงื่อนไขตรงทั้งหมด > $type/$tier > Class+BaseType+Rarity"""
    cond = []
    for line in block[1:]:
        s = line.split("#")[0].strip()
        if s and not ACTION.match(s):
            cond.append(" ".join(s.split()))
    exact = frozenset(cond) or None
    t, r = re.search(r"\$type->(\S+)", block[0]), re.search(r"\$tier->(\S+)", block[0])
    tag = (t[1], r[1]) if t and r else None
    loose = None
    if any(c.startswith(("Class ", "BaseType ")) for c in cond):
        loose = tuple(sorted(c for c in cond if c.startswith(("Class ", "BaseType ", "Rarity "))))
    return exact, tag, loose

def sound_file(line):
    m = re.search(r'CustomAlertSound\w*\s+(?:"([^"]+)"|(\S+))', line)
    name = m and (m[1] or m[2])
    return None if not name or name.lower() == "none" else name

def locate(name, old_dir, dest):
    p = Path(name)
    if p.is_absolute():
        return "ok" if p.is_file() else "missing"
    if (dest / p).is_file():
        return "ok"
    return "copy" if (old_dir / p).is_file() else "missing"

def read_old(path):
    old = Path(path)
    if not path or not old.is_file():
        raise ValueError("ยังไม่ได้เลือกไฟล์ .filter เก่า หรือหาไฟล์ไม่เจอ")
    return old, parse(old.read_text("utf-8-sig", errors="replace"))[1]

def audio_status(path, dest):
    old, blocks = read_old(path)
    names = {sound_file(l) for b in blocks for l in b if SOUND.match(l)} - {None}
    return [{"file": n, "status": locate(n, old.parent, dest)} for n in sorted(names)]

def build(old_path, new_text, dest):
    old, old_blocks = read_old(old_path)
    if old.resolve() == (dest / OUT_NAME).resolve():
        raise ValueError(f"ห้ามใช้ {OUT_NAME} เป็นไฟล์เก่า ให้เลือกไฟล์ต้นฉบับ")
    if not any("$type->" in b[0] for b in old_blocks):
        return overlay(old, old_blocks, new_text, dest)
    maps, sources, skipped = [{}, {}, {}], {}, set()
    for i, b in enumerate(old_blocks):
        lines = []
        for l in b:
            if SOUND.match(l) and sound_file(l):
                optional = l.strip().startswith("CustomAlertSoundOptional")
                if not optional and locate(sound_file(l), old.parent, dest) == "missing":
                    skipped.add(sound_file(l))
                else:
                    lines.append(l.strip())
        if not lines or b[0].strip().startswith("Hide"):
            continue
        sources[i] = b[0].strip()
        for m, k in zip(maps, keys(b)):
            if k:
                e = m.setdefault(k, {"lines": tuple(lines), "ids": set(), "clash": False})
                e["clash"] |= e["lines"] != tuple(lines)
                e["ids"].add(i)
    preamble, blocks = parse(new_text)
    out, used, tiers, replaced = list(preamble), set(), [0, 0, 0], 0
    for b in blocks:
        if not b[0].strip().startswith("Hide"):
            for n, (m, k) in enumerate(zip(maps, keys(b))):
                e = m.get(k) if k else None
                if e and not e["clash"]:
                    replaced += any(SOUND.match(l) for l in b)
                    clean = [l for l in b if not SOUND.match(l)]  # conflict cleaner
                    end = max(j for j, l in enumerate(clean) if j == 0 or (l.strip() and not l.lstrip().startswith("#")))
                    b = clean[:end + 1] + ["\t" + l for l in e["lines"]] + clean[end + 1:]
                    used |= e["ids"]
                    tiers[n] += 1
                    break
        out += b
    report = {"matched": sum(tiers), "tiers": tiers, "replaced": replaced,
              "unmapped": [v for i, v in sources.items() if i not in used], "skipped": sorted(skipped)}
    return "\n".join(out) + "\n", report

def overlay(old, blocks, new_text, dest):
    """filter ที่เขียนเอง: วางบล็อกเดิมไว้หน้า NeverSink (บล็อกที่ match ก่อนชนะ)"""
    has = [i for i, b in enumerate(blocks) if any(SOUND.match(l) and sound_file(l) for l in b)]
    if not has:
        raise ValueError("ไฟล์เก่าไม่มี CustomAlertSound")
    head, skipped = [], set()
    for b in blocks[:has[-1] + 1]:
        kept, dropped = [], False
        for l in b:
            name = SOUND.match(l) and sound_file(l)
            if name and locate(name, old.parent, dest) == "missing":
                skipped.add(name)  # ใช้เฉพาะไฟล์ที่มีจริง
                dropped = True
            else:
                kept.append(l)
        if dropped and not any(SOUND.match(l) for l in kept):
            kept = [l for l in kept if not l.strip().startswith("DisableDropSound")]  # ไม่ให้เงียบ
        head += kept
    report = {"mode": "overlay", "matched": len(has), "tiers": [0, 0, 0], "replaced": 0,
              "unmapped": [], "skipped": sorted(skipped)}
    return "\n".join(head) + "\n\n# ===== NeverSink =====\n" + new_text, report

def export(old_path, text, dest):
    dest.mkdir(parents=True, exist_ok=True)
    old_dir = Path(old_path).parent
    for a in audio_status(old_path, dest) if old_path else []:
        rel = Path(a["file"])
        if a["status"] == "copy" and ".." not in rel.parts:
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old_dir / rel, dest / rel)
    out = dest / OUT_NAME
    if out.is_file():
        if out.read_text("utf-8") == text:
            return "ไฟล์เป็นรุ่นล่าสุดอยู่แล้ว"
        shutil.copy2(out, f"{out}.bak")
    tmp = out.with_suffix(".tmp")
    tmp.write_text(text, "utf-8")
    os.replace(tmp, out)
    return f"เขียน {OUT_NAME} แล้ว"

PROPS = {"size": "SetFontSize", "text": "SetTextColor", "border": "SetBorderColor", "bg": "SetBackgroundColor"}

def style_key(block):
    return "|".join(sorted(keys(block)[0] or []))

def prop_values(block, word):
    for l in block[1:]:
        p = l.split("#")[0].split()
        if p and p[0] == word:
            return p[1:]

def list_styles(text):
    preamble, blocks = parse(text)
    items, above = [], preamble
    for b in blocks:
        tags = re.findall(r"^# \[R\d+\] \[(\w)\] ([^|\n]+)\| BaseType: ([^|\n]+)", "\n".join(above), re.M)
        above, key = b, style_key(b)
        if b[0].split()[0] not in ("Show", "Hide") or not key or any(l.strip() == "Continue" for l in b):
            continue
        base = next((l.split("BaseType", 1)[1].strip(" =\t") for l in b if l.strip().startswith("BaseType")), "")
        item = {"key": key, "tier": tags[-1][0] if tags else "", "name": tags[-1][2].strip() if tags else base or key}
        conds = [l.split("#")[0].strip() for l in b[1:] if not ACTION.match(l.strip())]
        item["state"] = "hide" if b[0].split()[0] == "Hide" else "show"
        item["names"] = [n.lower() for n in re.findall(r'"([^"]+)"', base)]
        item["cond"] = ", ".join(c for c in conds if c and not c.startswith(("BaseType", "Class")))
        item["search"] = " ".join([item["name"], base] + [c for c in conds if c.startswith("Class")]).lower()
        item["sound"] = next((sound_file(l) for l in b if SOUND.match(l) and sound_file(l)), None)
        for k, word in PROPS.items():
            v = prop_values(b, word)
            item[k] = None if not v else int(v[0]) if k == "size" else "#" + "".join(f"{int(x):02x}" for x in v[:3])
        items.append(item)
    return items

def clean_styles(styles):
    """รับเฉพาะค่าที่ถูกรูปแบบ กันข้อความแปลกปลอมหลุดเข้าไฟล์ filter"""
    out = {}
    for key, s in styles.items():
        good = {k: v for k, v in s.items() if (k == "size" and type(v) is int and 18 <= v <= 45)
                or (k == "sound" and re.fullmatch(r'POE2_Sounds/[^"/\\\r\n]+\.(mp3|wav)', str(v), re.I))
                or (k == "state" and v in ("show", "hide")) or (k == "fx" and v is False)
                or (k in ("text", "border", "bg") and re.fullmatch(r"#[0-9a-f]{6}", str(v)))}
        if good:
            out[key] = good
    return out

def apply_styles(text, styles):
    preamble, blocks = parse(text)
    out = list(preamble)
    for b in blocks:
        wanted = dict(styles.get(style_key(b)) or {})
        if wanted and b[0].split()[0] in ("Show", "Hide"):
            state, fx = wanted.pop("state", None), wanted.pop("fx", True)
            drop, add = set(), []
            if state == "hide":
                b = [re.sub(r"^(\s*)Show", r"\1Hide", b[0])] + b[1:]
                drop |= {"PlayEffect", "MinimapIcon", "PlayAlertSound", "PlayAlertSoundPositional",
                         "CustomAlertSound", "CustomAlertSoundOptional"}
                add.append("\tDisableDropSound")
                drop.add("DisableDropSound")
            elif state == "show" and b[0].split()[0] == "Hide":
                b = [re.sub(r"^(\s*)Hide", r"\1Show", b[0])] + b[1:]
                drop |= {"PlayEffect", "MinimapIcon", "PlayAlertSound", "DisableDropSound"}
            if fx is False:
                drop |= {"PlayEffect", "MinimapIcon"}
            sound = wanted.pop("sound", None)
            if sound and state != "hide":
                drop |= {"PlayAlertSound", "PlayAlertSoundPositional", "CustomAlertSound", "CustomAlertSoundOptional"}
                add.append(f'\tCustomAlertSoundOptional "{sound}" 300')
            for k, v in wanted.items():
                word = PROPS[k]
                drop.add(word)
                if k == "size":
                    add.append(f"\t{word} {v}")
                else:
                    alpha = (prop_values(b, word) or [])[3:4] or ["255"]
                    add.append(f"\t{word} {int(v[1:3], 16)} {int(v[3:5], 16)} {int(v[5:], 16)} {alpha[0]}")
            b = [b[0]] + add + [l for l in b[1:] if not (l.split() and l.split()[0] in drop)]
        out += b
    return "\n".join(out) + "\n"

def anchors(text):
    """จำว่าแต่ละบล็อกเป็น tier ไหน เพราะ NeverSink ย้ายไอเทมข้าม tier บ่อย ทำให้คีย์ของบล็อกเปลี่ยน"""
    found = {}
    for b in parse(text)[1]:
        tag, key = keys(b)[1], style_key(b)
        if tag and key and not any(l.strip() == "Continue" for l in b):
            rest = [c for c in key.split("|") if not c.startswith("BaseType")]
            found["|".join([*tag, *rest])] = key  # บล็อกที่แยกออกมาอยู่ก่อนบล็อกเดิม ตัวหลังสุดจึงเป็นบล็อกเดิม
    return found

def rekey(styles, marks, text):
    """ย้ายค่าที่ตั้งไว้ไปยังบล็อก tier เดิมเมื่อรายชื่อในบล็อกเปลี่ยน คืนค่า (styles, marks) ใหม่"""
    now = anchors(text)
    have = {style_key(b) for b in parse(text)[1]}
    out = {k: s for k, s in styles.items() if k in have}
    for k, s in styles.items():
        if k not in have:
            out.setdefault(now.get(marks.get(k), k), s)
    where = {key: mark for mark, key in now.items()}
    return out, {k: where.get(k) or marks.get(k) for k in out if where.get(k) or marks.get(k)}

def base_names(block):
    for i, l in enumerate(block):
        m = re.match(r"(\s*BaseType\s*(?:==)?\s*)(.*)", l.split("#")[0])
        if m:
            return i, m[1], re.findall(r'"([^"]+)"', m[2])
    return None, "", []

def is_unique(block):
    return any(re.match(r"\s*Rarity\s*=*\s*Unique\b", l) for l in block)

def by_name(old_path, new_text, dest):
    """NeverSink เป็นหลัก: ย้ายเฉพาะเสียงตามชื่อไอเทม แยกบล็อกเมื่อเสียงต่างกัน"""
    if not old_path:  # ไม่ใช้ filter เก่า: NeverSink ล้วน
        return new_text, {"mode": "plain", "matched": 0, "tiers": [0, 0, 0], "replaced": 0, "unmapped": [], "skipped": []}
    old, old_blocks = read_old(old_path)
    sounds, skipped = {}, set()
    for b in old_blocks:
        if b[0].split()[0] != "Show":
            continue
        lines = []
        for l in b:
            name = SOUND.match(l) and sound_file(l)
            if name and locate(name, old.parent, dest) == "missing":
                skipped.add(name)
            elif name:
                lines.append(l.strip())
        extra = any(l.split()[:1] and l.split()[0] in ("StackSize", "AreaLevel", "ItemLevel") for l in b)
        for n in base_names(b)[2] if lines else []:
            key = (n, is_unique(b))
            if key not in sounds or (sounds[key][0] and not extra):  # เลือกบล็อกที่เงื่อนไขกว้างกว่า
                sounds[key] = (extra, tuple(lines))
    preamble, blocks = parse(new_text)
    out, used = list(preamble), set()
    for b in blocks:
        i, head, names = base_names(b)
        if b[0].split()[0] == "Show" and not any(l.strip() == "Continue" for l in b):
            groups = {}
            for n in names:
                key = (n, is_unique(b))
                if key in sounds:
                    groups.setdefault(sounds[key][1], []).append(n)
                    used.add(key)
            for lines, group in groups.items():
                clone = [l for l in b if not SOUND.match(l) and l.strip() and not l.lstrip().startswith("#")]
                at = next(j for j, l in enumerate(clone) if l.split("#")[0].strip().startswith("BaseType"))
                clone[at] = head + " ".join(f'"{n}"' for n in group)
                out += clone + ["\t" + l for l in lines] + [""]
        out += b
    report = {"mode": "names", "matched": len(used), "tiers": [0, 0, 0], "replaced": 0,
              "unmapped": sorted({n for n, u in set(sounds) - used}), "skipped": sorted(skipped)}
    return "\n".join(out) + "\n", report

def split_names(text, names):
    """แยกชื่อไอเทมออกจากบล็อกรวมเป็นบล็อกของตัวเอง วางไว้ก่อนบล็อกเดิม ผลในเกมจึงเหมือนเดิมจนกว่าจะแก้"""
    if not names:
        return text
    preamble, blocks = parse(text)
    out = list(preamble)
    for b in blocks:
        i, head, have = base_names(b)
        if len(have) > 1 and b[0].split()[0] in ("Show", "Hide") and not any(l.strip() == "Continue" for l in b):
            for n in have:
                if n in names:
                    clone = list(b)
                    clone[i] = f'{head}"{n}"'
                    out += [l for l in clone if l.strip() and not l.lstrip().startswith("#")] + [""]
        out += b
    return "\n".join(out) + "\n"

def sound_dirs(old_path, dest):
    return [dest / "POE2_Sounds"] + ([Path(old_path).parent / "POE2_Sounds"] if old_path else [])

def find_sounds(old_path, dest):
    found = {}
    for d in sound_dirs(old_path, dest):
        for f in (d.iterdir() if d.is_dir() else []):
            if f.suffix.lower() in (".mp3", ".wav"):
                found.setdefault(f"POE2_Sounds/{f.name}", f)
    return found

def add_sound(name, data, dest):
    """บันทึกเสียงใหม่โดยไม่ทับไฟล์เดิม"""
    name = Path(name.replace("\\", "/")).name.replace('"', "")
    stem, ext = Path(name).stem, Path(name).suffix.lower()
    if ext not in (".mp3", ".wav") or len(data) > 5_000_000:
        raise ValueError("รับเฉพาะ .mp3 หรือ .wav ขนาดไม่เกิน 5 MB")
    folder = dest / "POE2_Sounds"
    folder.mkdir(parents=True, exist_ok=True)
    out, n = folder / f"{stem}{ext}", 1
    while out.exists():
        out, n = folder / f"{stem}-{n}{ext}", n + 1
    out.write_bytes(data)
    return f"POE2_Sounds/{out.name}"
