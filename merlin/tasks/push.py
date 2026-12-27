"""Single-mode MuMu push runner."""

import time
from pathlib import Path

import cv2

from merlin.device import ADB, ROOT, for_task
from recognition import (
    AUTO_BATTLE,
    HOSTED,
    HOST_DIALOG,
    BATTLE_SCENES,
    MANUAL_BATTLE,
    DIRECTORY,
    EXIT,
    LOADING,
    LINEUP,
    LINEUP_MODES,
    REGULAR_MENU,
    Recognizer,
    crop,
)
from merlin.roster_data import read_roster
from merlin.lineup import LineupMatcher
from navigation import Navigator, TransitionGuard, battle_action

BASE = Path(__file__).resolve().parents[2]
ON = "只显示已拥有阵容已开启"
OFF = "只显示已拥有阵容未开启"
PREP = "幻灵挑战"
FAIL = "战斗结束-失败"
WIN = "战斗结束-胜利"


def acceptable(cards, levels, frame=None):
    if len(cards) != 5:
        raise ValueError("阵容必须包含五个角色位")
    for card in cards:
        if not card.accepted:
            continue  # Unknown portraits are presumed owned after filtering.
        level = levels.get(card.hero_id, "未拥有")
        if level not in ("高", "低"):
            return False
        if level == "低" and card.hero_id not in {"meimo", "kululu", "shizi"}:
            if card.required_level != "低":
                return False
    return True


class Push:
    def __init__(self, mode, levels, retry_count=2, skip_manual=True):
        if retry_count not in (1, 2, 3):
            raise ValueError("换阵次数应为 1 到 3")
        self.mode = mode
        self.navigator = Navigator(mode, task_scenes=(PREP, LINEUP, WIN, FAIL))
        self.transition = TransitionGuard()
        self.levels = levels
        self.limit = retry_count
        self.skip_manual = skip_manual
        self.adopted = None
        self.failures = 0
        self.seek = None
        self.exiting = False
        self.pending = None
        self.scroll_attempts = 0
        self.last_scroll = None
        self.missing_stage_since = None
        self.failure_seen = False
        self.reset_list()

    def reset_list(self):
        self.index = 0
        self.previous = self.before_next = self.evaluated = None
        self.usable = None
        self.filter_clicked = None
        self.last_missing = None
        self.empty_since = None

    def decide(self, obs, frame, matcher, now):
        scene = obs.scene
        if not self.pending or self.pending[0] != scene or obs.dismiss_hint:
            self.navigator.retry_box = None
        if scene == LOADING or obs.dismiss_hint:
            self.previous = self.evaluated = None
            self.empty_since = self.last_missing = None
            if scene == LOADING:
                self.transition.last_box = None
                return None
            return self.transition.overlay_action(obs, now)
        if not scene:
            self.transition.last_box = None
            return None
        dismissed = self.transition.dismissed
        if not self.transition.ready():
            return None
        if (
            dismissed
            and self.pending
            and (
                self.pending[0] == scene
                or (scene != PREP and self.navigator.path(scene, self.mode) is not None)
            )
        ):
            # A popup may have eaten the tap or returned us to another menu.
            # Only PREP can confirm an adoption; never assume it from a detour.
            self.pending = None
        visible = {hit.name for hit in obs.elements if hit.accepted}
        if obs.action_hit(EXIT):
            visible.add(EXIT)
        requested_host_exit = self.pending == (HOSTED, HOSTED)
        if scene == HOST_DIALOG and (
            not obs.action_hit(HOST_DIALOG) or not {"确认", "取消"} <= visible
        ):
            return None
        if self.pending:
            source, action = self.pending
            if action == "常规玩法" and scene == DIRECTORY:
                # During a tab animation the shared title may appear first.
                return None
            if source == scene:
                target = LINEUP if action == LINEUP else self.mode
                return self.navigator.recover(obs, action, now, target=target)
            if action == "一键采用":
                if scene != PREP:
                    return None
                if not self.exiting:
                    self.adopted = self.index
                    self.failures = 0
                    self.seek = None
            self.pending = None
        if scene != LINEUP:
            self.reset_list()
        if scene in (PREP, AUTO_BATTLE):
            self.failure_seen = False
        if scene in BATTLE_SCENES:
            return battle_action(obs, leaving=False)
        if scene == HOST_DIALOG:
            return "确认" if requested_host_exit and not self.exiting else "取消"
        if scene == HOSTED:
            if self.exiting:
                return "完成"
            return HOSTED if obs.action_hit(HOSTED) else None
        if self.exiting:
            if scene in ("挂机关卡", "玩法目录-常规玩法", "家园") or (
                dismissed
                and scene not in (*LINEUP_MODES, LINEUP)
                and self.navigator.path(scene, self.mode) is not None
            ):
                return "完成"
            return "退出" if scene == PREP else None
        if scene == WIN:
            self.adopted = self.seek = None
            self.failures = 0
            self.failure_seen = False
            return EXIT
        if scene == FAIL:
            if not self.failure_seen:
                self.failure_seen = True
                if self.adopted is None:
                    self.seek = 0
                else:
                    self.failures += 1
                    if self.failures >= self.limit:
                        self.seek = self.adopted + 1
            return "再次挑战"
        if scene == PREP:
            return (
                self.navigator.next_action(obs, LINEUP)
                if self.seek is not None
                else "自动挑战"
            )
        if scene == LINEUP:
            return self.choose(visible, obs.lineup_box, frame, matcher, now)
        action = self.navigator.next_action(obs, self.mode)
        if (
            scene == REGULAR_MENU
            and self.last_scroll is not None
            and now - self.last_scroll < 0.6
        ):
            return None
        if action == "滚回顶部":
            if self.missing_stage_since is None:
                self.missing_stage_since = now
            if obs.scroll_section != "下段" and now - self.missing_stage_since < 0.8:
                return None
            if self.last_scroll is not None and now - self.last_scroll < 1.4:
                return None
            if self.scroll_attempts >= 2:
                raise TimeoutError("常规玩法已回顶两次，仍未识别到挂机关卡")
        elif scene != DIRECTORY:
            self.missing_stage_since = self.last_scroll = None
            self.scroll_attempts = 0
        return action

    def choose(self, visible, box, frame, matcher, now):
        if OFF in visible and ON not in visible:
            if self.filter_clicked is None:
                self.reset_list()
                self.filter_clicked = now
                return OFF
            return None
        if "一键采用" not in visible and "下一阵容" not in visible and EXIT in visible:
            if self.empty_since is None:
                self.empty_since = now
            if now - self.empty_since >= 2:
                self.exiting = True
                return EXIT
            return None
        self.empty_since = None
        if ON not in visible or OFF in visible:
            self.previous = None
            return None
        if not box or "一键采用" not in visible:
            self.previous = None
            return None
        # Confirm ON, then wait for stable portraits after the list reorders.
        strip = cv2.resize(crop(frame, box), (100, 24), interpolation=cv2.INTER_AREA)
        previous, self.previous = self.previous, strip
        if previous is None or cv2.absdiff(previous, strip).mean() > 2:
            return None
        if self.filter_clicked is not None:
            if now - self.filter_clicked < 0.6:
                return None
            self.filter_clicked = None
        if self.before_next is not None:
            if cv2.absdiff(self.before_next, strip).mean() < 3:
                return None
            self.before_next = None
            self.index += 1
            self.evaluated = None
        skip = self.index < (self.seek or 0) or (
            self.skip_manual and "手动战斗" in visible
        )
        if not skip:
            if self.evaluated is None or cv2.absdiff(self.evaluated, strip).mean() > 2:
                cards = matcher.recognize(frame, box)
                self.usable = acceptable(cards, self.levels)
                self.evaluated = strip
                return None  # Verify on a fresh frame after expensive recognition.
            if self.usable:
                return "一键采用"
        if "下一阵容" in visible and self.index < 29:
            self.before_next = strip
            self.last_missing = None
            return "下一阵容"
        if self.last_missing is None:
            self.last_missing = now
        if now - self.last_missing >= 1 and EXIT in visible:
            self.exiting = True
            return EXIT
        return None

    def submitted(self, obs, action, now=None):
        now = time.monotonic() if now is None else now
        self.navigator.submitted(obs, action, now)
        if obs.dismiss_hint:
            self.transition.sent(now)
            return
        self.transition.reset()
        if action == "滚回顶部":
            self.scroll_attempts += 1
            self.last_scroll = now
        if action not in (OFF, "下一阵容", "滚回顶部"):
            self.pending = (obs.scene, action)


def run(args, settings, log=print, control=None):
    adb = getattr(args, "adb", None) or (str(ADB) if ADB.exists() else "adb")
    device = for_task(control, adb, args.serial)
    _, levels = read_roster()
    task = getattr(args, "resume_task", None) or Push(
        args.mode, levels, args.failures, settings.get("skip_manual", True)
    )
    yield_at = getattr(args, "yield_at", None)
    vision = Recognizer(ROOT, BASE / "templates")
    if not vision.examples:
        raise ValueError("缺少场景识别资源，请将 AJA 完整包重新解压到新文件夹")
    matcher = LineupMatcher(vision.hero_matcher, log).load()
    deadline = time.monotonic() + 20
    last_scene = None
    actions = 0
    while True:
        if control and control.stopped.is_set():
            return
        if control and control.paused.is_set():
            paused_at = time.monotonic()
            if hasattr(control, "acknowledge_pause"):
                control.acknowledge_pause()
            while control.paused.is_set():
                if control.stopped.wait(0.1):
                    return
            deadline = time.monotonic() + 20
            if task.filter_clicked is not None:
                task.filter_clicked += time.monotonic() - paused_at
            task.previous = task.evaluated = None
            task.last_missing = task.empty_since = None
            task.transition.last_box = task.transition.loading_since = None
            task.navigator.retry_box = task.navigator.unexpected = None
            last_scene = None
        epoch = control.epoch if control else 0
        frame = device.read(vision)
        obs = task.navigator.observe(vision, frame, args.mode)
        if control and (
            epoch != control.epoch
            or control.paused.is_set()
            or control.stopped.is_set()
        ):
            continue
        now = time.monotonic()
        detail = f"点击{task.pending[1]}后" if task.pending else ""
        if now >= deadline or task.transition.recovering:
            obs = task.navigator.stalled_page(obs, vision, frame)
        deadline = task.transition.check_deadline(
            obs, now, deadline, log, detail + "未确认页面变化"
        )
        display_scene = obs.display_scene
        if display_scene != last_scene:
            last_scene = display_scene
            if hasattr(control, "update_scene"):
                control.update_scene(display_scene)
            route = (
                task.navigator.path(display_scene, args.mode)
                if display_scene not in {HOSTED, HOST_DIALOG}
                else None
            )
            log(
                task.navigator.route_note
                or " → ".join(
                    [display_scene or "识别中"] + [dest for _, dest in route or []]
                )
            )
        if (
            yield_at is not None
            and now >= yield_at
            and not obs.dismiss_hint
            and obs.scene == AUTO_BATTLE
            and not task.exiting
            and args.run
        ):
            # Leave the screen to the next task. Only logical push progress
            # survives the handoff; coordinates and in-flight actions expire.
            task.pending = None
            task.transition.reset()
            task.reset_list()
            task.failure_seen = False
            log("悬赏复查到期，暂存当前推图进度")
            return task
        if obs.scene in {AUTO_BATTLE, MANUAL_BATTLE} and not obs.dismiss_hint:
            deadline = now + 20
            task.pending = None
            task.failure_seen = False
            task.transition.reset()
            if control and control.demo and obs.scene == AUTO_BATTLE:
                log("已确认自动战斗中，演示结束，游戏继续自动战斗。")
                return
            if control:
                control.stopped.wait(0.4)
            continue
        if control and control.demo and obs.scene in (FAIL, WIN):
            log("已到战斗结算，演示结束。")
            return
        previous_state = vars(task).copy()
        action = task.decide(obs, frame, matcher, now)
        if action == "完成":
            log("本模式阵容用尽，已退出")
            return
        hit = obs.action_hit(action)
        swipe = (360, 340, 360, 995, 380) if action == "滚回顶部" else None
        if not swipe and not hit:
            continue
        if control and (
            epoch != control.epoch
            or control.paused.is_set()
            or control.stopped.is_set()
        ):
            vars(task).update(previous_state)
            continue
        if actions >= 12 and control and control.demo:
            raise RuntimeError("演示达到 12 步上限")
        control_name = f"（{hit.name}）" if hit and hit.name != action else ""
        retry = task.navigator.retry_note(obs, action)
        log(
            f"{display_scene} · {action}{control_name}{retry}  连续失败 {task.failures}"
        )
        if not args.run:
            return
        if hasattr(control, "submit") and not control.submit(epoch):
            vars(task).update(previous_state)
            continue
        if swipe:
            device.swipe(*swipe)
        else:
            device.tap(hit.box)
        actions += 1
        task.submitted(obs, action)
        deadline = time.monotonic() + (60 if action == "开始游戏" else 20)
