import json
import threading
import time
from collections import deque
from types import SimpleNamespace

from merlin.device import ADB, AdbDevice
from merlin.mumu import Bootstrap, Cancelled, running_serial
from merlin.hunt_quota import HuntQuota, REVIEW_MINUTES, seconds_to_reset
from merlin.tasks import arena, guild, push, roster_scan, routine
from recognition import ARENA, FRONT, HUNT, TRIAL, MAIL, FRIENDS

CONFIG = push.BASE / "config" / "scheduler.json"
MODES = ("幻灵挑战", "普通挑战", "循环推图")
ACTIVE = {"运行中", "暂停中", "已暂停", "停止中"}
PUSH_KEYS = ("phantom", "normal", "cycle")
TASKS = {
    "hunt": HUNT,
    "front": FRONT,
    **dict(zip(PUSH_KEYS, MODES)),
    "arena": ARENA,
    "scan": "角色识别",
    "mail": MAIL,
    "friends": FRIENDS,
    "trial": TRIAL,
}
GROUPS = {
    "公会玩法": ("hunt", "front"),
    "推图": PUSH_KEYS,
    "竞技场": ("arena",),
    "角色管理": ("scan",),
    "日常任务": ("mail", "friends", "trial"),
}
TITLES = dict(TASKS, arena="普通竞技场")
LEGACY = ("hunt", "front", "arena", "push")
DEFAULT_TASKS = dict(
    auto_launch=True,
    mumu_index="",
    roster_tip_seen=False,
    task_order=list(LEGACY),
    push_enabled=True,
    front_enabled=False,
    hunt_enabled=False,
    arena_enabled=False,
    force_sweep=True,
    arena_opponent=1,
    trial_refined=False,
    hunt_level=0,
    hunt_keep=0,
)


def queue_keys(settings):
    if "queue" in settings:
        return list(settings["queue"])
    order = settings.get("task_order", LEGACY)
    if (
        not isinstance(order, (tuple, list))
        or len(order) != len(LEGACY)
        or not all(k in order for k in LEGACY)
    ):
        order = LEGACY
    return [
        PUSH_KEYS[MODES.index(settings["mode"])] if k == "push" else k
        for k in order
        if settings[f"{k}_enabled"]
    ]


def with_queue(settings, keys):
    if any(not isinstance(key, str) or key not in TASKS for key in keys):
        raise ValueError("清单里有无法识别的任务")
    return dict(settings, queue=list(keys))


def task_names(settings):
    return [TASKS[key] for key in queue_keys(settings)]


def load_settings():
    legacy = push.BASE / "game_bot_config.json"
    if CONFIG.exists():
        saved = json.loads(CONFIG.read_text(encoding="utf8"))
        return {**DEFAULT_TASKS, **saved}
    old = (
        json.loads(legacy.read_text(encoding="utf8")).get("push_settings", {})
        if legacy.exists()
        else {}
    )
    return dict(
        **DEFAULT_TASKS,
        # Fresh installs start only the tasks explicitly added by the player.
        queue=[],
        mode=MODES[0],
        failures=old.get("retry_count", 2),
        skip_manual=old.get("skip_manual", True),
        serial="",
        adb=str(ADB) if ADB.exists() else "adb",
    )


class Scheduler:
    demo = False

    def __init__(self):
        self.lock = threading.RLock()
        self.settings = load_settings()
        # Old profiles kept the phantom values in the unprefixed fields.
        for key in PUSH_KEYS[1:]:
            for field in ("skip_manual", "failures"):
                self.settings.pop(f"{key}_{field}", None)
        self.settings.pop("hunt_interval", None)
        self.settings["force_sweep"] = True
        self.hunt_quota = None
        self.device = None
        self.current_index = None
        self.paused = threading.Event()
        self.stopped = threading.Event()
        self.epoch = 0
        self.status = "待机"
        self.scene = self.mode = self.serial = ""
        self.started = self.elapsed = 0
        self.logs = deque(maxlen=300)
        self.deferred = ""
        self.log("调度器已就绪")

    def log(self, message, kind="任务"):
        with self.lock:
            self.logs.append((time.strftime("%H:%M:%S"), kind, message))

    def snapshot(self):
        with self.lock:
            elapsed = time.monotonic() - self.started if self.started else self.elapsed
            return dict(
                status=self.status,
                current_index=self.current_index,
                scene=self.scene,
                mode=self.mode,
                serial=self.serial,
                seconds=int(elapsed),
                logs=list(self.logs),
                settings=self.settings,
                deferred=self.deferred,
            )

    def save(self, data):
        if (
            set(data) - {"queue"} != set(self.settings) - {"queue"}
            or data["mode"] not in MODES
            or (
                "queue" in data
                and (
                    not isinstance(data["queue"], list)
                    or any(
                        not isinstance(k, str) or k not in TASKS for k in data["queue"]
                    )
                )
            )
        ):
            raise ValueError("请检查任务配置")
        if type(data["failures"]) is not int or data["failures"] not in (1, 2, 3):
            raise ValueError("换阵次数应为 1 到 3")
        if data["arena_opponent"] not in arena.OPPONENTS:
            raise ValueError("请选择有效的竞技场对手")
        data["force_sweep"] = True
        if not isinstance(data["skip_manual"], bool) or not isinstance(
            data["serial"], str
        ):
            raise ValueError("配置格式有误")
        if not isinstance(data["adb"], str) or not data["adb"].strip():
            raise ValueError("请填写 ADB 路径")
        if data.get("mumu_index") and not str(data["mumu_index"]).isdecimal():
            raise ValueError("请重新选择 MuMu 实例")
        for key, default in DEFAULT_TASKS.items():
            if type(data[key]) is not type(default):
                raise ValueError("任务设置格式有误")
        if not (0 <= data["hunt_level"] <= 999 and 0 <= data["hunt_keep"] <= 24):
            raise ValueError("请检查悬赏等级和保留次数")
        CONFIG.parent.mkdir(exist_ok=True)
        temp = CONFIG.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
        temp.replace(CONFIG)
        self.settings = data
        self.serial = ""

    def command(self, action, data=None):
        with self.lock:
            if action == "clear":
                self.logs.clear()
                return
            if action in ("save", "start") and self.status not in ACTIVE:
                previous_queue = queue_keys(self.settings)
                self.save(data)
                if action == "save":
                    if previous_queue != queue_keys(data):
                        names = " → ".join(TITLES[k] for k in queue_keys(data))
                        self.log(
                            "任务清单 · " + names if names else "已清空任务清单", "设置"
                        )
                    else:
                        self.log("设置已保存", "设置")
                    return
                if not task_names(data):
                    raise ValueError("请至少选择一项任务")
                self.deferred = ""
                self.paused.clear()
                self.stopped.clear()
                self.status = "运行中"
                self.scene = self.mode = ""
                self.current_index = None
                self.started = time.monotonic()
                self.log("启动队列 · " + " → ".join(task_names(data)))
                threading.Thread(target=self.worker, daemon=True).start()
            elif action == "pause" and self.status == "运行中":
                self.status = "暂停中"
                self.epoch += 1
                self.paused.set()
                self.log("正在等待当前操作结束")
            elif action == "resume" and self.status == "已暂停":
                self.status = "运行中"
                self.paused.clear()
                self.log("恢复任务，重新识别场景")
            elif action == "stop" and self.status in ACTIVE:
                self.status = "停止中"
                self.stopped.set()
            else:
                raise ValueError("任务状态已变化，请刷新后再试")

    def acknowledge_pause(self):
        with self.lock:
            if self.status == "暂停中":
                self.status = "已暂停"
                self.log("任务已暂停")

    def submit(self, epoch):
        with self.lock:
            return self.status == "运行中" and self.epoch == epoch

    def update_scene(self, scene):
        with self.lock:
            self.scene = scene or "识别中"

    def run_queue(self, serial):
        settings = self.settings
        # Expand the first pair in place. Only pushing repeats after the first pass.
        order = queue_keys(settings)
        jobs = deque()
        cycles = []
        for index, key in enumerate(order):
            if key == "cycle":
                pair = [(index, mode) for mode in MODES[:2]]
                cycles.extend(pair)
                jobs.extend(pair)
            else:
                jobs.append((index, TASKS[key]))
        review_index = None
        retry_at = None
        self.hunt_quota = (
            HuntQuota(CONFIG.with_name("hunt_daily.json"), serial)
            if "hunt" in order
            else None
        )
        reset_at = None
        suspended = None
        while not self.stopped.is_set():
            if self.paused.is_set():
                self.acknowledge_pause()
                self.stopped.wait(0.1)
                continue
            # Short jobs finish as a unit. A push can yield during automatic battle only.
            review = False
            if reset_at is not None and time.monotonic() >= reset_at:
                retry_at = reset_at
                reset_at = None
            if retry_at is not None and time.monotonic() >= retry_at:
                retry_at = None
                if self.hunt_quota.remaining != 0:
                    jobs.appendleft((review_index, HUNT))
                    review = True
                else:
                    self.deferred = ""
                    reset_at = time.monotonic() + seconds_to_reset()
            if not jobs and cycles:
                jobs.extend(cycles)
            if not jobs:
                if retry_at is None:
                    return
                with self.lock:
                    self.mode = "等待悬赏复查"
                self.stopped.wait(0.2)
                continue
            index, mode = jobs.popleft()
            key = order[index]
            with self.lock:
                self.current_index = index
                self.mode = (
                    "悬赏复查" if review else ("普通竞技场" if mode == ARENA else mode)
                )
                self.scene = ""
            self.log("进入" + self.mode)
            if key == "scan":
                roster_scan.run(settings, serial, self)
            elif mode in (MAIL, FRIENDS, TRIAL):
                routine.run(mode, settings, serial, self)
            elif mode == ARENA:
                arena.run(settings, serial, self)
            elif mode in (HUNT, FRONT):
                if (
                    mode == HUNT
                    and self.hunt_quota.remaining == 0
                    and settings["hunt_keep"] == 24
                ):
                    self.log("今日加入奖励已用完，已设置不搜寻，跳过悬赏")
                    reason = ""
                else:
                    reason = guild.run(mode, settings, serial, self, review=review)
                if mode == HUNT:
                    review_index = index
                    retry_at = reset_at = None
                    self.deferred = ""
                    if self.hunt_quota.remaining == 0:
                        self.log("今日加入奖励已用完，UTC 00:00 刷新")
                        reset_at = time.monotonic() + seconds_to_reset()
                    elif reason:
                        retry_at = time.monotonic() + REVIEW_MINUTES * 60
                        self.deferred = f"{reason}，{REVIEW_MINUTES} 分钟后复查"
                        self.log(self.deferred)
            else:
                push_settings = dict(settings, mode=mode)
                args = SimpleNamespace(
                    mode=mode,
                    failures=push_settings["failures"],
                    serial=serial,
                    adb=settings["adb"],
                    run=True,
                    yield_at=retry_at if retry_at is not None else reset_at,
                    resume_task=suspended,
                )
                if suspended is not None:
                    self.log("悬赏复查结束，恢复" + mode)
                suspended = push.run(args, push_settings, self.log, self)
                if suspended is not None:
                    # The due review is inserted ahead of this same mode at
                    # the top of the loop, including during cyclic pushing.
                    jobs.appendleft((index, mode))

    def worker(self):
        settings = self.settings
        result = "已完成"
        try:
            if settings["auto_launch"]:
                with self.lock:
                    self.mode = "启动准备"
                serial = Bootstrap(settings, self).open()
            else:
                serial = running_serial(
                    settings["adb"], settings["serial"], settings["mumu_index"]
                )
            with self.lock:
                self.serial = serial
                self.device = AdbDevice(settings["adb"], serial)
            self.log("已选择 " + serial, "设备")
            if settings["auto_launch"]:
                self.update_scene("等待游戏就绪")
                routine.run_task(routine.LoginTask(self.log), settings, serial, self)
                if self.stopped.is_set():
                    return
                self.log("游戏已就绪，开始执行清单")
            self.run_queue(serial)
        except Cancelled:
            result = "已停止"
        except Exception as exc:
            self.log(str(exc), "错误")
            result = "异常"
        finally:
            with self.lock:
                self.elapsed = time.monotonic() - self.started
                self.started = 0
                self.device = None
                self.status = "已停止" if self.stopped.is_set() else result
                self.log("任务" + self.status)
