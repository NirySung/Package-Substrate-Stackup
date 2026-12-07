"""
stackup_script.py
SBT 疊構 → ANSYS SpaceClaim 2022 R2 命名 / 上色腳本。
層角色判斷、預設命名、Quick Actions、驗證、腳本產生、讀回腳本。
完全不依賴 tkinter（同 Material Generator 的 substrate_calc.py，抽出來方便測試）。
"""

import ast
import datetime
import math
import re

MAX_LAYERS = 99

# ── .NET System.Drawing 具名顏色（SpaceClaim Color.FromName 認得的名稱）──
# 後面的 hex 只用於 GUI 色塊預覽
_NET_COLOR_TABLE = """
AliceBlue F0F8FF  AntiqueWhite FAEBD7  Aqua 00FFFF  Aquamarine 7FFFD4  Azure F0FFFF
Beige F5F5DC  Bisque FFE4C4  Black 000000  BlanchedAlmond FFEBCD  Blue 0000FF
BlueViolet 8A2BE2  Brown A52A2A  BurlyWood DEB887  CadetBlue 5F9EA0  Chartreuse 7FFF00
Chocolate D2691E  Coral FF7F50  CornflowerBlue 6495ED  Cornsilk FFF8DC  Crimson DC143C
Cyan 00FFFF  DarkBlue 00008B  DarkCyan 008B8B  DarkGoldenrod B8860B  DarkGray A9A9A9
DarkGreen 006400  DarkKhaki BDB76B  DarkMagenta 8B008B  DarkOliveGreen 556B2F
DarkOrange FF8C00  DarkOrchid 9932CC  DarkRed 8B0000  DarkSalmon E9967A
DarkSeaGreen 8FBC8B  DarkSlateBlue 483D8B  DarkSlateGray 2F4F4F  DarkTurquoise 00CED1
DarkViolet 9400D3  DeepPink FF1493  DeepSkyBlue 00BFFF  DimGray 696969  DodgerBlue 1E90FF
Firebrick B22222  FloralWhite FFFAF0  ForestGreen 228B22  Fuchsia FF00FF  Gainsboro DCDCDC
GhostWhite F8F8FF  Gold FFD700  Goldenrod DAA520  Gray 808080  Green 008000
GreenYellow ADFF2F  Honeydew F0FFF0  HotPink FF69B4  IndianRed CD5C5C  Indigo 4B0082
Ivory FFFFF0  Khaki F0E68C  Lavender E6E6FA  LavenderBlush FFF0F5  LawnGreen 7CFC00
LemonChiffon FFFACD  LightBlue ADD8E6  LightCoral F08080  LightCyan E0FFFF
LightGoldenrodYellow FAFAD2  LightGray D3D3D3  LightGreen 90EE90  LightPink FFB6C1
LightSalmon FFA07A  LightSeaGreen 20B2AA  LightSkyBlue 87CEFA  LightSlateGray 778899
LightSteelBlue B0C4DE  LightYellow FFFFE0  Lime 00FF00  LimeGreen 32CD32  Linen FAF0E6
Magenta FF00FF  Maroon 800000  MediumAquamarine 66CDAA  MediumBlue 0000CD
MediumOrchid BA55D3  MediumPurple 9370DB  MediumSeaGreen 3CB371  MediumSlateBlue 7B68EE
MediumSpringGreen 00FA9A  MediumTurquoise 48D1CC  MediumVioletRed C71585
MidnightBlue 191970  MintCream F5FFFA  MistyRose FFE4E1  Moccasin FFE4B5
NavajoWhite FFDEAD  Navy 000080  OldLace FDF5E6  Olive 808000  OliveDrab 6B8E23
Orange FFA500  OrangeRed FF4500  Orchid DA70D6  PaleGoldenrod EEE8AA  PaleGreen 98FB98
PaleTurquoise AFEEEE  PaleVioletRed DB7093  PapayaWhip FFEFD5  PeachPuff FFDAB9
Peru CD853F  Pink FFC0CB  Plum DDA0DD  PowderBlue B0E0E6  Purple 800080  Red FF0000
RosyBrown BC8F8F  RoyalBlue 4169E1  SaddleBrown 8B4513  Salmon FA8072  SandyBrown F4A460
SeaGreen 2E8B57  SeaShell FFF5EE  Sienna A0522D  Silver C0C0C0  SkyBlue 87CEEB
SlateBlue 6A5ACD  SlateGray 708090  Snow FFFAFA  SpringGreen 00FF7F  SteelBlue 4682B4
Tan D2B48C  Teal 008080  Thistle D8BFD8  Tomato FF6347  Turquoise 40E0D0  Violet EE82EE
Wheat F5DEB3  White FFFFFF  WhiteSmoke F5F5F5  Yellow FFFF00  YellowGreen 9ACD32
"""
_tokens = _NET_COLOR_TABLE.split()
NET_COLORS = {name: "#" + hexv for name, hexv in zip(_tokens[0::2], _tokens[1::2])}
_COLOR_LOOKUP = {name.lower(): name for name in NET_COLORS}

COMMON_COLORS = [
    "DarkGreen", "Green", "Yellow", "Gold", "Orange", "DarkOrange", "Magenta", "Purple",
    "Blue", "RoyalBlue", "Cyan", "Red", "Brown", "Gray", "Silver", "White", "Black",
]
COLOR_CHOICES = COMMON_COLORS + sorted(c for c in NET_COLORS if c not in COMMON_COLORS)

NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")

BODY_ORDERS = [
    ("list",    "Body list order (same as sbt_name.py)"),
    ("reverse", "Reversed list"),
    ("z_desc",  "Sort by Z height (highest = L01)"),
]


# ── 層角色：與 Material Generator 堆疊表配色規則一致 ─────────────
# 優先序：中央 Core > 最外層 SR (L01 / LN) > 偶數層 Cu > 其餘奇數層 PP

ROLE_DEFAULTS = {          # role: (thickness µm, SpaceClaim color)
    "SR":   ("15",   "DarkGreen"),
    "Cu":   ("18",   "Yellow"),
    "PP":   ("35",   "Magenta"),
    "Core": ("1280", "Blue"),
}
CU_NEAR_CORE_THICKNESS = "25"   # center-1 / center+1 的銅層


def center_indices(n: int) -> set[int]:
    """Zero-based center layer index/indices（同 app._get_center_layer_indices）。"""
    if n <= 0:
        return set()
    if n % 2 == 1:
        return {n // 2}
    return {n // 2 - 1, n // 2}


def layer_role(idx: int, n: int) -> str:
    if idx in center_indices(n):
        return "Core"
    if idx in (0, n - 1):
        return "SR"
    return "Cu" if (idx + 1) % 2 == 0 else "PP"


def copper_special_indices(n: int) -> set[int]:
    """Fill Copper Thickness 的特殊層：center-1 與 center+1。"""
    c = n // 2
    return {c - 1, c + 1}


def default_names(n: int) -> list[str]:
    """SR1 / CuL1 / PP1 / CuL2 / Core / ... / SR2；只有一層的角色不加編號。"""
    roles = [layer_role(i, n) for i in range(n)]
    seen: dict[str, int] = {}
    names = []
    for role in roles:
        seen[role] = seen.get(role, 0) + 1
        if role == "Cu":
            names.append(f"CuL{seen[role]}")
        elif roles.count(role) == 1:
            names.append(role)
        else:
            names.append(f"{role}{seen[role]}")
    return names


def default_stackup(n: int) -> list[list[str]]:
    """預設疊構 [[name, thickness, color], ...]；n=9 時與 sbt_name.py 完全相同。"""
    special = copper_special_indices(n)
    rows = []
    for i, name in enumerate(default_names(n)):
        role = layer_role(i, n)
        thick, color = ROLE_DEFAULTS[role]
        if role == "Cu" and i in special:
            thick = CU_NEAR_CORE_THICKNESS
        rows.append([name, thick, color])
    return rows


# ── Quick Actions（直接修改 rows）────────────────────────────────

def apply_auto_names(rows: list[list[str]]) -> None:
    """名稱與顏色依層位置重排（SR / CuL / PP / Core），厚度不動。"""
    n = len(rows)
    for i, name in enumerate(default_names(n)):
        rows[i][0] = name
        rows[i][2] = ROLE_DEFAULTS[layer_role(i, n)][1]


def mirror_symmetric(rows: list[list[str]]) -> None:
    """上半部的厚度與顏色鏡射到下半部；名稱各層唯一，不鏡射。"""
    n = len(rows)
    for i in range(n // 2):
        rows[n - 1 - i][1] = rows[i][1]
        rows[n - 1 - i][2] = rows[i][2]


def fill_copper_thickness(rows: list[list[str]], common: float, special: float) -> int:
    """
    銅層厚度：center-1 / center+1 用 special，其餘銅層用 common。
    只改 Cu 角色的層（中央 Core 落在偶數層時不會被覆蓋）。回傳修改層數。
    """
    n = len(rows)
    special_idx = copper_special_indices(n)
    changed = 0
    for i in range(n):
        if layer_role(i, n) != "Cu":
            continue
        rows[i][1] = f"{special if i in special_idx else common:g}"
        changed += 1
    return changed


# ── 驗證 ──────────────────────────────────────────────────────

def normalize_color(text) -> str | None:
    return _COLOR_LOOKUP.get(str(text).strip().lower())


def parse_thickness(text):
    """回傳 int / float (> 0)；無效時回傳 None。"""
    try:
        v = float(str(text).strip())
    except ValueError:
        return None
    if not math.isfinite(v) or v <= 0:
        return None
    return int(v) if v.is_integer() else v


def fmt_num(v) -> str:
    if isinstance(v, float):
        v = round(v, 6)
        return str(int(v)) if v.is_integer() else repr(v)
    return str(v)


def validate_layers(rows):
    """
    rows: [[name, thickness_text, color_text], ...]
    回傳 (layers 或 None, errors, bad)；bad = {(row_index, field_index)}
    """
    errors, bad, layers, seen = [], set(), [], {}
    if not rows:
        errors.append("At least one layer is required.")
    for i, (name, thick, color) in enumerate(rows):
        lid = f"L{i + 1:02d}"
        name = name.strip()
        if not name:
            errors.append(f"{lid}: name is empty.")
            bad.add((i, 0))
        elif not NAME_RE.match(name):
            errors.append(f"{lid}: name '{name}' may only use letters, digits, _ - .")
            bad.add((i, 0))
        elif name.lower() in seen:
            errors.append(f"{lid}: name '{name}' duplicates {seen[name.lower()]}.")
            bad.add((i, 0))
        else:
            seen[name.lower()] = lid
        t = parse_thickness(thick)
        if t is None:
            errors.append(f"{lid}: thickness must be a number > 0 (µm).")
            bad.add((i, 1))
        c = normalize_color(color)
        if c is None:
            errors.append(f"{lid}: '{color.strip()}' is not a .NET color name.")
            bad.add((i, 2))
        layers.append((name, t, c))
    return (None if errors else layers), errors, bad


# ── SpaceClaim 腳本（IronPython 2.7 相容：不用 f-string、print 只給單一參數）──

_ORDER_BLOCKS = {
    "list": (
        "    # 2. Body 對應順序：依模型 Body 清單順序（同原始腳本，不反轉）\n"
        "    #    若命名結果上下顛倒，請在 GUI 改選「Reversed list」重新產生\n"
    ),
    "reverse": (
        "    # 2. Body 對應順序：反轉模型 Body 清單順序\n"
        "    all_bodies.reverse()\n"
    ),
    "z_desc": (
        "    # 2. Body 對應順序：依 Z 方向高度排序，Z 最高的 Body 對應第 1 層\n"
        "    try:\n"
        "        all_bodies.sort(key=lambda b: b.Shape.GetBoundingBox(Matrix.Identity).Center.Z,\n"
        "                        reverse=True)\n"
        "    except Exception as ex:\n"
        "        print(\"無法依 Z 高度排序，已停止：\" + str(ex))\n"
        "        return\n"
    ),
}

_SCRIPT_TEMPLATE = '''\
# -*- coding: utf-8 -*-
# ==============================================================================
# SBT {n} 層自動命名 + 上色 + Named Selection
# 由 SpaceClaim SBT Stackup Builder 產生：{stamp}
# 適用：ANSYS SpaceClaim 2022 R2 Script Editor (IronPython)
# 總厚度：{total} um
# ==============================================================================

# [名稱, 厚度(um), 顏色]  由頂部 (第 1 層) 到底部
layer_configs = [
{rows}
]


def finalize_layers():
    doc = DocumentHelper.GetActiveDocument()
    part = doc.MainPart

    # 1. 取得所有 Body
    all_bodies = list(part.Bodies)

    if len(all_bodies) != len(layer_configs):
        print("數量不符：模型有 {{}} 塊，清單有 {{}} 層".format(len(all_bodies), len(layer_configs)))
        return

{order_block}
    print(">>> 開始命名 {{}} 層...".format(len(layer_configs)))

    for i in range(len(layer_configs)):
        target_body = all_bodies[i]
        name, thick, color_str = layer_configs[i]

        # 命名
        target_body.Name = name

        # 建立 Named Selection
        body_sel = Selection.Create(target_body)
        NamedSelection.Create(body_sel, Selection.Empty(), name)

        # 上色
        try:
            options = SetColorOptions()
            options.FaceColorTarget = FaceColorTarget.Body
            ColorHelper.SetColor(body_sel, options, Color.FromName(color_str))
        except Exception as ex:
            print("上色失敗 ({{}}): {{}}".format(name, ex))

        print("已完成: " + name)

    print(">>> 全部 {{}} 層命名完成".format(len(layer_configs)))


# 執行
finalize_layers()
'''


def build_script(layers, order: str = "list", stamp: str | None = None) -> str:
    """layers: [(name, thickness, color), ...]（已通過 validate_layers）"""
    if order not in _ORDER_BLOCKS:
        raise ValueError(f"Unknown body order: {order!r}")
    name_cells = [f'"{name}",' for name, _, _ in layers]
    thick_cells = [fmt_num(t) + "," for _, t, _ in layers]
    wn = max(len(c) for c in name_cells)
    wt = max(len(c) for c in thick_cells)
    lines = [
        f'    [{nc.ljust(wn)} {tc.ljust(wt)} "{color}"]'
        for nc, tc, (_, _, color) in zip(name_cells, thick_cells, layers)
    ]
    total = fmt_num(round(sum(t for _, t, _ in layers), 6))
    if stamp is None:
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    return _SCRIPT_TEMPLATE.format(
        n=len(layers),
        stamp=stamp,
        total=total,
        rows=",\n".join(lines),
        order_block=_ORDER_BLOCKS[order],
    )


# ── 讀回腳本（sbt_name.py / sbt_slice.py / 本工具產生的腳本）────────

def _find_list_literal(text: str):
    targets = ("layer_configs", "layer_info")
    try:
        tree = ast.parse(text)
    except SyntaxError:
        tree = None
    if tree is not None:
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id in targets for t in node.targets
            ):
                return ast.literal_eval(node.value)
    # 退路：腳本含 Python 3 不能解析的語法時，用括號配對擷取清單
    m = re.search(r"\b(?:layer_configs|layer_info)\s*=\s*\[", text)
    if not m:
        return None
    start = m.end() - 1
    depth = 0
    for j in range(start, len(text)):
        if text[j] == "[":
            depth += 1
        elif text[j] == "]":
            depth -= 1
            if depth == 0:
                return ast.literal_eval(text[start:j + 1])
    return None


def extract_layers_from_script(text: str):
    """
    讀 [名稱, 厚度, 顏色]（sbt_name.py）或 [名稱, 厚度]（sbt_slice.py）清單。
    回傳 (rows, order)；缺顏色時依層位置給預設色。
    """
    data = _find_list_literal(text)
    if not data:
        raise ValueError("No layer_configs or layer_info list found in this script.")
    n = len(data)
    rows = []
    for k, item in enumerate(data):
        if not isinstance(item, (list, tuple)) or not item:
            raise ValueError(f"L{k + 1:02d}: unexpected entry {item!r}")
        name = str(item[0])
        thick = fmt_num(item[1]) if len(item) > 1 else ROLE_DEFAULTS[layer_role(k, n)][0]
        color = str(item[2]) if len(item) > 2 else ROLE_DEFAULTS[layer_role(k, n)][1]
        rows.append([name, thick, color])
    if re.search(r"^[ \t]*all_bodies\.reverse\(\)", text, re.M):
        order = "reverse"
    elif "GetBoundingBox" in text:
        order = "z_desc"
    else:
        order = "list"
    return rows, order


def read_text(path: str) -> str:
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "cp950"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")
