import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import os
import subprocess
import threading
import re
import sys
from tkinterdnd2 import TkinterDnD, DND_FILES
import datetime
import time
from guessit import guessit
from ffmpeg_runtime import find_ffmpeg

class SimpleVideoCutter:
    allow_bundled_ffmpeg = False
    ABBREVIATIONS = dict(p="psyche", d="dance", dr="drama", f="fun", s="sexy",
                         l="live", r="romance", a="action", k="kiss", h="horror")
    # 需要排除的数字（分辨率、年份等）
    EXCLUDED_NUMBERS = {480, 720, 1080, 2160, 4320}
    
    def __init__(self, root):
        self.root = root
        self.root.title("视频片段截取工具")
        
        # 设置初始窗口大小
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        
        # 减小窗口宽度
        window_width = 520
        window_height = 380
        
        # 设置窗口大小和位置(居中显示)
        self.root.geometry(f"{window_width}x{window_height}")
        x = (screen_width - window_width) // 2
        y = (screen_height - window_height) // 2
        self.root.geometry(f"+{x}+{y}")
        
        # 设置窗口最小尺寸
        self.root.minsize(520, 380)
        
        # 初始化变量
        self.video_path = tk.StringVar()
        self.output_folder = tk.StringVar()
        
        # 命名框变量
        self.box1_var = tk.StringVar()
        self.box2_var = tk.StringVar()
        self.box3_var = tk.StringVar()
        self.box4_var = tk.StringVar()
        
        # 记录框1和框2的自动填充值和用户修改状态
        self.box1_auto_value = ""
        self.box2_auto_value = ""
        self.box1_user_modified = False
        self.box2_user_modified = False
        
        # 时间变量
        self.start_time = tk.StringVar()
        self.end_time = tk.StringVar()
        
        # 缩写字典
        self.abbreviations = self.ABBREVIATIONS
        
        # 状态历史记录
        self.status_history = []
        
        # 输入法状态管理
        self.last_input_method = None  # 记录上一次的输入法状态
        self.box3_has_focus = False   # 记录标签1是否拥有焦点
        
        # 创建UI
        self.create_widgets()
        
        # 添加快捷键
        self.setup_shortcuts()
        
        # 检查ffmpeg是否可用
        self.check_ffmpeg()
        
    def create_widgets(self):
        # 主框架 - 使用grid布局管理器
        main_frame = ttk.Frame(self.root, padding="6")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # 配置权重
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.columnconfigure(2, weight=1)
        main_frame.columnconfigure(3, weight=1)
        main_frame.rowconfigure(7, weight=1)
        
        # 标题
        title_label = ttk.Label(main_frame, text="视频片段截取工具", 
                               font=('微软雅黑', 13, 'bold'), foreground='#2E86C1')
        title_label.grid(row=0, column=0, columnspan=4, pady=(0, 4), sticky=tk.W)
        
        # 视频文件选择
        row = 1
        ttk.Label(main_frame, text="拖入视频文件:", 
                 font=('微软雅黑', 9)).grid(row=row, column=0, sticky=tk.W, pady=(1, 1))
        
        self.video_entry = ttk.Entry(main_frame, textvariable=self.video_path, 
                                    font=('微软雅黑', 9))
        self.video_entry.grid(row=row, column=1, columnspan=3, sticky=(tk.W, tk.E), 
                             pady=(1, 1), padx=(5, 0))
        
        # 输出文件夹选择
        row += 1
        ttk.Label(main_frame, text="输出文件夹:", 
                 font=('微软雅黑', 9)).grid(row=row, column=0, sticky=tk.W, pady=(2, 2))
        
        folder_frame = ttk.Frame(main_frame)
        folder_frame.grid(row=row, column=1, columnspan=3, sticky=(tk.W, tk.E), pady=(2, 2))
        folder_frame.columnconfigure(0, weight=1)
        
        ttk.Entry(folder_frame, textvariable=self.output_folder).grid(
            row=0, column=0, sticky=(tk.W, tk.E), padx=(0, 4))
        ttk.Button(folder_frame, text="浏览", command=self.browse_output_folder, 
                  width=5).grid(row=0, column=1)
        
        # 四个命名框
        row += 1
        
        # 定义其他输入框获得焦点时的处理函数
        def on_other_entry_focus_in(event):
            """当其他输入框获得焦点时，确保输入法为中文（如果框3未激活）"""
            if not self.box3_has_focus:
                # 如果框3没有焦点，设置为中文输入法
                self.root.after(50, lambda: self.set_input_method(english=False, save_state=False))
        
        # 框1 - 作品名
        self.box1_entry = self.create_entry_with_placeholder(
            main_frame, self.box1_var, "作品名", 12, row, 0, padx=(0, 5),
            custom_focus_in=on_other_entry_focus_in
        )
        
        # 框2 - 集数/特征
        self.box2_entry = self.create_entry_with_placeholder(
            main_frame, self.box2_var, "集数/特征", 10, row, 1, padx=(0, 5),
            custom_focus_in=on_other_entry_focus_in
        )
        
        # 框3 - 标签1 (设置英文输入法)
        self.box3_entry = self.create_entry_with_placeholder(
            main_frame, self.box3_var, "标签1", 12, row, 2, padx=(0, 5),
            custom_focus_in=lambda e: self.on_box3_focus_in(),
            custom_focus_out=lambda e: self.on_box3_focus_out()
        )
        
        # 框4 - 标签2 (设置中文输入法)
        self.box4_entry = self.create_entry_with_placeholder(
            main_frame, self.box4_var, "标签2", 12, row, 3,
            custom_focus_in=lambda e: self.on_box4_focus_in(),
            custom_focus_out=lambda e: self.on_box4_focus_out()
        )
        
        # 时间设置
        row += 1
        time_frame = ttk.Frame(main_frame)
        time_frame.grid(row=row, column=0, columnspan=4, sticky=(tk.W, tk.E), pady=(2, 2))
        
        # 起始时间
        ttk.Label(time_frame, text="起始:", 
                 font=('微软雅黑', 9)).pack(side=tk.LEFT, padx=(0, 2))
        self.start_entry = tk.Entry(time_frame, textvariable=self.start_time, 
                                    width=8, font=('微软雅黑', 9), bg='white')
        self.start_entry.pack(side=tk.LEFT, padx=(0, 10))
        # 绑定验证函数，只允许输入数字
        self.start_entry.bind('<KeyRelease>', lambda e: self.validate_time_input(self.start_entry))
        # 绑定鼠标点击事件，确保能够输入
        self.start_entry.bind('<Button-1>', lambda e: self.start_entry.focus_set())
        # 绑定焦点事件
        self.start_entry.bind("<FocusIn>", on_other_entry_focus_in)
        
        # 结束时间
        ttk.Label(time_frame, text="结束:", 
                 font=('微软雅黑', 9)).pack(side=tk.LEFT, padx=(0, 2))
        self.end_entry = tk.Entry(time_frame, textvariable=self.end_time, 
                                  width=8, font=('微软雅黑', 9), bg='white')
        self.end_entry.pack(side=tk.LEFT)
        # 绑定验证函数，只允许输入数字
        self.end_entry.bind('<KeyRelease>', lambda e: self.validate_time_input(self.end_entry))
        # 绑定鼠标点击事件，确保能够输入
        self.end_entry.bind('<Button-1>', lambda e: self.end_entry.focus_set())
        # 绑定焦点事件
        self.end_entry.bind("<FocusIn>", on_other_entry_focus_in)
        
        # 截取按钮容器
        button_frame = ttk.Frame(time_frame)
        button_frame.pack(side=tk.RIGHT, padx=(10, 0))
        
        # 截取按钮
        self.cut_button = ttk.Button(button_frame, text="截取片段", command=self.cut_video,
                  width=12, style='Cut.TButton')
        self.cut_button.pack(side=tk.RIGHT)
        
        # 示例时间格式
        ttk.Label(main_frame, 
                 text="时间示例: 123 → 00:01:23, 12345 → 01:23:45", 
                 foreground="gray", font=('微软雅黑', 8)).grid(
            row=row+1, column=0, columnspan=4, pady=(0, 2), sticky=tk.W)
        
        # 状态日志行
        row += 2
        status_frame = ttk.Frame(main_frame)
        status_frame.grid(row=row, column=0, columnspan=4, sticky=(tk.W, tk.E), pady=(3, 1))
        status_frame.columnconfigure(0, weight=1)
        
        # 状态日志标签
        status_label = ttk.Label(status_frame, text="状态日志:", 
                                font=('微软雅黑', 9, 'bold'))
        status_label.grid(row=0, column=0, sticky=tk.W)
        
        # 清除按钮放在状态日志行右侧
        self.clear_button = ttk.Button(status_frame, text="清除", command=self.clear_naming_boxes,
                  width=10)
        self.clear_button.grid(row=0, column=1, padx=(10, 0))
        
        # 创建带滚动条的文本框
        row += 1
        status_text_frame = ttk.Frame(main_frame)
        status_text_frame.grid(row=row, column=0, columnspan=4, 
                         sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 0))
        
        status_text_frame.columnconfigure(0, weight=1)
        status_text_frame.rowconfigure(0, weight=1)
        
        # 创建滚动条
        scrollbar = ttk.Scrollbar(status_text_frame)
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))
        
        # 创建文本框
        self.status_text = tk.Text(status_text_frame, wrap=tk.WORD, height=6,
                                  font=('微软雅黑', 8),
                                  yscrollcommand=scrollbar.set,
                                  state='disabled',
                                  bg='#f8f8f8',
                                  relief=tk.SOLID,
                                  borderwidth=1)
        self.status_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # 配置滚动条
        scrollbar.config(command=self.status_text.yview)
        
        # 允许文本框内容被选择和复制
        self.status_text.bind("<Button-3>", self.show_text_menu)
        
        # 设置样式
        style = ttk.Style()
        style.configure('Cut.TButton', font=('微软雅黑', 9, 'bold'), 
                       foreground='black')
        style.map('Cut.TButton',
                 background=[('active', '#e0e0e0'), ('pressed', '#d0d0d0')])
        
        # 初始化状态日志
        self.add_status_message("就绪")
        
        # 设置拖放
        self.setup_drag_drop()
        
        # 绑定框1和框2的输入事件
        self.box1_var.trace_add("write", self.on_box1_change)
        self.box2_var.trace_add("write", self.on_box2_change)
    
    def on_box3_focus_in(self):
        """框3获得焦点时的处理 - 强制切换到英文输入法"""
        self.box3_has_focus = True
        # 使用after延迟执行，确保焦点已经完全切换
        self.root.after(50, lambda: self.set_input_method(english=True, save_state=False))
    
    def on_box3_focus_out(self):
        """框3失去焦点时的处理 - 强制切换到中文输入法"""
        self.box3_has_focus = False
        # 使用after延迟执行，确保焦点已经完全切换
        self.root.after(50, lambda: self.set_input_method(english=False, save_state=False))
    
    def on_box4_focus_in(self):
        """框4获得焦点时的处理 - 设置为中文输入法"""
        # 设置中文输入法
        self.set_input_method(english=False, save_state=False)
    
    def on_box4_focus_out(self):
        """框4失去焦点时的处理"""
        # 失去焦点时保持中文输入法，不做额外处理
        pass
    
    def validate_time_input(self, entry_widget):
        """验证时间输入框，只允许输入数字"""
        current_text = entry_widget.get()
        
        # 如果文本为空，直接返回
        if not current_text:
            return
        
        # 检查是否只包含数字
        if not current_text.isdigit():
            # 删除非数字字符
            new_text = ''.join(filter(str.isdigit, current_text))
            entry_widget.delete(0, tk.END)
            entry_widget.insert(0, new_text)
            
            # 如果当前有焦点，将光标移到最后
            if entry_widget.focus_get() == entry_widget:
                entry_widget.icursor(tk.END)
    
    def create_entry_with_placeholder(self, parent, textvar, placeholder, width, row, column, padx=(0,0), 
                                      custom_focus_in=None, custom_focus_out=None):
        """创建带placeholder的输入框"""
        entry = tk.Entry(parent, textvariable=textvar, 
                        width=width, font=('微软雅黑', 9), bg='white')
        entry.grid(row=row, column=column, sticky=tk.W, padx=padx, pady=(2, 2))
        
        # 存储placeholder值
        entry.placeholder = placeholder
        
        def on_focus_in(event):
            current_text = textvar.get()
            if current_text == placeholder:
                textvar.set("")
                entry.config(foreground='black')
            # 确保控件获得焦点
            entry.focus_set()
            # 调用自定义回调
            if custom_focus_in:
                custom_focus_in(event)
        
        def on_focus_out(event):
            current_text = textvar.get()
            if current_text.strip() == '':
                textvar.set(placeholder)
                entry.config(foreground='gray')
            # 调用自定义回调
            if custom_focus_out:
                custom_focus_out(event)
        
        # 处理鼠标点击事件
        def on_mouse_click(event):
            current_text = textvar.get()
            if current_text == placeholder:
                textvar.set("")
                entry.config(foreground='black')
            # 确保控件获得焦点
            entry.focus_set()
            # 将光标移到最后
            entry.icursor(tk.END)
        
        # 初始状态
        textvar.set(placeholder)
        entry.config(foreground='gray')
        
        # 绑定事件 - 使用Button-1确保鼠标点击时也能触发
        entry.bind('<Button-1>', on_mouse_click)
        entry.bind('<FocusIn>', on_focus_in)
        entry.bind('<FocusOut>', on_focus_out)
        
        return entry
    
    def set_input_method(self, english=True, save_state=False):
        """设置输入法 - 使用Windows IME API控制中英文模式"""
        try:
            if sys.platform == "win32":
                import ctypes
                from ctypes import wintypes
                
                # 定义Windows API函数
                imm32 = ctypes.windll.imm32
                user32 = ctypes.windll.user32
                
                # 获取当前窗口句柄
                hwnd = user32.GetForegroundWindow()
                if not hwnd:
                    return
                
                if english:
                    # 切换到英文模式
                    # 方法1：先切换到英文键盘布局
                    user32.ActivateKeyboardLayout(0x04090409, 0)  # 英语(美国)
                    
                    # 方法2：关闭输入法
                    himc = imm32.ImmGetContext(hwnd)
                    if himc:
                        try:
                            imm32.ImmSetOpenStatus(himc, 0)  # 关闭输入法
                        finally:
                            imm32.ImmReleaseContext(hwnd, himc)
                else:
                    # 切换到中文模式
                    # 关键：先切换到中文键盘布局，再打开输入法
                    
                    # 方法1：枚举所有键盘布局，找到中文输入法
                    num_layouts = user32.GetKeyboardLayoutList(0, None)
                    if num_layouts > 0:
                        layouts = (ctypes.c_void_p * num_layouts)()
                        user32.GetKeyboardLayoutList(num_layouts, layouts)
                        
                        # 查找中文输入法布局
                        chinese_layout = None
                        for layout in layouts:
                            layout_id = layout & 0xFFFF
                            # 0x0804 = 中文(简体,中国)
                            # 0x0404 = 中文(繁体,台湾) 
                            # 0x0C04 = 中文(繁体,香港)
                            if layout_id in [0x0804, 0x0404, 0x0C04]:
                                chinese_layout = layout
                                break
                        
                        # 如果找到中文布局，激活它
                        if chinese_layout:
                            user32.ActivateKeyboardLayout(chinese_layout, 0)
                        else:
                            # 如果没找到，尝试直接激活常见的中文布局
                            user32.ActivateKeyboardLayout(0x08040804, 0)  # 中文(简体)
                    
                    # 方法2：打开输入法
                    himc = imm32.ImmGetContext(hwnd)
                    if himc:
                        try:
                            imm32.ImmSetOpenStatus(himc, 1)  # 打开输入法
                            
                            # 额外：设置输入模式为中文
                            # IME_CMODE_NATIVE = 0x0001 (中文模式)
                            # IME_CMODE_KATAKANA = 0x0002
                            # IME_CMODE_FULLSHAPE = 0x0008 (全角)
                            conv_mode = ctypes.c_uint(0)
                            sent_mode = ctypes.c_uint(0)
                            imm32.ImmGetConversionStatus(himc, ctypes.byref(conv_mode), ctypes.byref(sent_mode))
                            
                            # 设置为中文模式
                            new_conv_mode = 0x0001   # 中文 
                            imm32.ImmSetConversionStatus(himc, new_conv_mode, sent_mode.value)
                            
                        finally:
                            imm32.ImmReleaseContext(hwnd, himc)
                    
                    # 方法3：强制更新窗口
                    user32.InvalidateRect(hwnd, None, True)
                    user32.UpdateWindow(hwnd)
                    
        except Exception as e:
            print(f"设置输入法失败: {e}")
            import traceback
            traceback.print_exc()
    
    def on_box1_change(self, *args):
        """框1内容变化时的处理"""
        current_value = self.box1_var.get()
        if current_value == "作品名":
            # 重置为placeholder状态
            self.box1_entry.config(foreground='gray')
            self.box1_user_modified = False
            self.box1_auto_value = ""
            return
            
        # 检查是否与自动填充值一致
        if current_value == self.box1_auto_value:
            self.box1_entry.config(foreground='blue')
            self.box1_user_modified = False
        else:
            # 用户修改了内容，颜色变为黑色
            self.box1_entry.config(foreground='black')
            self.box1_user_modified = True

    def on_box2_change(self, *args):
        """框2内容变化时的处理"""
        current_value = self.box2_var.get()
        if current_value == "集数/特征":
            # 重置为placeholder状态
            self.box2_entry.config(foreground='gray')
            self.box2_user_modified = False
            self.box2_auto_value = ""
            return
            
        # 检查是否与自动填充值一致
        if current_value == self.box2_auto_value:
            self.box2_entry.config(foreground='blue')
            self.box2_user_modified = False
        else:
            # 用户修改了内容，颜色变为黑色
            self.box2_entry.config(foreground='black')
            self.box2_user_modified = True
    
    def clear_naming_boxes(self):
        """清除4个命名框的文字和时间"""
        # 清空框1
        self.box1_var.set("")
        self.box1_var.set("作品名")
        self.box1_entry.config(foreground='gray')
        
        # 清空框2
        self.box2_var.set("")
        self.box2_var.set("集数/特征")
        self.box2_entry.config(foreground='gray')
        
        # 清空框3
        self.box3_var.set("")
        self.box3_var.set("标签1")
        self.box3_entry.config(foreground='gray')
        
        # 清空框4
        self.box4_var.set("")
        self.box4_var.set("标签2")
        self.box4_entry.config(foreground='gray')
        
        # 清空起始时间和结束时间
        self.start_time.set("")
        self.end_time.set("")
        
        # 重置用户修改标记和自动填充值
        self.box1_user_modified = False
        self.box2_user_modified = False
        self.box1_auto_value = ""
        self.box2_auto_value = ""
        
        # 添加状态消息
        self.add_status_message("已清空命名框和时间")
    
    def setup_shortcuts(self):
        """设置快捷键"""
        self.root.bind('<Control-q>', lambda event: self.cut_video())
        self.root.bind('<Control-Q>', lambda event: self.cut_video())
    
    def show_text_menu(self, event):
        """显示文本框右键菜单"""
        try:
            menu = tk.Menu(self.root, tearoff=0)
            menu.add_command(label="复制", command=self.copy_text)
            menu.add_command(label="清空", command=self.clear_status)
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
    
    def copy_text(self):
        """复制选中的文本"""
        try:
            selected = self.status_text.get(tk.SEL_FIRST, tk.SEL_LAST)
            self.root.clipboard_clear()
            self.root.clipboard_append(selected)
        except:
            content = self.status_text.get(1.0, tk.END)
            if content.strip():
                self.root.clipboard_clear()
                self.root.clipboard_append(content)
    
    def clear_status(self):
        """清空状态日志"""
        self.status_text.config(state='normal')
        self.status_text.delete(1.0, tk.END)
        self.status_text.config(state='disabled')
        self.add_status_message("日志已清空")
    
    def add_status_message(self, message, msg_type="info"):
        """向状态文本框添加消息，倒序显示"""
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        
        if msg_type == "error":
            tag_color = "red"
            prefix = "[错误]"
        elif msg_type == "cut_success":  # 新增：截取视频成功类型
            tag_color = "green"
            prefix = "[成功]"
        elif msg_type == "success":
            tag_color = "#2E86C1"  # 保持蓝色
            prefix = "[成功]"
        else:
            tag_color = "#333333"
            prefix = "[信息]"
        
        self.status_text.config(state='normal')
        
        full_message = f"{timestamp} {prefix} {message}\n"
        self.status_text.insert("1.0", full_message)
        
        start_pos = "1.0"
        end_pos = "2.0" if self.status_text.get("2.0") != "" else "end-1c"
        
        tag_name = f"color_{msg_type}_{int(time.time() * 1000)}"
        self.status_text.tag_add(tag_name, start_pos, end_pos)
        self.status_text.tag_config(tag_name, foreground=tag_color)
        
        self.status_text.see("1.0")
        self.status_text.config(state='disabled')
        
        self.status_history.insert(0, full_message)
        
        if len(self.status_history) > 100:
            self.status_history = self.status_history[:100]
    
    def setup_drag_drop(self):
        """设置拖放功能"""
        try:
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind('<<Drop>>', self.on_drop)
        except Exception as e:
            self.add_status_message(f"拖放设置失败: {e}", "error")
    
    def on_drop(self, event):
        """处理拖放事件"""
        files = event.data
        if files:
            file_list = self.root.tk.splitlist(files)
            if file_list:
                file_path = file_list[0]
                
                video_extensions = ['.mp4', '.avi', '.mkv', '.mov', '.wmv', '.flv', 
                                '.m4v', '.webm', '.mpg','.mpeg', '.ts', '.rmvb', '.3gp']
                ext = os.path.splitext(file_path)[1].lower()
                
                if ext in video_extensions and os.path.exists(file_path):
                    self.video_path.set(file_path)
                    
                    # 根据用户修改状态决定是否自动填充
                    need_parse_box1 = not self.box1_user_modified or self.box1_var.get() == "作品名"
                    need_parse_box2 = not self.box2_user_modified or self.box2_var.get() == "集数/特征"
                    
                    # 只有在需要时才解析文件名
                    if need_parse_box1 or need_parse_box2:
                        self.parse_and_fill_filename(file_path, need_parse_box1, need_parse_box2)
                    else:
                        self.add_status_message(f"已加载视频: {os.path.basename(file_path)} (命名框已手动锁定)", "success")
                    
                    if not self.output_folder.get():
                        self.auto_set_output_folder(file_path)
                    
                    if need_parse_box1 or need_parse_box2:
                        self.add_status_message(f"已加载视频: {os.path.basename(file_path)}", "success")
                else:
                    self.add_status_message("错误: 不是有效的视频文件", "error")
    
    def _parse_episode_info(self, filename):
        """
        解析剧集信息（移植自 VideoNameParser）
        
        优先级：
        1. guessit 解析
        2. 正则回退链：
           - SxxExx / Season / Episode
           - OP/ED/NCOP/NCED
           - OVA/OAD/SP/Special
           - Movie/Film
           - PV/MV/Trailer/CM
           - 独立数字
           - 保底 PV+时间戳
        """
        # ========== 第零优先级：OP/ED 完整检测（优先于 guessit） ==========
        
        oped_result = None
        
        # ① S数字+OP/ED 紧凑格式，带数字+可选字母后缀（如 S2OP1A → S02OP1A, S1NCED2 → S01NCED2）
        s_oped = re.search(r'(?<![A-Za-z])S(\d+)((?:NC)?(?:OP|ED))(\d+[A-Za-z]*)', filename, re.IGNORECASE)
        if s_oped:
            season = int(s_oped.group(1))
            type_ = s_oped.group(2).upper()
            suffix = s_oped.group(3)
            return f"S{season:02d}{type_}{suffix}"
        
        # ① S数字+OP/ED 紧凑格式，无后缀（如 S2OP → S02OP）
        s_oped = re.search(r'(?<![A-Za-z])S(\d+)((?:NC)?(?:OP|ED))(?![A-Za-z0-9])', filename, re.IGNORECASE)
        if s_oped:
            season = int(s_oped.group(1))
            type_ = s_oped.group(2).upper()
            return f"S{season:02d}{type_}"
        
        # ② OP/ED/NCOP/NCED 带数字+可选字母后缀（如 OP1A, NCED2B）
        oped_match = re.search(r'(?<![A-Za-z])(NC)?(OP|ED)(\d+[A-Za-z]*)', filename, re.IGNORECASE)
        if oped_match:
            nc = (oped_match.group(1) or '').upper()
            type_ = oped_match.group(2).upper()
            suffix = oped_match.group(3)
            oped_result = f"{nc}{type_}{suffix}"
        
        # ③ 纯 OP/ED/NCOP/NCED（无后缀）
        if not oped_result:
            oped_match = re.search(r'(?<![A-Za-z])(NC)?(OP|ED)(?![A-Za-z0-9])', filename, re.IGNORECASE)
            if oped_match:
                nc = (oped_match.group(1) or '').upper()
                type_ = oped_match.group(2).upper()
                oped_result = f"{nc}{type_}"
        
        # ④ Opening/Ending 全拼
        if not oped_result:
            if re.search(r'\bOpening\b', filename, re.IGNORECASE):
                oped_result = "OP"
            elif re.search(r'\bEnding\b', filename, re.IGNORECASE):
                oped_result = "ED"
        
        # 如果检测到 OP/ED，尝试拼接 season 信息
        if oped_result:
            season_match = re.search(r'(?:S|Season)[\s_\-]*(\d+)', filename, re.IGNORECASE)
            if season_match:
                season = int(season_match.group(1))
                return f"S{season:02d}{oped_result}"
            return oped_result
        
        # ========== 第一优先级：guessit ==========
        try:
            guess = guessit(filename)
            season = guess.get('season')
            episode = guess.get('episode')
            
            # 处理列表情况
            if isinstance(season, list):
                season = season[0]
            if isinstance(episode, list):
                episode = episode[0]
            
            if season is not None and episode is not None:
                return f"S{int(season):02d}E{int(episode):02d}"
            elif episode is not None:
                # 支持小数集数
                if isinstance(episode, float):
                    return f"E{episode}"
                return f"E{int(episode):02d}"
            
        except Exception:
            pass
        
        # ========== 第二优先级：正则回退链 ==========
        
        # ① 标准剧集：SxxExx / Season / Episode
        season_match = re.search(r'(?:S|Season)[\s_\-]*(\d+)', filename, re.IGNORECASE)
        ep_match = re.search(r'(?:E|EP|Episode)[\s_\-]*(\d+)', filename, re.IGNORECASE)
        
        if season_match and ep_match:
            return f"S{int(season_match.group(1)):02d}E{int(ep_match.group(1)):02d}"
        if ep_match:
            return f"E{int(ep_match.group(1)):02d}"
        
        # ①b 小数集数（如 "- 12.5" → E12.5）
        decimal_ep = re.search(r'(?:^|[\s\-])(\d+\.\d+)(?:$|[\s\-])', filename)
        if decimal_ep:
            ep_val = decimal_ep.group(1)
            if season_match:
                return f"S{int(season_match.group(1)):02d}E{ep_val}"
            return f"E{ep_val}"
        
        # ①c S数字 [数字] 格式（如 S3 [01] → S03E01）
        s_bracket = re.search(r'[Ss](\d+)\s*\[(\d+)\]', filename)
        if s_bracket:
            return f"S{int(s_bracket.group(1)):02d}E{int(s_bracket.group(2)):02d}"
        
        # ①d S数字 分隔符 数字 格式（如 S1 - 01, S1_01 → S01E01）
        s_sep_ep = re.search(r'[Ss](\d+)[\s_\-]+(\d+)', filename)
        if s_sep_ep:
            ep_num = int(s_sep_ep.group(2))
            if ep_num not in self.EXCLUDED_NUMBERS and ep_num < 500:
                return f"S{int(s_sep_ep.group(1)):02d}E{ep_num:02d}"
        
        # ② OVA/OAD/SP/Special
        special = re.search(r'\b(OVA|OAD|SP|Special)[\s_\-]*(\d*)\b', filename, re.IGNORECASE)
        if special:
            type_ = "SP" if special.group(1).upper() == "SPECIAL" else special.group(1).upper()
            num = special.group(2) or ''
            return f"{type_}{num}"
        
        # ④ Movie/Film
        movie = re.search(r'\b(Movie|Film)[\s_\-]*(\d*)\b', filename, re.IGNORECASE)
        if movie:
            num = movie.group(2) or ''
            return f"Movie{num}"
        
        # ⑤ Music Video / PV/MV/Trailer/Preview/CM（PV/MV 类型加时间戳）
        music_video = re.search(r'\bMusic[\s_\-]*Video[\s_\-]*(\d*)\b', filename, re.IGNORECASE)
        if music_video:
            num = music_video.group(1) or ''
            if num:
                return f"MV{num}"
            return f"MV{datetime.datetime.now().strftime('%Y%m%d%H%M')}"
        
        pv = re.search(r'\b(PV|MV|Trailer|Preview|CM)(\d*)\b', filename, re.IGNORECASE)
        if pv:
            type_ = pv.group(1).upper()
            if type_ in ["TRAILER", "PREVIEW", "CM"]:
                type_ = "PV"
            if type_ in ["PV", "MV"]:
                return f"{type_}{datetime.datetime.now().strftime('%Y%m%d%H%M')}"
        
        # ⑥ 独立数字（如 "- 05", "[01]"）
        standalone = re.search(r'[\s\-_\[]+(\d{1,3})(?:[\s\-_\.\]\)]|$)', filename)
        if standalone:
            num = int(standalone.group(1))
            if num not in self.EXCLUDED_NUMBERS and num < 500:
                return f"E{num:02d}"
        
        # ⑦ 保底：PV+时间戳
        return f"PV{datetime.datetime.now().strftime('%Y%m%d%H%M')}"
    
    def _parse_title(self, filename, episode_str):
        """
        解析剧名（移植自 VideoNameParser）
        
        优先级：
        1. 特殊括号提取（《》『』""）
        2. guessit.title
        3. 正则清理文件名
        """
        # ========== 第一优先级：特殊括号 ==========
        special_title = self.extract_title_with_special_brackets(filename)
        if special_title:
            return special_title
        
        # ========== 第二优先级：guessit ==========
        title = None
        try:
            guess = guessit(filename)
            guessit_title = guess.get('title')
            if guessit_title and isinstance(guessit_title, str):
                title = guessit_title
        except Exception:
            pass
        
        # ========== 第三优先级：清理文件名 ==========
        if not title:
            title = filename
        
        # 移除方括号内容（如 [Judas], [1080p]）
        title = re.sub(r'\[.*?\]', '', title).strip()
        
        # 移除剧集信息
        title = re.sub(r'[\s\-_]*\bS\d+E\d+(?:v\d+)?\b', '', title, flags=re.IGNORECASE).strip()
        title = re.sub(r'[\s\-_]*\bS[\s_\-]*\d+\b', '', title, flags=re.IGNORECASE).strip()
        title = re.sub(r'[\s\-_]*\bE[\s_\-]*\d+\b', '', title, flags=re.IGNORECASE).strip()
        title = re.sub(r'[\s\-_]*\bEP[\s_\-]*\d+\b', '', title, flags=re.IGNORECASE).strip()
        title = re.sub(r'[\s\-_]*\bSeason[\s_\-]*\d+\b', '', title, flags=re.IGNORECASE).strip()
        title = re.sub(r'[\s\-_]*\bEpisode[\s_\-]*\d+\b', '', title, flags=re.IGNORECASE).strip()
        # 移除 OP/ED/NCOP/NCED
        title = re.sub(r'[\s\-_]*\b(?:NC)?(?:OP|ED)\d*\b', '', title, flags=re.IGNORECASE).strip()
        # 移除 Opening/Ending
        title = re.sub(r'[\s\-_]*\bOpening\b[\s\-_]*\bTheme\b', '', title, flags=re.IGNORECASE).strip()
        title = re.sub(r'[\s\-_]*\bEnding\b[\s\-_]*\bTheme\b', '', title, flags=re.IGNORECASE).strip()
        title = re.sub(r'[\s\-_]*\bOpening\b', '', title, flags=re.IGNORECASE).strip()
        title = re.sub(r'[\s\-_]*\bEnding\b', '', title, flags=re.IGNORECASE).strip()
        # 移除 OVA/OAD/SP/Special
        title = re.sub(r'[\s\-_]*\bSpecial[\s_\-]*\d*\b', '', title, flags=re.IGNORECASE).strip()
        title = re.sub(r'[\s\-_]*\b(?:OVA|OAD|SP)[\s_\-]*\d*\b', '', title, flags=re.IGNORECASE).strip()
        # 移除 Film
        title = re.sub(r'[\s\-_]*\bFilm[\s_\-]*\d*\b', '', title, flags=re.IGNORECASE).strip()
        # 移除 PV/MV/Trailer/CM
        title = re.sub(r'[\s\-_]*\b(?:PV|MV|Trailer|Preview|CM)\d*\b', '', title, flags=re.IGNORECASE).strip()
        # 移除独立数字
        title = re.sub(r'[\s\-_]+\d{1,3}(?=[\s\-_\.]|$)', '', title).strip()
        
        # 移除编码信息
        title = re.sub(r'\b(?:x26[45]|HEVC|H\.?264|AVC|10bit|Hi10P)\b', '', title, flags=re.IGNORECASE).strip()
        title = re.sub(r'\b(?:FLAC|AAC|AC3|DTS|MP3|Opus)\b', '', title, flags=re.IGNORECASE).strip()
        title = re.sub(r'\b(?:1080p|720p|480p|2160p|4K|BD|BluRay|WEB-DL|HDR)\b', '', title, flags=re.IGNORECASE).strip()
        
        # 移除年份
        title = re.sub(r'\s*[\(\[]\d{4}[\)\]]', '', title).strip()
        
        # 清理多余的分隔符
        title = re.sub(r'[\s\-_]+', ' ', title).strip()
        title = re.sub(r'^[\s\-_]+|[\s\-_]+$', '', title).strip()
        
        if not title:
            title = filename
        
        return title
    
    def parse_and_fill_filename(self, file_path, parse_box1=True, parse_box2=True):
        """解析文件名并自动填充命名框，根据参数决定填充哪些框"""
        if not parse_box1 and not parse_box2:
            return
            
        filename = os.path.basename(file_path)
        filename_without_ext = os.path.splitext(filename)[0]
        
        # 使用新的解析方法
        box2_value = ""
        box1_value = ""
        
        if parse_box2:
            box2_value = self._parse_episode_info(filename_without_ext)
        
        if parse_box1:
            box1_value = self._parse_title(filename_without_ext, box2_value)
        
        # 填充 UI
        if parse_box2 and box2_value:
            self.box2_var.set(box2_value)
            self.box2_entry.config(foreground='blue')
            self.box2_auto_value = box2_value
            self.box2_user_modified = False
        
        if parse_box1 and box1_value:
            self.box1_var.set(box1_value)
            self.box1_entry.config(foreground='blue')
            self.box1_auto_value = box1_value
            self.box1_user_modified = False
    
    def extract_title_with_special_brackets(self, filename):
        """提取特殊括号内的剧名"""
        special_bracket_patterns = [
            r'^"(.+?)"',
            r'^《(.+?)》',
            r'^『(.+?)』',
        ]
        
        for pattern in special_bracket_patterns:
            match = re.search(pattern, filename)
            if match:
                return match.group(1)
        
        return None
    
    def auto_set_output_folder(self, input_path):
        """自动设置输出文件夹"""
        if input_path:
            dir_name = os.path.dirname(input_path)
            self.output_folder.set(dir_name)
    
    def format_time_entry(self, time_var):
        """格式化时间输入，支持数字简写（前台保持用户输入，后台自动计算）"""
        time_str = time_var.get().strip()
        
        if not time_str:
            return time_str
            
        # 如果已经是标准格式，直接返回
        if re.match(r'^\d{2}:\d{2}:\d{2}$', time_str):
            return time_str
        
        # 后台自动计算为HH:MM:SS格式，但不在前台显示（用户继续看到原始数字）
        # 只返回计算后的值供后台使用，不修改UI显示
        digits = re.sub(r'\D', '', time_str)
        
        if not digits:
            return "00:00:00"
        
        if len(digits) == 1:
            seconds = int(digits)
            formatted = f"00:00:{seconds:02d}"
        elif len(digits) == 2:
            seconds = int(digits)
            formatted = f"00:00:{seconds:02d}"
        elif len(digits) == 3:
            minutes = int(digits[0])
            seconds = int(digits[1:])
            formatted = f"00:{minutes:02d}:{seconds:02d}"
        elif len(digits) == 4:
            minutes = int(digits[:2])
            seconds = int(digits[2:])
            formatted = f"00:{minutes:02d}:{seconds:02d}"
        elif len(digits) == 5:
            hours = int(digits[0])
            minutes = int(digits[1:3])
            seconds = int(digits[3:])
            formatted = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        elif len(digits) >= 6:
            hours = int(digits[:2])
            minutes = int(digits[2:4])
            seconds = int(digits[4:6])
            formatted = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        else:
            formatted = "00:00:00"
        
        return formatted
    
    def get_formatted_time_for_backend(self, time_str):
        """获取格式化后的时间（用于后台处理）"""
        time_var = tk.StringVar(value=time_str)
        formatted = self.format_time_entry(time_var)
        return formatted
    
    def validate_time_format(self, time_str):
        """验证时间格式，支持数字简写，后台自动转换为HH:MM:SS格式"""
        formatted_time = self.get_formatted_time_for_backend(time_str)
        
        pattern = r'^\d{2}:\d{2}:\d{2}$'
        if not re.match(pattern, formatted_time):
            return False
        
        parts = formatted_time.split(':')
        hours, minutes, seconds = map(int, parts)
        
        if hours < 0 or hours > 23:
            return False
        if minutes < 0 or minutes > 59:
            return False
        if seconds < 0 or seconds > 59:
            return False
            
        return True
    
    def time_to_seconds(self, time_str):
        """将用户输入的时间（数字简写或HH:MM:SS格式）转换为秒数"""
        formatted_time = self.get_formatted_time_for_backend(time_str)
        parts = formatted_time.split(':')
        hours, minutes, seconds = map(int, parts)
        return hours * 3600 + minutes * 60 + seconds
    
    def format_time_for_filename(self, time_str):
        """格式化时间用于文件名"""
        if not time_str:
            return ""
        
        formatted_time = self.get_formatted_time_for_backend(time_str)
        
        parts = formatted_time.split(':')
        if len(parts) != 3:
            return ""
        
        hours, minutes, seconds = map(int, parts)
        
        if hours > 0:
            return f"{hours}{minutes:02d}{seconds:02d}"
        elif minutes > 0:
            return f"{minutes}{seconds:02d}"
        else:
            return f"{seconds}"
    
    def expand_abbreviations(self, text):
        """展开缩写，同时支持中文逗号和英文逗号"""
        if not text or text in ["标签1", "标签2"]:
            return ""
        
        parts = []
        items = re.split(r'[，,]', text)
        
        for item in items:
            item = item.strip()
            if not item:
                continue
            if item in self.abbreviations:
                parts.append(self.abbreviations[item])
            else:
                parts.append(item)
        
        return '_'.join(parts)
    
    def browse_output_folder(self):
        """选择输出文件夹"""
        initial_dir = self.output_folder.get() if self.output_folder.get() else "."
        
        folder_path = filedialog.askdirectory(
            title="选择输出文件夹",
            initialdir=initial_dir
        )
        if folder_path:
            self.output_folder.set(folder_path)
            self.add_status_message(f"输出文件夹已设置为: {folder_path}", "info")
    
    def check_ffmpeg(self):
        self.ffmpeg = None
        exe = find_ffmpeg(self.allow_bundled_ffmpeg)
        if not exe:
            self.add_status_message("未找到 FFmpeg，请将其所在目录加入 PATH 后重新打开工具。", "error")
            return False
        try:
            subprocess.run([exe, "-version"], capture_output=True, check=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError) as exc:
            self.add_status_message(f"无法运行 FFmpeg：{exe}（{exc}）", "error")
            return False
        self.ffmpeg = exe
        self.add_status_message(f"使用 FFmpeg：{exe}", "success")
        return True
    
    def generate_output_filename(self, start_time_str):
        """生成输出文件名"""
        input_path = self.video_path.get()
        if not input_path:
            return ""
        
        ext = os.path.splitext(input_path)[1]
        
        box1 = self.box1_var.get().strip()
        if box1 == "作品名":
            box1 = ""
        
        box2 = self.box2_var.get().strip()
        if box2 == "集数/特征":
            box2 = ""
        
        box3 = self.expand_abbreviations(self.box3_var.get().strip())
        box4 = self.expand_abbreviations(self.box4_var.get().strip())
        
        start_time_clean = self.format_time_for_filename(start_time_str)
        
        parts = []
        if box1:
            parts.append(box1)
        if box2:
            parts.append(box2)
        if box3:
            parts.append(box3)
        if box4:
            parts.append(box4)
        
        parts.append(start_time_clean)
        
        filename = "_".join(parts)
        filename = re.sub(r'[<>:"/\\|?*]', '', filename)
        
        return f"{filename}{ext}"
    
    def cut_video(self, event=None):
        """截取视频片段"""
        video_path = self.video_path.get()
            
        if not video_path:
            self.add_status_message("错误: 请拖入视频文件", "error")
            return
            
        if not os.path.exists(video_path):
            self.add_status_message("错误: 视频文件不存在", "error")
            return
            
        output_folder = self.output_folder.get()
        if not output_folder:
            self.add_status_message("错误: 请选择输出文件夹", "error")
            return
        
        # 验证时间格式
        if not self.start_time.get():
            self.add_status_message("错误: 请输入起始时间", "error")
            return
            
        if not self.end_time.get():
            self.add_status_message("错误: 请输入结束时间", "error")
            return
        
        # 使用后台格式化时间进行验证
        try:
            if not self.validate_time_format(self.start_time.get()):
                self.add_status_message("错误: 起始时间格式不正确", "error")
                return
                
            if not self.validate_time_format(self.end_time.get()):
                self.add_status_message("错误: 结束时间格式不正确", "error")
                return
        except Exception as e:
            self.add_status_message(f"错误: 时间格式错误 - {str(e)}", "error")
            return
        
        try:
            start_seconds = self.time_to_seconds(self.start_time.get())
            end_seconds = self.time_to_seconds(self.end_time.get())
            
            if start_seconds >= end_seconds:
                self.add_status_message("错误: 起始时间必须小于结束时间", "error")
                return
            
            duration = end_seconds - start_seconds + 1
            
            output_filename = self.generate_output_filename(self.start_time.get())
            if not output_filename:
                self.add_status_message("错误: 无法生成输出文件名", "error")
                return
            
            output_path = os.path.join(output_folder, output_filename)
            
            # 使用后台格式化后的时间
            start_formatted = self.get_formatted_time_for_backend(self.start_time.get())
            
            if not self.ffmpeg and not self.check_ffmpeg():
                return
            cmd = [
                self.ffmpeg,
                '-ss', start_formatted,
                '-i', video_path,
                '-t', str(duration),
                '-c', 'copy',
                '-avoid_negative_ts', 'make_zero',
                '-y',
                output_path
            ]
            
            self.add_status_message(f"开始截取视频片段: {os.path.basename(video_path)}", "info")
            self.add_status_message(f"时间范围: {start_formatted} - {self.get_formatted_time_for_backend(self.end_time.get())}", "info")
            self.add_status_message(f"输出文件: {output_filename}", "info")
            
            thread = threading.Thread(target=self._process_video, args=(cmd, output_path, video_path))
            thread.daemon = True
            thread.start()
            
        except Exception as e:
            self.add_status_message(f"错误: {str(e)}", "error")
    
    def _process_video(self, cmd, output_path, video_path):
        """处理视频的函数"""
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                                    errors='replace', creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if result.returncode:
                detail = result.stderr.strip().splitlines()
                message = detail[-1] if detail else f"退出码 {result.returncode}"
                self.root.after(0, lambda: self.add_status_message(f"FFmpeg 截取失败：{message}", "error"))
                return
            
            if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
                file_size = os.path.getsize(output_path) / (1024 * 1024)
                # 使用 cut_success 类型，显示为绿色
                self.root.after(0, lambda: self.add_status_message(
                    f"视频截取成功: {os.path.basename(output_path)} ({file_size:.2f}MB)", "cut_success"))
            else:
                if os.path.exists(output_path):
                    try:
                        os.remove(output_path)
                    except:
                        pass
                self.root.after(0, lambda: self.add_status_message("错误: 输出文件创建失败", "error"))
                
        except subprocess.CalledProcessError as e:
            if os.path.exists(output_path):
                try:
                    os.remove(output_path)
                except:
                    pass
            
            error_msg = e.stderr if e.stderr else str(e)
            if "Invalid data found" in error_msg:
                error_display = "无效的视频文件或格式不支持"
            elif "Permission denied" in error_msg:
                error_display = "权限被拒绝，无法写入文件"
            elif "No such file or directory" in error_msg:
                error_display = "文件或目录不存在"
            else:
                error_display = "视频截取失败，请检查输入参数"
            
            self.root.after(0, lambda: self.add_status_message(f"错误: {error_display}", "error"))
            
        except Exception as e:
            if os.path.exists(output_path):
                try:
                    os.remove(output_path)
                except:
                    pass
            
            self.root.after(0, lambda: self.add_status_message(f"错误: {str(e)}", "error"))

def main():
    root = TkinterDnD.Tk()
    app = SimpleVideoCutter(root)
    root.mainloop()

if __name__ == "__main__":
    main()
