"""PotPlayer bookmark edition of VideoCutter8 (Windows)."""
import ctypes
import os
import queue
import subprocess
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import win32api
import win32gui

from potplayer_bookmarks import PLAYER_CLASSES, playing_file, read_current, select_player, timestamp
from vid_cut_8 import SimpleVideoCutter
from ffmpeg_runtime import find_ffmpeg


def export_clip(source, destination, start, end, replace=False, exe=None):
    if not 0 <= start < end:
        raise ValueError("结束书签必须晚于开始书签。")
    if destination.resolve() == source.resolve() or (destination.exists() and destination.samefile(source)):
        raise ValueError("输出路径与源视频相同，请修改名称或目录。")
    exe = exe or find_ffmpeg(allow_bundled=True)
    if not exe:
        raise ValueError("找不到 ffmpeg.exe。")
    # Publish only a completed clip. Failed exports leave existing files intact.
    fd, temp = tempfile.mkstemp(dir=destination.parent, prefix=".potcut-", suffix=source.suffix)
    os.close(fd)
    try:
        proc = subprocess.run([exe, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                               "-ss", timestamp(start), "-i", str(source),
                               "-t", timestamp(end - start), "-c", "copy", "-avoid_negative_ts",
                               "make_zero", temp], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode or not os.stat(temp).st_size:
            raise ValueError(proc.stderr.decode("utf-8", "replace").strip()[-1400:] or "FFmpeg 未生成有效片段。")
        if replace:
            os.replace(temp, destination)
        else:
            os.rename(temp, destination)  # Windows refuses to overwrite a competing output.
    finally:
        Path(temp).unlink(missing_ok=True)
    return destination


class BookmarkCutter(SimpleVideoCutter):
    allow_bundled_ffmpeg = True

    def __init__(self, root):
        self.marks = []
        self.player = None
        self.busy = False
        self.events = queue.Queue()
        self.commands = queue.Queue()
        super().__init__(root)
        root.title("PotPlayer 书签剪辑")
        root.geometry("650x445")
        root.minsize(590, 410)
        self.root.after(60, self.poll)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def create_widgets(self):
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill="both", expand=True)
        bar = ttk.Frame(main)
        bar.pack(fill="x")
        ttk.Label(bar, text="当前视频").pack(side="left")
        self.read_button = ttk.Button(bar, text="读取书签", command=self.refresh)
        self.read_button.pack(side="right")
        ttk.Entry(main, textvariable=self.video_path, state="readonly").pack(fill="x", pady=(4, 8))
        self.selectors = []
        for title in ("开始书签", "结束书签"):
            line = ttk.Frame(main)
            line.pack(fill="x", pady=2)
            ttk.Label(line, text=title, width=10).pack(side="left")
            combo = ttk.Combobox(line, state="readonly")
            combo.pack(side="left", fill="x", expand=True)
            combo.bind("<<ComboboxSelected>>", lambda _: self.update_range())
            self.selectors.append(combo)
        self.range_label = ttk.Label(main)
        self.range_label.pack(anchor="w", pady=(3, 5))
        names = ttk.Frame(main)
        names.pack(fill="x", pady=(0, 6))
        self.box1_entry = self.create_entry_with_placeholder(names, self.box1_var, "作品名", 18, 0, 0, (0,5))
        self.box2_entry = self.create_entry_with_placeholder(names, self.box2_var, "集数/特征", 12, 0, 1, (0,5))
        self.box3_entry = self.create_entry_with_placeholder(names, self.box3_var, "标签1", 12, 0, 2, (0,5),
                                                            self.on_box3_focus_in, self.on_box3_focus_out)
        self.box4_entry = self.create_entry_with_placeholder(names, self.box4_var, "标签2", 12, 0, 3, (0,5),
                                                            self.on_box4_focus_in, self.on_box4_focus_out)
        self.box1_var.trace_add("write", self.on_box1_change)
        self.box2_var.trace_add("write", self.on_box2_change)
        ttk.Button(names, text="清空命名", command=self.clear_names).grid(row=0, column=4)
        folder = ttk.Frame(main)
        folder.pack(fill="x", pady=2)
        ttk.Label(folder, text="输出目录", width=10).pack(side="left")
        ttk.Entry(folder, textvariable=self.output_folder).pack(side="left", fill="x", expand=True)
        ttk.Button(folder, text="浏览", command=self.browse_output_folder).pack(side="right")
        actions = ttk.Frame(main)
        actions.pack(fill="x", pady=6)
        ttk.Label(actions, text="播放器内按 Ctrl+Alt+F8 读取书签").pack(side="left")
        self.cut_button = ttk.Button(actions, text="导出片段", command=self.cut_video, state="disabled")
        self.cut_button.pack(side="right")
        self.status_text = tk.Text(main, height=4, state="disabled", wrap="word")
        self.status_text.pack(fill="both", expand=True)
        self.status_text.bind("<Button-3>", self.show_text_menu)
        self.update_range()

    def clear_names(self):
        for variable, label in [(self.box1_var, "作品名"), (self.box2_var, "集数/特征"),
                                (self.box3_var, "标签1"), (self.box4_var, "标签2")]:
            variable.set(label)
        for entry in (self.box1_entry, self.box2_entry, self.box3_entry, self.box4_entry):
            entry.config(foreground="gray")

    def selection(self):
        a, b = (w.current() for w in self.selectors)
        if a >= 0 and b >= 0 and self.marks[a].ms < self.marks[b].ms:
            return self.marks[a].ms, self.marks[b].ms
        return None

    def update_range(self):
        pair = self.selection()
        self.cut_button.configure(state="normal" if pair and not self.busy else "disabled")
        if pair:
            msg = "片段时长  " + timestamp(pair[1] - pair[0])
        elif len(self.marks) >= 2:
            msg = "请选择开始和结束书签，结束时间须晚于开始时间。"
        else:
            msg = "在 PotPlayer 中按 P 添加两个不同时间的书签，然后读取。"
        self.range_label.configure(text=msg)

    def reset_marks(self):
        self.marks = []
        for combo in self.selectors:
            combo.set("")
            combo.configure(values=())
        self.update_range()

    def job(self, work, success):
        self.busy = True
        self.read_button.configure(state="disabled")
        self.update_range()
        def run():
            try:
                self.events.put((success, work(), None))
            except Exception as exc:
                self.events.put((None, None, str(exc)))
        threading.Thread(target=run, daemon=True).start()

    def poll(self):
        while not self.commands.empty():
            command, value = self.commands.get()
            if command == "read":
                self.show()
                self.refresh(value)
            elif command == "show":
                self.show()
            else:
                self.add_status_message(value, "error")
        try:
            done, value, error = self.events.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            self.read_button.configure(state="normal")
            if error:
                self.add_status_message(error, "error")
            else:
                done(value)
            self.update_range()
        self.root.after(60, self.poll)

    def refresh(self, foreground=None):
        if self.busy:
            return
        self.reset_marks()
        self.player = None
        try:
            hwnd = select_player(foreground)
        except ValueError as exc:
            self.add_status_message(str(exc), "error")
            return
        def loaded(snapshot):
            path, self.marks = snapshot
            previous = self.video_path.get()
            if str(path) != previous:
                self.video_path.set(str(path))
                if not self.output_folder.get() or (previous and self.output_folder.get() == str(Path(previous).parent)):
                    self.output_folder.set(str(path.parent))
                self.parse_and_fill_filename(str(path), not self.box1_user_modified, not self.box2_user_modified)
            self.player = hwnd
            labels = [f"{i}.  {mark.label()}" for i, mark in enumerate(self.marks, 1)]
            for w in self.selectors:
                w.configure(values=labels)
            if len(labels) == 2:
                for i, w in enumerate(self.selectors):
                    w.current(i)
            self.add_status_message(f"{path.name} · 已读取 {len(labels)} 个书签")
            self.show()
        self.job(lambda: read_current(hwnd), loaded)

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(150, lambda: self.root.attributes("-topmost", False))

    def format_time_for_filename(self, start):
        # Preserve the original compact filename timestamp and add its fraction.
        hms, ms = timestamp(start).split(".")
        return (hms.replace(":", "").lstrip("0") or "0") + "." + ms

    def cut_video(self, event=None):
        pair = self.selection()
        if self.busy or not pair or not self.player:
            return
        if not self.ffmpeg and not self.check_ffmpeg():
            return
        source = Path(self.video_path.get())
        folder = self.output_folder.get().strip()
        if not folder or not Path(folder).is_dir():
            self.add_status_message("请选择有效的输出目录。", "error")
            return
        target = Path(folder) / self.generate_output_filename(pair[0])
        exists = target.exists()
        if exists and target.samefile(source):
            self.add_status_message("输出文件与源视频相同，请修改名称。", "error")
            return
        if exists and not messagebox.askyesno("覆盖已有片段", f"覆盖 {target.name}？", parent=self.root):
            return
        player = self.player
        def write():
            if playing_file(player) != source:
                raise ValueError("当前视频已切换，请重新读取书签。")
            return export_clip(source, target, *pair, replace=exists, exe=self.ffmpeg)
        self.add_status_message(f"正在导出 {timestamp(pair[0])} 至 {timestamp(pair[1])}")
        self.job(write, lambda path: self.add_status_message(f"已导出 {path}", "cut_success"))

    def close(self):
        if self.busy:
            self.add_status_message("任务正在进行，完成后可关闭窗口。")
            return
        self.root.destroy()


HOTKEY_CLASS = "VideoCutter8.PotPlayer.BookmarkHotkey"
WM_SHOW_CUTTER = 0x8001


def listen_for_hotkey(commands):
    # Run the Win32 message pump separately from Tk's event loop.
    def on_message(hwnd, message, wparam, lparam):
        if message == 0x0312:  # WM_HOTKEY
            current = win32gui.GetForegroundWindow()
            if current and win32gui.GetClassName(current) in PLAYER_CLASSES:
                commands.put(("read", current))
            return 0
        if message == WM_SHOW_CUTTER:
            commands.put(("show", None))
            return 0
        if message == 0x0010:
            win32gui.PostQuitMessage(0)
            return 0
        return win32gui.DefWindowProc(hwnd, message, wparam, lparam)
    wc = win32gui.WNDCLASS()
    wc.hInstance = win32api.GetModuleHandle(None)
    wc.lpszClassName = HOTKEY_CLASS
    wc.lpfnWndProc = on_message
    atom = win32gui.RegisterClass(wc)
    hwnd = win32gui.CreateWindow(atom, "", 0, 0, 0, 0, 0, 0, 0, wc.hInstance, None)
    registered = ctypes.windll.user32.RegisterHotKey(hwnd, 1, 0x4003, 0x77)
    if not registered:
        commands.put(("error", "Ctrl+Alt+F8 已被占用，可在此窗口点击“读取书签”。"))
    try:
        win32gui.PumpMessages()
    finally:
        if registered:
            ctypes.windll.user32.UnregisterHotKey(hwnd, 1)
        win32gui.DestroyWindow(hwnd)


def main():
    existing = win32gui.FindWindow(HOTKEY_CLASS, None)
    if existing:
        win32gui.PostMessage(existing, WM_SHOW_CUTTER, 0, 0)
        return
    root = tk.Tk()
    app = BookmarkCutter(root)
    listener = threading.Thread(target=listen_for_hotkey, args=(app.commands,), daemon=True)
    listener.start()
    try:
        root.mainloop()
    finally:
        hwnd = win32gui.FindWindow(HOTKEY_CLASS, None)
        if hwnd:
            win32gui.PostMessage(hwnd, 0x0010, 0, 0)
            listener.join(2)


if __name__ == "__main__":
    main()

