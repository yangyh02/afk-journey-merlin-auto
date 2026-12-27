"""Navigate to the hall, read overlapping pages and commit once after exiting."""

import cv2

from merlin.roster_data import FILE, IDS, read_roster, write_roster
from merlin.tasks.daily import DailyTask, run_task
from merlin.warehouse_scan import WarehouseScanner
from recognition import WAREHOUSE, EXIT, FOLDED_LIST

UNFOLD = "展开收起的角色面板"
EXPAND = "展开角色列表"
REWIND = "返回角色列表顶部"
NEXT = "查看下一组角色"


def same(a, b):
    return a is not None and cv2.absdiff(a, b).mean() < 7


class ScanTask(DailyTask):
    swipes = {
        **DailyTask.swipes,
        UNFOLD: ("350", "1060", "350", "710", "650"),
        EXPAND: ("350", "910", "350", "600", "650"),
        REWIND: ("350", "590", "350", "945", "550"),
        NEXT: ("350", "910", "350", "770", "850"),
    }

    def __init__(self, log, scanner=None):
        super().__init__(WAREHOUSE, log)
        self.scanner = scanner or WarehouseScanner()
        self.reset_pages()

    def reset_pages(self):
        self.finished = False
        self.rewind = True
        self.sample = self.before = None
        self.repeats = self.advances = 0
        self.readings = {}
        self.last_names = set()
        self.panel_state = None
        self.panel_swipes = 0

    def resume(self, now):
        super().resume(now)
        if not self.exiting:
            self.log("恢复角色识别，将重新检查列表顶部")

    def entered_scene(self, scene):
        if scene == WAREHOUSE and not self.exiting:
            self.reset_pages()

    def on_action(self, obs, action, frame, now):
        if action in (UNFOLD, EXPAND):
            self.panel_swipes += 1
            self.panel_state = self.sample = self.before = None
            self.rewind = False
            self.repeats = 0
            self.until = now + 0.65
        elif action in (REWIND, NEXT):
            self.before, self.sample = self.sample, None
            self.advances += 1
            self.until = now + 0.55
        else:
            super().on_action(obs, action, frame, now)

    def plan(self, obs, frame, vision, now):
        if obs.scene != WAREHOUSE:
            return self.navigate(obs, now)
        if self.finished:
            return EXIT
        # A pull down on the half-open entry panel hides the roster. Only
        # rewind within the fully expanded list, never from the illustration.
        header = obs.action_hit("共鸣骑士")
        if obs.action_hit(FOLDED_LIST):
            panel = UNFOLD
        elif header and header.box[1] > 520:
            panel = EXPAND
        elif not header and (obs.action_hit("赛季装备") or obs.action_hit("赛季回响")):
            self.panel_state = self.sample = None
            return None
        else:
            panel = None
        if panel:
            if self.panel_state != panel:
                self.panel_state = panel
                return None
            if self.panel_swipes >= 4:
                raise RuntimeError("未能展开英雄厅堂，已保留原数据")
            return panel
        self.panel_state = None
        strip = frame[520:970:4, 35:685:4]
        stable = same(self.sample, strip)
        self.sample = strip.copy()
        if not stable:
            return None
        if self.advances >= 40:
            raise RuntimeError("角色列表过长，未更新仓库")
        self.repeats = self.repeats + 1 if same(self.before, strip) else 0
        if self.rewind:
            if self.repeats < 2:
                return REWIND
            self.rewind = False
            self.repeats = self.advances = 0
        if self.repeats >= 2:
            if not self.results():
                raise ValueError("没有识别到可更新的角色，已保留原数据")
            self.finished = True
            return EXIT
        if not self.repeats:
            cards = self.scanner.scan(frame)
            if not cards:
                raise ValueError("未找到完整角色卡片，已保留原数据")
            names = {c.name for c in cards if c.box[2] == 110 and c.reliable}
            if names and self.last_names and names.isdisjoint(self.last_names):
                raise ValueError("角色列表滑动时跳过了部分角色，已保留原数据")
            self.last_names = names
            for card in cards:
                key = IDS.get(card.name)
                if key and card.reliable and card.level in ("高", "低"):
                    self.readings.setdefault(key, set()).add(card.level)
            self.log(f"已识别 {len(self.results())} 位角色")
        return NEXT

    def results(self):
        return {
            key: next(iter(levels))
            for key, levels in self.readings.items()
            if len(levels) == 1
        }


def run(settings, serial, control, path=FILE):
    original, levels = read_roster(path)
    task = ScanTask(control.log)
    run_task(task, settings, serial, control)
    if control.stopped.is_set() or not task.finished or not task.exiting:
        return
    updates = task.results()
    changes = sum(levels[key] != value for key, value in updates.items())
    levels.update(updates)
    write_roster(path, original, levels)
    control.log(
        f"角色仓库已保存 · 识别 {len(updates)} 位，变更 {changes} 位，其余保持原值"
    )
