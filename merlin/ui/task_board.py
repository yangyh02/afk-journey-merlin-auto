"""Two independently scrollable lists. Task instances are addressed by queue index."""

import tkinter as tk
import tkinter.font as tkfont
from PIL import ImageTk

from merlin.scheduler import ACTIVE, TITLES, GROUPS, PUSH_KEYS
from merlin.tasks.arena import OPPONENTS
from merlin.ui.theme import FONT, INK, SERIF, SYMBOL, COLORS, JADE, NIGHT, AMBER, crest


def summary(key, values):
    if key == "mail":
        return "阅读全部邮件，领取附件"
    if key == "friends":
        return "一键赠送和收取好友礼物"
    if key == "trial":
        return "挑战与扫荡  ·  " + (
            "允许精致徽记" if values.get("trial_refined") else "仅用普通徽记"
        )
    if key in PUSH_KEYS:
        failures = values["failures"]
        return (
            "幻灵与普通轮换" if key == "cycle" else "仅用已拥有阵容"
        ) + f"  ·  失败 {failures} 次换阵"
    if key == "scan":
        return "识别角色和练度，更新角色仓库"
    if key == "hunt":
        level = values["hunt_level"]
        return (f"{level} 级起" if level else "不限等级") + (
            f"  ·  保留 {values['hunt_keep']} 次搜寻"
            if values["hunt_keep"]
            else "  ·  用完搜寻次数"
        )
    if key == "front":
        return "直接扫荡"
    return "对手选择  ·  " + OPPONENTS[values.get("arena_opponent", 1)]


class TaskBoard(tk.Canvas):
    def __init__(self, parent, on_change, on_settings, skin=JADE):
        super().__init__(
            parent,
            bg=skin.paper,
            bd=0,
            highlightthickness=0,
            width=720,
            height=340,
            takefocus=True,
        )
        self.skin = skin
        self.on_change = on_change
        self.on_settings = on_settings
        self.order = []
        self.settings = {}
        self.status = ""
        self.current = None
        self.boxes = []
        self.rows = []
        self.icons = {}
        self.hover = self.pressed = self.drag = None
        self.focus_index = None
        self.area = None
        self.offset = [0, 0]
        self.capacity = [9, 5]
        self.scroll_job = None
        self.entries = [
            entry for name, keys in GROUPS.items() for entry in (name, *keys)
        ]
        self.small_font = tkfont.Font(self, family=FONT, size=-13)
        self.bind("<Configure>", self.resize)
        self.bind("<Motion>", self.motion)
        self.bind("<Leave>", lambda e: self.highlight(None))
        self.bind("<ButtonPress-1>", self.press)
        self.bind("<B1-Motion>", self.move)
        self.bind("<ButtonRelease-1>", self.release)
        self.bind("<MouseWheel>", self.wheel)
        self.bind("<Escape>", self.cancel)
        for key in ("Up", "Down", "Delete", "Return"):
            self.bind("<" + key + ">", self.keyboard)
        self.bind("<FocusOut>", lambda e: self.select(None))

    @property
    def active(self):
        return self.status in ACTIVE

    def display(self, settings, order, status, current):
        if (self.settings, self.order, self.status, self.current) == (
            settings,
            order,
            status,
            current,
        ):
            return
        self.settings, self.order, self.status, self.current = (
            dict(settings),
            list(order),
            status,
            current,
        )
        if self.active:
            self.cancel()
            self.focus_index = None
        target = current if self.active else self.focus_index
        if target is not None:
            self.offset[1] = max(
                0, min(target, max(self.offset[1], target - self.capacity[1] + 1))
            )
        self.draw()

    def resize(self, event):
        self.cancel()
        self.draw()

    def icon(self, x, y, key, size):
        if (key, size) not in self.icons:
            self.icons[key, size] = ImageTk.PhotoImage(crest(key, size))
        self.create_image(x, y, image=self.icons[key, size])

    def rounded(self, x, y, w, h, fill, outline="", r=9, width=1, **kw):
        return self.create_polygon(
            x + r,
            y,
            x + w - r,
            y,
            x + w,
            y,
            x + w,
            y + r,
            x + w,
            y + h - r,
            x + w,
            y + h,
            x + w - r,
            y + h,
            x + r,
            y + h,
            x,
            y + h,
            x,
            y + h - r,
            x,
            y + r,
            x,
            y,
            smooth=True,
            splinesteps=12,
            fill=fill,
            outline=outline,
            width=width,
            **kw,
        )

    def text(
        self, x, y, string, size=14, color=INK, bold=False, font=FONT, anchor="w", **kw
    ):
        return self.create_text(
            x,
            y,
            text=string,
            anchor=anchor,
            fill=color,
            font=(font, -size, "bold" if bold else "normal"),
            **kw,
        )

    def fit(self, text, width):
        if self.small_font.measure(text) <= width:
            return text
        while text and self.small_font.measure(text + "…") > width:
            text = text[:-1]
        return text + "…"

    def draw(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 400 or h < 200 or not self.settings:
            return
        p = self.skin
        self.delete("all")
        self.boxes.clear()
        self.rows.clear()
        split = int(w * 0.366)
        right = split + 14
        self.area = (right, 0, w, h)
        for x, end, title, note in [
            (1, split, "任务列表", "点击或拖动添加" if not self.active else "全部玩法"),
            (right, w - 1, "任务清单", f"共 {len(self.order)} 项"),
        ]:
            self.rounded(x, 1, end - x, h - 3, p.card, p.line, 10)
            self.create_rectangle(x + 1, 9, end - 1, 44, fill=p.row, outline="")
            self.create_line(x + 1, 44, end - 1, 44, fill=p.line)
            self.create_polygon(
                x + 14, 23, x + 20, 15, x + 26, 23, x + 20, 31, fill=p.gold
            )
            self.text(x + 34, 23, title, 17, p.ink, True)
            self.text(end - 16, 23, note, 13, p.muted, anchor="e")
        self.capacity[0] = max(1, min(len(self.entries), (h - 61) // 27))
        hint = (
            "清单完成后，只重复循环推图"
            if "cycle" in self.order
            else "拖动调整先后顺序，点击齿轮修改设置"
        )
        self.capacity[1] = max(1, (h - 81) // 57)
        self.offset = [min(k, self.maximum(i)) for i, k in enumerate(self.offset)]
        gap = (h - 60) / self.capacity[0]
        for j, entry in enumerate(
            self.entries[self.offset[0] : self.offset[0] + self.capacity[0]]
        ):
            y = round(51 + gap * j)
            cy = round(y + gap / 2)
            if entry in GROUPS:
                tone, bg = COLORS[GROUPS[entry][0]]
                if p == NIGHT:
                    tone = {
                        "推图": "#ccbaff",
                        "公会玩法": "#8be2cb",
                        "竞技场": "#ffc298",
                        "角色管理": "#eecb80",
                        "日常任务": "#f8c997",
                    }[entry]
                    bg = p.bar
                elif p == AMBER:
                    tone, bg = p.accent, p.bar
                self.rounded(13, cy - 12, split - 29, 24, bg, r=4)
                self.text(26, cy, entry, 13, tone, True)
                self.text(split - 30, cy, "◇   ◇", 11, tone, anchor="e")
            else:
                hot = self.hover == ("card", entry)
                if hot:
                    self.rounded(14, y, split - 32, int(gap) - 1, p.tint, r=5)
                self.icon(40, cy, entry, min(32, int(gap) - 3))
                self.text(66, cy, TITLES[entry], 15, p.ink, True)
                if not self.active:
                    self.text(
                        split - 37, cy, "\ue710", 16, p.accent, True, SYMBOL, "center"
                    )
                    self.boxes.append(((14, y, split - 32, int(gap)), ("card", entry)))
        self.scrollbar(0, split - 8, h - 62)
        left, end = right + 13, w - 17
        self.row_h = (h - 84) // self.capacity[1]
        for i in range(
            self.offset[1], min(len(self.order), self.offset[1] + self.capacity[1])
        ):
            y = 53 + (i - self.offset[1]) * self.row_h
            self.rows.append((i, y, self.row_h - 6))
            self.row(left, y, end - left, self.row_h - 6, i)
        self.scrollbar(1, w - 9, h - 84)
        y = 53 + len(self.rows) * self.row_h
        if y < h - 54 and not self.active:
            self.rounded(left, y, end - left, h - 34 - y, p.row, p.line, 7, dash=(4, 4))
            cx, cy = (left + end) // 2, (h - 34 + y) // 2
            if h - 34 - y > 92:
                self.text(
                    cx,
                    cy - 21,
                    "✦",
                    27,
                    p.gold,
                    font="Segoe UI Symbol",
                    anchor="center",
                )
                cy += 15
            self.text(
                cx,
                cy,
                "拖到这里添加任务" if self.order else "从左边挑选今天要做的任务",
                14,
                p.muted,
                anchor="center",
            )
        self.text(
            left + 4,
            h - 18,
            ("停止后可以调整清单" if self.active else hint),
            13,
            p.gold,
        )
        if self.drag:
            self.draw_drag(*self.drag)

    def row(self, x, y, w, h, i):
        key = self.order[i]
        p = self.skin
        cy = y + h // 2
        current = self.active and self.current == i
        hot = self.hover == ("row", i) or i == self.focus_index
        self.rounded(
            x,
            y,
            w,
            h,
            p.tint if current or hot else p.row,
            p.accent if current else p.gold if hot else p.line,
            8,
        )
        self.create_line(
            x + 3,
            y + 9,
            x + 3,
            y + h - 9,
            width=3,
            fill=COLORS[key][0] if p != NIGHT else p.gold,
        )
        if not self.active:
            self.boxes.append(((x, y, w, h), ("row", i)))
            for dx in (14, 19):
                for dy in (-6, 0, 6):
                    self.create_oval(
                        x + dx - 1,
                        cy + dy - 1,
                        x + dx + 1,
                        cy + dy + 1,
                        outline=p.muted,
                    )
        self.text(x + 43, cy, f"{i + 1:02}", 16, p.gold, True, SERIF, "center")
        self.icon(x + 84, cy, key, 39)
        self.text(x + 115, cy - 10, TITLES[key], 15, p.ink, True)
        self.text(
            x + 115,
            cy + 11,
            self.fit(summary(key, self.settings), w - 222),
            13,
            p.muted,
        )
        if current:
            self.text(x + w - 53, cy, self.status, 13, p.accent, True, anchor="e")
        commands = [("settings", "\ue713", 21, 0)]
        if not self.active:
            commands = [("settings", "\ue713", 54, 0), ("remove", "\ue711", 21, 0)]
            if i:
                commands.append(("up", "\ue70e", 88, -11))
            if i + 1 < len(self.order):
                commands.append(("down", "\ue70d", 88, 11))
        for name, char, offset, dy in commands:
            cx = x + w - offset
            hot = self.hover == (name, i)
            if hot:
                self.create_oval(
                    cx - 13,
                    cy + dy - 13,
                    cx + 13,
                    cy + dy + 13,
                    fill=p.tint,
                    outline="",
                )
            self.text(
                cx,
                cy + dy,
                char,
                13 if dy else 16,
                p.accent if hot else p.muted,
                font=SYMBOL,
                anchor="center",
            )
            self.boxes.append(
                (
                    (cx - 15, cy + dy - (11 if dy else 17), 30, 22 if dy else 34),
                    (name, i),
                )
            )

    def maximum(self, side):
        return max(0, len(self.order if side else self.entries) - self.capacity[side])

    def scrollbar(self, side, x, h):
        n = self.maximum(side)
        if n:
            height = max(24, h * self.capacity[side] / (self.capacity[side] + n))
            y = 51 + (h - height) * self.offset[side] / n
            self.rounded(x - 2, 51, 5, h, self.skin.bar, r=2)
            self.rounded(x - 2, y, 5, height, self.skin.gold, r=2)
            self.boxes.append(((x - 6, 51, 13, h), ("scroll", side)))

    def scroll(self, side, delta):
        before = self.offset[side]
        self.offset[side] = min(self.maximum(side), max(0, before + delta))
        if before != self.offset[side]:
            self.draw()

    def wheel(self, e):
        self.scroll(int(e.x >= self.area[0]), -1 if e.delta > 0 else 1)
        return "break"

    def scroll_to(self, side, y):
        h = self.winfo_height() - (84 if side else 62)
        self.scroll(
            side,
            round(
                (y - 51) / h * (self.maximum(side) + self.capacity[side])
                - self.capacity[side] / 2
            )
            - self.offset[side],
        )

    def target(self, x, y):
        for (left, top, w, h), cmd in reversed(self.boxes):
            if left <= x < left + w and top <= y < top + h:
                return cmd
        return None

    def highlight(self, target):
        if target == self.hover or self.drag:
            return
        self.hover = target
        self.configure(cursor="hand2" if target else "")
        self.draw()

    def motion(self, e):
        self.highlight(self.target(e.x, e.y))

    def select(self, i):
        self.focus_index = i
        self.draw()

    def press(self, e):
        self.focus_set()
        command = self.target(e.x, e.y)
        self.pressed = (command, e.x, e.y) if command else None
        if command and command[0] == "scroll":
            self.scroll_to(command[1], e.y)
        else:
            self.select(command[1] if command and command[0] != "card" else None)

    def slot(self, origin, x, y):
        if not self.area or not (
            self.area[0] <= x < self.area[2] and 0 <= y < self.area[3]
        ):
            return None
        if origin is not None:
            for i, top, h in self.rows:
                if top <= y <= top + h:
                    return i
        index = self.offset[1] + sum(y > t + h / 2 for i, t, h in self.rows)
        return index - int(origin is not None and origin < index)

    def draw_drag(self, origin, key, x, y):
        self.delete("drag")
        pos = self.slot(origin, x, y)
        if pos is not None:
            slot = pos + int(origin is not None and origin < pos)
            yy = 50 + (slot - self.offset[1]) * self.row_h
            self.create_line(
                self.area[0] + 13,
                yy,
                self.area[2] - 14,
                yy,
                width=3,
                fill=self.skin.accent,
                tags="drag",
            )
        gx = min(x + 10, self.winfo_width() - 132)
        gy = max(1, min(y - 18, self.winfo_height() - 39))
        self.rounded(gx, gy, 123, 36, self.skin.header, self.skin.gold, 7, tags="drag")
        self.text(
            gx + 61,
            gy + 18,
            TITLES[key],
            14,
            "white",
            True,
            anchor="center",
            tags="drag",
        )

    def auto_scroll(self):
        self.scroll_job = None
        if not self.drag:
            return
        _, _, x, y = self.drag
        if x >= self.area[0] and (y < 55 or y > self.area[3] - 42):
            self.scroll(1, -1 if y < 55 else 1)
            self.scroll_job = self.after(180, self.auto_scroll)

    def move(self, e):
        if self.active or not self.pressed:
            return
        (kind, item), x, y = self.pressed
        if kind == "scroll":
            self.scroll_to(item, e.y)
            return
        if kind not in ("card", "row") or (
            not self.drag and abs(x - e.x) + abs(y - e.y) < 6
        ):
            return
        origin, key = (None, item) if kind == "card" else (item, self.order[item])
        self.drag = (origin, key, e.x, e.y)
        self.configure(cursor="fleur")
        self.draw_drag(*self.drag)
        if not self.scroll_job:
            self.scroll_job = self.after(250, self.auto_scroll)

    def cancel(self, event=None):
        self.pressed = self.drag = self.hover = None
        if self.scroll_job:
            self.after_cancel(self.scroll_job)
            self.scroll_job = None
        self.delete("drag")
        self.configure(cursor="")

    def release(self, e):
        pressed, drag = self.pressed, self.drag
        self.cancel()
        self.draw()
        if not pressed:
            return
        (kind, item), _, _ = pressed
        if drag and not self.active:
            origin, key, _, _ = drag
            pos = self.slot(origin, e.x, e.y)
            if pos is not None:
                self.insert(key, pos, origin)
        elif self.target(e.x, e.y) == (kind, item):
            self.invoke(kind, item)

    def keyboard(self, e):
        if self.active or self.focus_index is None:
            return
        self.invoke(
            {"Up": "up", "Down": "down", "Delete": "remove", "Return": "settings"}[
                e.keysym
            ],
            self.focus_index,
        )

    def invoke(self, kind, item):
        if kind == "settings":
            self.on_settings(self.order[item])
        elif not self.active:
            if kind == "card":
                self.insert(item, len(self.order))
            elif kind == "remove":
                self.focus_index = None
                self.on_change(self.order[:item] + self.order[item + 1 :])
            elif kind in ("up", "down"):
                pos = min(
                    len(self.order) - 1, max(0, item + (1 if kind == "down" else -1))
                )
                self.insert(self.order[item], pos, item)

    def insert(self, key, index, origin=None):
        result = list(self.order)
        if origin is not None:
            result.pop(origin)
        result.insert(index, key)
        self.focus_index = index
        if result != self.order:
            self.on_change(result)
