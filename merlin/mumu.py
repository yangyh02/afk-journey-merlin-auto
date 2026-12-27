"""Target one MuMu instance through its local manager. No desktop focus or clicks."""

import json
import re
import subprocess
import time
from pathlib import Path


def run(*args, timeout=5):
    proc = subprocess.run(
        list(map(str, args)),
        capture_output=True,
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode:
        raise RuntimeError(
            proc.stderr.decode("utf8", "replace").strip()[:160] or "MuMu 命令失败"
        )
    return proc.stdout.decode("utf-8-sig", "replace").strip()


def manager(adb, *args):
    exe = Path(adb).with_name("MuMuManager.exe")
    if not exe.is_file():
        raise FileNotFoundError("请在设备设置选择与 MuMuManager.exe 同目录的 adb.exe")
    raw = run(exe, *args)
    try:
        data = json.loads(raw)
    except ValueError:
        raise RuntimeError("MuMu 未返回有效的设备信息") from None
    if not isinstance(data, dict) or data.get("errcode"):
        raise RuntimeError(
            str(data.get("errmsg") if isinstance(data, dict) else "MuMu 返回格式错误")
        )
    return data


def offline_port(adb, index):
    # info omits adb_port while the instance is shut down.
    roots = Path(adb).parent.parent / "vms"
    for path in roots.glob(f"*-{index}/configs/vm_config.json"):
        try:
            doc = json.loads(path.read_text(encoding="utf-8-sig"))
            return int(doc["vm"]["nat"]["port_forward"]["adb"]["host_port"])
        except (OSError, ValueError, KeyError, TypeError):
            continue


def instances(adb):
    result = []
    for d in manager(adb, "info", "-v", "all").values():
        if not isinstance(d, dict) or not str(d.get("index", "")).isdecimal():
            continue
        index = str(d["index"])
        port = d.get("adb_port") or offline_port(adb, index)
        result.append(dict(d, index=index, serial=f"127.0.0.1:{port}" if port else ""))
    return result


def choose(devices, settings):
    index, serial = (
        settings.get("mumu_index", ""),
        settings["serial"].replace("localhost:", "127.0.0.1:"),
    )
    if index:
        matches = [d for d in devices if d["index"] == index]
    elif serial:
        matches = [d for d in devices if d["serial"] == serial]
    elif len(devices) == 1:
        matches = devices
    else:
        matches = [d for d in devices if d.get("is_process_started")]
    if len(matches) != 1:
        raise ValueError("无法确定目标 MuMu，请在设备设置中选择实例并保存")
    return matches[0]


def running_serial(adb, serial, index):
    """Resolve a selected instance against the running VM before testing or using it."""
    if not index and serial:
        return serial
    device = choose(instances(adb), {"mumu_index": index, "serial": ""})
    index = device["index"]
    if not device.get("is_process_started"):
        raise ValueError(f"请先启动 MuMu {index} 号实例")
    # The saved address and offline_port() can both be stale after a port change.
    port = device.get("adb_port")
    if not port or device.get("is_android_started") is False:
        raise ValueError(f"MuMu {index} 号实例尚未就绪，请稍后重试")
    return f"127.0.0.1:{port}"


def game_package(apps):
    candidates = []
    for package, info in apps.items():
        if not isinstance(info, dict) or not re.fullmatch(
            r"[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+", package
        ):
            continue
        name = re.sub(r"[\s:：·]+", "", str(info.get("app_name", ""))).casefold()
        if package == "com.lilithgame.igame.android.cn" or name in {
            "剑与远征启程",
            "劍與遠征啟程",
            "afkjourney",
        }:
            candidates.append(package)
    if apps.get("active") in candidates:
        return apps["active"]
    if len(candidates) > 1:
        raise ValueError("该实例装有多个版本的启程，请先打开要使用的版本")
    return candidates[0] if candidates else None


class Cancelled(Exception):
    """Stop during a boot poll without dispatching the queue."""


class Bootstrap:
    def __init__(self, settings, control):
        self.settings = settings
        self.adb = settings["adb"]
        self.control = control

    def checkpoint(self):
        while not self.control.stopped.is_set():
            if not self.control.paused.is_set():
                return
            self.control.acknowledge_pause()
            self.control.stopped.wait(0.1)
        raise Cancelled

    def status(self, message):
        self.control.update_scene(message)
        self.control.log(message, "设备")

    def launch(self, *args):
        self.checkpoint()
        try:
            manager(self.adb, "control", "-v", self.index, *args)
        except subprocess.TimeoutExpired:
            # The request may already be accepted. Poll the target rather
            # than submitting a second launch or stopping on a slow machine.
            self.status("等待 MuMu 确认启动状态")

    def wait(self, probe, seconds, error):
        remaining = seconds
        last = ""
        while remaining > 0:
            self.checkpoint()
            start = time.monotonic()
            try:
                value = probe()
                if value:
                    return value
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                last = str(exc)
            self.control.stopped.wait(0.8)
            remaining -= time.monotonic() - start
        raise TimeoutError(error + (f" · {last}" if last else ""))

    def android(self):
        d = manager(self.adb, "info", "-v", self.index)
        if (
            str(d.get("index")) != self.index
            or not d.get("is_android_started")
            or not d.get("adb_port")
        ):
            return
        serial = f"127.0.0.1:{d['adb_port']}"
        try:
            if (
                run(
                    self.adb,
                    "-s",
                    serial,
                    "shell",
                    "getprop",
                    "sys.boot_completed",
                    timeout=3,
                )
                == "1"
            ):
                return serial
        except (RuntimeError, subprocess.TimeoutExpired):
            run(self.adb, "connect", serial, timeout=3)

    def open(self):
        self.checkpoint()
        device = choose(instances(self.adb), self.settings)
        self.index = device["index"]
        target = ("control", "-v", self.index)
        if not device.get("is_process_started"):
            self.status(f"启动 MuMu · {self.index} 号实例")
            self.launch("launch")
        self.status(f"连接 MuMu · {self.index} 号实例")
        serial = self.wait(self.android, 120, "MuMu 未就绪，请检查实例和 ADB 连接")
        self.checkpoint()

        def app_info():
            return manager(self.adb, *target, "app", "info", "-i")

        def locate():
            apps = app_info()
            package = game_package(apps)
            if package:
                return package, apps.get("active")

        package, active = self.wait(
            locate, 15, "未找到《剑与远征：启程》，请检查实例和游戏版本"
        )
        if active != package:
            self.status("启动《剑与远征：启程》")
            self.launch("app", "launch", "-pkg", package)
            self.wait(
                lambda: app_info().get("active") == package,
                60,
                "游戏未进入前台，请检查模拟器",
            )
        self.checkpoint()
        return serial
