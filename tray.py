"""ไอคอนข้างนาฬิกาของ Windows ใช้ ctypes ล้วน ไม่ต้องลงอะไรเพิ่ม"""
import ctypes, threading, time
from ctypes import wintypes as w

user, shell, kernel = (ctypes.WinDLL(n) for n in ("user32", "shell32", "kernel32"))
LRESULT, UINT_PTR = ctypes.c_ssize_t, ctypes.c_size_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

class WNDCLASS(ctypes.Structure):
    _fields_ = [("style", w.UINT), ("proc", WNDPROC), ("clsExtra", ctypes.c_int), ("wndExtra", ctypes.c_int),
                ("instance", w.HINSTANCE), ("icon", w.HANDLE), ("cursor", w.HANDLE), ("brush", w.HANDLE),
                ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]

class NOTIFYICONDATA(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("hWnd", w.HWND), ("uID", w.UINT), ("uFlags", w.UINT), ("message", w.UINT),
                ("hIcon", w.HANDLE), ("tip", w.WCHAR * 128), ("state", w.DWORD), ("stateMask", w.DWORD),
                ("info", w.WCHAR * 256), ("version", w.UINT), ("infoTitle", w.WCHAR * 64), ("infoFlags", w.DWORD),
                ("guid", ctypes.c_byte * 16), ("balloonIcon", w.HANDLE)]

def proto(fn, res, *args):
    fn.restype, fn.argtypes = res, args

proto(kernel.GetModuleHandleW, w.HMODULE, w.LPCWSTR)
proto(user.RegisterClassW, w.ATOM, ctypes.POINTER(WNDCLASS))
proto(user.CreateWindowExW, w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID)
proto(user.DefWindowProcW, LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
proto(user.LoadImageW, w.HANDLE, w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT)
proto(user.GetMessageW, ctypes.c_int, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
proto(user.DispatchMessageW, LRESULT, ctypes.POINTER(w.MSG))
proto(user.RegisterWindowMessageW, w.UINT, w.LPCWSTR)
proto(user.SetTimer, UINT_PTR, w.HWND, UINT_PTR, w.UINT, w.LPVOID)
proto(user.CreatePopupMenu, w.HMENU)
proto(user.AppendMenuW, w.BOOL, w.HMENU, w.UINT, UINT_PTR, w.LPCWSTR)
proto(user.SetMenuDefaultItem, w.BOOL, w.HMENU, w.UINT, w.UINT)
proto(user.TrackPopupMenu, ctypes.c_int, w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, w.LPVOID)
proto(user.DestroyMenu, w.BOOL, w.HMENU)
proto(user.GetCursorPos, w.BOOL, ctypes.POINTER(w.POINT))
proto(user.SetForegroundWindow, w.BOOL, w.HWND)
proto(user.PostMessageW, w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
proto(shell.Shell_NotifyIconW, w.BOOL, w.DWORD, ctypes.POINTER(NOTIFYICONDATA))

ADD, MODIFY, DELETE = 0, 1, 2
CLICK = 0x8001  # ข้อความที่ Windows ส่งมาเมื่อมีคนกดไอคอน

class Tray:
    """menu: [(ข้อความ, ฟังก์ชัน)] รายการแรกคือสิ่งที่ทำเมื่อกดไอคอน, tip: ฟังก์ชันคืนข้อความตอนเอาเมาส์ชี้"""
    def __init__(self, icon, menu, tip):
        self.icon, self.menu, self.tip = str(icon), menu, tip
        self.nid, self.shown, self.last_click = None, "", 0
        self.ready = threading.Event()
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        inst = kernel.GetModuleHandleW(None)
        self.taskbar = user.RegisterWindowMessageW("TaskbarCreated")
        self.proc = WNDPROC(self.on_message)  # ต้องเก็บไว้ ไม่งั้นถูกลบจากหน่วยความจำ
        cls = WNDCLASS(proc=self.proc, instance=inst, name="PoE2SoundPatcherTray")
        user.RegisterClassW(ctypes.byref(cls))
        hwnd = user.CreateWindowExW(0, cls.name, "PoE 2 Filter Sound Patcher", 0, 0, 0, 0, 0, None, None, inst, None)
        n = NOTIFYICONDATA(cbSize=ctypes.sizeof(NOTIFYICONDATA), hWnd=hwnd, uID=1, message=CLICK)
        n.hIcon = user.LoadImageW(None, self.icon, 1, user.GetSystemMetrics(49), user.GetSystemMetrics(50), 0x10)
        self.nid = n
        self.add()
        user.SetTimer(hwnd, 1, 5000, None)
        self.ready.set()
        msg = w.MSG()
        while user.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user.DispatchMessageW(ctypes.byref(msg))

    def add(self):
        self.nid.uFlags, self.nid.tip = 7, self.tip()[:127]
        self.shown = self.nid.tip
        self.added = bool(shell.Shell_NotifyIconW(ADD, ctypes.byref(self.nid)))

    def on_message(self, hwnd, msg, wp, lp):
        if msg == CLICK and lp == 0x202 and time.time() - self.last_click > 1:  # คลิกซ้าย (ดับเบิลคลิกนับครั้งเดียว)
            self.last_click = time.time()
            self.start(self.menu[0][1])
        elif msg == CLICK and lp == 0x205:
            self.popup(hwnd)
        elif msg == 0x113 and self.nid and (not self.added or self.tip()[:127] != self.shown):
            if self.added:
                self.nid.uFlags, self.nid.tip = 4, self.tip()[:127]
                self.shown = self.nid.tip
                shell.Shell_NotifyIconW(MODIFY, ctypes.byref(self.nid))
            else:
                self.add()
        elif msg == self.taskbar and self.nid:  # Explorer เริ่มใหม่ ต้องใส่ไอคอนอีกครั้ง
            self.add()
        return user.DefWindowProcW(hwnd, msg, wp, lp)

    def popup(self, hwnd):
        m, p = user.CreatePopupMenu(), w.POINT()
        for i, (text, _) in enumerate(self.menu, 1):
            user.AppendMenuW(m, 0, i, text)
        user.SetMenuDefaultItem(m, 1, 0)
        user.GetCursorPos(ctypes.byref(p))
        user.SetForegroundWindow(hwnd)  # ไม่งั้นเมนูไม่ปิดเมื่อคลิกที่อื่น
        picked = user.TrackPopupMenu(m, 0x102, p.x, p.y, 0, hwnd, None)
        user.PostMessageW(hwnd, 0, 0, 0)
        user.DestroyMenu(m)
        if picked:
            self.start(self.menu[picked - 1][1])

    @staticmethod
    def start(fn):
        threading.Thread(target=fn, daemon=True).start()

    def notify(self, text):
        if self.ready.wait(5):
            self.nid.uFlags, self.nid.info, self.nid.infoFlags = 0x10, text[:255], 1
            self.nid.infoTitle = "PoE 2 Filter Sound Patcher"
            shell.Shell_NotifyIconW(MODIFY, ctypes.byref(self.nid))

    def remove(self):
        if self.nid:
            shell.Shell_NotifyIconW(DELETE, ctypes.byref(self.nid))
