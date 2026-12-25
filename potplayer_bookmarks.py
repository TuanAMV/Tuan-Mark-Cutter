"""Verify the current file in the PotPlayer window that requested an export."""
import ctypes as C
import time
from pathlib import Path
from uuid import uuid4

import win32api
import win32gui as gui

WM_USER = 0x0400
GET_FILENAME = 0x6020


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
