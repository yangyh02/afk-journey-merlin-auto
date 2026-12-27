"""Local support pages. Only an explicit click opens the project website."""

import tkinter as tk
import webbrowser
from pathlib import Path

from PIL import Image, ImageTk

from update_aja import REPO
from merlin.ui.ornaments import Cover, heading
from merlin.ui.theme import (
    CARD,
    FONT,
    GOLD,
    GREEN,
    INK,
    LINE,
    MUTED,
    PAPER,
    SERIF,
    button,
    glyph,
    label,
    panel,
)

PROJECT = f"https://github.com/{REPO}"
QQ_GROUP = "728050630"
SPONSOR_IMAGE = Path(__file__).resolve().parents[2] / "sponsor_qrcode.png"


class SupportPage(tk.Frame):
    def __init__(self, parent, name, back):
        super().__init__(parent, bg=PAPER, padx=20, pady=15)
        if name == "反馈":
            intro = "提交问题、分享建议，或加入 QQ 群交流"
            title, caption, key = "联系作者", "期待你的来信", "mail"
        else:
            intro = "感谢你支持 AJA 的开发与维护"
            title, caption, key = "感谢支持", "每一份心意都很珍贵", "friends"
        heading(self, name, intro, back)
        body = tk.Frame(self, bg=PAPER)
        body.pack(fill="both", expand=True)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=3, uniform="part")
        body.columnconfigure(1, weight=7, uniform="part")
        Cover(body, "日常任务", title, caption, key, portrait=True).grid(
            row=0, column=0, sticky="nsew", padx=(0, 12)
        )
        content = tk.Frame(body, bg=PAPER)
        content.grid(row=0, column=1, sticky="nsew")
        if name == "反馈":
            self.feedback(content)
        else:
            self.sponsor(content)

    def feedback(self, parent):
        def section(title, icon, description, action, callback, gap=0):
            card = panel(parent, padx=22, pady=18)
            card.pack(fill="both", expand=True, pady=(gap, 0))
            row = tk.Frame(card, bg=CARD)
            row.pack(fill="x")
            glyph(row, icon, GOLD, 21).pack(side="left", padx=(0, 10))
            label(row, title, 14, INK, True).pack(side="left")
            control = button(row, action, callback, True)
            control.pack(side="right")
            tk.Frame(card, bg=LINE, height=1).pack(fill="x", pady=(12, 0))
            note = label(card, description, 10, MUTED, justify="left", wraplength=450)
            note.pack(side="bottom", anchor="w")
            return card, control

        repo, self.open_button = section(
            "GitHub 项目主页",
            "\ue774",
            "可在 Issues 提交问题或建议。反馈异常时，请附上任务名、复现步骤和已遮挡个人信息的截图。",
            "打开仓库",
            self.open_project,
        )
        link = label(
            repo,
            PROJECT,
            color=GREEN,
            cursor="hand2",
        )
        link.configure(font=(FONT, -14, "underline"))
        link.pack(anchor="w", expand=True, pady=10)
        link.bind("<Button-1>", lambda _: self.open_project())

        group, self.copy_button = section(
            "QQ 交流群",
            "\ue716",
            "在 QQ 的「找群」中粘贴群号，即可搜索交流群。",
            "复制群号",
            self.copy_group,
            gap=12,
        )
        self.number = tk.Label(
            group, text=QQ_GROUP, font=(SERIF, -32, "bold"), fg=GREEN, bg=CARD
        )
        self.number.pack(anchor="w", expand=True, pady=10)
        self.reset_copy = None

    def open_project(self):
        if not webbrowser.open(PROJECT):
            self.open_button.configure(
                text="复制网址", command=lambda: self.copy_text(PROJECT)
            )

    def copy_text(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)

    def copy_group(self):
        self.copy_text(QQ_GROUP)
        if self.reset_copy:
            self.after_cancel(self.reset_copy)
        self.copy_button.configure(text="已复制")
        self.reset_copy = self.after(
            1800, lambda: self.copy_button.configure(text="复制群号")
        )

    def sponsor(self, parent):
        card = panel(parent, padx=18, pady=16)
        card.pack(fill="both", expand=True)
        label(card, "微信赞赏码", 14, INK, True).pack()
        label(card, "打开微信「扫一扫」，自愿选择赞赏金额。", 10, MUTED).pack(
            side="bottom"
        )
        holder = tk.Frame(card, bg=CARD)
        holder.pack(fill="both", expand=True, pady=12)
        self.qr = tk.Label(holder, bg=CARD, bd=0, fg=MUTED, font=(FONT, -15))
        self.qr.place(relx=0.5, rely=0.5, anchor="center")
        try:
            with Image.open(SPONSOR_IMAGE) as image:
                self.original = image.convert("RGBA")
        except (OSError, ValueError):
            self.qr.configure(text="暂时无法显示赞赏码，请检查安装文件是否完整。")
            return
        holder.bind("<Configure>", self.fit_code)

    def fit_code(self, event):
        size = min(event.width, event.height, 560)
        if size < 2 or size == getattr(self, "code_size", None):
            return
        self.code_size = size
        image = self.original.copy()
        image.thumbnail((size, size), Image.Resampling.LANCZOS)
        self.qr.image = ImageTk.PhotoImage(image, master=self)
        self.qr.configure(image=self.qr.image)
