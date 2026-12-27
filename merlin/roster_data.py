"""Single on-disk roster for the editor, recognition task and push runner."""

from pathlib import Path
from tempfile import NamedTemporaryFile

from hero_metadata import HERO_CN_NAMES

FILE = Path(__file__).resolve().parents[1] / "warehouse_heroes.txt"
IDS = {name: key for key, name in HERO_CN_NAMES.items()}


def read_roster(path=FILE):
    original = path.read_bytes() if path.exists() else b""
    levels = dict.fromkeys(HERO_CN_NAMES, "高")
    levels.update(
        line.split(",", 1)
        for line in original.decode("utf-8-sig").splitlines()
        if "," in line
    )
    return original, levels


def write_roster(path, original, levels):
    data = "".join(f"{k},{v}\n" for k, v in levels.items()).encode("utf8")
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        stream.write(data)
    try:
        if (path.read_bytes() if path.exists() else b"") != original:
            raise ValueError("角色仓库已被其他程序修改，请重新打开后核对")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return data
