# PoE 2 Filter Sound Patcher

ใส่เสียงของคุณเองลงใน loot filter ของ NeverSink สำหรับ Path of Exile 2 และอัปเดตตาม NeverSink ให้อัตโนมัติ

Put your own drop sounds into NeverSink's Path of Exile 2 loot filter, and keep them when NeverSink updates. [English below](#english)

![หน้าจอโปรแกรม](docs/screenshot.png)

## ดาวน์โหลด

โหลด `PoE2SoundPatcher.exe` จากหน้า [Releases](../../releases/latest) แล้วดับเบิลคลิก ไม่ต้องลง Python

ไฟล์ยังไม่ได้เซ็นดิจิทัล Windows จึงอาจขึ้น "Windows protected your PC" ให้กด **More info** แล้ว **Run anyway** ทุก release มีไฟล์ `.sha256` ไว้เทียบว่าไฟล์ไม่ถูกแก้

## ใช้งานครั้งแรก

1. เลือก **NeverSink** ในหัวข้อ "ใช้อะไรเป็นหลัก" (หรือเลือกไฟล์ `.filter` ของคุณ ถ้ามีอยู่แล้ว)
2. เลือกความเข้ม 0–6 และเลือกว่าจะเอาไฟล์จาก **ตัวที่ follow ในเกม** หรือ **GitHub** (ดูด้านล่าง)
3. ค้นไอเทม เช่น `divine orb` แล้วกด **แยก … เป็นแถวของตัวเอง**
4. เลือกหรืออัปโหลดเสียง (`.mp3` / `.wav` ไม่เกิน 5 MB)
5. กด **บันทึกและ Patch**
6. ในเกม ไปที่ Options แล้วเลือก filter ชื่อ `NeverSink-Patched`

ปิดหน้าต่างแล้วโปรแกรมยังทำงานต่อที่ไอคอนข้างนาฬิกา คลิกขวาที่ไอคอนเพื่อ Sync หรือปิดโปรแกรม

## Follow หรือ GitHub

สีของไอเทมขึ้นกับ tier และสองแหล่งนี้จัด tier ไม่เท่ากัน

- **ตัวที่ follow ในเกม:** ปรับ tier ตามราคาตลาดบ่อยกว่า โปรแกรมอ่านไฟล์ที่เกมโหลดมาเก็บไว้ใน `OnlineFilters` ต้อง follow [NeverSink บนเว็บ PoE](https://www.pathofexile.com/account/view-profile/NeverSink-3349/item-filters) แล้วเปิดเกมหนึ่งครั้ง
- **GitHub:** ไม่ต้อง follow อะไร แต่อัปเดตช้ากว่า

## ถอนการติดตั้ง

ปิดโปรแกรมจากไอคอนข้างนาฬิกา แล้วลบ `PoE2SoundPatcher.exe` กับโฟลเดอร์ `%LOCALAPPDATA%\PoE2SoundPatcher` ถ้าไม่ใช้ filter แล้ว ให้ลบ `NeverSink-Patched.filter`, `NeverSink-Patched.filter.bak` และ `POE2_Sounds` ใน `Documents\My Games\Path of Exile 2` ด้วย

---

## English

The interface is in Thai.

**What it does**

- Downloads the current NeverSink filter for the strictness you pick (0–6) and writes `NeverSink-Patched.filter` to your Path of Exile 2 folder, with a `.bak` of the previous one.
- Can use the NeverSink filter you follow in game instead of the GitHub one. The followed one is re-tiered to match the market more often, so item colors can differ between the two.
- Adds your own sounds, sizes and colors, per item. You can start from NeverSink alone or bring an existing filter.
- Uses only sound files that exist, so a missing file never silences a drop.
- Auto-Sync: when NeverSink updates, every 6 hours, daily, or when the game starts.

**Install:** download `PoE2SoundPatcher.exe` from [Releases](../../releases/latest) and run it. The exe is not signed yet, so Windows may show a SmartScreen warning.

**Uninstall:** quit from the tray icon, then delete the exe and `%LOCALAPPDATA%\PoE2SoundPatcher`. Optionally delete `NeverSink-Patched.filter`, its `.bak` and `POE2_Sounds` from `Documents\My Games\Path of Exile 2`.

**Changes to your system:** it writes only to those two folders and only reads the game's `OnlineFilters` folder. It installs no service, does not start with Windows and does not touch the game's program files or memory.

## Privacy

This program sends no personal data and has no telemetry. It connects to `api.github.com` and `raw.githubusercontent.com` to download the NeverSink filter, when you patch or when Auto-Sync runs. Its page is served only on your own computer (`127.0.0.1:8765`).

## Build from source

Windows, Python 3.11 or newer. The program itself uses only the standard library.

```
py app.py                               run from source
py -m unittest discover -s tests        run the tests
build.bat                               build dist\PoE2SoundPatcher.exe
```

GitHub Actions builds every push. Pushing a tag such as `v1.0.0` also publishes a release.

## Code signing policy

See [CODE_SIGNING_POLICY.md](CODE_SIGNING_POLICY.md).

## License

[MIT](LICENSE). Embedded fonts and other components: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

This is a fan-made tool. It is not affiliated with or endorsed by Grinding Gear Games or NeverSink. The [NeverSink filter](https://github.com/NeverSinkDev/NeverSink-Filter-for-PoE2) is downloaded from its own repository and is not included here.
