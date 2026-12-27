"""Scene-driven guild tasks. Only submitted actions advance spending state."""

import cv2

from merlin.bounty import green
from merlin.tasks.daily import DailyTask, DONE as DONE, run_task
from recognition import (
    BATTLE_SCENES,
    EXIT,
    FRONT,
    GUILD_MENU,
    HALL,
    HUNT,
    SWEEP,
    Hit,
    crop,
)

JOIN = "加入悬赏"
SEARCH = "搜寻精怪"
DOWN = "悬赏下翻"


class GuildTask(DailyTask):
    swipes = {**DailyTask.swipes, DOWN: ("360", "838", "360", "486", "480")}

    def __init__(self, goal, settings, log, review=False, quota=None):
        super().__init__(goal, log, task_scenes=(HALL,) if goal == HUNT else (SWEEP,))
        self.settings = settings
        self.review = review
        self.quota = quota
        self.hall_taps = 0
        self.hall_retry = 0
        self.hall_rerouted = False
        self.opened = self.maxed = self.swept = False
        self.board = None
        self.confirm = None
        self.join_box = None
        self.scan = "join"
        self.scrolls = 0
        self.before_scroll = None
        self.joined = self.searched = 0
        self.reward_context = False
        self.interrupted = False
        self.retries = 0
        self.unchanged_since = None

    def resume(self, now):
        super().resume(now)
        self.before_scroll = None

    def timeout_detail(self):
        return (
            self.confirm[0] + "后的剩余次数"
            if self.confirm
            else super().timeout_detail()
        )

    def reward_chain(self, scene):
        return self.reward_context or scene == HUNT

    def entered_scene(self, scene):
        if scene == HALL and self.goal == HUNT and not self.exiting:
            self.reward_context = True
            self.log("已到公会内，等待角色自动进入狩猎悬赏")

    def plan(self, obs, frame, vision, now):
        scene = obs.scene
        if self.goal == FRONT and scene in (FRONT, SWEEP):
            return self.front(obs, frame, now)
        if self.goal == HUNT:
            if scene == HALL:
                if (
                    now - self.entered < 4
                    or now < self.hall_retry
                    or (self.confirm and not self.interrupted)
                ):
                    return None
                if obs.action_hit(HUNT) and self.hall_taps < 2:
                    return HUNT
                # When starting far from the board the sign may be off-screen.
                if (
                    not self.hall_rerouted
                    and not self.hall_taps
                    and now - self.entered >= 7
                ):
                    return "玩法目录" if obs.action_hit("玩法目录") else EXIT
                return None
            if scene == HUNT:
                self.reward_context = True
                if now - self.entered < 0.6 or not obs.action_hit(EXIT):
                    return None
                self.board, _ = vision.read_hunt(frame)
                old, self.previous = self.previous, self.board
                if not self.board.matches(old):
                    return None
                return self.hunt(obs, frame, now)
        if self.swept or (self.confirm and not self.interrupted):
            return None  # Never navigate away from an unconfirmed submission.
        return self.navigate(obs, now)

    def front(self, obs, frame, now):
        if obs.scene == SWEEP:
            if self.swept:
                return None
            if not self.opened:
                # Starting in this dialog bypasses the challenge check.
                return EXIT
            return "扫荡" if self.maxed else "最大"
        enabled, disabled, locked = (
            obs.action_hit(name) for name in ("扫荡可用", "扫荡不可用", "挑战不可用")
        )
        if bool(enabled) == bool(disabled):
            return None
        if not self.stable((bool(enabled), bool(locked))):
            return None
        if disabled and not green(crop(frame, disabled.box)):
            self.log("已确认扫荡不可用")
            return EXIT
        if self.swept or not enabled or not green(crop(frame, enabled.box)):
            return None
        # Normalized correlation can match the same lettering on a green button.
        if not self.settings["force_sweep"] and (
            not locked or green(crop(frame, locked.box)) or obs.action_hit("挑战可用")
        ):
            if now - self.entered < 2:
                return None
            self.log("未确认挑战不可用，按设置跳过本次扫荡")
            return EXIT
        return "扫荡可用"

    def hunt(self, obs, frame, now):
        board = self.board
        remaining = board.remaining
        if self.confirm:
            action, old = self.confirm
            current = board.remaining if action == JOIN else board.searches
            # Joining the last available card can remove every visible counter.
            # Accept only the actual target changing to 已加入; never infer a
            # fresh quota from the number of joined cards (own posts count too).
            if (
                action == JOIN
                and current is None
                and board.cards
                and all(c.joined for c in board.cards)
                and any(
                    max(abs(a - b) for a, b in zip(self.join_box, c.box)) <= 6
                    for c in board.cards
                )
            ):
                current = old - 1
                if not current:
                    self.scan = "search"
            if current == old - 1:
                if action == JOIN:
                    remaining = current
                self.log(f"{action}已确认，剩余 {current} 次")
                self.retries = 0
            elif current == old and (self.interrupted or self.guard.recovering):
                if self.unchanged_since is None:
                    self.unchanged_since = now
                    return None
                if now - self.unchanged_since < 1.5 or self.retries >= 2:
                    return None
                self.retries += 1
                if action == SEARCH:
                    self.searched -= 1
                else:
                    self.joined -= 1
                self.log(f"{action}次数仍为 {old}，重新检查可用操作 · {self.retries}/2")
            else:
                self.unchanged_since = None
                return None
            self.confirm = None
            self.unchanged_since = None
            self.interrupted = False

        if self.quota is not None:
            self.quota.observe(remaining)
            if remaining is None:
                remaining = self.quota.remaining
        if remaining == 0:
            self.defer = ""
            self.scan = "search"
        if self.scan == "join":
            eligible = board.best(self.settings["hunt_level"])
            if eligible and self.joined < 3:
                obs.elements.append(Hit(JOIN, 1, 1, eligible.box, ("操作按钮",)))
                self.log(f"选择等级 {eligible.level}，剩余奖励 {board.remaining}/3")
                return JOIN
            # Other players' cards are descending. Only an entire page of
            # already-joined cards can hide a better eligible card below.
            if board.cards and all(c.joined for c in board.cards):
                if self.scrolls < 12 and (
                    self.before_scroll is None or self.moved(frame)
                ):
                    return DOWN
                self.defer = "可见悬赏均已加入，未确认剩余奖励"
            elif board.remaining and all(c.readable for c in board.cards):
                self.defer = f"没有符合等级要求的悬赏，奖励剩余 {board.remaining}/3"
            else:
                self.defer = "悬赏列表为空或读数不完整"
            self.scan = "search"
        if self.review or self.settings["hunt_keep"] == 24:
            return EXIT
        if board.searches is None:
            return None
        if board.searches <= self.settings["hunt_keep"]:
            return EXIT
        if self.searched >= 24:
            raise RuntimeError("本轮搜寻达到安全上限，已停止")
        hit = obs.action_hit(SEARCH)
        return SEARCH if hit and green(crop(frame, hit.box)) else None

    @staticmethod
    def list_image(frame):
        # Downsampling keeps small countdown changes below the motion threshold.
        return cv2.resize(frame[260:1080], (72, 82), interpolation=cv2.INTER_AREA)

    def moved(self, frame):
        return cv2.absdiff(self.before_scroll, self.list_image(frame)).mean() > 4

    def overlay_sent(self):
        if self.confirm:
            self.interrupted = True
            self.unchanged_since = None
            self.log("奖励打断悬赏，关闭后重新核对剩余次数")
        if (
            self.pending
            and self.pending[0] not in BATTLE_SCENES
            and self.pending[1] not in (EXIT, HUNT)
        ):
            self.pending = None

    def on_action(self, obs, action, frame, now):
        if action == HUNT and obs.scene == HALL:
            self.hall_taps += 1
            self.hall_retry = now + 4
        elif action == DOWN:
            self.scrolls += 1
            self.before_scroll = self.list_image(frame)
            self.until = now + 0.85
        elif action == "最大":
            self.maxed = True
            self.until = now + 0.55
        elif action == "扫荡":
            self.swept = True
            self.reward_context = True
        elif action == JOIN:
            self.confirm = JOIN, self.board.remaining
            self.join_box = obs.action_hit(JOIN).box
            self.joined += 1
        elif action == SEARCH:
            self.confirm = SEARCH, self.board.searches
            self.searched += 1
        else:
            if obs.scene == HALL:
                self.hall_rerouted = True
            if action == HUNT and obs.scene == GUILD_MENU:
                self.reward_context = True
            if action == "扫荡可用":
                self.opened = True
                self.maxed = False
            self.pending = obs.scene, action


def run(goal, settings, serial, control, review=False):
    """Return a reason for deferral, or an empty string on completion."""
    return run_task(
        GuildTask(
            goal, settings, control.log, review, getattr(control, "hunt_quota", None)
        ),
        settings,
        serial,
        control,
    )
