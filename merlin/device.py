"""Discover MuMu's ADB without tying the release to a developer's install."""

import json
import struct
import subprocess
from io import BytesIO

import cv2
import numpy as np
from PIL import Image
import os
from pathlib import Path
import shutil


def default_adb():
    roots = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
    ]
    folders = [Path(__file__).resolve().parents[1] / "tools" / "adb"]
    for root in roots:
        for product in ("MuMuPlayer-12.0", "MuMuPlayer"):
            folders.extend(
                (root / "Netease" / product / "nx_main", root / product / "nx_main")
            )
    candidates = [p / "adb.exe" for p in folders]
    return next(
        (p for p in candidates if p.is_file()), Path(shutil.which("adb") or "adb")
    )


ROOT = Path(__file__).resolve().parents[1] / "dataset"
ADB = default_adb()


def detect(adb):
    manager = Path(adb).with_name("MuMuManager.exe")
    if not manager.is_file():
        return ""
    try:
        raw = subprocess.check_output(
            [str(manager.resolve()), "info", "-v", "all"],
            timeout=4,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        devices = [
            f"127.0.0.1:{d['adb_port']}"
            for d in json.loads(raw.decode(errors="replace")).values()
            if d.get("is_process_started") and d.get("adb_port")
        ]
        return devices[0] if len(devices) == 1 else ""
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


def capture(adb, serial):
    serial = serial or detect(adb)
    if not serial:
        raise ValueError("请填写实例的 ADB 地址或设备序列号")

    def run(*args):
        return subprocess.run(
            [adb, *args],
            timeout=8,
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    # MuMu supports raw RGBA. Only reconnect when a capture actually fails.
    try:
        raw = run("-s", serial, "exec-out", "screencap").stdout
    except subprocess.TimeoutExpired:
        raw = b""
    if len(raw) >= 12:
        width, height, fmt = struct.unpack_from("<III", raw)
        header = len(raw) - width * height * 4
        if width and height and header in (12, 16) and fmt in (1, 2, 5):
            return Image.frombytes(
                "RGBA",
                (width, height),
                raw[header:],
                "raw",
                "BGRA" if fmt == 5 else "RGBA",
            ).convert("RGB")
    if ":" in serial and not raw:
        run("connect", serial)
    result = run("-s", serial, "exec-out", "screencap", "-p")
    if not result.stdout.startswith(b"\x89PNG"):
        raise ValueError(
            result.stderr.decode(errors="replace") or "截图失败，请检查实例与 ADB 地址"
        )
    return Image.open(BytesIO(result.stdout)).convert("RGB")


class LandscapeError(ValueError):
    pass


class AdbDevice:
    """Device boundary. Task coordinates always refer to the current 720x1280 view."""

    def __init__(self, adb, serial):
        self.adb, self.serial = adb, serial or detect(adb)
        if not self.serial:
            raise ValueError("请选择要连接的设备")
        self.view = None

    def read(self, vision):
        self.view = None
        raw = cv2.cvtColor(
            np.asarray(capture(self.adb, self.serial)), cv2.COLOR_RGB2BGR
        )
        if raw.shape[0] < raw.shape[1]:
            raise LandscapeError("请切换到竖屏游戏画面")
        frame, self.view = vision.screen.prepare(raw)
        return frame

    def _send(self, *args):
        subprocess.run(
            [self.adb, "-s", self.serial, "shell", "input", *map(str, args)],
            timeout=5,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def tap(self, box):
        x, y, w, h = box
        self._send("tap", *self.view.point(x + w // 2, y + h // 2))

    def swipe(self, x, y, u, v, duration):
        self._send(
            "swipe",
            *self.view.point(int(x), int(y)),
            *self.view.point(int(u), int(v)),
            duration,
        )


def for_task(control, adb, serial):
    return getattr(control, "device", None) or AdbDevice(adb, serial)
