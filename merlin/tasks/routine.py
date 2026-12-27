"""Mailbox, friend gifts and goddess trials. Only confirmed actions change intent."""

from merlin.bounty import green
from merlin.tasks.daily import DONE, DailyTask, run_task
from recognition import (
    EXIT,
    LOADING,
    LOGIN,
    MONTH_REWARD,
    MAIL,
    FRIENDS,
    TRIAL,
    TRIAL_FORM,
    TRIAL_WIN,
    TRIAL_SWEEP,
    crop,
)

COLLECT = {
    MAIL: ("阅读全部", "已经领取全部"),
    FRIENDS: ("一键赠礼并收取", "赠礼已完成"),
}


class LoginTask(DailyTask):
    """Wait through startup, then hand the first playable scene to the queue."""

    initial_timeout = 150
    portrait_wait = 30

    def __init__(self, log):
        super().__init__("家园", log, task_scenes=(LOGIN, MONTH_REWARD))
        self.guard.loading_left = self.initial_timeout

    def timeout_detail(self):
        return "游戏登录状态，请检查游戏更新、账号登录或验证提示"

    def timeout_after(self, action):
        return self.initial_timeout if action == "开始游戏" else 45

    def decide(self, obs, frame, vision, now):
        if (
            obs.scene
            and obs.scene not in (LOGIN, MONTH_REWARD, LOADING)
            and not obs.dismiss_hint
        ):
            return DONE
        return super().decide(obs, frame, vision, now)


class CollectTask(DailyTask):
    def __init__(self, goal, log):
        super().__init__(goal, log)
        self.attempts = 0
        self.retry_at = 0

    def reward_chain(self, scene):
        return self.attempts > 0

    def decide(self, obs, frame, vision, now):
        # A reward overlay can leave the title and green button visible.
        # Check for its close hint before accepting a partly visible mailbox.
        if (
            self.goal == obs.scene == MAIL
            and not obs.dismiss_hint
            and not obs.context_note
            and not obs.action_hit(EXIT)
            and obs.action_hit(COLLECT[MAIL][0])
        ):
            obs.dismiss_hint = vision.find_dismiss(frame, frame.shape[1::-1])
        return super().decide(obs, frame, vision, now)

    def plan(self, obs, frame, vision, now):
        if obs.scene != self.goal:
            return self.navigate(obs, now)
        action, done = COLLECT[self.goal]
        active = obs.action_hit(action)
        enabled = active and green(crop(frame, active.box))
        if not obs.action_hit(EXIT):
            # The back arrow can lie outside its search strip on tall phones.
            # Require two stable reads of the actual action. Never guess an exit.
            if (
                self.goal != MAIL
                or not enabled
                or not obs.action_hit(MAIL)
                or obs.action_hit(done)
                or obs.context_note
            ):
                self.previous = None
                return None
            if not self.stable((MAIL, action, active.box)):
                return None
        if enabled and now >= self.retry_at and self.attempts < 2:
            return action
        completed = obs.action_hit(done)
        if completed and not enabled and not green(crop(frame, completed.box)):
            if self.stable((self.goal, done)):
                return EXIT
        return None

    def on_action(self, obs, action, frame, now):
        if action == COLLECT[self.goal][0]:
            self.attempts += 1
            self.retry_at = now + 4
            return
        super().on_action(obs, action, frame, now)


class TrialTask(DailyTask):
    def __init__(self, settings, log):
        super().__init__(TRIAL, log, task_scenes=(TRIAL_FORM, TRIAL_SWEEP, TRIAL_WIN))
        self.allow_refined = settings.get("trial_refined", False) is True
        self.currency = None
        self.used = set()
        self.opened = self.maxed = self.swept = False
        self.challenge = self.started = self.resolved = self.skip = False

    def reward_chain(self, scene):
        return self.swept

    def entered_scene(self, scene):
        # Leaving the dialog invalidates its earlier balance check. An unknown
        # animation frame does not count as leaving the dialog.
        if scene != TRIAL_SWEEP and not (
            scene == TRIAL and self.pending == (TRIAL, "扫荡")
        ):
            self.opened = self.maxed = False

    def plan(self, obs, frame, vision, now):
        scene = obs.scene
        if scene == TRIAL_WIN:
            return EXIT if obs.action_hit(EXIT) else None
        if scene == TRIAL_FORM:
            if self.challenge and not self.started and obs.action_hit("自动挑战"):
                return "自动挑战"
            return None
        if scene == TRIAL_SWEEP:
            if self.swept:
                return None
            if not self.opened:
                return EXIT
            if not self.maxed:
                return "最大" if obs.action_hit("最大") else None
            # The game fixes the currency when the panel opens. Max cannot
            # cross into premium badges. Only the sweep button is needed now.
            return "扫荡" if obs.action_hit("扫荡") else None
        if scene != TRIAL:
            return self.navigate(obs, now)
        if self.skip or (
            self.swept and (not self.allow_refined or "精致徽记" in self.used)
        ):
            return EXIT
        if self.challenge and not self.resolved:
            return None
        challenge, sweep = obs.action_hit("挑战"), obs.action_hit("扫荡")
        if challenge and not sweep:
            if self.resolved:
                return EXIT if now - self.entered >= 1 else None
            if green(crop(frame, challenge.box)):
                return "挑战"
        if not sweep or challenge:
            return None
        counts = vision.read_trial(frame)
        # A failed read of the premium counter must not veto an ordinary sweep.
        normal = counts.normal
        refined = counts.refined if self.allow_refined and normal == 0 else None
        if not self.stable((scene, normal, refined)):
            return None
        self.log(counts.label)
        if normal is None or (not normal and self.allow_refined and refined is None):
            self.log("未确认可用徽记，跳过扫荡")
            return EXIT
        if normal > 0 and "普通徽记" not in self.used:
            self.currency = "普通徽记"
        elif (
            normal == 0
            and refined is not None
            and refined > 0
            and "精致徽记" not in self.used
        ):
            self.currency = "精致徽记"
        else:
            return EXIT
        self.log(f"使用{self.currency}扫荡")
        return "扫荡"

    def on_action(self, obs, action, frame, now):
        if obs.scene == TRIAL and action == "挑战":
            self.challenge = True
            self.in_own_battle = True
            self.pending = obs.scene, action
        elif obs.scene == TRIAL_FORM and action == "自动挑战":
            self.started = True
            self.pending = obs.scene, action
        elif (
            obs.scene in (TRIAL_WIN, "战斗结束-胜利", "战斗结束-失败")
            and action == EXIT
        ):
            self.resolved = True
            self.in_own_battle = False
            self.skip = obs.scene == "战斗结束-失败"
            self.pending = (obs.scene, action)
        elif obs.scene == TRIAL and action == "扫荡":
            self.opened = True
            self.swept = self.maxed = False
            self.pending = obs.scene, action
        elif obs.scene == TRIAL_SWEEP and action == "最大":
            self.maxed = True
            self.until = now + 0.55
        elif obs.scene == TRIAL_SWEEP and action == "扫荡":
            self.used.add(self.currency)
            self.opened = False
            self.swept = True
        else:
            super().on_action(obs, action, frame, now)


def run(goal, settings, serial, control):
    task = (
        TrialTask(settings, control.log)
        if goal == TRIAL
        else CollectTask(goal, control.log)
    )
    return run_task(task, settings, serial, control)
