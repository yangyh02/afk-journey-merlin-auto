"""Arena policy. Only a submitted challenge can authorize a free-ticket check."""

import random

from merlin.tasks.daily import DONE, DailyTask, run_task
from navigation import same_box
from recognition import (
    ARENA,
    ARENA_FIGHT,
    ARENA_FORMATION,
    ARENA_WIN,
    ARENA_LOSS,
    EXIT,
    OPPONENT,
    REGULAR_MENU,
    TICKET,
)

START = "开始挑战"
CONFIRM = "确认"
CANCEL = "取消"
FREE_LIMIT = 2
OPPONENTS = {
    1: "第 1 位 · 左侧",
    2: "第 2 位 · 中间",
    3: "第 3 位 · 右侧",
    0: "随机选择",
}
STEPS = {
    ARENA_FORMATION: "战斗",
    ARENA_FIGHT: "跳过",
    ARENA_WIN: EXIT,
    ARENA_LOSS: EXIT,
}


class ArenaTask(DailyTask):
    def __init__(self, log, opponent=1):
        super().__init__(ARENA, log, task_scenes={OPPONENT, *STEPS})
        if type(opponent) is not int or opponent not in OPPONENTS:
            raise ValueError("请选择有效的竞技场对手")
        self.opponent = opponent
        self.target = None
        self.free_submitted = 0
        self.requested = False
        self.finishing = False
        self.entry_candidate = None

    def resume(self, now):
        self.entry_candidate = None
        super().resume(now)

    def ready_to_submit(self, obs, action):
        previous, self.entry_candidate = self.entry_candidate, None
        if action not in (ARENA, START):
            return True
        hit = obs.action_hit(action)
        if not hit or "操作按钮" not in hit.roles or obs.context_note:
            return False
        x, y, w, h = hit.box
        cx, cy = x + w // 2, y + h // 2
        if action == ARENA:
            if obs.scene != REGULAR_MENU or not (128 <= cy <= 1070 and cx < 640):
                return False
        elif (
            obs.scene != ARENA
            or not obs.action_hit(EXIT)
            or not (265 <= cx <= 690 and 1140 <= cy <= 1250)
        ):
            return False
        # Re-check the exact button after scrolling or a scene animation.
        if previous and previous[0] == action and same_box(previous[1], hit.box):
            return True
        self.entry_candidate = action, hit.box
        return False

    def entered_scene(self, scene):
        if scene != OPPONENT:
            self.target = None

    def plan(self, obs, frame, vision, now):
        if self.finishing:
            if (
                obs.scene != ARENA
                and obs.scene not in STEPS
                and self.navigator.path(obs.scene, ARENA)
            ):
                return DONE
            return EXIT if obs.scene == ARENA and obs.action_hit(EXIT) else None
        if obs.scene == TICKET:
            return self.ticket(obs, frame, vision)
        self.requested = False
        if obs.scene == ARENA:
            return START if obs.action_hit(START) else None
        if obs.scene == OPPONENT:
            if self.target is None:
                self.target = self.opponent or random.randint(1, 3)
            action = f"战斗{self.target}"
            return action if obs.action_hit(action) else None
        if obs.scene in STEPS:
            action = STEPS[obs.scene]
            return action if obs.action_hit(action) else None
        return self.navigate(obs, now)

    def ticket(self, obs, frame, vision):
        if not all(
            obs.action_hit(name)
            for name in ("竞技场门票文字", "钻石消耗图标", CANCEL, CONFIRM)
        ):
            self.previous = None
            return None
        if not self.requested:
            self.log("启动时已有购票弹窗，取消后重新挑战")
            return CANCEL
        price = vision.read_ticket(frame)
        if not self.stable(
            (TICKET, price.amount, price.box, obs.action_hit(CONFIRM).box)
        ):
            return None
        if price.amount != 0 or not price.box:
            self.log(f"{price.label}，取消购票并结束竞技场")
            return CANCEL
        if self.free_submitted >= FREE_LIMIT:
            self.log("本轮已申请两张免费票，取消购票")
            return CANCEL
        return CONFIRM

    def on_action(self, obs, action, frame, now):
        super().on_action(obs, action, frame, now)
        if obs.scene == TICKET:
            if action == CONFIRM:
                self.free_submitted += 1
                self.log(f"已提交 0 钻购票 · 本轮 {self.free_submitted}/{FREE_LIMIT}")
            elif action == CANCEL:
                self.finishing = self.requested
        self.requested = obs.scene == ARENA and action == START


def run(settings, serial, control):
    return run_task(
        ArenaTask(control.log, settings.get("arena_opponent", 1)),
        settings,
        serial,
        control,
    )
