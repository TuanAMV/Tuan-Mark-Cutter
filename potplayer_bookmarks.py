"""Read the current local video and its live bookmarks from a PotPlayer window."""
import ctypes as C
import re
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import pythoncom
import pywintypes
import win32api
import win32gui as gui
import win32process

PLAYER_CLASSES = {"PotPlayer", "PotPlayer64"}
WM_USER = 0x0400
GET_FILENAME = 0x6020
BOOKMARK_EDITOR = 10330
TV_GETNEXT = 0x110A
ROOT, NEXT = 0, 1
TIME = re.compile(r"^\[(\d+):([0-5]\d):([0-5]\d)\.(\d{3})\]\s*(.*)$", re.S)


@dataclass(frozen=True)
class Bookmark:
    ms: int
    title: str

    def label(self):
        return f"{timestamp(self.ms)}  {self.title}"


def timestamp(ms):
    seconds, fraction = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}.{fraction:03}"


def windows():
    result = []
    gui.EnumWindows(lambda hwnd, _: result.append(hwnd) or True, None)
    return result


def select_player(foreground=None):
    players = [hwnd for hwnd in windows() if gui.GetClassName(hwnd) in PLAYER_CLASSES]
    if foreground in players:
        return foreground
    if len(players) == 1:
        return players[0]
    if players:
        raise ValueError("已打开多个播放器，请在目标 PotPlayer 窗口按 Ctrl+Alt+F8。")
    raise ValueError("请先用 PotPlayer 打开本地视频。")


class CopyData(C.Structure):
    _fields_ = [("tag", C.c_size_t), ("size", C.c_uint32), ("data", C.c_void_p)]


def playing_file(player):
    """0x6020 replies by sending WM_COPYDATA to a window on this thread."""
    paths = []
    def receive(hwnd, msg, wparam, lparam):
        if msg == 0x004A and lparam:
            packet = CopyData.from_address(lparam)
            if packet.tag == GET_FILENAME and packet.data and 0 < packet.size < 131072:
                paths.append(C.string_at(packet.data, packet.size).rstrip(b"\0").decode("utf-8"))
            return 1
        return gui.DefWindowProc(hwnd, msg, wparam, lparam)

    wc = gui.WNDCLASS()
    wc.hInstance = win32api.GetModuleHandle(None)
    wc.lpszClassName = "PotCutPath" + uuid4().hex
    wc.lpfnWndProc = receive
    atom = gui.RegisterClass(wc)
    hwnd = gui.CreateWindow(atom, "", 0, 0, 0, 0, 0, 0, 0, wc.hInstance, None)
    try:
        gui.PostMessage(player, WM_USER, GET_FILENAME, hwnd)
        until = time.monotonic() + 2
        while not paths and time.monotonic() < until:
            gui.PumpWaitingMessages()
            time.sleep(.01)
    finally:
        gui.DestroyWindow(hwnd)
        gui.UnregisterClass(wc.lpszClassName, wc.hInstance)
    if not paths or not paths[0] or not Path(paths[0]).is_absolute() or not Path(paths[0]).is_file():
        raise ValueError("未能取得当前本地视频路径，请确认视频已打开，播放器与工具以相同权限运行。")
    return Path(paths[0])


def editor_for(pid):
    controls = ((3315, "SysTreeView32"), (3004, "ComboBox"), (3069, "Edit"),
                (3070, "Edit"), (3031, "Button"))
    for hwnd in windows():
        if (win32process.GetWindowThreadProcessId(hwnd)[1] != pid
                or gui.GetClassName(hwnd) != "#32770" or not gui.IsWindowVisible(hwnd)):
            continue
        if all((child := C.windll.user32.GetDlgItem(hwnd, ident)) and gui.GetParent(child) == hwnd
               and gui.GetClassName(child).casefold() == cls.casefold() for ident, cls in controls):
            return hwnd, C.windll.user32.GetDlgItem(hwnd, 3315)
    return None


def send(hwnd, msg, wparam, lparam):
    return gui.SendMessageTimeout(hwnd, msg, wparam, lparam, 2, 1200)[1]


def siblings(tree, item):
    while item:
        yield item
        item = send(tree, TV_GETNEXT, NEXT, item)


def accessible_tree(tree):
    iid = pywintypes.IID("{618736E0-3C3D-11CF-810C-00AA00389B71}")
    ptr = C.c_void_p()
    hr = C.windll.oleacc.AccessibleObjectFromWindow(tree, -4, bytes(iid), C.byref(ptr))
    if hr or not ptr:
        raise RuntimeError("无法访问 PotPlayer 的书签列表。")
    try:
        return pythoncom.ObjectFromAddress(ptr.value, pythoncom.IID_IDispatch)
    finally:
        # ObjectFromAddress owns its own reference. Release the original MSAA reference.
        C.WINFUNCTYPE(C.c_ulong)(2, "Release")(ptr)


def read_tree(tree, path):
    # Expand file groups in the temporary editor so MSAA exposes every bookmark.
    for root in siblings(tree, send(tree, TV_GETNEXT, ROOT, 0)):
        send(tree, 0x1102, 2, root)  # TVM_EXPAND, TVE_EXPAND
    acc = accessible_tree(tree)
    result = []
    active = False
    count = acc.Invoke(-5001, 0, 2, True)  # accChildCount
    for child in range(1, count + 1):
        label = acc.Invoke(-5003, 0, 2, True, child) or ""  # accName
        level = acc.Invoke(-5004, 0, 2, True, child)  # accValue: tree depth
        if str(level) == "0":
            name, sep, folder = label.rpartition(" / ")
            active = bool(sep and Path(folder) == path.parent and
                          name.partition(" - ")[2].casefold() == path.name.casefold())
        elif active and str(level) == "1":
            match = TIME.fullmatch(label)
            if not match:
                raise ValueError("当前 PotPlayer 的书签时间格式无法识别。")
            h, m, s, ms = map(int, match.groups()[:4])
            result.append(Bookmark(((h * 60 + m) * 60 + s) * 1000 + ms, match[5]))
    return sorted(result, key=lambda b: b.ms)


def read_current(player):
    pythoncom.CoInitialize()
    try:
        path = playing_file(player)
        pid = win32process.GetWindowThreadProcessId(player)[1]
        if editor_for(pid):
            raise ValueError("请先关闭已打开的 PotPlayer 书签编辑器，再读取书签。")
        gui.PostMessage(player, 0x0111, BOOKMARK_EDITOR, 0)
        until = time.monotonic() + 3
        while not (editor := editor_for(pid)):
            if time.monotonic() >= until:
                raise ValueError("未打开书签编辑器，请关闭播放器中的弹窗后重试。")
            time.sleep(.035)
        try:
            # The dialog rebuilds its initial tree after creating the controls.
            time.sleep(.25)
            marks = read_tree(editor[1], path)
        finally:
            gui.PostMessage(editor[0], 0x0010, 0, 0)
        if playing_file(player) != path:
            raise ValueError("读取时视频已切换，请重新读取。")
        return path, marks
    finally:
        pythoncom.CoUninitialize()

