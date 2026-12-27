"""Category browser and editable task details. Drafts live across page changes."""

import tkinter as tk
from PIL import ImageTk

from merlin.scheduler import TITLES, GROUPS as SCHEDULE_GROUPS, PUSH_KEYS
from merlin.tasks.arena import OPPONENTS
from merlin.hunt_quota import REVIEW_MINUTES

from merlin.ui.roster import Roster
from merlin.ui.ornaments import option_block, Cover, heading, entry, toggle
from merlin.ui.theme import (
    CARD,
    FONT,
    GOLD,
    GREEN,
    INK,
    MUTED,
    PAPER,
    TINT,
    LINE,
    BRASS,
    crest,
    button,
    label,
    panel,
)

GROUPS = {**SCHEDULE_GROUPS, "推图": ("push",)}
TASKS = {key: TITLES[key] for key in TITLES if key not in PUSH_KEYS}
TASKS["push"] = "推图"
CAPTIONS = {
    "日常任务": "领取邮件与好友赠礼，安排女神试炼",
    "公会玩法": "安排悬赏搜寻与结社战线扫荡",
    "推图": "三种推图任务共用阵容筛选和换阵设置",
    "竞技场": "选择普通竞技场的挑战对手",
    "角色管理": "查看角色仓库，管理推图使用的练度",
}
SUBTITLES = {
    "mail": "阅读邮件，领取附件",
    "friends": "赠送和收取好友礼物",
    "trial": "自动挑战与扫荡",
    "hunt": "加入悬赏与搜寻",
    "front": "扫荡条件与奖励",
    "push": "幻灵、普通与循环推图共用",
    "arena": "选择挑战对手",
    "scan": "角色仓库 · 查看与修改练度",
}


class TaskSettings(tk.Frame):
    def __init__(self, parent, scheduler, back):
        super().__init__(parent, bg=PAPER, padx=20, pady=15)
        self.scheduler = scheduler
        self.back = back
        self.locked = False
        self.note, self.action = heading(self, "任务设置", "", self.go_back)
        tabs = tk.Frame(self, bg=PAPER)
        tabs.pack(fill="x", pady=(0, 12))
        self.pages = {}
        self.tabs = {}
        self.tiles = {}
        self.summaries = {}
        self.catalogs = {}
        self.current = None
        self.editors = []
        self.siblings = {}
        self.quota_label = None
        self.fields = {}
        self.category = next(iter(GROUPS))
        for i, (group, keys) in enumerate(GROUPS.items()):
            tabs.columnconfigure(i, weight=1, uniform="group")
            tab = button(tabs, group, lambda g=group: self.browse(g), compact=True)
            tab.icon = ImageTk.PhotoImage(
                crest("guild" if group == "公会玩法" else keys[0], 26), master=self
            )
            tab.configure(
                image=tab.icon,
                text="  " + group,
                compound="left",
                font=(FONT, -15, "bold"),
                pady=7,
            )
            tab.grid(row=0, column=i, sticky="ew", padx=(8 if i else 0, 0))
            self.tabs[group] = tab
            catalog = tk.Frame(self, bg=PAPER)
            self.catalogs[group] = catalog
            for key in reversed(keys):
                self.tile(catalog, key)
            Cover(catalog, group, group, CAPTIONS[group]).pack(fill="both", expand=True)
        self.roster = Roster(self, scheduler)
        self.pages["roster"] = self.roster
        for key in TASKS:
            if key != "scan":
                self.build_form(key)
        self.browse(self.category)

    @staticmethod
    def group_for(key):
        return next(g for g, keys in GROUPS.items() if key in keys)

    def tile(self, parent, key):
        box = panel(parent, padx=17, pady=12)
        box.pack(side="bottom", fill="x", pady=(10, 0))
        self.tiles[key] = box
        icon = ImageTk.PhotoImage(crest(key, 50), master=self)
        symbol = tk.Label(box, image=icon, bg=CARD, bd=0)
        symbol.image = icon
        symbol.pack(side="left", padx=(0, 16))
        words = tk.Frame(box, bg=CARD)
        words.pack(side="left")
        label(words, TASKS[key], 12, INK, True).pack(anchor="w")
        label(words, SUBTITLES[key], 10, MUTED).pack(anchor="w", pady=(3, 0))
        label(box, "›", 20, GOLD, True).pack(side="right", padx=(18, 0))
        info = label(box, "", 10, GREEN, True)
        info.pack(side="right")
        self.summaries[key] = info

        def open_row(event):
            self.show(key)

        def hover(event):
            box.configure(
                highlightbackground=GOLD if event.type == tk.EventType.Enter else LINE
            )

        for child in (box, *box.winfo_children(), *words.winfo_children()):
            child.configure(cursor="hand2")
            child.bind("<Button-1>", open_row)
            child.bind("<Enter>", hover)
            child.bind("<Leave>", hover)
        box.configure(takefocus=True, highlightcolor=GOLD)
        box.bind("<Return>", open_row)
        box.bind("<space>", open_row)

    def summary(self, key):
        if key in ("mail", "friends"):
            return ""
        if key == "trial":
            return (
                "允许使用精致徽记"
                if self.fields[key]["trial_refined"].get()
                else "仅用普通徽记"
            )
        if key == "scan":
            return self.roster.summary()
        fields = self.fields[key]
        if key == "push":
            n = fields["failures"].get()
            skip = fields["skip_manual"].get()
            return f"失败 {n} 次换阵  ·  " + ("跳过手动阵容" if skip else "含手动阵容")
        if key == "hunt":
            lv = fields["hunt_level"].get()
            keep = fields["hunt_keep"].get()
            return (
                ("不限等级" if lv == "0" else f"{lv} 级起")
                + "  ·  "
                + ("用完搜寻次数" if keep == "0" else f"保留 {keep} 次搜寻")
            )
        if key == "front":
            return "直接扫荡"
        return OPPONENTS[fields["arena_opponent"].get()]

    def go_back(self):
        if self.current is None:
            self.back()
        else:
            self.browse(self.category)

    def switch(self, group, key=None):
        if self.current:
            self.pages[self.current].pack_forget()
        else:
            self.catalogs[self.category].pack_forget()
        self.current = key
        self.category = group
        for g, tab in self.tabs.items():
            tab.configure(
                bg=GREEN if g == group else CARD,
                fg="#fff0ce" if g == group else INK,
                activebackground=GREEN if g == group else TINT,
                activeforeground=CARD if g == group else INK,
            )
        self.action.configure(text="返回列表" if key else "返回调度")
        self.update_note()

    def browse(self, group):
        self.switch(group)
        for key in GROUPS[group]:
            self.summaries[key].configure(text=self.summary(key))
        self.catalogs[group].pack(fill="both", expand=True)

    def show(self, key):
        if key in PUSH_KEYS:
            key = "push"
        if key == "scan":
            key = "roster"
        if key == "roster":
            self.roster.reload()
        self.switch(self.group_for("scan" if key == "roster" else key), key)
        self.pages[key].pack(fill="both", expand=True)
        self.refresh_quota()

    def field(self, key, name, var):
        var.set(self.scheduler.settings[name])
        self.fields[key][name] = var
        var.trace_add("write", lambda *_: self.update_note())
        return var

    def option(self, parent, title, description):
        outer = option_block(parent)
        row = tk.Frame(outer, bg=outer["bg"])
        row.pack(fill="x", pady=(1, 6))
        label(row, "◆  " + title, 11, INK, True).pack(side="left")
        line = label(
            outer, description, 10, MUTED, justify="left", anchor="w", wraplength=415
        )
        line.pack(fill="x", padx=(1, 0))
        outer.bind(
            "<Configure>", lambda ev: line.configure(wraplength=max(200, ev.width - 5))
        )
        return row

    def stepper(self, row, value, minimum, maximum):
        group = tk.Frame(row, bg=LINE, padx=1, pady=1)
        group.pack(side="right")

        def step(delta):
            try:
                before = int(value.get())
            except ValueError:
                before = minimum
            value.set(max(minimum, min(maximum, before + delta)))

        for sign, delta in [("−", -1), ("+", 1)]:
            b = button(group, sign, lambda d=delta: step(d), compact=True)
            b.configure(width=2, padx=3, pady=3, repeatdelay=400, repeatinterval=80)
            b.pack(side="left" if delta == -1 else "right")
            self.editors.append(b)
        inp = entry(group, value, 6)
        inp.configure(justify="center")
        inp.pack(side="left", fill="y")
        self.editors.append(inp)

    def choice(self, row, var, n, text, *, big=False):
        radio = tk.Radiobutton(
            row,
            text=text,
            value=n,
            variable=var,
            indicatoron=False,
            bg=TINT,
            fg=INK,
            activebackground=BRASS,
            selectcolor=GREEN,
            relief="flat",
            offrelief="flat",
            font=(FONT, -15 if big else -14, "bold"),
            bd=0,
            cursor="hand2",
            padx=11,
            pady=11 if big else 5,
            highlightthickness=0,
        )

        def paint(*_):
            radio.configure(fg=CARD if var.get() == n else INK, activeforeground=INK)

        var.trace_add("write", paint)
        paint()
        self.editors.append(radio)
        return radio

    def refresh_quota(self):
        if self.current != "hunt":
            return
        quota = self.scheduler.hunt_quota
        count = quota.remaining if quota is not None else None
        label_text = f"今日已用 {3 - count}/3" if count is not None else "每日 3 次"
        if self.quota_label["text"] != label_text:
            self.quota_label.configure(text=label_text)

    def build_form(self, key):
        self.fields[key] = {}
        page = tk.Frame(self, bg=PAPER)
        self.pages[key] = page
        page.rowconfigure(0, weight=1)
        page.columnconfigure(0, weight=3, uniform="part")
        page.columnconfigure(1, weight=7, uniform="part")
        group = self.group_for(key)
        Cover(page, group, TASKS[key], SUBTITLES[key], key, portrait=True).grid(
            row=0, column=0, sticky="nsew", padx=(0, 12)
        )
        form = panel(page, padx=20, pady=15)
        form.grid(row=0, column=1, sticky="nsew")
        head = tk.Frame(form, bg=CARD)
        head.pack(fill="x", pady=(0, 8))
        heading_text = {"mail": "任务说明", "friends": "任务说明", "arena": "对手选择"}
        label(head, heading_text.get(key, "任务参数"), 14, INK, True).pack(side="left")
        for other in reversed(GROUPS[group]):
            if other != key:
                switch = button(
                    head,
                    "切换到" + TASKS[other] + "  ›",
                    lambda k=other: self.show(k),
                    compact=True,
                )
                switch.pack(side="right")
                self.siblings[key] = switch
        tk.Frame(form, height=2, bg=LINE).pack(fill="x")
        if key in ("mail", "friends"):
            self.option(
                form,
                "领取邮件附件" if key == "mail" else "好友互赠",
                "自动阅读全部邮件并领取附件，保留已读邮件。"
                if key == "mail"
                else "自动向好友赠送礼物，并收取好友送来的礼物。",
            )
            return
        footer = tk.Frame(form, bg=CARD)
        footer.pack(side="bottom", fill="x", pady=(12, 0))
        if key == "front":
            label(footer, "自动推进尚未开放，当前仅支持直接扫荡。", 10, GOLD).pack(
                side="left"
            )
            row = self.option(
                form, "直接扫荡", "关闭后会先推进再扫荡。自动推进上线后可更改此项。"
            )
            self.sweep_enabled = tk.BooleanVar(self, True)
            self.sweep = toggle(row, self.sweep_enabled)
            self.sweep.configure(state="disabled", cursor="arrow")
            self.sweep.pack(side="right")
            label(row, "已开启", 10, GREEN, True).pack(side="right", padx=8)
            label(
                self.option(form, "扫荡次数", "用完可用的扫荡次数并领取奖励。"),
                "最大次数",
                10,
                GREEN,
                True,
            ).pack(side="right")
            return
        save = button(footer, "保存设置", self.save, True)
        save.pack(side="right")
        self.editors.append(save)
        label(footer, "启动任务时也会保存设置", 9, MUTED).pack(side="left")
        if key == "trial":
            row = self.option(
                form,
                "允许使用精致徽记",
                "默认只用普通徽记。开启后，普通徽记用尽时可再用精致徽记扫荡。",
            )
            switch = toggle(row, self.field(key, "trial_refined", tk.BooleanVar(self)))
            switch.pack(side="right")
            self.editors.append(switch)
            return
        if key == "arena":
            value = self.field(key, "arena_opponent", tk.IntVar(self))
            groupbox = option_block(form)
            label(groupbox, "按游戏中的位置选择对手", 11, INK, True).pack(
                anchor="w", pady=(0, 15)
            )
            choices = tk.Frame(groupbox, bg=groupbox["bg"])
            choices.pack(fill="x")
            for i, pos in enumerate(("左侧", "中间", "右侧")):
                choices.columnconfigure(i, weight=1, uniform="rival")
                self.choice(
                    choices, value, i + 1, f"第 {i + 1} 位\n{pos}", big=True
                ).grid(row=0, column=i, sticky="ew", padx=3)
            self.choice(choices, value, 0, "随机选择", big=True).grid(
                row=1, column=0, columnspan=3, sticky="ew", padx=3, pady=(8, 0)
            )
            label(groupbox, "选择随机时，每场挑战重新抽取一位对手。", 10, MUTED).pack(
                anchor="w", pady=(14, 0)
            )
            return
        if key == "hunt":
            for name, title, maximum, hint in (
                (
                    "hunt_level",
                    "悬赏最低等级",
                    999,
                    "填 0 不限等级，优先加入高等级悬赏。",
                ),
                (
                    "hunt_keep",
                    "保留搜寻次数",
                    24,
                    "搜寻次数单独恢复。填 0 全部用完，填 24 不搜寻。",
                ),
            ):
                row = self.option(form, title, hint)
                self.stepper(row, self.field(key, name, tk.StringVar(self)), 0, maximum)
            row = self.option(
                form,
                "加入奖励",
                f"每 {REVIEW_MINUTES} 分钟复查，奖励用完后停止。北京时间 08:00 刷新。",
            )
            self.quota_label = label(row, "每日 3 次", 10, GREEN, True)
            self.quota_label.pack(side="right")
            return
        row = self.option(
            form,
            "连续失败几次后换阵",
            "只使用已拥有的角色。可在角色仓库更新角色和练度。",
        )
        value = self.field(key, "failures", tk.IntVar(self))
        for n in (3, 2, 1):
            self.choice(row, value, n, f"{n} 次").pack(side="right", padx=(3, 0))
        row = self.option(
            form, "跳过手动战斗阵容", "关闭后，带手动战斗标识的阵容也会参与筛选。"
        )
        enabled = self.field(key, "skip_manual", tk.BooleanVar(self))
        switch = toggle(row, enabled)
        switch.pack(side="right")
        self.editors.append(switch)
        status = label(row, "", 10, GREEN, True)
        status.pack(side="right", padx=8)

        def describe(*_):
            status.configure(
                text="已开启" if enabled.get() else "已关闭",
                fg=GREEN if enabled.get() else MUTED,
            )

        enabled.trace_add("write", describe)
        describe()

    def update_note(self):
        if self.current is None:
            text = "选择玩法分类，点击任务查看设置"
        else:
            name = "角色仓库" if self.current == "roster" else TASKS[self.current]
            text = f"{self.category}   /   {name}"
        if self.locked:
            text += "   ·   运行期间设置已锁定"
        elif self.current in self.fields and any(
            str(v.get()) != str(self.scheduler.settings[k])
            for k, v in self.fields[self.current].items()
        ):
            text += "   ·   修改尚未保存"
        self.note.configure(text=text)

    def set_locked(self, locked):
        self.locked = locked
        self.roster.set_locked(locked)
        if not locked:
            self.roster.reload()
        for widget in self.editors:
            widget.configure(state="disabled" if locked else "normal")
        self.update_note()

    def options(self, only=None):
        data = dict(self.scheduler.settings)
        for key, fields in self.fields.items():
            if only is not None and key != only:
                continue
            for name, var in fields.items():
                try:
                    data[name] = type(data[name])(var.get())
                except ValueError:
                    raise ValueError(f"请在{TASKS[key]}设置中填写整数") from None
        return data

    def save(self):
        if self.current == "roster":
            self.roster.save()
        elif not self.locked and self.current and self.current != "front":
            self.scheduler.command("save", self.options(self.current))
            self.note.configure(text=TASKS[self.current] + "设置已保存")
