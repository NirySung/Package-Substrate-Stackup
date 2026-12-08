"""
stackup_script.py
SBT 疊構 → ANSYS SpaceClaim 2022 R2 建模腳本（逐層長出獨立實體 → 命名 → 上色）。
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
    """預設疊構 [[name, thickness, color], ...]；n=9 時為 SR1 / CuL1 / PP1 / CuL2 / Core / … / SR2。"""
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


# ── 基板尺寸 ──────────────────────────────────────────────────

DEFAULT_SUBSTRATE_MM = "31.0"      # 同 (Copilot)SBT_generate_in one file.py


def parse_dimension(text):
    """基板 X / Y (mm)：回傳 float (> 0)；無效時回傳 None。"""
    try:
        v = float(str(text).strip())
    except ValueError:
        return None
    if not math.isfinite(v) or v <= 0:
        return None
    return v


def validate_substrate(x_text, y_text):
    """回傳 ((x_mm, y_mm) 或 None, errors, bad)；bad ⊆ {"x", "y"}"""
    errors, bad = [], set()
    x, y = parse_dimension(x_text), parse_dimension(y_text)
    if x is None:
        errors.append("Substrate X must be a number > 0 (mm).")
        bad.add("x")
    if y is None:
        errors.append("Substrate Y must be a number > 0 (mm).")
        bad.add("y")
    return (None if errors else (x, y)), errors, bad


# ── SpaceClaim 腳本 ───────────────────────────────────────────
# 格式同 (Copilot)SBT_generate_in one file.py：
#   由下往上逐層 BlockBody.Create（ExtrudeType.ForceIndependent → 每層獨立實體，不需 Split Body）
#   → 命名 → 上色。
# IronPython 2.7 相容：不用 f-string、print 只給單一參數；內容全 ASCII（名稱已限制英數）。
# 第一行 "# Python Script, API Version = V22" 是 SpaceClaim 判斷 API 版本用的，必須保留。

_SCRIPT_TEMPLATE = '''\
# Python Script, API Version = V22
# ============================================================
# ANSYS SpaceClaim 2022 R2
# Create complete SBT substrate automatically
# Generated by SpaceClaim SBT Stackup Builder: @@STAMP@@
#
# Creates @@N@@ independent stacked solid bodies.
# Each layer is named and colored.
# ============================================================


# ------------------------------------------------------------
# User settings
# ------------------------------------------------------------

substrate_x_mm = @@SX@@
substrate_y_mm = @@SY@@

center_at_origin = @@CENTER@@
clear_existing_geometry = @@CLEAR@@


# Layer order: bottom -> top
# [name, thickness_um, color]

layers_bottom_to_top = [
@@LAYERS@@
]

expected_total_um = @@TOTAL@@


# ------------------------------------------------------------
# Create point with mm unit
# ------------------------------------------------------------

def make_point(x_mm, y_mm, z_mm):

    return Point.Create(
        MM(x_mm),
        MM(y_mm),
        MM(z_mm)
    )


# ------------------------------------------------------------
# Get newly created body
# ------------------------------------------------------------

def get_new_body(part, body_count_before):

    body_count_after = part.Bodies.Count

    if body_count_after <= body_count_before:
        return None

    return part.Bodies[body_count_after - 1]


# ------------------------------------------------------------
# Set body color
# ------------------------------------------------------------

def set_body_color(body, color_name):

    try:

        body_selection = Selection.Create(body)

        color_options = SetColorOptions()
        color_options.FaceColorTarget = FaceColorTarget.Body

        ColorHelper.SetColor(
            body_selection,
            color_options,
            Color.FromName(color_name)
        )

    except Exception as ex:

        print(
            "Color warning [{}]: {}".format(
                body.Name,
                str(ex)
            )
        )


# ------------------------------------------------------------
# Main function
# ------------------------------------------------------------

def create_substrate():

    doc = DocumentHelper.GetActiveDocument()
    part = doc.MainPart

    # Clear existing geometry if requested
    if clear_existing_geometry:

        try:

            ClearAll()

            doc = DocumentHelper.GetActiveDocument()
            part = doc.MainPart

            print("Existing geometry cleared.")

        except Exception as ex:

            print("ClearAll skipped: " + str(ex))


    # Substrate XY position
    if center_at_origin:

        x0 = -substrate_x_mm / 2.0
        x1 =  substrate_x_mm / 2.0

        y0 = -substrate_y_mm / 2.0
        y1 =  substrate_y_mm / 2.0

    else:

        x0 = 0.0
        y0 = 0.0

        x1 = substrate_x_mm
        y1 = substrate_y_mm


    z_bottom_mm = 0.0

    created_bodies = []


    print("--------------------------------------------------")
    print(
        ">>> Creating SBT: {} x {} mm".format(
            substrate_x_mm,
            substrate_y_mm
        )
    )
    print("--------------------------------------------------")


    # Create each layer
    for layer_name, thickness_um, color_name in layers_bottom_to_top:

        thickness_mm = float(thickness_um) / 1000.0
        z_top_mm = z_bottom_mm + thickness_mm

        try:

            print("Creating layer: " + layer_name)

            body_count_before = part.Bodies.Count


            # Create an independent body.
            # ForceIndependent prevents adjacent layers from merging.
            BlockBody.Create(
                make_point(x0, y0, z_bottom_mm),
                make_point(x1, y1, z_top_mm),
                ExtrudeType.ForceIndependent
            )


            # Find the newly created body
            new_body = get_new_body(
                part,
                body_count_before
            )


            if new_body is None:

                raise Exception(
                    "No new independent body was created."
                )


            # Rename body
            new_body.Name = layer_name


            # Set body color
            set_body_color(
                new_body,
                color_name
            )


            created_bodies.append(new_body)


            print(
                "Created: {:<8} Z = {:.3f} to {:.3f} mm".format(
                    layer_name,
                    z_bottom_mm,
                    z_top_mm
                )
            )


            # Update Z position for next layer
            z_bottom_mm = z_top_mm


        except Exception as ex:

            print(
                "ERROR creating {}: {}".format(
                    layer_name,
                    str(ex)
                )
            )

            print("Script stopped at layer: " + layer_name)

            return


    print("--------------------------------------------------")
    print(
        ">>> Finished: {} solid bodies".format(
            len(created_bodies)
        )
    )

    print(
        ">>> Total thickness: {:.3f} mm".format(
            z_bottom_mm
        )
    )

    print(
        ">>> Expected total thickness: {:.3f} mm".format(
            float(expected_total_um) / 1000.0
        )
    )

    print(">>> Each layer is an independent solid body.")
    print(">>> Split Body is not needed.")
    print("--------------------------------------------------")


# ------------------------------------------------------------
# Run
# ------------------------------------------------------------

create_substrate()
'''


def _fmt_mm(v: float) -> str:
    """31 → '31.0'，31.25 → '31.25'（腳本裡保持浮點數）。"""
    return repr(float(round(v, 6)))


def build_script(layers, x_mm: float, y_mm: float, center: bool = True,
                 clear: bool = False, stamp: str | None = None) -> str:
    """
    layers: [(name, thickness, color), ...]，由上到下（L01 = 最上層，已通過 validate_layers）。
    腳本內 layers_bottom_to_top 為由下到上，所以這裡反轉。
    """
    bottom_up = list(reversed(layers))
    name_cells = [f'"{name}",' for name, _, _ in bottom_up]
    thick_cells = [fmt_num(t) + "," for _, t, _ in bottom_up]
    wn = max(len(c) for c in name_cells)
    wt = max(len(c) for c in thick_cells)
    lines = [
        f'    [{nc.ljust(wn)} {tc.ljust(wt)} "{color}"]'
        for nc, tc, (_, _, color) in zip(name_cells, thick_cells, bottom_up)
    ]
    total = fmt_num(round(sum(t for _, t, _ in layers), 6))
    if stamp is None:
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    values = {
        "@@STAMP@@": stamp,
        "@@N@@": str(len(layers)),
        "@@SX@@": _fmt_mm(x_mm),
        "@@SY@@": _fmt_mm(y_mm),
        "@@CENTER@@": str(bool(center)),
        "@@CLEAR@@": str(bool(clear)),
        "@@LAYERS@@": ",\n".join(lines),
        "@@TOTAL@@": total,
    }
    script = _SCRIPT_TEMPLATE
    for key, value in values.items():
        script = script.replace(key, value)
    return script


# ── 讀回腳本 ─────────────────────────────────────────────────
# 支援：本工具產生的腳本 / (Copilot)SBT_generate_in one file.py（layers_bottom_to_top）、
#       舊版 sbt_name.py（layer_configs）、sbt_slice.py（layer_info）

_LIST_NAMES = ("layers_bottom_to_top", "layer_configs", "layer_info")
_SETTING_NAMES = ("substrate_x_mm", "substrate_y_mm", "center_at_origin",
                  "clear_existing_geometry")


def _find_assignments(text: str) -> dict:
    """回傳 {變數名: 值}，只抓 _LIST_NAMES / _SETTING_NAMES 的常值指定。"""
    wanted = _LIST_NAMES + _SETTING_NAMES
    found = {}
    try:
        tree = ast.parse(text)
    except SyntaxError:
        tree = None
    if tree is not None:
        for node in tree.body:
            if not isinstance(node, ast.Assign):
                continue
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id in wanted and t.id not in found:
                    try:
                        found[t.id] = ast.literal_eval(node.value)
                    except ValueError:
                        pass
        return found
    # 退路：腳本含 Python 3 不能解析的語法時，用括號配對擷取清單、正則抓設定
    for var in _LIST_NAMES:
        m = re.search(rf"^\s*{var}\s*=\s*\[", text, re.M)
        if not m:
            continue
        start = m.end() - 1
        depth = 0
        for j in range(start, len(text)):
            if text[j] == "[":
                depth += 1
            elif text[j] == "]":
                depth -= 1
                if depth == 0:
                    found[var] = ast.literal_eval(text[start:j + 1])
                    break
    for var in _SETTING_NAMES:
        m = re.search(rf"^\s*{var}\s*=\s*([^\s#]+)", text, re.M)
        if m:
            try:
                found[var] = ast.literal_eval(m.group(1))
            except (ValueError, SyntaxError):
                pass
    return found


def extract_layers_from_script(text: str):
    """
    讀回 [名稱, 厚度, 顏色]（缺顏色 / 厚度時依層位置給預設值）。
    回傳 (rows, settings)：rows 由上到下；settings 只含腳本裡有的
    substrate_x_mm / substrate_y_mm / center_at_origin / clear_existing_geometry。
    """
    found = _find_assignments(text)
    data = None
    for var in _LIST_NAMES:
        if found.get(var):
            data = list(found[var])
            if var == "layers_bottom_to_top":
                data.reverse()
            break
    if not data:
        raise ValueError("No layers_bottom_to_top / layer_configs / layer_info list found in this script.")
    n = len(data)
    rows = []
    for k, item in enumerate(data):
        if not isinstance(item, (list, tuple)) or not item:
            raise ValueError(f"L{k + 1:02d}: unexpected entry {item!r}")
        name = str(item[0])
        thick = fmt_num(item[1]) if len(item) > 1 else ROLE_DEFAULTS[layer_role(k, n)][0]
        color = str(item[2]) if len(item) > 2 else ROLE_DEFAULTS[layer_role(k, n)][1]
        rows.append([name, thick, color])
    settings = {k: found[k] for k in _SETTING_NAMES if k in found}
    return rows, settings


def read_text(path: str) -> str:
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "cp950"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")
