"""Shared frame loop, navigation and submission guards for daily tasks."""

import time


from merlin.device import ROOT, LandscapeError, for_task
from navigation import Navigator, TransitionGuard, battle_action
from recognition import (
    AUTO_BATTLE,
    AUTO_LABEL,
    BATTLE_SCENES,
    EXIT,
    LOADING,
    PAUSE_MENU,
    Recognizer,
)

DONE = "完成"
TOP = "滚回顶部"


class DailyTask:
    initial_timeout = 20
    portrait_wait = 0
    swipes = {TOP: ("360", "340", "360", "995", "380")}

    def __init__(self, goal, log, *, task_scenes=()):
        self.goal = goal
        self.log = log
        self.navigator = Navigator(goal, task_scenes=task_scenes)
        self.guard = TransitionGuard()
        self.last_scene = None
        self.entered = self.until = 0
        self.pending = None
        self.exiting = False
        self.defer = ""
        self.previous = None
        self.top_attempts = 0
        self.in_own_battle = False

    def timeout_detail(self):
        if self.pending:
            source, action = self.pending
            return f"在{source}点击{action}后的页面变化"
        return "页面或按钮状态"

    def timeout_after(self, action):
        if self.in_own_battle and action != "挑战":
            return 300
        return 60 if action == "开始游戏" else 20

    def entered_scene(self, scene):
        pass

    def ready_to_submit(self, obs, action):
        return True

    def stable(self, key):
        old, self.previous = self.previous, key
        return old == key

    def resume(self, now):
        self.previous = self.last_scene = self.guard.last_box = None
        self.navigator.retry_box = self.navigator.unexpected = None
        self.guard.loading_since = None
        self.guard.recovering = False
        self.until = now + 0.4

    def decide(self, obs, frame, vision, now):
        scene = obs.scene
        if not scene or scene != self.last_scene or obs.dismiss_hint:
            self.navigator.retry_box = None
        if now < self.until:
            return None
        if scene == LOADING:
            self.previous = self.guard.last_box = None
            return None
        if obs.dismiss_hint:
            self.previous = None
            return self.guard.overlay_action(
                obs, now, reward_chain=self.reward_chain(scene)
            )
        if not scene:
            self.previous = self.guard.last_box = None
            return None
        if not self.guard.ready():
            return None
        if scene != self.last_scene:
            self.entered = now
            self.last_scene = scene
            self.previous = None
            self.entered_scene(scene)
        if self.exiting:
            return (
                DONE
                if scene != self.goal
                else self.navigator.recover(obs, EXIT, now, leaving=True)
            )
        requested = self.pending == (AUTO_BATTLE, AUTO_LABEL)
        if self.pending:
            source, pending_action = self.pending
            if scene == source:
                return self.navigator.recover(obs, pending_action, now, leaving=True)
            if (
                self.pending == (PAUSE_MENU, EXIT)
                and scene in BATTLE_SCENES
                and now - self.entered < 1.5
            ):
                return None  # A fading pause menu may expose the battlefield again.
        if scene in BATTLE_SCENES:
            action = battle_action(
                obs, leaving=not self.in_own_battle, requested=requested
            )
            # A single missed monthly control or a fading status strip should
            # not trigger the alternate path. Keep intent until submission.
            if not action or not self.stable((scene, action)):
                return None
            return action
        self.pending = None
        if scene in ("战斗结束-胜利", "战斗结束-失败"):
            return EXIT if obs.action_hit(EXIT) else None
        return self.plan(obs, frame, vision, now)

    def navigate(self, obs, now):
        action = self.navigator.next_action(obs, self.goal)
        if action == TOP:
            if self.top_attempts >= 3 or (
                obs.scroll_section != "下段" and now - self.entered < 0.8
            ):
                return None
        return action

    def plan(self, obs, frame, vision, now):
        return self.navigate(obs, now)

    def reward_chain(self, scene):
        return False

    def overlay_sent(self):
        pass

    def submitted(self, obs, action, frame, now):
        self.navigator.submitted(obs, action, now)
        self.previous = None
        self.until = now + 0.35
        if obs.dismiss_hint:
            self.guard.sent(now)
            self.until = now + 1.1
            self.overlay_sent()
            return
        self.guard.reset()
        if action == EXIT and obs.scene == self.goal:
            self.exiting = True
        elif action == TOP:
            self.top_attempts += 1
            self.until = now + 0.85
        else:
            self.on_action(obs, action, frame, now)

    def on_action(self, obs, action, frame, now):
        self.pending = obs.scene, action


def run_task(task, settings, serial, control):
    log = control.log
    vision = Recognizer(ROOT, ROOT.parent / "templates")
    device = for_task(control, settings["adb"], serial)
    deadline = time.monotonic() + task.initial_timeout
    portrait_deadline = time.monotonic() + task.portrait_wait
    last = None
    actions = 0
    while not control.stopped.is_set():
        if control.paused.is_set():
            control.acknowledge_pause()
            while control.paused.is_set():
                if control.stopped.wait(0.1):
                    return ""
            task.resume(time.monotonic())
            deadline = time.monotonic() + task.initial_timeout
            portrait_deadline = time.monotonic() + task.portrait_wait
        epoch = control.epoch
        try:
            frame = device.read(vision)
        except LandscapeError:
            if time.monotonic() >= portrait_deadline:
                raise
            control.update_scene("等待游戏切换竖屏")
            control.stopped.wait(0.3)
            continue
        obs = task.navigator.observe(vision, frame)
        if not control.submit(epoch):
            continue
        now = time.monotonic()
        if now >= deadline or task.guard.recovering:
            obs = task.navigator.stalled_page(obs, vision, frame)
        deadline = task.guard.check_deadline(
            obs, now, deadline, log, f"{task.goal}未能确认{task.timeout_detail()}"
        )
        scene = obs.display_scene
        if scene != last:
            last = scene
            control.update_scene(scene)
            log(scene or "识别中")
        if task.navigator.route_note:
            log(task.navigator.route_note)
        action = task.decide(obs, frame, vision, now)
        if action == DONE:
            return task.defer
        if not task.ready_to_submit(obs, action):
            control.stopped.wait(0.08)
            continue
        swipe = task.swipes.get(action)
        hit = obs.action_hit(action)
        if not swipe and not hit:
            control.stopped.wait(0.08)
            continue
        if actions >= 90:
            raise RuntimeError(f"{task.goal}操作次数异常，已停止")
        if not control.submit(epoch):
            continue
        label = "请求关闭自动挑战" if action == AUTO_LABEL else action
        if obs.dismiss_hint:
            label = obs.dismiss_hint.name
        log(f"{scene} · {label}" + task.navigator.retry_note(obs, action))
        if swipe:
            device.swipe(*swipe)
        else:
            device.tap(hit.box)
        actions += 1
        task.submitted(obs, action, frame, time.monotonic())
        deadline = time.monotonic() + task.timeout_after(action)
    return ""
