"""Read-only template recognition for annotated MuMu frames."""

import json
from pathlib import Path
from collections import defaultdict
from dataclasses import dataclass

import cv2
import numpy as np

from merlin.warehouse_layout import BOXES, layout, MODEL as HALL_MODEL
from hero_metadata import HERO_CN_NAMES, HERO_RACE
from merlin.screen import ScreenMapper
from merlin.search import Pyramid, peak, nearby, intersect

Box = tuple[int, int, int, int]
DIRECTORY = "玩法目录"
LINEUP = "通关阵容"
LINEUP_MODES = ("普通挑战", "幻灵挑战")
LOADING = "加载过场"
STAGE_REWARD = "挂机关卡-奖励"
AUTO_BATTLE = "战斗中"
MANUAL_BATTLE = "战斗中（无自动）"
AUTO_DIALOG = "战斗暂停"
PAUSE_MENU = "暂停界面"
AUTO_LABEL = "自动战斗中"
MONTHLY = "月卡托管"
HOSTED = "月卡极速托管挑战中"
HOST_DIALOG = "是否退出挂机托管"
WAREHOUSE = "英雄厅堂"
LOGIN = "登录界面"
MONTH_REWARD = "月卡奖励"
WORLD = "世界"
MAIL = "邮件"
FRIENDS = "好友列表"
TRIAL = "女神试炼"
TRIAL_SWEEP = "女神试炼-扫荡"
TRIAL_WIN = "女神试炼-胜利"
TRIAL_FORM = "女神试炼-布阵"
FOLDED_LIST = "角色列表已收起"
ARENA = "竞技场"
OPPONENT = "选择对手"
ARENA_FORMATION = "竞技场-布阵"
ARENA_FIGHT = "战斗界面"
ARENA_WIN = "竞技场战斗胜利"
ARENA_LOSS = "竞技场战斗失败"
TICKET = "竞技场-购票界面"
GENERIC_CHOICES = {"确认", "确定", "取消", "否定", "对勾", "叉", "是", "否"}
BATTLE_SCENES = {AUTO_BATTLE, MANUAL_BATTLE, AUTO_DIALOG, PAUSE_MENU}
# These pages own their exit controls. Re-evaluate on each new frame so
# rewards immediately following a battle exit can still be dismissed.
NO_GENERIC_EXIT = BATTLE_SCENES | {
    ARENA_FIGHT,
    ARENA_WIN,
    ARENA_LOSS,
    TRIAL_WIN,
    "战斗结束-胜利",
    "战斗结束-失败",
    TICKET,
    HOST_DIALOG,
    LINEUP,
    LOADING,
}
DISMISS = "通用关闭提示"
BACK_HINT = "通用返回"
DISMISS_CONTROLS = ("点击空白处关闭", "点击空白关闭", "点击屏幕退出")
DISMISS_NAMES = {*DISMISS_CONTROLS, DISMISS}
EXIT = "退出"
HALL = "公会内"
HUNT = "狩猎悬赏"
FRONT = "结社战线"
SWEEP = "结社战线-扫荡"
GUILD_MENU = "玩法目录-公会玩法"
REGULAR_MENU = "玩法目录-常规玩法"
MOVING_SIGNS = {HUNT, "沙盘演兵"}
BOTTOM_NAV = {"神秘屋", "玩法目录", "英雄厅堂", "公会", "目录", EXIT}
EXIT_CONTROLS = (EXIT, "返回", "关闭阵容", *DISMISS_CONTROLS)
DIRECTORY_SHARED = frozenset(
    {
        "玩法目录",
        "退出",
        "目录",
        "神秘屋",
        "英雄厅堂",
        "公会",
        "常规玩法",
        "公会玩法",
        "活动",
    }
)
DIRECTORY_SCROLL_MARKERS = {
    "上段": frozenset(
        {"挂机关卡", "迷梦之域", "竞技场", "巅峰联赛", "女神试炼", "巅峰竞技场"}
    ),
    "下段": frozenset({"天穹试炼", "迷梦追猎", "异界迷宫", "超凡挑战", "荣誉对决"}),
}


def directory_page(scene):
    return scene == DIRECTORY or scene.startswith(DIRECTORY + "-")


def lineup_mode(scene):
    if scene == LINEUP:
        return "幻灵挑战"
    for mode in LINEUP_MODES:
        if scene in {f"{LINEUP}（{mode}）", f"{LINEUP}({mode})"}:
            return mode
    return None


def crop(image, box):
    x, y, width, height = box
    return image[y : y + height, x : x + width]


def read_image(path):
    return cv2.imdecode(
        np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR
    )


def match_template(frame, template, area):
    return peak(frame, template, area)


def find_sign(gray, reduced, template):
    """Guild signs move and scale independently as the camera follows the player."""
    h, w = gray.shape
    original = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
    best = match_template(gray, original, (0, 0, w, h))
    if best[0] >= 0.96:
        return best
    # Find the sign at half resolution, then verify the original pixels locally.
    candidates = []
    for percent in range(65, 136, 5):
        ratio = percent / 200
        small = cv2.resize(
            original, None, fx=ratio, fy=ratio, interpolation=cv2.INTER_AREA
        )
        score, box = match_template(reduced, small, (0, 0, w // 2, h // 2))
        if box and score >= 0.46:
            candidates.append((score, percent, box))
    for _, percent, (x, y, tw, th) in sorted(candidates, reverse=True)[:2]:
        left, top = max(0, 2 * x - 12), max(0, 2 * y - 12)
        window = (left, top, min(w - left, 2 * tw + 24), min(h - top, 2 * th + 24))
        for scale in range(percent - 4, percent + 5):
            test = cv2.resize(original, None, fx=scale / 100, fy=scale / 100)
            result = match_template(gray, test, window)
            if result[0] > best[0]:
                best = result
    return best


@dataclass
class Hit:
    name: str
    score: float
    threshold: float
    box: Box | None
    roles: tuple[str, ...]
    hero_id: str | None = None
    border_rise: int | None = None

    @property
    def required_level(self):
        if self.border_rise is None:
            return None
        return "高" if self.border_rise >= 2 else "低"

    @property
    def accepted(self):
        return self.score >= self.threshold and (
            "角色" not in self.roles or self.hero_id is not None
        )


@dataclass
class Observation:
    scene: str | None
    candidates: list
    elements: list[Hit]
    heroes: list[Hit]
    scroll_section: str | None = None
    lineup_note: str | None = None
    lineup_box: Box | None = None
    dismiss_hint: Hit | None = None
    context_note: str = ""

    @property
    def display_scene(self):
        if self.dismiss_hint:
            return "未知页面" if self.dismiss_hint.name == BACK_HINT else "未知弹窗"
        return self.scene or self.context_note

    def action_hit(self, action):
        """Resolve one logical exit against the current foreground layer."""
        if self.scene == LOADING:
            return None
        if self.dismiss_hint:
            return (
                self.dismiss_hint
                if action == EXIT and self.dismiss_hint.accepted
                else None
            )
        if self.scene is None:
            return None
        names = EXIT_CONTROLS if action == EXIT else (action,)
        return next(
            (
                h
                for name in names
                for h in self.elements
                if h.accepted and h.name == name and h.box
            ),
            None,
        )


def probe(frame, item, roles, template):
    x, y, w, h = item["box"]
    rx, ry, rw, rh = item["roi"]
    # Centered labels can slide inside their own narrow strip as text changes.
    if item.get("search_full_roi"):
        area = (rx, ry, rw, rh)
    else:
        left, top = max(rx, x - 24), max(ry, y - 24)
        right, bottom = min(rx + rw, x + w + 24), min(ry + rh, y + h + 24)
        area = (left, top, right - left, bottom - top)
    score, box = match_template(frame, template, area)
    return Hit(item["name"], score, item["threshold"], box, roles)


def relative_box(box, reference, found, size):
    """Carry the label-to-data offset along with a detected UI element."""
    x, y, w, h = box
    rx, ry, rw, rh = reference
    fx, fy, fw, fh = found
    sx, sy = fw / rw, fh / rh
    left, top = round(fx + (x - rx) * sx), round(fy + (y - ry) * sy)
    width, height = round(w * sx), round(h * sy)
    if 0 <= left <= size[0] - width and 0 <= top <= size[1] - height:
        return left, top, width, height


# A weak match can help with navigation only after an independent anchor
# has confirmed the page. Never use it to authorize a transaction or exit.
NAV_CONTROLS = {
    "玩法目录",
    "目录",
    "世界",
    "英雄厅堂",
    "社交",
    "邮件",
    "挂机关卡",
    "女神试炼",
    "结社战线",
    "狩猎悬赏",
    "通关阵容",
}
STRICT = (
    GENERIC_CHOICES
    | DISMISS_NAMES
    | {
        "扫荡",
        "最大",
        "扫荡可用",
        "钻石消耗图标",
        "竞技场门票文字",
        "只显示已拥有阵容已开启",
        "只显示已拥有阵容未开启",
        "手动战斗",
        "取消",
        "确认",
        "战斗1",
        "战斗2",
        "战斗3",
    }
)
ALTERNATES = (
    {"阅读全部", "已经领取全部"},
    {"一键赠礼并收取", "赠礼已完成"},
    {"扫荡可用", "扫荡不可用"},
    {"挑战", "扫荡"},
    {"只显示已拥有阵容已开启", "只显示已拥有阵容未开启"},
)


def refine_scene(search, scene, entries, matches, *, expected=False, rescue=False):
    if scene in {LOADING, WAREHOUSE, AUTO_DIALOG, HOST_DIALOG} or directory_page(scene):
        return
    if scene == TICKET:
        # Move the dialog as one unit. Don't independently search for a checkmark.
        spec = next((i for i, _, _ in entries if i["name"] == "竞技场门票文字"), None)
        if spec and matches[spec["name"]].accepted:
            anchor = matches[spec["name"]].box
            for item, roles, t in entries:
                if item["name"] not in GENERIC_CHOICES | {"钻石消耗图标"}:
                    continue
                box = relative_box(
                    item["box"], spec["box"], anchor, search.frame.shape[1::-1]
                )
                if box:
                    hit = probe(search.frame, dict(item, box=box), roles, t)
                    if hit.score > matches[item["name"]].score:
                        matches[item["name"]] = hit
        return

    def distinctive(h):
        return (
            h.name not in GENERIC_CHOICES
            and h.name not in EXIT_CONTROLS
            and h.name not in BOTTOM_NAV
        )

    confirmed = {h.name for h in matches.values() if h.accepted and distinctive(h)}
    anchors = {n for n in confirmed if "场景锚点" in matches[n].roles}
    # Don't scan the whole screen for every known template on every frame.
    if not (rescue or anchors or len(confirmed) >= 2 or (expected and confirmed)):
        return
    shift = None
    for item, roles, t in sorted(entries, key=lambda e: "场景锚点" not in e[1]):
        name = item["name"]
        hit = matches[name]
        anchor = "场景锚点" in roles
        if hit.accepted:
            if name in anchors and shift is None:
                shift = (hit.box[0] - item["box"][0], hit.box[1] - item["box"][1])
            continue
        if not confirmed and not anchor and not (expected and rescue):
            continue
        if scene == "家园" and not confirmed and name not in {WORLD, "愿望单"}:
            continue
        if any(name in group and group & confirmed for group in ALTERNATES):
            continue
        if name in GENERIC_CHOICES or name in DISMISS_NAMES:
            continue
        if not anchors and not expected and not anchor and len(confirmed) < 2:
            continue
        x, y, w, h = item["box"]
        roi = item["roi"]
        if shift and shift != (0, 0):
            predicted = (x + shift[0], y + shift[1], w, h)
            score, box = peak(search.frame, t, intersect(roi, nearby(predicted, 15)))
            if score >= hit.threshold:
                matches[name] = Hit(name, score, hit.threshold, box, roles)
                if distinctive(matches[name]):
                    confirmed.add(name)
                    if anchor:
                        anchors.add(name)
                continue
        if name in STRICT or name in EXIT_CONTROLS or item.get("search_full_roi"):
            continue
        if not (
            anchor
            or name in NAV_CONTROLS
            or hit.score >= 0.5
            or expected
            or name
            in {
                "开始游戏",
                "开始挑战",
                "阅读全部",
                "一键赠礼并收取",
                "搜寻精怪",
                "自动挑战",
                "一键采用",
                "下一阵容",
                "领取奖励",
                "收获奖励",
            }
        ):
            continue
        if (
            anchors
            and anchor
            and name not in NAV_CONTROLS
            and hit.score < 0.45
            and not expected
        ):
            continue
        score, box = search.locate(
            t,
            roi,
            item["box"],
            hit.threshold,
            wide=anchor or bool(anchors) or name in NAV_CONTROLS,
        )
        if hit.score > score:
            score, box = hit.score, hit.box
        threshold = hit.threshold
        if anchors and name in NAV_CONTROLS and not anchor and threshold == 0.85:
            threshold = 0.80
        if box and score >= threshold:
            hit = matches[name] = Hit(name, score, threshold, box, roles)
            if distinctive(hit):
                confirmed.add(name)
                if anchor:
                    anchors.add(name)
                    shift = (box[0] - x, box[1] - y)


def measure_border(card):
    """在 720×1280 阵容卡的浅色底板上找外轮廓，返回顶部凸起的像素高度。"""
    height, width = card.shape[:2]
    inset = max(1, round(width * 0.10))
    band = card[: round(height * 0.25), inset : width - inset]
    if min(band.shape[:2]) < 5:
        return None
    # 从上往下只取每列首次离开浅色底板的位置，忽略框内的星星和头像。
    foreground = band.min(axis=2) < 205
    valid = foreground.any(axis=0)
    if valid.mean() < 0.85 or foreground[0].mean() > 0.35:
        return None
    contour = foreground.argmax(axis=0)
    baseline = int(np.percentile(contour[valid], 80))
    # 凸起至少连续覆盖三列，避免单个噪点触发。
    contour[~valid] = baseline
    peak = np.maximum.reduce([contour[:-2], contour[1:-1], contour[2:]]).min()
    return max(0, baseline - int(peak))


def lineup_cards(lineup):
    """Full card boxes shared by the monitor and template matcher."""
    x, y, width, height = lineup
    left = x + round(width * 0.023)
    right = x + round(width * 0.969)
    edges = [left + round((right - left) * i / 5) for i in range(6)]
    return [(a, y, b - a, height) for a, b in zip(edges, edges[1:])]


class HeroMatcher:
    def __init__(self, directory):
        self.templates = []
        self.previous_strip = None
        self.previous_result = []
        for path in sorted(directory.iterdir()):
            if path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
                continue
            hero = (
                path.stem if path.stem in HERO_RACE else path.stem.rstrip("0123456789")
            )
            if hero not in HERO_RACE:
                continue
            image = read_image(path)
            if image is None:
                continue
            # Reuse the desktop lineup recognizer's scale range and scoring.
            for percent in range(40, 81, 5):
                scale = percent / 100
                width = round(image.shape[1] * scale)
                height = round(image.shape[0] * scale)
                if min(width, height) >= 2:
                    resized = cv2.resize(
                        image, (width, height), interpolation=cv2.INTER_AREA
                    )
                    self.templates.append((hero, resized))

    def recognize(self, frame, lineup):
        # Five adjacent cards, excluding decorations and the bottom level text.
        # Fractions are calibrated on the two annotated portrait lineup samples.
        x, y, width, height = lineup
        strip = crop(frame, lineup).tobytes()
        cache_key = (lineup, strip)
        if cache_key == self.previous_strip:
            return self.previous_result
        top = y + round(height * 0.098)
        bottom = y + round(height * 0.755)
        cards = []
        for slot, (start, _, w, _) in enumerate(lineup_cards(lineup)):
            area = (start, top, w, bottom - top)
            best_score, best_hero = -1.0, ""
            for hero, template in self.templates:
                score, _ = match_template(frame, template, area)
                if score > best_score:
                    best_score, best_hero = score, hero
            threshold = 0.8 if best_hero in {"gubian", "dashu", "luka"} else 0.75
            name = HERO_CN_NAMES.get(best_hero, best_hero) or "无候选"
            rise = measure_border(frame[y : y + height, start : start + w])
            cards.append(
                Hit(
                    f"{slot + 1}. {name}",
                    best_score,
                    threshold,
                    area,
                    ("角色",),
                    best_hero if best_score >= threshold else None,
                    rise,
                )
            )
        self.previous_strip, self.previous_result = cache_key, cards
        return cards


def part_name(box):
    return "ref-" + "-".join(map(str, box)) + ".png"


def reference_crop(path, box):
    if path.is_file():
        return crop(read_image(path), box).copy()
    return read_image(path.with_name(part_name(box)))


def has_reference(path):
    return path.is_file() or any(path.parent.glob("ref-*.png"))


class Recognizer:
    def __init__(self, dataset, templates, *, reference=reference_crop):
        self.examples = []
        self.warnings = []
        self.element_scenes = defaultdict(set)
        self.directory_templates = []
        self.selected_tabs = []
        self.bottom_templates = []
        self.lineup_regions = defaultdict(list)
        self.loading_markers = []
        self.dismiss_templates = []
        self.back_templates = []
        self.hunt_specs = defaultdict(list)
        self.hunt_reader = None
        self.hunt_icon = None
        self.ticket_reader = None
        self.trial_reader = None
        self.trial_icons = {}
        self.trial_boxes = {}
        # Use the same pair of headings as the card locator. They move together
        # when the optional hero strip above the list expands.
        guild_examples = defaultdict(list)
        if HALL_MODEL.is_file():
            parts = []
            for name, box in BOXES.items():
                moving = name != EXIT
                spec = dict(
                    name=name,
                    box=box,
                    roi=(20, box[1] - 8, 127, 393) if moving else (0, 0, 720, 1280),
                    search_full_roi=moving,
                    threshold=0.85,
                )
                parts.append(
                    (
                        spec,
                        ("场景锚点" if moving else "操作按钮",),
                        layout()[name],
                    )
                )
                self.element_scenes[name].add(WAREHOUSE)
            guild_examples[WAREHOUSE, (720, 1280)].extend(parts)
        guild_menu = {}
        self.hero_matcher = HeroMatcher(templates)
        lineup_elements = defaultdict(list)
        lineup_variants = set()
        # A local annotation overrides the distributed scene with the same ID.
        bundled = Path(__file__).resolve().parent / "resources" / "scenes"
        paths = {}
        if dataset == bundled.parent.parent / "dataset":
            paths.update({p.parent.name: p for p in bundled.glob("*/labels.json")})
        paths.update({p.parent.name: p for p in dataset.glob("*/labels.json")})
        for _, path in sorted(paths.items()):
            try:
                data = json.loads(path.read_text(encoding="utf8"))
                elements = []
                for item in data["items"]:
                    roles = tuple(item.get("roles") or [item["kind"]])
                    image = None
                    if set(roles) != {"数据区域"}:
                        image = read_image(path.parent / item["file"])
                        if image is None:
                            raise ValueError(f"模板损坏：{item['name']}")
                    elements.append((item, roles, image))
                size = tuple(data["size"])
                scene = data["scene"]
                if scene == "login":
                    scene = data["scene"] = LOGIN
                    for item, _, _ in elements:
                        item["name"] = {
                            "login.start": "开始游戏",
                            "login.logo": "登录标志",
                        }.get(item["name"], item["name"])
                if scene == FRIENDS:
                    for item, roles, _ in elements:
                        if item["name"] == "一键赠礼并收取" and "操作按钮" not in roles:
                            item["name"] = "赠礼已完成"
                if scene == TRIAL:
                    self.trial_boxes.update(
                        {
                            i["name"]: tuple(i["box"])
                            for i, roles, _ in elements
                            if "数据区域" in roles
                        }
                    )
                if size == (720, 1280):
                    extra = {
                        MONTH_REWARD: [("月刊今日奖励", (286, 379, 144, 43))],
                        TRIAL_SWEEP: [
                            ("扫荡次数", (305, 969, 111, 34)),
                            (EXIT, (40, 1167, 62, 55)),
                        ],
                        TRIAL_WIN: [("试炼胜利标题", (102, 151, 473, 171))],
                    }.get(scene, [])
                    ref = path.with_name("frame.png")
                    for name, box in extra:
                        spec = dict(
                            name=name, box=box, roi=(0, 0, *size), threshold=0.86
                        )
                        elements.append(
                            (
                                spec,
                                ("操作按钮" if name == EXIT else "场景锚点",),
                                reference(ref, box),
                            )
                        )
                    if scene == TRIAL and any(
                        i["name"] == "徽记" for i, _, _ in elements
                    ):
                        for name, box in (
                            ("精致徽记", (345, 18, 33, 39)),
                            ("徽记", (534, 18, 33, 39)),
                        ):
                            self.trial_boxes[name + "图标"] = box
                            self.trial_icons[name] = reference(ref, box)
                if (
                    scene == WAREHOUSE
                    and size == (720, 1280)
                    and {"赛季装备", "赛季回响"}
                    <= {item["name"] for item, _, _ in elements}
                ):
                    ref = path.with_name("frame.png")
                    if has_reference(ref):
                        # The artwork can be pulled down over the list. Its level
                        # caption moves with the panel, while the total changes.
                        for name, source, box in (
                            ("厅堂标题", (18, 19, 155, 50), (18, 19, 155, 50)),
                            (FOLDED_LIST, (248, 410, 147, 28), (248, 825, 147, 28)),
                        ):
                            spec = dict(
                                name=name, box=box, roi=(0, 0, *size), threshold=0.9
                            )
                            elements.append((spec, ("状态",), reference(ref, source)))
                if scene == STAGE_REWARD and size == (720, 1280):
                    # Exclude the timer and changing reward values.
                    ref = path.with_name("frame.png")
                    box = (534, 375, 94, 30)
                    spec = dict(
                        name="挂机时长", box=box, roi=(0, 0, *size), threshold=0.88
                    )
                    elements.append((spec, ("场景锚点",), reference(ref, box)))
                if scene in {ARENA_FORMATION, ARENA_FIGHT, ARENA_WIN} and size == (
                    720,
                    1280,
                ):
                    ref = path.with_name("frame.png")
                    if scene == ARENA_WIN:
                        markers = [
                            ("竞技场击败奖励", (307, 942, 109, 35)),
                            ("竞技场胜利标题", (339, 148, 325, 122)),
                        ]
                    else:
                        # Only the 竞技场 prefix is stable. The centered map
                        # number and optional "-特殊" shift it horizontally.
                        markers = [("竞技场战场标题", (322, 26, 70, 31))]
                    for name, box in markers:
                        spec = dict(
                            name=name, box=box, roi=(0, 0, *size), threshold=0.85
                        )
                        if name == "竞技场战场标题":
                            spec.update(roi=(234, 10, 260, 64), search_full_roi=True)
                        elements.append((spec, ("场景锚点",), reference(ref, box)))
                if scene == TICKET and size == (720, 1280):
                    # Only the currency glyph is stable in the annotated price
                    # field. Never treat a price match as permission to purchase.
                    for item, _, _ in tuple(elements):
                        if item["name"] != "钻石消耗":
                            continue
                        ref = path.with_name("frame.png")
                        x, y, _, _ = item["box"]
                        for label, box, role in (
                            ("竞技场门票文字", (408, 592, 165, 39), "场景锚点"),
                            ("钻石消耗图标", (x, y + 4, 26, 31), "状态"),
                        ):
                            spec = dict(
                                name=label, box=box, roi=(0, 0, *size), threshold=0.88
                            )
                            elements.append((spec, (role,), reference(ref, box)))
                if scene == GUILD_MENU:
                    guild_menu[size] = path.with_name("frame.png")
                if (
                    scene == HALL
                    and size == (720, 1280)
                    and has_reference(path.with_name("frame.png"))
                ):
                    tab = dict(
                        name=DIRECTORY,
                        box=(269, 1192, 81, 83),
                        roi=(0, 0, *size),
                        threshold=0.85,
                    )
                    self.bottom_templates.append(
                        (
                            size,
                            tab,
                            ("操作按钮",),
                            reference(path.with_name("frame.png"), tab["box"]),
                        )
                    )
                if scene == HUNT:
                    if any(i["name"] == "搜寻精怪次数" for i, _, _ in elements):
                        ref = path.with_name("frame.png")
                        box = (519, 11, 43, 28)
                        if ref.exists() or ref.with_name(part_name(box)).exists():
                            self.hunt_icon = reference(ref, box)
                    for item, _, _ in elements:
                        self.hunt_specs[size, item["name"]].append((item, path.parent))
                    # Variable list entries must never vote for a scene or become a static tap.
                    elements = [
                        e
                        for e in elements
                        if not e[0]["name"].startswith(
                            ("加入次数", "已加入", "悬赏等级")
                        )
                    ]
                for item, roles, image in elements:
                    if image is None:
                        continue
                    if item["name"] in {EXIT, "返回"} and "操作按钮" in roles:
                        x, y, w, h = item["box"]
                        # Only annotated lower-left back arrows. Never generic
                        # crosses, purchase choices or the battle quit control.
                        if (
                            x + w <= size[0] * 0.22
                            and y >= size[1] * 0.88
                            and min(w, h) >= 30
                        ):
                            self.back_templates.append((size, item, image))
                    if (scene == "家园" or directory_page(scene) or scene == HALL) and (
                        item["name"] in BOTTOM_NAV and item["box"][1] > size[1] * 0.90
                    ):
                        self.bottom_templates.append((size, item, roles, image))
                    if data["scene"] in {LOADING, "加载中"} and "场景锚点" in roles:
                        self.loading_markers.append((size, item, roles, image))
                    if item["name"] in DISMISS_NAMES and "操作按钮" in roles:
                        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
                        if gray.std() >= 3 and min(gray.shape) >= 8:
                            small = cv2.resize(
                                gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA
                            )
                            self.dismiss_templates.append((size, item, gray, small))
                # A shared template is not evidence for its source scene.
                elements = [e for e in elements if e[0]["name"] != DISMISS]
                if not elements:
                    continue
                mode = lineup_mode(data["scene"])
                if mode:
                    # Both portrait layouts share the filter caption and bottom close hint.
                    if size == (720, 1280) and not lineup_elements[size]:
                        ref = path.with_name("frame.png")
                        if has_reference(ref):
                            for name, box, role in (
                                ("阵容筛选标题", (83, 27, 222, 29), "场景锚点"),
                                ("关闭阵容", (280, 1196, 160, 26), "操作按钮"),
                            ):
                                spec = dict(
                                    name=name,
                                    box=box,
                                    roi=(0, 0, *size),
                                    threshold=0.85,
                                )
                                lineup_elements[size].append(
                                    (spec, (role,), reference(ref, box))
                                )
                    for item, roles, image in elements:
                        if item["name"] == "阵容" and "数据区域" in roles:
                            self.lineup_regions[size, mode].append(tuple(item["box"]))
                        if image is not None:
                            name = (
                                "下一阵容" if item["name"] == "下一个" else item["name"]
                            )
                            variant = (
                                size,
                                name,
                                tuple(item["box"]),
                                tuple(item["roi"]),
                                item["threshold"],
                                roles,
                                image.tobytes(),
                            )
                            if variant not in lineup_variants:
                                lineup_variants.add(variant)
                                lineup_elements[size].append(
                                    (dict(item, name=name), roles, image)
                                )
                    continue
                if scene in {
                    FRONT,
                    HUNT,
                    HALL,
                    WAREHOUSE,
                    SWEEP,
                    TICKET,
                    LOGIN,
                    FRIENDS,
                    MAIL,
                    TRIAL,
                }:
                    guild_examples[scene, size].extend(elements)
                else:
                    self.examples.append((scene, size, elements))
                for item, roles, image in elements:
                    if image is None:
                        continue
                    if (
                        directory_page(data["scene"])
                        and item["name"] in DIRECTORY_SHARED
                    ):
                        if scene == REGULAR_MENU and item["name"] == "常规玩法":
                            self.selected_tabs.append((size, REGULAR_MENU, item, image))
                        self.directory_templates.append(
                            (tuple(data["size"]), item, roles, image)
                        )
                    else:
                        self.element_scenes[item["name"]].add(data["scene"])
            except (OSError, ValueError, KeyError, TypeError) as exc:
                self.warnings.append(f"{path.parent.name}：{exc}")
        self.examples.extend(
            (scene, size, items) for (scene, size), items in guild_examples.items()
        )
        # The unselected regular tab uses different lettering on the guild page.
        for size, path in guild_menu.items():
            if has_reference(path) and size == (720, 1280):
                active = dict(
                    name="公会玩法",
                    box=(340, 1098, 107, 32),
                    roi=(0, 0, *size),
                    threshold=0.85,
                )
                self.selected_tabs.append(
                    (size, GUILD_MENU, active, reference(path, active["box"]))
                )
                tab = dict(
                    name="常规玩法",
                    box=(109, 1093, 109, 39),
                    roi=(0, 0, *size),
                    threshold=0.85,
                )
                self.directory_templates.append(
                    (
                        size,
                        tab,
                        ("操作按钮",),
                        reference(path, tab["box"]),
                    )
                )
        for size, elements in lineup_elements.items():
            self.examples.append((LINEUP, size, elements))
            for item, _, _ in elements:
                self.element_scenes[item["name"]].add(LINEUP)
        self.screen = ScreenMapper(self.examples)

    def read_trial(self, frame):
        from merlin.trial_reader import TrialReader

        if self.trial_reader is None:
            self.trial_reader = TrialReader(self.trial_boxes, self.trial_icons)
        return self.trial_reader.read(frame)

    def read_ticket(self, frame):
        from merlin.arena_price import TicketReader, Price

        try:
            if self.ticket_reader is None:
                self.ticket_reader = TicketReader()
            return self.ticket_reader.read(frame)
        except (ImportError, OSError, ValueError, RuntimeError, cv2.error) as exc:
            return Price(None, reason=f"票价识别失败，{exc}")

    def read_hunt(self, frame):
        if self.hunt_reader is None:
            from merlin.bounty import BountyReader

            self.hunt_reader = BountyReader(self.hunt_specs, self.hunt_icon)
        return self.hunt_reader.read(frame)

    def directory_controls(self, frame, size, templates=None):
        shared = {}
        for template_size, item, roles, template in (
            self.directory_templates if templates is None else templates
        ):
            if template_size != size:
                continue
            hit = probe(frame, item, roles, template)
            previous = shared.get(hit.name)
            if previous is None or (hit.accepted, hit.score) > (
                previous.accepted,
                previous.score,
            ):
                shared[hit.name] = hit
        return list(shared.values())

    def active_directory(self, frame, size, shared):
        """Resolve the selected tab separately from the scrolling cards."""
        visible = {h.name for h in shared if h.accepted}
        if EXIT not in visible or not visible.intersection(
            {DIRECTORY, "活动", "常规玩法", "公会玩法"}
        ):
            return None
        selected = {}
        for expected, scene, spec, image in self.selected_tabs:
            if size == expected:
                hit = probe(frame, spec, ("场景锚点",), image)
                if hit.accepted:
                    selected[scene] = hit
        if len(selected) != 1:
            return None
        scene, tab = next(iter(selected.items()))
        # Event banners and arbitrary scroll offsets change the card positions.
        # Search the content area once per annotation across both scroll samples.
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        cards = {}
        regions = {}
        arena_template = None
        search = Pyramid(frame)
        for page, expected, elements in self.examples:
            if page != scene or expected != size:
                continue
            for item, roles, template in elements:
                if template is None or item["name"] in DIRECTORY_SHARED:
                    continue
                x, y, w, h = item["roi"]
                top, bottom = max(y, round(size[1] * 0.10)), min(y + h, tab.box[1] - 20)
                tw, th = template.shape[1], template.shape[0]
                if bottom - top < th or w < tw:
                    continue
                area = (x, top, w, bottom - top)
                if item["name"] == ARENA:
                    arena_template = item, roles, template, area
                if area not in regions:
                    regions[area] = cv2.resize(
                        crop(gray, area),
                        None,
                        fx=0.5,
                        fy=0.5,
                        interpolation=cv2.INTER_AREA,
                    )
                reduced = regions[area]
                small = cv2.resize(
                    cv2.cvtColor(template, cv2.COLOR_BGR2GRAY),
                    None,
                    fx=0.5,
                    fy=0.5,
                    interpolation=cv2.INTER_AREA,
                )
                _, rough, _, (dx, dy) = cv2.minMaxLoc(
                    cv2.matchTemplate(reduced, small, cv2.TM_CCOEFF_NORMED)
                )
                left, upper = max(x, x + 2 * dx - 5), max(top, top + 2 * dy - 5)
                window = (
                    left,
                    upper,
                    min(x + w - left, tw + 10),
                    min(bottom - upper, th + 10),
                )
                score, box = match_template(frame, template, window)
                threshold = item["threshold"]
                if (
                    score < threshold
                    and rough >= 0.36
                    and (item["name"] in NAV_CONTROLS or item["name"] == ARENA)
                ):
                    value, found = search.locate(template, area, item["box"], threshold)
                    if value > score:
                        score, box = value, found
                    if threshold == 0.85 and item["name"] != ARENA:
                        threshold = 0.80
                hit = Hit(item["name"], score, threshold, box, roles)
                if hit.name not in cards or score > cards[hit.name].score:
                    cards[hit.name] = hit
        # The normal card is always in a row above 巅峰竞技场. The latter's
        # suffix can score higher than the real card. Re-search above that row.
        summit = cards.get("巅峰竞技场")
        if summit and summit.accepted and arena_template:
            arena = cards.get(ARENA)
            limit = summit.box[1]
            if (
                arena is None
                or not arena.accepted
                or arena.box[1] + arena.box[3] > limit
            ):
                cards.pop(ARENA, None)
                item, roles, template, area = arena_template
                upper = intersect(area, (0, 0, size[0], limit))
                if upper[3] >= template.shape[0]:
                    score, box = search.locate(
                        template, upper, item["box"], item["threshold"]
                    )
                    if box and score >= item["threshold"]:
                        cards[ARENA] = Hit(ARENA, score, item["threshold"], box, roles)
        section = None
        if scene == REGULAR_MENU:
            found = {h.name for h in cards.values() if h.accepted}
            # Middle rows appear in both samples. A visible target takes precedence.
            if "挂机关卡" in found:
                section = "上段"
            elif found & DIRECTORY_SCROLL_MARKERS["下段"]:
                section = "下段"
        controls = [h for h in shared if h.name != tab.name]
        return Observation(
            scene,
            [(scene, 4, tab.score)],
            [*cards.values(), tab, *controls],
            [],
            section,
        )

    def find_dismiss(self, frame, size):
        """Locate the annotated text itself, even if a modal shifts it vertically."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        best = None
        for expected, item, template, small in self.dismiss_templates:
            if expected != size:
                continue
            roi = tuple(item["roi"])
            threshold = max(0.90, item["threshold"])
            # Locate cheaply, then require a full-resolution match within the marked ROI.
            x, y, w, h = roi
            th, tw = template.shape
            if w < tw or h < th:
                continue
            reduced = cv2.resize(
                crop(gray, roi), None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA
            )
            _, peak, _, (dx, dy) = cv2.minMaxLoc(
                cv2.matchTemplate(reduced, small, cv2.TM_CCOEFF_NORMED)
            )
            if peak < 0.56:
                continue
            left, top = max(0, 2 * dx - 5), max(0, 2 * dy - 5)
            window = (x + left, y + top, min(w - left, tw + 10), min(h - top, th + 10))
            score, box = match_template(gray, template, window)
            # Text stays legible above a translucent reward even when buttons
            # underneath change. Retain the original tap box and verify glyphs.
            if box and tw >= 215 and th >= 26 and score < 0.95:
                cx, cy = tw // 2, th // 2
                letters = template[cy - 13 : cy + 13, cx - 78 : cx + 78]
                core, _ = match_template(gray, letters, box)
                if core >= 0.955:
                    score = core
            if box and score >= threshold and (not best or score > best.score):
                best = Hit(DISMISS, score, threshold, box, ("操作按钮",))
                if score > 0.9999:
                    break
        return best

    def find_back(self, frame, size):
        area = (
            0,
            int(size[1] * 0.88),
            int(size[0] * 0.22),
            size[1] - int(size[1] * 0.88),
        )
        for dims, item, template in self.back_templates:
            if dims != size:
                continue
            score, box = match_template(frame, template, area)
            threshold = max(0.95, item["threshold"])
            if box and score >= threshold:
                return Hit(BACK_HINT, score, threshold, box, ("操作按钮",))
        return None

    def observe(
        self,
        frame,
        challenge_mode=None,
        *,
        detect_heroes=True,
        expected=(),
        check_known=None,
        nearby_scenes=(),
    ):
        if frame.shape[:2] != (1280, 720) and not any(
            size == frame.shape[1::-1] for _, size, _ in self.examples
        ):
            frame, _ = self.screen.prepare(frame)
        size = frame.shape[1], frame.shape[0]
        for marker_size, item, roles, image in self.loading_markers:
            if size == marker_size:
                hit = probe(frame, item, roles, image)
                if hit.accepted:
                    return Observation(LOADING, [(LOADING, 4, hit.score)], [hit], [])
        obs = None
        # Results never outlive this frame. A failed prediction only needs
        # to evaluate the remaining templates before ranking all scenes.
        cache = {}
        if nearby_scenes and not detect_heroes:
            # Still evaluate competing foreground dialogs and both forms of
            # combat. A shared tick, back button or bottom bar is insufficient.
            targets = set(nearby_scenes)
            shortlist = targets | {AUTO_DIALOG, HOST_DIALOG, TICKET, MONTH_REWARD}
            if targets & (BATTLE_SCENES | set(LINEUP_MODES) | {TRIAL_FORM}):
                shortlist.update(
                    BATTLE_SCENES | {"战斗结束-胜利", "战斗结束-失败", TRIAL_WIN}
                )
            if targets & {"挂机关卡", HOSTED}:
                shortlist.update({STAGE_REWARD, HOSTED, "挂机关卡"})
            if TRIAL_FORM in targets:
                shortlist.add("幻灵挑战")
            if targets & {WORLD, "家园", HALL, WAREHOUSE}:
                shortlist.update({WORLD, "家园", HALL, WAREHOUSE})
            trial = self._scene(
                frame,
                challenge_mode,
                detect_heroes=False,
                expected=expected,
                only=shortlist,
                cache=cache,
            )
            if self._confident_neighbor(trial, targets):
                obs = trial
        if obs is None:
            obs = self._scene(
                frame,
                challenge_mode,
                detect_heroes=detect_heroes,
                expected=expected,
                cache=cache,
            )
        # Native close hints belong to these pages, not an incidental overlay.
        if obs.context_note or obs.scene in NO_GENERIC_EXIT:
            return obs
        # The monitor inspects every frame. Tasks only look for an overlay
        # when the scene is unknown or navigation reports inconsistent evidence.
        if obs.scene and check_known is not None and not check_known(obs):
            return obs
        if any(
            h.accepted and h.name in {"阵容筛选标题", "战斗结束胜利"}
            for h in obs.elements
        ):
            return obs
        if obs.scene and any(
            h.accepted and h.name in DISMISS_NAMES for h in obs.elements
        ):
            return obs
        if self.dismiss_templates:
            obs.dismiss_hint = self.find_dismiss(frame, size)
        if not obs.scene and not obs.dismiss_hint and not obs.candidates:
            obs = self._scene(
                frame,
                challenge_mode,
                detect_heroes=detect_heroes,
                expected=expected,
                rescue=True,
            )
            if not obs.scene and not obs.candidates and not obs.context_note:
                obs.dismiss_hint = self.find_back(frame, size)
        if obs.dismiss_hint:
            obs.elements.append(obs.dismiss_hint)
        return obs

    def _confident_neighbor(self, obs, targets):
        if obs.scene not in targets or obs.context_note or len(obs.candidates) > 1:
            return False
        # Never shortcut purchase checks or a partially rendered directory.
        if obs.scene in {TICKET, AUTO_DIALOG, HOST_DIALOG, DIRECTORY, MANUAL_BATTLE}:
            return False
        strong = {
            h.name
            for h in obs.elements
            if h.accepted
            and h.score >= 0.90
            and h.name not in GENERIC_CHOICES
            and h.name not in EXIT_CONTROLS
            and h.name not in BOTTOM_NAV
        }
        unique = {n for n in strong if len(self.element_scenes.get(n, ())) == 1}
        if obs.scene == AUTO_BATTLE:
            return AUTO_LABEL in strong
        return bool(unique) and (
            len(strong) >= 2
            or any(
                h.name in unique and "场景锚点" in h.roles and h.score >= 0.95
                for h in obs.elements
            )
        )

    @staticmethod
    def _match_scene(frame, search, scene, elements, expected, rescue):
        matches = {}
        entries = []
        for item, roles, template in elements:
            if template is None:
                continue
            if directory_page(scene) and item["name"] in DIRECTORY_SHARED:
                continue
            if scene == HALL and item["name"] in MOVING_SIGNS:
                continue  # Search moving labels only after the hall is confirmed.
            hit = probe(frame, item, roles, template)
            if (
                scene == TICKET
                and item["name"] == "竞技场门票文字"
                and not hit.accepted
            ):
                score, box = search.locate(
                    template,
                    item["roi"],
                    item["box"],
                    item["threshold"],
                    wide=False,
                    scales=False,
                )
                if score >= 0.92:
                    hit = Hit(item["name"], score, item["threshold"], box, roles)
            entries.append((item, roles, template))
            previous = matches.get(hit.name)
            if previous is None or (hit.accepted, hit.score) > (
                previous.accepted,
                previous.score,
            ):
                matches[hit.name] = hit
        refine_scene(
            search,
            scene,
            entries,
            matches,
            expected=scene in expected,
            rescue=rescue,
        )
        return matches

    def _scene(
        self,
        frame,
        challenge_mode=None,
        *,
        detect_heroes=True,
        expected=(),
        rescue=False,
        only=None,
        cache=None,
    ):
        size = (frame.shape[1], frame.shape[0])
        if cache is None:
            cache = {}
        if "directory" not in cache:
            shared = self.directory_controls(frame, size)
            cache["directory"] = (shared, self.active_directory(frame, size, shared))
            cache["search"] = Pyramid(frame)
        shared, directory = cache["directory"]
        search = cache["search"]
        if directory:
            return directory
        by_scene = {}
        choice_pair = False
        best_unconfirmed = None
        for scene, expected_size, elements in self.examples:
            if expected_size != size or (only is not None and scene not in only):
                continue
            key = scene, id(elements)
            if key not in cache:
                cache[key] = self._match_scene(
                    frame, search, scene, elements, expected, rescue
                )
            matches = cache[key]
            hits = list(matches.values())
            choices = {h.name for h in hits if h.accepted and h.name in GENERIC_CHOICES}
            if choices & {"确认", "确定", "对勾", "是"} and choices & {
                "否定",
                "取消",
                "叉",
                "否",
            }:
                choice_pair = True
            # Both lineup close templates can match a single generic prompt.
            accepted = [
                hit
                for hit in hits
                if hit.accepted
                and hit.name not in GENERIC_CHOICES
                and not (scene == LINEUP and hit.name in DISMISS_NAMES | {"关闭阵容"})
            ]
            anchors = sum("场景锚点" in hit.roles for hit in accepted)
            names = {h.name for h in accepted}
            required = {
                LOGIN: {"开始游戏", "登录标志"},
                MONTH_REWARD: {"月刊今日奖励", "领取奖励"},
                TRIAL: {TRIAL, EXIT},
                TRIAL_SWEEP: {"扫荡次数", "扫荡"},
                TRIAL_WIN: {"试炼胜利标题", "再次挑战", EXIT},
                MAIL: {MAIL},
                FRIENDS: {"好友"},
                WORLD: {"家园"},
            }
            if scene in required and not required[scene] <= names:
                continue
            # Max may change appearance after being pressed. Retain three
            # controls as evidence, without needing to read the badge again.
            if scene == TRIAL_SWEEP and not names.intersection({"最大", EXIT}):
                continue
            if scene == "幻灵挑战" and TRIAL_FORM in expected and "自动挑战" in names:
                by_scene[TRIAL_FORM] = ((8, matches["自动挑战"].score), hits)
                continue
            if scene == WAREHOUSE:
                markers = {h.name for h in accepted if "场景锚点" in h.roles}
                aligned = {"共鸣骑士", "共鸣之手"} <= markers and abs(
                    matches["共鸣骑士"].box[1] - matches["共鸣之手"].box[1] - 261
                ) <= 3
                folded = {"厅堂标题", FOLDED_LIST} <= {h.name for h in accepted}
                if (
                    not aligned
                    and not folded
                    and not {"赛季装备", "赛季回响"} <= markers
                ):
                    continue
                anchors = max(anchors, 1)
            if scene in {HOSTED, HOST_DIALOG}:
                if not any(h.name == scene for h in accepted):
                    continue
                anchors = 1
            if scene == STAGE_REWARD and not {"挂机时长", "收获奖励"} <= {
                h.name for h in accepted
            }:
                continue
            if scene in {ARENA, OPPONENT} and not anchors:
                continue
            if scene == ARENA and not any(h.name == "开始挑战" for h in accepted):
                # The ranking overlay can leave the lobby title visible.
                continue
            if scene == ARENA_WIN:
                names = {h.name for h in accepted}
                if (
                    not {"竞技场击败奖励", "竞技场胜利标题"} <= names
                    or not names & DISMISS_NAMES
                ):
                    continue
            if scene in {ARENA_FORMATION, ARENA_FIGHT}:
                control = "战斗" if scene == ARENA_FORMATION else "跳过"
                if not {"竞技场战场标题", control} <= {h.name for h in accepted}:
                    continue
            if scene == TICKET and not {"竞技场门票文字", "钻石消耗图标"} <= {
                h.name for h in accepted
            }:
                continue
            if scene in BATTLE_SCENES:
                # Pause is visible even during automatic play. The status text,
                # not the optional monthly-pass button, distinguishes the two.
                names = {hit.name for hit in accepted}
                if scene == AUTO_BATTLE and AUTO_LABEL not in names:
                    continue
                if scene == MANUAL_BATTLE and "暂停" not in names:
                    continue
                # Purchase dialogs share the same checkmark and cross.
                if scene == AUTO_DIALOG and AUTO_DIALOG not in names:
                    continue
                if scene == PAUSE_MENU and not {"继续", EXIT} <= names:
                    continue
                anchors = 1
            if scene == "家园" and not any(
                h.name in {"愿望单", "聊天", WORLD}
                or (h.name == "神秘屋" and h.score >= 0.96)
                for h in accepted
            ):
                continue  # Shared bottom navigation is visible inside the guild too.
            if scene == "家园":
                accepted = [
                    h
                    for h in accepted
                    if h.name not in BOTTOM_NAV
                    or (h.name == "神秘屋" and h.score >= 0.96)
                ]
                anchors = sum("场景锚点" in hit.roles for hit in accepted)
            if scene in {FRONT, HUNT, HALL, SWEEP} and not anchors:
                continue
            distinctive = [
                hit
                for hit in accepted
                if len(self.element_scenes[hit.name]) == 1
                or (
                    "场景锚点" in hit.roles
                    # Both the arena title and the "战斗" button are shared.
                    # The pair was verified above, so neither needs to be unique.
                    and scene
                    in {
                        HUNT,
                        HALL,
                        FRONT,
                        SWEEP,
                        ARENA_FORMATION,
                        ARENA_FIGHT,
                        *required,
                    }
                )
                or scene == GUILD_MENU
            ]
            strength = 3 * len(distinctive) + sum(
                "场景锚点" in hit.roles for hit in distinctive
            )
            mean = (
                sum(hit.score for hit in accepted) / len(accepted) if accepted else 0.0
            )
            rank = (strength, mean)
            if best_unconfirmed is None or rank > best_unconfirmed[0]:
                best_unconfirmed = (rank, hits)
            if distinctive and (anchors or len(accepted) >= 2):
                old = by_scene.get(scene)
                if old is None or rank > old[0]:
                    by_scene[scene] = (rank, hits)
        if choice_pair and not by_scene.keys() & {AUTO_DIALOG, TICKET, HOST_DIALOG}:
            return Observation(
                None, [], [], [], context_note="通用对勾和叉，弹窗内容未确认"
            )
        if HOST_DIALOG in by_scene:
            by_scene = {HOST_DIALOG: by_scene[HOST_DIALOG]}
        if WORLD in by_scene:
            by_scene.pop("家园", None)
        if TRIAL_WIN in by_scene:
            by_scene = {TRIAL_WIN: by_scene[TRIAL_WIN]}
        if MONTH_REWARD in by_scene:
            by_scene = {MONTH_REWARD: by_scene[MONTH_REWARD]}
        if STAGE_REWARD in by_scene or HOSTED in by_scene:
            by_scene.pop("挂机关卡", None)
        if by_scene.keys() & {AUTO_BATTLE, AUTO_DIALOG, PAUSE_MENU}:
            by_scene.pop(MANUAL_BATTLE, None)
        if by_scene.keys() & {AUTO_DIALOG, PAUSE_MENU}:
            by_scene.pop(AUTO_BATTLE, None)
        ordered = sorted(by_scene, key=lambda scene: by_scene[scene][0], reverse=True)
        candidates = [(scene, *by_scene[scene][0]) for scene in ordered]
        ambiguous = (
            len(candidates) > 1
            and candidates[0][1] == candidates[1][1]
            and candidates[0][2] - candidates[1][2] < 0.04
        )
        if ambiguous and expected:
            # Context only resolves a visual tie. A predicted destination must
            # still pass the same evidence checks as any other candidate.
            eligible = [
                name
                for name, strength, score in candidates
                if strength == candidates[0][1]
                and candidates[0][2] - score < 0.04
                and name in expected
            ]
            if len(eligible) == 1:
                ordered.remove(eligible[0])
                ordered.insert(0, eligible[0])
                ambiguous = False
        title = any(hit.name == DIRECTORY and hit.accepted for hit in shared)
        if not ordered or ambiguous:
            if title:
                return Observation(DIRECTORY, candidates, shared, [])
            return Observation(
                None, candidates, best_unconfirmed[1] if best_unconfirmed else [], []
            )
        scene = ordered[0]
        _, hits = by_scene[scene]
        if scene in {HALL, WAREHOUSE, WORLD}:
            present = {hit.name for hit in hits if hit.accepted}
            hits.extend(
                hit
                for hit in self.directory_controls(frame, size, self.bottom_templates)
                if hit.name not in present and hit.name != scene
            )
        if scene == HALL:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            reduced = cv2.resize(
                gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA
            )
            signs = {}
            for name, expected, elements in self.examples:
                if name != HALL or expected != size:
                    continue
                for spec, roles, template in elements:
                    if spec["name"] in MOVING_SIGNS and template is not None:
                        score, box = find_sign(gray, reduced, template)
                        hit = Hit(spec["name"], score, spec["threshold"], box, roles)
                        previous = signs.get(hit.name)
                        if previous is None or (hit.accepted, score) > (
                            previous.accepted,
                            previous.score,
                        ):
                            signs[hit.name] = hit
            hits.extend(signs.values())
        if directory_page(scene):
            confirmed = {hit.name for hit in hits if hit.accepted}
            sections = (
                [
                    name
                    for name, markers in DIRECTORY_SCROLL_MARKERS.items()
                    if confirmed & markers
                ]
                if scene == DIRECTORY + "-常规玩法"
                else []
            )
            section = sections[0] if len(sections) == 1 else None
            return Observation(scene, candidates, hits + shared, [], section)
        if scene == LINEUP:
            available = [
                mode for mode in LINEUP_MODES if self.lineup_regions.get((size, mode))
            ]
            mode = challenge_mode or (available[0] if len(available) == 1 else None)
            regions = self.lineup_regions.get((size, mode))
            if regions:
                # Combine small drawing differences between samples of the same layout.
                region = tuple(
                    round(float(np.median(edges))) for edges in zip(*regions)
                )
                marker = next(
                    (h for h in hits if h.accepted and h.name == "下一阵容"), None
                )
                if marker:
                    refs = [
                        i["box"]
                        for name, dims, items in self.examples
                        if name == LINEUP and dims == size
                        for i, _, _ in items
                        if i["name"] == marker.name
                    ]
                    ref = min(
                        refs,
                        key=lambda b: abs(b[2] - marker.box[2])
                        + abs(b[3] - marker.box[3]),
                    )
                    region = relative_box(region, ref, marker.box, size)
                    if not region:
                        return Observation(
                            scene, candidates, hits, [], lineup_note="阵容位置超出画面"
                        )
                heroes = (
                    self.hero_matcher.recognize(frame, region) if detect_heroes else []
                )
                return Observation(
                    scene,
                    candidates,
                    hits,
                    heroes,
                    lineup_note=f"{mode}布局",
                    lineup_box=region,
                )
            note = f"缺少{mode}的阵容框" if mode else "请指定挑战模式以定位阵容"
            return Observation(scene, candidates, hits, [], lineup_note=note)
        return Observation(scene, candidates, hits, [])
