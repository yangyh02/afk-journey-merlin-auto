"""Folder updates. The launcher calls apply_pending before importing any task modules."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
REPO = "yangyh02/afk-journey-merlin-auto"
SITE = f"https://github.com/{REPO}/releases"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=100"
STATE = "aja-installed.json"
WORK = ".aja-update"
GROUPS = {
    "app": (
        "sponsor_qrcode.png",
        "recognition.py",
        "hero_metadata.py",
        "navigation.py",
        "merlin",
    ),
    "scenes": ("navigation.json", "scene_outcomes.json", "resources/scenes"),
    "heroes": ("templates", "resources/hero_live.npz"),
}
LABELS = {"app": "程序与模型", "scenes": "导航与场景", "heroes": "角色库"}
LIMIT = 128 * 1024 * 1024


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def version(text):
    if not re.fullmatch(r"\d+\.\d+\.\d+", text):
        raise ValueError("版本号不正确")
    return tuple(map(int, text.split(".")))


def installed(root=ROOT):
    file = root / STATE
    return json.loads(file.read_text("utf8")) if file.is_file() else None


def choose(local, releases):
    tags = {
        r["tag_name"][5:]: r
        for r in releases
        if not r.get("draft")
        and re.fullmatch(r"aja-v\d+\.\d+\.\d+", r.get("tag_name", ""))
    }
    if not tags:
        return None
    latest = max(tags, key=version)
    if version(latest) <= version(local["version"]):
        return None
    assets = {a["name"]: a for a in tags[latest]["assets"] if a["state"] == "uploaded"}
    result = {"version": latest, "url": f"{SITE}/tag/aja-v{latest}", "changes": {}}
    for group in GROUPS:
        name = f"aja-app-{local['base']}.zip" if group == "app" else f"aja-{group}.zip"
        asset = assets.get(name, {})
        sha = asset.get("digest") or ""
        if (
            not re.fullmatch("sha256:[a-f0-9]{64}", sha)
            or not 0 < asset["size"] <= LIMIT
        ):
            return dict(result, full=True)
        if local["packs"].get(group) != sha[7:]:
            result["changes"][group] = (name, sha[7:], asset["size"])
    return result


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "AJA-Desktop"})
    return urllib.request.urlopen(request, timeout=30)


def check(local):
    with fetch(API) as response:
        return choose(local, json.load(response))


def stage(plan, root=ROOT):
    local = installed(root)
    if plan.get("full") or version(local["version"]) >= version(plan["version"]):
        raise ValueError("请重新检查版本")
    pending = root / WORK
    with TemporaryDirectory(dir=root) as tmp:
        work = Path(tmp)
        for group, (name, sha, size) in plan["changes"].items():
            target = work / (group + ".zip")
            url = f"{SITE}/download/aja-v{plan['version']}/{name}"
            with fetch(url) as response, target.open("wb") as out:
                while chunk := response.read(256 * 1024):
                    if out.tell() + len(chunk) > size:
                        raise ValueError("下载大小异常")
                    out.write(chunk)
            if target.stat().st_size != size or digest(target) != sha:
                raise ValueError("组件校验失败，请重试")
            local["packs"][group] = sha
        local["version"] = plan["version"]
        (work / STATE).write_text(json.dumps(local), encoding="utf8")
        work.rename(pending)


def reserved(name):
    if hasattr(os.path, "isreserved"):
        return os.path.isreserved(name)
    return Path(name).is_reserved()


def unpack(path, group, dest):
    with zipfile.ZipFile(path) as z:
        total = 0
        seen = set()
        for info in z.infolist():
            name = info.filename
            parts = name.split("/")
            total += info.file_size
            if (
                total > LIMIT
                or name.lower() in seen
                or "\\" in name
                or ":" in name
                or any(
                    p in ("", ".", "..") or p.rstrip(" .") != p or reserved(p)
                    for p in parts
                )
                or not any(
                    name == prefix or name.startswith(prefix + "/")
                    for prefix in GROUPS[group]
                )
            ):
                raise ValueError("更新包包含无效路径或大小异常")
            seen.add(name.lower())
            target = dest / name
            target.parent.mkdir(exist_ok=True, parents=True)
            with z.open(info) as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
    if not all((dest / p).exists() for p in GROUPS[group]):
        raise ValueError("组件文件不完整")


class RejectedUpdate(ValueError):
    """A bad download was discarded before any installed file was changed."""


def prepare_update(work, local, temp):
    new = installed(work)
    if (
        not new
        or local["base"] != new["base"]
        or version(new["version"]) <= version(local["version"])
    ):
        raise ValueError("更新版本不兼容")
    changed = []
    for group, paths in GROUPS.items():
        if local["packs"][group] == new["packs"][group]:
            continue
        file = work / (group + ".zip")
        if digest(file) != new["packs"][group]:
            raise ValueError("更新包已损坏")
        unpack(file, group, temp)
        changed.extend(paths)
    shutil.copyfile(work / STATE, temp / STATE)
    return changed


def apply_pending(root=ROOT):
    work = root / WORK
    if not work.exists():
        return
    # Restore an interrupted swap before reading the installed version.
    managed = [p for paths in GROUPS.values() for p in paths] + [STATE]
    backup = work / "previous"

    def restore():
        for rel in reversed(managed):
            saved = backup / rel
            if saved.exists():
                target = root / rel
                if target.exists():
                    if target.is_dir():
                        shutil.rmtree(target)
                    else:
                        target.unlink()
                saved.rename(target)

    restore()
    local = installed(root)
    if not local:
        raise ValueError("缺少安装信息，请重新解压完整包")
    with TemporaryDirectory(dir=root) as tmp:
        temp = Path(tmp)
        try:
            changed = prepare_update(work, local, temp)
        except (
            ValueError,
            TypeError,
            KeyError,
            FileNotFoundError,
            zipfile.BadZipFile,
        ) as exc:
            # Only retire invalid downloads after a successful restore. Keep
            # interrupted swaps and transient I/O failures retryable.
            if backup.exists() and any(p.is_file() for p in backup.rglob("*")):
                raise
            work.rename(temp / "rejected")
            raise RejectedUpdate(
                "更新文件损坏或不兼容，已保留原版本。请在「设备设置」中重新检查更新。"
            ) from exc
        try:
            for rel in changed + [STATE]:
                saved = backup / rel
                saved.parent.mkdir(parents=True, exist_ok=True)
                (root / rel).rename(saved)
                (temp / rel).rename(root / rel)
            # Publish the new state by atomically retiring the pending directory.
            os.rename(work, temp / "done")
        except Exception:
            restore()
            raise
