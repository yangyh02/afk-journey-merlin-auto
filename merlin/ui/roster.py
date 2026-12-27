"""Manual edits to the same roster used by the recognition task."""

import tkinter as tk
from tkinter import ttk, messagebox

from merlin.roster_data import FILE, read_roster, write_roster
from hero_metadata import (
    HERO_CN_NAMES,
    HERO_RACE,
    HERO_JOB,
    RACE_NAMES,
    JOB_NAMES,
    PUSH_COMMON_HEROES,
)
from merlin.scheduler import ACTIVE
from merlin.ui.ornaments import toggle
from merlin.ui.theme import CARD, FONT, GREEN, INK, LINE, MUTED, TINT, label, button

LEVELS = {"高": "高练度 · 巅峰+及以上", "低": "低练度 · 不到巅峰+", "未拥有": "未拥有"}
LEVEL_ORDER = {"未拥有": 0, "低": 1, "高": 2}


class Roster(tk.Frame):
    def __init__(self, parent, scheduler, path=FILE):
        super().__init__(
            parent,
            bg=CARD,
            padx=16,
            pady=14,
            highlightthickness=1,
            highlightbackground=LINE,
        )
        self.scheduler = scheduler
        self.path = path

        self.original, self.values = read_roster(path)
        self.drafts = {}
        self.buttons = []
        self.locked = False
        top = tk.Frame(self, bg=CARD)
        top.pack(fill="x", pady=(0, 12))
        label(top, "角色仓库", 11, INK, True).pack(side="left", padx=(0, 12))
        for level, title in (
            ("高", "全体高练度"),
            ("低", "全体低练度"),
            ("未拥有", "全体未拥有"),
        ):
            b = button(top, title, lambda v=level: self.bulk(v), compact=True)
            b.pack(side="left", padx=(0, 7))
            self.buttons.append(b)
        save = button(top, "保存修改", self.save, True, compact=True)
        save.pack(side="right")
        self.buttons.append(save)
        tk.Frame(self, height=1, bg=LINE).pack(fill="x", pady=(0, 12))
        filters = tk.Frame(self, bg=CARD)
        filters.pack(fill="x", pady=(0, 10))
        self.filters = []
        for vals in [
            ("全部种族", *RACE_NAMES.values()),
            ("全部职业", *JOB_NAMES.values()),
        ]:
            box = ttk.Combobox(
                filters,
                values=vals,
                state="readonly",
                width=11,
                font=(FONT, -14),
                style="Aja.TCombobox",
                cursor="hand2",
            )
            box.current(0)
            box.pack(side="left", padx=(0, 10))
            box.bind("<<ComboboxSelected>>", self.refresh)
            self.filters.append(box)
        self.common = tk.BooleanVar(self, False)
        self.common_toggle = toggle(filters, self.common, "推图常用", self.refresh)
        self.common_toggle.pack(side="left", padx=(1, 10))
        self.count = label(filters, "", 9, MUTED)
        self.count.pack(side="right")

        self.status = tk.StringVar(
            value="可按住 Ctrl 多选角色。全体设置也会修改筛选范围外的角色。"
        )
        tk.Label(
            self, textvariable=self.status, bg=CARD, fg=MUTED, font=(FONT, -13)
        ).pack(side="bottom", anchor="w", pady=(7, 0))
        edits = tk.Frame(self, bg=CARD)
        edits.pack(side="bottom", fill="x", pady=(11, 0))
        label(edits, "选中角色", 10, INK, True).pack(side="left", padx=(0, 10))
        for key, title in [
            ("高", "设为高练度"),
            ("低", "设为低练度"),
            ("未拥有", "设为未拥有"),
            (None, "撤销修改"),
        ]:
            btn = button(edits, title, lambda k=key: self.edit(k), compact=True)
            btn.pack(side="left", padx=(0, 6))
            self.buttons.append(btn)
        area = tk.Frame(self, bg=CARD)
        area.pack(fill="both", expand=True)
        style = ttk.Style(self)
        style.configure(
            "Merlin.Treeview",
            font=(FONT, -14),
            rowheight=31,
            foreground=INK,
            background=CARD,
            fieldbackground=CARD,
            borderwidth=0,
        )

        style.map(
            "Merlin.Treeview",
            background=[("selected", GREEN)],
            foreground=[("selected", "white")],
        )
        style.layout("Merlin.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        self.gridview = ttk.Treeview(
            area,
            columns=("name", "race", "job", "level"),
            show="",
            style="Merlin.Treeview",
            height=4,
        )
        header = tk.Frame(area, bg=TINT)
        header.pack(fill="x")
        for k, title in zip(
            self.gridview["columns"], ("角色", "种族", "职业", "当前练度")
        ):
            label(header, title, 10, INK, True, width=1).pack(
                side="left", fill="x", expand=True, pady=6
            )
            self.gridview.column(k, width=110, anchor="center")
        scrollbar = ttk.Scrollbar(
            area, command=self.gridview.yview, style="Aja.Vertical.TScrollbar"
        )
        scrollbar.pack(side="right", fill="y")
        self.gridview.configure(yscrollcommand=scrollbar.set)
        self.gridview.pack(fill="both", expand=True)

        self.gridview.tag_configure("edited", background="#f7ce8b", foreground=GREEN)
        self.gridview.tag_configure("stripe", background="#f9e8c8")
        self.last_filters = None
        self.refresh()

    def summary(self):
        if self.drafts:
            return f"{len(self.drafts)} 位待保存"
        owned = sum(self.values[key] in ("高", "低") for key in HERO_CN_NAMES)
        return f"已拥有 {owned} / {len(HERO_CN_NAMES)} 位"

    def set_locked(self, locked):
        self.locked = locked
        for btn in self.buttons:
            btn.configure(state="disabled" if locked else "normal")

    def reload(self):
        if self.drafts:
            return
        raw, levels = read_roster(self.path)
        if raw != self.original:
            self.original, self.values = raw, levels
            self.status.set("角色仓库已更新。")
            self.refresh()

    def refresh(self, event=None):
        tree = self.gridview
        selected = tree.selection()
        pos = tree.yview()[0]
        tree.delete(*tree.get_children())
        race, job = [b.get() for b in self.filters]
        common = self.common.get()
        filters = (race, job, common)
        if filters != self.last_filters:
            pos = 0
            self.last_filters = filters
        visible = 0
        keys = PUSH_COMMON_HEROES if common else HERO_CN_NAMES
        for key in sorted(
            keys, key=lambda k: LEVEL_ORDER.get(self.drafts.get(k, self.values[k]), 0)
        ):
            r, j = RACE_NAMES[HERO_RACE[key]], JOB_NAMES[HERO_JOB[key]]
            if race not in ("全部种族", r) or job not in ("全部职业", j):
                continue
            value = self.drafts.get(key, self.values[key])
            visible += 1
            tree.insert(
                "",
                "end",
                iid=key,
                values=(HERO_CN_NAMES[key], r, j, LEVELS.get(value, value)),
                tags=("edited",)
                if key in self.drafts
                else ("stripe",)
                if visible % 2 == 0
                else (),
            )
        self.count.configure(text=f"{visible} / {len(HERO_CN_NAMES)} 位")
        tree.selection_set([k for k in selected if tree.exists(k)])
        tree.yview_moveto(pos)

    def bulk(self, level):
        self.edit(level, all_heroes=True)

    def edit(self, level, *, all_heroes=False):
        if self.locked:
            return
        keys = HERO_CN_NAMES if all_heroes else self.gridview.selection()
        if not keys:
            self.status.set("请先选中要修改的角色。")
            return
        for key in keys:
            if level is None or self.values[key] == level:
                self.drafts.pop(key, None)
            else:
                self.drafts[key] = level
        self.refresh()
        self.status.set(
            f"有 {len(self.drafts)} 位角色的修改尚未保存。"
            if self.drafts
            else "没有待保存的修改。"
        )

    def save(self):
        if self.locked or self.scheduler.snapshot()["status"] in ACTIVE:
            return
        values = {**self.values, **self.drafts}
        self.original = write_roster(self.path, self.original, values)
        self.values = values
        self.drafts.clear()
        self.refresh()
        self.status.set("角色仓库已保存。")

    def discard(self):
        return not self.drafts or messagebox.askyesno(
            "未保存", "放弃角色仓库中未保存的修改？", parent=self
        )
