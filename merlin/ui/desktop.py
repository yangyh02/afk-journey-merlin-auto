"""Merlin desktop shell. The scheduler owns the active run, the UI edits the next queue."""

import tkinter as tk
import threading
import webbrowser
import update_aja
from queue import SimpleQueue
from tkinter import filedialog, messagebox, ttk

from PIL import ImageTk

from merlin.device import detect, capture
from merlin.screen import supported
from merlin.mumu import instances, running_serial
from merlin.scheduler import ACTIVE, Scheduler, queue_keys, with_queue
from merlin.ui.ornaments import (
    option_block,
    Cover,
    heading,
    entry,
    install_styles,
    toggle,
)
from merlin.ui.task_board import TaskBoard
from merlin.ui.task_settings import TaskSettings
from merlin.ui.support import SupportPage
from merlin.ui.theme import (
    BRASS,
    FONT,
    GOLD,
    GREEN,
    INK,
    LINE,
    CARD,
    MUTED,
    NAV,
    PAPER,
    SERIF,
    TINT,
    AMBER,
    Banner,
    button,
    compass,
    glyph,
    label,
    night_forest,
    panel,
)


class Desktop(tk.Tk):
    def __init__(self, skin=AMBER):
        self.skin = skin
        super().__init__()
        self.title("AJA  ·  启程助手")
        self.geometry(
            f"{min(1320, self.winfo_screenwidth() - 48)}x{min(870, self.winfo_screenheight() - 82)}"
        )
        self.minsize(990, 630)
        self.configure(bg=PAPER)
        install_styles(self)
        self.scheduler = Scheduler()
        self.pages = {}
        self.buttons = {}
        self.current = None
        self.last_logs = None
        self.last_active = None
        self.expanded = False
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Control-s>", self.save_current)
        self.logo = ImageTk.PhotoImage(compass(56))
        self.iconphoto(True, self.logo)
        self.sidebar = tk.Frame(self, bg=NAV, width=200)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        self.landscape = ImageTk.PhotoImage(night_forest())
        tk.Label(self.sidebar, image=self.landscape, bd=0).place(
            x=0, rely=1, anchor="sw"
        )
        brand = tk.Frame(self.sidebar, bg=NAV)
        brand.pack(fill="x", pady=(23, 20))
        tk.Label(brand, image=self.logo, bd=0, bg=NAV).pack(side="left", padx=(17, 5))
        wordmark = tk.Frame(brand, bg=NAV)
        wordmark.pack(side="left")
        tk.Label(
            wordmark,
            text="AJA",
            font=(SERIF, -31, "bold"),
            fg="#ffe4af",
            bg=NAV,
            bd=0,
        ).pack(anchor="w")
        label(wordmark, "启  程  助  手", 9, "#e8bd86").pack(anchor="w", padx=3)
        rule = tk.Canvas(
            self.sidebar, width=162, height=10, bd=0, highlightthickness=0, bg=NAV
        )
        rule.pack(pady=(0, 17))
        rule.create_line(0, 5, 162, 5, fill="#906043")
        rule.create_polygon(74, 5, 81, 1, 88, 5, 81, 9, fill=BRASS)

        for x in (8, 64, 98, 154):
            rule.create_polygon(x - 3, 5, x, 2, x + 3, 5, x, 8, fill=BRASS)
        self.body = tk.Frame(self, bg=PAPER)
        self.body.pack(fill="both", expand=True)
        self.nav("任务调度", "\ue80f")
        self.nav("任务设置", "\ue9e9")
        self.nav("设备设置", "\ue7f8")
        links = tk.Frame(self.sidebar, bg="#321b1a", padx=10, pady=6)
        links.pack(side="bottom", fill="x")
        self.nav("反馈", "\ue939", links, compact=True)
        self.nav("赞助", "\ueb51", links, compact=True)
        self.home()
        self.params = TaskSettings(
            self.body, self.scheduler, lambda: self.show("任务调度")
        )
        self.pages["任务设置"] = self.params
        self.devices()
        self.show("任务调度")
        self.refresh()

    def save_current(self, event=None):
        if self.current == "任务设置":
            self.params.save()

    def report_callback_exception(self, exc, value, tb):
        messagebox.showerror("操作失败", str(value), parent=self)

    def nav(self, name, icon, parent=None, *, compact=False):
        row = tk.Frame(
            parent or self.sidebar,
            bg=NAV,
            cursor="hand2",
            height=39 if compact else 47,
            width=1,
        )
        if compact:
            row.pack(side="left", fill="x", expand=True, padx=2)
        else:
            row.pack(fill="x", padx=13, pady=3)
        row.pack_propagate(False)
        marker = tk.Frame(row, width=3, bg=NAV)
        marker.pack(side="left", fill="y", pady=9)
        pict = glyph(row, icon, size=16 if compact else 18)
        pict.pack(side="left", padx=(11, 7) if compact else (18, 13))
        title = label(row, name, 10 if compact else 11, bold=True)
        title.pack(side="left")
        self.buttons[name] = (row, marker, pict, title)
        for widget in self.buttons[name]:
            widget.bind("<Button-1>", lambda _, key=name: self.select_page(key))
            widget.bind("<Enter>", lambda _, key=name: self.nav_style(key, True))
            widget.bind("<Leave>", lambda _, key=name: self.nav_style(key))

    def nav_style(self, name, hover=False):
        row, marker, pict, title = self.buttons[name]
        selected = self.current == name
        bg = "#864631" if selected else "#613329" if hover else row.master["bg"]
        row.configure(bg=bg)
        marker.configure(bg=BRASS if selected else bg)
        pict.configure(bg=bg, fg=BRASS if selected else "#dea86b")
        title.configure(bg=bg, fg="#fff2d4" if selected else "#f3d8b5")

    def select_page(self, name):
        if name == "任务设置":
            self.params.browse(self.params.category)
        self.show(name)

    def show(self, name):
        if name not in self.buttons:
            return
        if self.current == name:
            return
        if self.current:
            old = self.pages[self.current]
            old.pack_forget()
        if name not in self.pages and name in ("反馈", "赞助"):
            self.pages[name] = SupportPage(
                self.body, name, lambda: self.show("任务调度")
            )
        self.current = name
        self.pages[name].pack(fill="both", expand=True)
        for key in self.buttons:
            self.nav_style(key)

    def open_settings(self, key):
        self.params.show(key)
        self.show("任务设置")

    def home(self):
        p = self.skin
        page = tk.Frame(self.body, bg=p.paper, padx=20, pady=15)
        self.pages["任务调度"] = page
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, minsize=306, weight=2)
        page.rowconfigure(2, minsize=174, weight=1)
        header = Banner(page, p)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 15))
        self.stop = button(header, "停止", lambda: self.scheduler.command("stop"))
        self.stop.configure(bg=p.bar, fg=p.ink)
        self.stop.pack(side="right", padx=(9, 18))
        self.start = button(header, "▶   启动任务", self.primary, True)
        self.start.configure(
            bg="#f4d393", fg="#392b16", activebackground="#ffdfaa", activeforeground=INK
        )
        self.start.pack(side="right")
        heading = tk.Frame(header, bg=p.header)
        heading.pack(anchor="w", padx=20, pady=(12, 5))
        label(heading, "任务调度", 18, "#fff5d8", bold=True).pack(side="left")
        self.badge = label(heading, "", 10, p.accent, True)
        self.badge.configure(bg=TINT, padx=10, pady=4)
        self.badge.pack(side="left", padx=13)
        self.current_mode = label(heading, "", 11, BRASS, True)
        self.current_mode.pack(side="left")
        self.metrics = label(header, "", 10, "#f0eada", anchor="w")
        self.metrics.pack(anchor="w", padx=20)

        self.board = TaskBoard(page, self.change_queue, self.open_settings, p)
        self.board.grid(row=1, column=0, sticky="nsew")
        self.records = panel(page, padx=17, pady=10)
        self.records.configure(bg=p.card, highlightbackground=p.line)
        self.records.grid(row=2, column=0, sticky="nsew", pady=(14, 0))
        bar = tk.Frame(self.records, bg=p.card)
        bar.pack(fill="x", pady=(0, 7))
        glyph(bar, "\ue81c", GOLD, 17).pack(side="left", padx=(0, 8))
        label(bar, "运行记录", 12, p.ink, bold=True).pack(side="left")
        self.expand_button = button(bar, "展开", self.expand_logs, compact=True)
        self.expand_button.pack(side="right")
        button(bar, "清空", lambda: self.scheduler.command("clear"), compact=True).pack(
            side="right", padx=8
        )
        self.hint = label(bar, "", 9, GOLD, anchor="w")
        self.hint.pack(side="left", padx=14, fill="x", expand=True)
        for b in bar.winfo_children():
            if isinstance(b, tk.Button):
                b.configure(bg=p.bar, fg=p.ink)
        tk.Frame(self.records, bg=p.line, height=1).pack(fill="x", pady=(0, 6))
        if not self.scheduler.settings.get("roster_tip_seen"):
            self.tip = tk.Frame(self.records, bg=p.tint)
            self.tip.pack(fill="x", pady=(0, 5))
            label(
                self.tip,
                "默认全体高练度。在「任务设置 → 角色管理」手动修改，或添加「角色识别」自动更新。",
                9,
                p.ink,
            ).pack(side="left", padx=8)
            self.tip_close = button(self.tip, "知道了", self.dismiss_tip, compact=True)
            self.tip_close.pack(side="right")
        self.logs = tk.Text(
            self.records,
            width=20,
            height=3,
            bg=p.card,
            relief="flat",
            wrap="word",
            font=(FONT, -14),
            fg=p.ink,
            spacing3=6,
            state="disabled",
            highlightthickness=0,
        )
        scroll = ttk.Scrollbar(
            self.records, command=self.logs.yview, style="Aja.Vertical.TScrollbar"
        )
        scroll.pack(side="right", fill="y")
        self.logs.configure(yscrollcommand=scroll.set)
        self.logs.pack(fill="both", expand=True)
        self.logs.tag_configure("time", foreground=p.muted, font=("Consolas", -14))
        self.logs.tag_configure("error", foreground="#b44e36")
        self.logs.tag_configure("action", foreground=p.accent)

    def dismiss_tip(self):
        self.scheduler.command(
            "save", dict(self.scheduler.settings, roster_tip_seen=True)
        )
        self.tip.destroy()
        self.tip = None

    def expand_logs(self):
        page = self.pages["任务调度"]
        self.expanded = not self.expanded
        if self.expanded:
            self.board.grid_remove()
        else:
            self.board.grid()
        page.rowconfigure(
            1, minsize=0 if self.expanded else 306, weight=0 if self.expanded else 2
        )
        self.expand_button.configure(text="收起" if self.expanded else "展开")

    def change_queue(self, keys):
        self.scheduler.command("save", with_queue(self.scheduler.settings, keys))
        self.render(self.scheduler.snapshot())

    def devices(self):
        page = tk.Frame(self.body, bg=PAPER, padx=20, pady=15)
        self.pages["设备设置"] = page
        heading(
            page,
            "设备设置",
            "首次使用可查看「连接指南」，按步骤连接 MuMu 模拟器",
            lambda: self.show("任务调度"),
        )
        body = tk.Frame(page, bg=PAPER)
        body.pack(fill="both", expand=True)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=3, uniform="part")
        body.columnconfigure(1, weight=7, uniform="part")
        Cover(
            body, "设备设置", "MuMu 模拟器", "竖屏  ·  推荐 720 × 1280", portrait=True
        ).grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        card = panel(body, padx=20, pady=18)
        card.grid(row=0, column=1, sticky="nsew")
        self.device_card = card
        title_bar = tk.Frame(card, bg=CARD)
        title_bar.pack(fill="x", pady=(0, 9))
        label(title_bar, "连接设置", 14, INK, True).pack(side="left")
        self.update_btn = button(
            title_bar, "检查更新", self.check_updates, compact=True
        )
        self.update_btn.pack(side="right")
        self.guide_button = button(
            title_bar, "连接指南", self.show_device_guide, compact=True
        )
        self.guide_button.pack(side="right", padx=(0, 8))
        self.guide_button.configure(bg=GREEN, fg=CARD)
        self.updating = False
        version = (update_aja.installed() or {}).get("version", "源码版")
        label(title_bar, f"AJA  {version}", 9, MUTED).pack(side="right", padx=10)
        tk.Frame(card, bg=LINE, height=2).pack(fill="x")
        self.adb = tk.StringVar(value=self.scheduler.settings["adb"])
        self.serial = tk.StringVar(value=self.scheduler.settings["serial"])
        self.mumu_index = self.scheduler.settings["mumu_index"]
        self.auto_launch = tk.BooleanVar(value=self.scheduler.settings["auto_launch"])
        self.device_inputs = []
        for title, value, hint, name, callback in [
            (
                "ADB 程序路径",
                self.adb,
                "选择 MuMu 安装目录下 nx_main 文件夹中的 adb.exe。",
                "选择文件",
                self.browse,
            ),
            (
                "MuMu 实例地址",
                self.serial,
                "选中安装了游戏的实例即可自动填入地址。",
                "选择实例",
                self.choose_instance,
            ),
        ]:
            block = option_block(card)
            title_row = tk.Frame(block, bg=block["bg"])
            title_row.pack(fill="x", pady=(1, 8))
            label(title_row, "◆  " + title, 11, INK, True).pack(side="left")
            row = tk.Frame(block, bg=block["bg"])
            row.pack(fill="x")
            act = button(row, name, callback, compact=True)
            if value is self.serial:
                self.instance_button = act
            act.pack(side="right", padx=(8, 0))
            field = entry(row, value)
            field.pack(fill="x", expand=True, ipady=7)
            self.device_inputs.extend([field, act])
            label(block, hint, 10, MUTED, justify="left", wraplength=430).pack(
                anchor="w", pady=(6, 1)
            )
        guide = tk.Frame(card, bg=TINT, padx=14, pady=10)
        guide.pack(fill="x", pady=(14, 0))
        self.test_device = button(guide, "测试连接", self.test_connection, compact=True)
        self.test_device.configure(bg=GREEN, fg=CARD)
        self.test_device.pack(side="right", padx=(10, 0))
        self.device_inputs.append(self.test_device)
        auto = toggle(guide, self.auto_launch, "自动启动模拟器和游戏")
        auto.pack(anchor="w")
        self.device_inputs.append(auto)
        label(
            guide,
            "测试连接前，请先在 MuMu 中打开游戏。",
            9,
            INK,
            wraplength=320,
            justify="left",
        ).pack(anchor="w", pady=(4, 0))
        footer = tk.Frame(card, bg=CARD)
        footer.pack(fill="x", pady=(15, 0))
        self.save_device = button(footer, "保存设备设置", self.apply_device, True)
        self.save_device.pack(side="right")
        self.device_inputs.append(self.save_device)
        self.device_status = label(
            footer,
            "保存后，下次启动任务时生效",
            9,
            MUTED,
            wraplength=255,
            justify="left",
        )
        self.device_status.pack(side="left")
        for var in (self.adb, self.serial):
            var.trace_add("write", lambda *_: setattr(self, "mumu_index", ""))
        for var in (self.adb, self.serial, self.auto_launch):
            var.trace_add(
                "write",
                lambda *_: self.device_status.configure(text="修改尚未保存", fg=GOLD),
            )
        self.device_guide = self.build_device_guide(body)

    def build_device_guide(self, body):
        guide = panel(body, padx=18, pady=14)
        bar = tk.Frame(guide, bg=CARD)
        bar.pack(fill="x", pady=(0, 8))
        label(bar, "首次连接 MuMu", 14, INK, True).pack(side="left")
        self.guide_back = button(
            bar, "返回设置", self.hide_device_guide, True, compact=True
        )
        self.guide_back.pack(side="right")
        tk.Frame(guide, bg=LINE, height=2).pack(fill="x")
        steps = (
            (
                "准备游戏",
                "选择竖屏，推荐 720 × 1280 或 1080 × 1920。打开中文版《剑与远征：启程》，完成更新和首次登录。",
            ),
            (
                "选择 ADB 程序",
                "点「选择文件」，在 MuMu 安装目录的 nx_main 文件夹里选 adb.exe。同一文件夹里应有 MuMuManager.exe。",
            ),
            (
                "选择游戏所在的实例",
                "点「选择实例」，按名称和编号选中装有游戏的模拟器。地址会自动填入，多开时请核对账号。",
            ),
            (
                "测试并保存",
                "保持游戏打开，点「测试连接」。连接成功后，开启「自动启动模拟器和游戏」，点「保存设备设置」。",
            ),
        )
        for number, (title, detail) in enumerate(steps, 1):
            block = option_block(guide)
            label(block, f"{number:02}   {title}", 11, GREEN, True).pack(anchor="w")
            line = label(
                block, detail, 10, INK, anchor="w", justify="left", wraplength=410
            )
            line.pack(fill="x", pady=(4, 0))
            block.bind(
                "<Configure>",
                lambda e, text=line: text.configure(wraplength=max(180, e.width - 4)),
            )
        label(guide, "下次直接启动清单即可，无需提前打开 MuMu。", 10, GREEN, True).pack(
            anchor="w", pady=(10, 0)
        )
        return guide

    def show_device_guide(self):
        self.device_card.grid_remove()
        self.device_guide.grid(row=0, column=1, sticky="nsew")
        self.guide_back.focus_set()

    def hide_device_guide(self):
        self.device_guide.grid_remove()
        self.device_card.grid()
        self.guide_button.focus_set()

    def check_updates(self):
        if self.updating:
            return
        local = update_aja.installed()
        if not local:
            webbrowser.open(update_aja.SITE)
            return
        if (update_aja.ROOT / update_aja.WORK).exists():
            messagebox.showinfo(
                "AJA 更新", "更新包已就绪，请关闭并重新打开 AJA。", parent=self
            )
            return
        self.updating = True
        results = SimpleQueue()

        def run(plan=None):
            try:
                if plan is None:
                    results.put(update_aja.check(local))
                else:
                    update_aja.stage(plan)
                    results.put("ready")
            except Exception as exc:
                results.put(exc)

        def start(plan=None):
            self.update_btn.configure(
                state="disabled", text="下载中…" if plan else "检查中…"
            )
            threading.Thread(target=run, args=(plan,), daemon=True).start()
            self.after(150, finish)

        def finish():
            if results.empty():
                self.after(150, finish)
                return
            result = results.get()
            if isinstance(result, Exception):
                messagebox.showwarning(
                    "AJA 更新", f"未能完成更新，请稍后重试。\n{result}", parent=self
                )
            elif not result:
                messagebox.showinfo("AJA 更新", "没有发现更高版本。", parent=self)
            elif result == "ready":
                messagebox.showinfo(
                    "AJA 更新",
                    "下载完成，下次启动时安装。当前任务不受影响。",
                    parent=self,
                )
            elif result.get("full"):
                if messagebox.askyesno(
                    "AJA 更新",
                    f"版本 {result['version']} 需要下载完整包。\n是否打开 GitHub 发布页？",
                    parent=self,
                ):
                    webbrowser.open(result["url"])
            else:
                names = (
                    "、".join(update_aja.LABELS[k] for k in result["changes"])
                    or "版本信息"
                )
                size = sum(a[2] for a in result["changes"].values()) / 1048576
                if messagebox.askyesno(
                    "AJA 更新",
                    f"发现版本 {result['version']}\n{names} · {size:.2f} MB\n现在下载并在下次启动时安装吗？",
                    parent=self,
                ):
                    start(result)
                    return
            self.updating = False
            self.update_btn.configure(state="normal", text="检查更新")

        start()

    def test_connection(self):
        adb, serial = self.adb.get().strip(), self.serial.get().strip()
        index = self.mumu_index
        results = SimpleQueue()
        self.device_status.configure(text="正在检查连接与分辨率…", fg=GOLD)
        self.test_device.configure(state="disabled")

        def check():
            address = None
            try:
                address = running_serial(adb, serial, index)
                width, height = capture(adb, address).size
                ok = supported(width, height)
                message = (
                    f"连接成功 · {width} × {height}"
                    if ok
                    else f"当前 {width} × {height}，请改为 720 × 1280 竖屏"
                )
                if ok and abs(height - width * 1280 / 720) > 2:
                    message += " · 请核对首次运行的点击位置"
            except FileNotFoundError:
                message, ok = "找不到 ADB，请选择 MuMu 目录中的 adb.exe", False
            except Exception as exc:
                message, ok = str(exc).strip()[:65] or "请检查实例地址", False
            results.put((message, ok, address))

        def finish():
            if results.empty():
                self.after(100, finish)
                return
            message, ok, address = results.get()
            if (adb, serial, index) == (
                self.adb.get().strip(), self.serial.get().strip(), self.mumu_index
            ):
                if ok and index and address != serial:
                    self.serial.set(address)
                    self.mumu_index = index  # Manual edits clear the binding via trace.
                    message += " · 地址已更新，请保存"
                self.device_status.configure(text=message, fg=GREEN if ok else GOLD)
            if self.scheduler.snapshot()["status"] not in ACTIVE:
                self.test_device.configure(state="normal")

        threading.Thread(target=check, daemon=True).start()
        self.after(100, finish)

    def browse(self):
        path = filedialog.askopenfilename(filetypes=[("ADB", "*.exe")])
        if path:
            self.adb.set(path)

    def detect(self):
        address = detect(self.adb.get().strip())
        if address:
            self.serial.set(address)
        self.device_status.configure(
            text=f"已检测到 {address}，请保存"
            if address
            else "请启动一个 MuMu 实例，或手动填写地址"
        )

    def select_instance(self, device):
        self.serial.set(device["serial"])
        self.mumu_index = device["index"]
        self.device_status.configure(
            text=f"已选 {self.mumu_index} 号实例，请保存", fg=GOLD
        )

    def choose_instance(self):
        adb = self.adb.get().strip()
        results = SimpleQueue()
        self.instance_button.configure(state="disabled")
        self.device_status.configure(text="正在查找 MuMu 实例…", fg=GOLD)

        def read():
            try:
                results.put(instances(adb))
            except Exception as exc:
                results.put(str(exc)[:60])

        def show():
            if results.empty():
                self.after(100, show)
                return
            if self.scheduler.snapshot()["status"] in ACTIVE:
                return
            b = self.instance_button
            b.configure(state="normal")
            if adb != self.adb.get().strip() or not b.winfo_viewable():
                return
            items = results.get()
            if isinstance(items, str) or not items:
                self.device_status.configure(text=items or "未找到 MuMu 实例")
                return
            menu = tk.Menu(
                b,
                tearoff=False,
                bg=CARD,
                fg=INK,
                activebackground=GREEN,
                activeforeground=CARD,
            )
            for device in items:
                index = device["index"]
                state = "运行中" if device.get("is_process_started") else "未启动"
                menu.add_command(
                    label=f"{index} 号 · {device.get('name', 'MuMu')}    {state}",
                    command=lambda d=device: self.select_instance(d),
                )
            self.device_status.configure(text="请选择安装了启程的实例")
            try:
                menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
            finally:
                menu.grab_release()

        threading.Thread(target=read, daemon=True).start()
        self.after(100, show)

    def apply_device(self):
        settings = dict(
            self.scheduler.settings,
            adb=self.adb.get().strip(),
            serial=self.serial.get().strip(),
            auto_launch=self.auto_launch.get(),
            mumu_index=self.mumu_index,
        )
        self.scheduler.command("save", settings)
        self.device_status.configure(text="设备设置已保存")

    def primary(self):
        state = self.scheduler.snapshot()["status"]
        action = {"运行中": "pause", "已暂停": "resume"}.get(state, "start")
        values = self.params.options() if action == "start" else None
        if values and "scan" in queue_keys(values) and self.params.roster.drafts:
            self.open_settings("roster")
            raise ValueError("角色仓库有未保存的修改，请先保存或撤销，再启动角色识别")
        if values and getattr(self, "tip", None):
            values["roster_tip_seen"] = True
        self.scheduler.command(action, values)
        if values and getattr(self, "tip", None):
            self.tip.destroy()
            self.tip = None
        self.render(self.scheduler.snapshot())

    def refresh(self):
        self.render(self.scheduler.snapshot())
        self.params.refresh_quota()
        self.after(300, self.refresh)

    def render(self, data):
        status = data["status"]
        active = status in ACTIVE
        settings = data["settings"]
        keys = queue_keys(settings)
        self.board.display(settings, keys, status, data["current_index"])
        self.badge.configure(
            text="◆  " + status,
            fg="#a24634" if status == "异常" else self.skin.accent,
            bg="#f6e1d7" if status == "异常" else self.skin.tint,
        )
        self.current_mode.configure(text=data["mode"] if active else "")
        hours, rest = divmod(data["seconds"], 3600)
        minutes, seconds = divmod(rest, 60)
        address = data["serial"] or settings["serial"] or "自动检测"
        scene = data["scene"] or "—"
        if len(scene) > 14:
            scene = scene[:13] + "…"
        self.metrics.configure(
            text=f"已运行  {hours:02}:{minutes:02}:{seconds:02}    ·    {scene if scene != '—' else '等待出发'}    ·    MuMu  {address}"
        )
        self.hint.configure(text=data["deferred"] if active else "")
        if self.last_active != active:
            self.last_active = active
            self.params.set_locked(active)
            if getattr(self, "tip", None):
                self.tip_close.configure(state="disabled" if active else "normal")
            for widget in self.device_inputs:
                widget.configure(state="disabled" if active else "normal")
        self.start.configure(
            text={
                "运行中": "暂停任务",
                "已暂停": "▶   继续任务",
                "暂停中": "暂停中",
                "停止中": "停止中",
            }.get(status, "▶   启动任务"),
            state="disabled"
            if status in ("暂停中", "停止中") or (not keys and not active)
            else "normal",
        )
        self.stop.configure(
            state="normal" if active and status != "停止中" else "disabled"
        )
        if data["logs"] != self.last_logs:
            first, last = self.logs.yview()
            self.logs.configure(state="normal")
            self.logs.delete("1.0", "end")
            for when, kind, message in data["logs"]:
                self.logs.insert("end", when + "    ", "time")
                tag = (
                    "error"
                    if kind == "错误"
                    else "action"
                    if " · " in message
                    else "normal"
                )
                self.logs.insert("end", message + "\n", tag)
            if last > 0.98:
                self.logs.see("end")
            else:
                self.logs.yview_moveto(first)
            self.logs.configure(state="disabled")
            self.last_logs = data["logs"]
            if "scan" in keys:
                self.params.roster.reload()

    def close(self):
        roster = self.params.roster
        if not roster.discard():
            return
        if self.scheduler.snapshot()["status"] in ACTIVE:
            self.scheduler.command("stop")
        self.destroy()
