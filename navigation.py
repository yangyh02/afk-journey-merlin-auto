import json
import time
from collections import deque
from pathlib import Path
from recognition import (
    ARENA,
    ARENA_FIGHT,
    AUTO_BATTLE,
    AUTO_DIALOG,
    AUTO_LABEL,
    BACK_HINT,
    HOSTED,
    HOST_DIALOG,
    HUNT,
    BATTLE_SCENES,
    NO_GENERIC_EXIT,
    MANUAL_BATTLE,
    MONTHLY,
    OPPONENT,
    PAUSE_MENU,
    TICKET,
    TRIAL,
    TRIAL_FORM,
    TRIAL_WIN,
    Observation,
    DIRECTORY,
    GUILD_MENU,
    WAREHOUSE,
    EXIT,
    EXIT_CONTROLS,
    LOADING,
    REGULAR_MENU,
    directory_page,
)


# Navigation edges are reversible. Other actions must opt in by scene, never
# by a shared icon or by elapsed time alone. Spending actions stay unlisted.
RETRYABLE = {
    (TRIAL_WIN, EXIT),
    (TRIAL, "挑战"),
    (TRIAL_FORM, "自动挑战"),
    (AUTO_BATTLE, MONTHLY),
    (HOSTED, HOSTED),
    (AUTO_BATTLE, AUTO_LABEL),
    (MANUAL_BATTLE, "暂停"),
    (PAUSE_MENU, EXIT),
    (PAUSE_MENU, "继续"),
    (AUTO_DIALOG, "否定"),
    (ARENA, "开始挑战"),
    (OPPONENT, "战斗1"),
    (OPPONENT, "战斗2"),
    (OPPONENT, "战斗3"),
    (ARENA_FIGHT, "跳过"),
    ("战斗结束-胜利", EXIT),
    ("战斗结束-失败", "再次挑战"),
}


def same_box(previous, current):
    return (
        previous is not None and max(abs(a - b) for a, b in zip(previous, current)) <= 5
    )


def battle_action(obs, *, leaving, requested=False):
    """Only a deliberate tap on auto status authorizes turning off auto play."""
    if obs.dismiss_hint:
        return None
    if obs.scene == AUTO_BATTLE and leaving:
        # Any tap opens the dialog. Use the detected status strip, away from
        # other controls, when the monthly shortcut is absent.
        action = MONTHLY if obs.action_hit(MONTHLY) else AUTO_LABEL
    elif obs.scene == AUTO_DIALOG and obs.action_hit(AUTO_DIALOG):
        action = "确认" if leaving and requested else "否定"
    elif obs.scene == MANUAL_BATTLE and leaving:
        action = "暂停"
    elif obs.scene == PAUSE_MENU:
        action = EXIT if leaving else "继续"
    else:
        return None
    return action if obs.action_hit(action) else None


class Navigator:
    def __init__(self, goal=None, *, task_scenes=()):
        self.goal = goal
        self.task_scenes = frozenset(task_scenes)
        self.graph = json.loads(
            Path(__file__).with_name("navigation.json").read_text(encoding="utf8")
        )
        self.outcomes = json.loads(
            Path(__file__).with_name("scene_outcomes.json").read_text(encoding="utf8")
        )
        self.previous = self.action = None
        self.unexpected = None
        self.route_note = ""
        self.retry_key = self.retry_box = None
        self.attempts = 0
        self.retry_after = 0
        self.resuming = False

    @property
    def expected(self):
        edges = self.graph.get(self.previous, {})
        branches = self.outcomes.get(self.previous, {})
        if self.action:
            if self.action in branches:
                return set(branches[self.action])
            if edges.get(self.action) == DIRECTORY:
                # A fast transition may skip the unselected directory frame.
                return {DIRECTORY, REGULAR_MENU, GUILD_MENU}
            if self.action in edges:
                return {edges[self.action]}
            if self.action == EXIT:
                return {dest for name, dest in edges.items() if name in EXIT_CONTROLS}
            return set(branches.get("*", ()))
        return set(edges.values()).union(*branches.values())

    def submitted(self, obs, action, now=0):
        self.retry_box = self.unexpected = None
        if obs.dismiss_hint:
            # The overlay owns this tap. Its guard already waits for two clear
            # frames. Re-localize without requiring the interrupted edge.
            self.previous = self.action = None
            self.resuming = True
            return
        if obs.scene and not obs.dismiss_hint and obs.scene != LOADING:
            self.previous, self.action = obs.scene, action
            key = obs.scene, action
            edges = self.graph.get(obs.scene, {})
            if (
                key not in RETRYABLE
                and action not in edges
                and not (
                    action == EXIT and any(name in edges for name in EXIT_CONTROLS)
                )
            ):
                key = None
            self.attempts = (
                self.attempts + 1 if key and key == self.retry_key else int(bool(key))
            )
            self.retry_key = key
            self.retry_after = now + 1 + self.attempts
            if action == "开始游戏":
                self.retry_after = now + 15
            elif action == DIRECTORY or (
                obs.scene in (REGULAR_MENU, GUILD_MENU) and action in edges
            ):
                # A cold module can retain the source page for several seconds.
                # Only defer retries. A recognized destination is usable immediately.
                self.retry_after = now + 4 + self.attempts

    def recover(self, obs, previous, now, *, leaving=False, target=None):
        """Replan on the source page. Never replay coordinates or an unverified transaction."""
        if self.retry_key != (obs.scene, previous) or now < self.retry_after:
            return None
        goal = target or self.goal
        if obs.scene in BATTLE_SCENES:
            action = battle_action(obs, leaving=leaving)
        elif (
            obs.scene != goal
            and goal
            and obs.scene in self.graph
            and (previous in self.graph[obs.scene] or previous == EXIT)
        ):
            action = self.next_action(obs, goal)
            # A fading bottom bar can make the exit arrow the only remaining
            # route on the source frame. Don't tap back during that transition.
            if (previous != EXIT and action == EXIT) or (
                previous == DIRECTORY and action != previous
            ):
                self.retry_box = None
                return None
        else:
            action = previous
        if not action:
            self.retry_box = None
            return None
        hit = obs.action_hit(action)
        if (
            not hit
            or obs.dismiss_hint
            or obs.context_note
            or (obs.scene == AUTO_BATTLE and not obs.action_hit(AUTO_LABEL))
            or (obs.scene == AUTO_DIALOG and not obs.action_hit(AUTO_DIALOG))
        ):
            self.retry_box = None
            return None
        old, self.retry_box = self.retry_box, (action, hit.box)
        if not old or old[0] != action or not same_box(old[1], hit.box):
            return None
        if self.attempts >= 3 and action == previous:
            raise TimeoutError(f"{action}已点击 3 次，仍在{obs.scene}，停止重试")
        return action

    def retry_note(self, obs, action):
        if not obs.dismiss_hint and self.retry_key and self.retry_key[0] == obs.scene:
            if self.retry_key[1] != action:
                return f" · 原动作{self.retry_key[1]}未生效，已重新规划"
            return f" · 仍在原场景，重试 {self.attempts}/2"
        return ""

    def needs_recovery(self, obs):
        scene = obs.scene
        if self.resuming:
            return True
        if self.previous and scene != self.previous:
            if scene not in self.expected and scene not in self.outcomes.get(
                self.previous, {}
            ).get("*", ()):
                return True
        elif self.action and time.monotonic() >= self.retry_after:
            return True
        # A reward can leave the bounty title and exit visible while covering
        # the actual controls. Do not wait for OCR or an action timeout here.
        if scene == HUNT and not obs.action_hit("搜寻精怪"):
            return True
        if scene == self.goal or scene in self.task_scenes:
            return not any(
                h.accepted and h.name not in EXIT_CONTROLS and h.name != scene
                for h in obs.elements
            )
        return bool(self.goal and self.next_action(obs, self.goal) is None)

    def observe(self, vision, frame, mode=None):
        self.route_note = ""
        expected = self.expected
        if self.goal == TRIAL and self.previous == TRIAL_FORM:
            expected.add(TRIAL_FORM)
        elif self.goal != TRIAL or self.action != "挑战":
            expected.discard(TRIAL_FORM)
        # A shortlist only reduces work. It never counts as visual evidence or
        # grants permission to confirm an unexpected dialog.
        nearby = set()
        if self.previous and not self.resuming and not self.unexpected:
            nearby.update(expected)
            nearby.add(self.previous)
            nearby.update(self.outcomes.get(self.previous, {}).get("*", ()))
            if self.goal:
                nearby.add(self.goal)
        obs = vision.observe(
            frame,
            mode,
            detect_heroes=False,
            expected=expected,
            nearby_scenes=nearby,
            check_known=self.needs_recovery,
        )
        if (
            obs.scene
            and obs.scene != self.goal
            and obs.scene not in self.task_scenes
            and self.goal
            and self.path(obs.scene, self.goal) is None
        ):
            obs = self.stalled_page(obs, vision, frame, checked=True)
        if not obs.scene or obs.scene == LOADING or obs.dismiss_hint:
            self.unexpected = self.retry_box = None
            return obs
        if self.resuming:
            self.resuming = False
            self.route_note = f"已回到{obs.scene}，继续{self.goal}"
        if obs.scene == self.previous:
            self.unexpected = None
            return obs  # stale frame after input, keep the pending expectation
        # During a tab switch or while leaving a card, only the shared
        # directory title may survive the animation. Keep the original edge
        # until the new scene appears or the retry window opens.
        if (
            obs.scene == DIRECTORY
            and self.previous in (REGULAR_MENU, GUILD_MENU)
            and self.action in self.graph[self.previous]
            and time.monotonic() < self.retry_after
        ):
            self.unexpected = self.retry_box = None
            return Observation(
                None, obs.candidates, [], [], context_note="等待玩法切换"
            )
        possible = self.expected
        spontaneous = self.outcomes.get(self.previous, {}).get("*", ())
        guarded = obs.scene in {AUTO_DIALOG, TICKET, HOST_DIALOG}
        if self.previous and obs.scene not in possible and obs.scene not in spontaneous:
            # A different page can be real (manual intervention, a skipped page
            # or an overlay). A conflicting purchase/confirmation never becomes
            # valid just because it has persisted for several frames.
            strict = self.previous == ARENA and self.action == "开始挑战"
            route = self.path(obs.scene, self.goal) if self.goal else None
            local = obs.scene == self.goal or obs.scene in self.task_scenes
            reroute = bool(
                self.action
                and possible
                and (local or route is not None)
                and not guarded
            )
            if (
                guarded
                or (strict and not reroute)
                or (reroute and self.unexpected != obs.scene)
            ):
                self.unexpected = obs.scene if reroute else None
                self.retry_box = None
                return Observation(
                    None,
                    obs.candidates,
                    [],
                    [],
                    context_note=f"{self.previous} → {obs.scene} 与场景关系冲突，等待重新识别",
                )
            if reroute:
                if local:
                    self.route_note = f"已定位到{obs.scene}，直接继续{self.goal}"
                else:
                    self.route_note = "重新规划 · " + " → ".join(
                        [obs.scene, *(dest for _, dest in route)]
                    )
        self.unexpected = self.retry_box = None
        self.previous, self.action = obs.scene, None
        return obs

    def path(self, start, goal, visible=None):
        queue = deque([(start, [])])
        seen = {start}
        while queue:
            scene, route = queue.popleft()
            if scene == goal:
                return route
            for button, destination in self.graph.get(scene, {}).items():
                # The hero hall is a task destination, not a shortcut between
                # menus. Entering it loads a separate roster and changes Back.
                if destination == WAREHOUSE and goal != WAREHOUSE:
                    continue
                if not route and visible is not None and button not in visible:
                    continue
                if destination not in seen:
                    seen.add(destination)
                    queue.append((destination, route + [(button, destination)]))
        return None

    def stalled_page(self, obs, vision, frame, *, checked=False):
        """A generic arrow may only leave a page with no usable route."""
        if obs.dismiss_hint or obs.context_note or obs.scene in NO_GENERIC_EXIT:
            return obs
        size = frame.shape[1], frame.shape[0]
        hint = None if checked else vision.find_dismiss(frame, size)
        if not hint and not (
            obs.scene
            and (
                obs.scene == self.goal
                or obs.scene in self.task_scenes
                or self.path(obs.scene, self.goal) is not None
            )
        ):
            hint = vision.find_back(frame, size)
        if not hint:
            return obs
        return Observation(None, obs.candidates, [hint], [], dismiss_hint=hint)

    def next_action(self, obs, goal):
        if obs.scene == LOADING or obs.dismiss_hint:
            return None
        visible = {hit.name for hit in obs.elements if hit.accepted}
        if obs.action_hit(EXIT):
            visible.update(EXIT_CONTROLS)
        card = goal if goal in (ARENA, TRIAL) else "挂机关卡"
        scroll_to_card = obs.scene == REGULAR_MENU and card not in visible
        if scroll_to_card:
            visible.add(card)
        # Wait for the intended tab or bottom icon on a partly drawn menu.
        # Filtering by a transient visible subset can select an unrelated exit.
        is_directory = directory_page(obs.scene or "")
        route = self.path(obs.scene, goal, None if is_directory else visible)
        if not route:
            return None
        button = route[0][0]
        if is_directory and button not in visible:
            return None
        if button in EXIT_CONTROLS:
            return EXIT
        if button == card and scroll_to_card:
            return "滚回顶部"
        if any(hit.accepted and hit.name == button for hit in obs.elements):
            return button
        return None


class TransitionGuard:
    """A loading screen and an unmatched overlay do not complete a graph edge."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.last_box = None
        self.last_hint = None
        self.back_since = 0
        self.retry_after = 0
        self.dismissed = False
        self.clear_frames = 0
        self.attempts = 0
        self.loading_since = None
        self.loading_left = 60.0
        self.recovering = False
        self.late_prompt = False

    def check_deadline(self, obs, now, deadline, log, detail):
        """Use existing observations. One bounded recovery window per action."""
        deadline = self.wait_for_load(obs.scene, now, deadline)
        if self.recovering and obs.dismiss_hint and not self.late_prompt:
            self.late_prompt = True
            deadline = max(deadline, now + 4)
        if now < deadline:
            return deadline
        if self.recovering:
            raise TimeoutError(
                f"{detail}，恢复后仍未确认，当前为{obs.display_scene or '未识别页面'}"
            )
        self.recovering = True
        log(f"{detail}，尝试关闭弹窗或返回已知页面")
        return now + 5

    def wait_for_load(self, scene, now, deadline):
        if self.loading_since is not None:
            elapsed = now - self.loading_since
            self.loading_left -= elapsed
            if self.loading_left <= 0:
                raise TimeoutError("加载过场累计超过 60 秒，已停止等待")
            deadline += elapsed
        self.loading_since = now if scene == LOADING else None
        return deadline

    def overlay_action(self, obs, now, *, reward_chain=False):
        """Only a stable recognized close hint is actionable on an unknown layer."""
        hit = obs.action_hit(EXIT)
        back = hit and hit.name == BACK_HINT
        if back:
            reward_chain = False
        if not hit or self.attempts >= (12 if reward_chain else 3):
            return None
        self.clear_frames = 0
        if self.dismissed and not reward_chain and now < self.retry_after:
            self.last_box = None
            return None
        stable = same_box(self.last_box, hit.box) and self.last_hint == hit.name
        self.last_hint = hit.name
        self.last_box = hit.box
        if back:
            if not stable:
                self.back_since = now
            if obs.scene or obs.context_note or now - self.back_since < 1.2:
                return None
        if stable:
            return EXIT
        return None

    def sent(self, now):
        self.recovering = False
        self.late_prompt = False
        self.attempts += 1
        self.retry_after = now + 3
        self.dismissed = True
        self.last_box = None

    def ready(self):
        self.last_box = None
        if not self.dismissed:
            return True
        self.clear_frames += 1
        if self.clear_frames < 2:
            return False
        self.dismissed = False
        return True
