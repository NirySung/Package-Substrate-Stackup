"""
ui_theme.py
UI 主題：沿用 Material Generator 的 ttkbootstrap（flatly）設計 token 與小元件工廠，
兩個工具外觀一致。

視覺語言：
- 石板深藍（結構：頁首、主要按鈕）+ 湖水綠（動作：CTA、焦點）。
- 堆疊表功能色貼近實體基板：導體層淡銅色、外層 SR 淡綠、中央 Core 淡藍。
"""

import tkinter as tk
import ttkbootstrap as tb

THEME_NAME = "flatly"


# ── 停用 ttkbootstrap 對傳統 tk 元件的自動上色 ──────────────────
# ttkbootstrap 匯入時會攔截 tk.Frame / tk.Label 等傳統元件的建構式，
# 建立當下強制套上主題色，蓋掉明確指定的 bg/fg（頁首深色、堆疊列功能色
# 都會消失）。把傳統元件的 autostyle 預設改成 False；ttk 元件照常吃主題。

def _disable_legacy_autostyle():
    legacy_classes = (
        tk.Frame, tk.Label, tk.Text, tk.Canvas, tk.Toplevel,
        tk.Button, tk.Entry, tk.Checkbutton, tk.Radiobutton, tk.Listbox,
    )
    for cls in legacy_classes:
        patched = cls.__init__
        # 只在 ttkbootstrap 的攔截器存在時包裝，否則 autostyle 不是合法參數
        if "ttkbootstrap" not in getattr(patched, "__module__", ""):
            continue

        def _make_init(patched_init):
            def __init__(self, *args, **kwargs):
                kwargs.setdefault("autostyle", False)
                patched_init(self, *args, **kwargs)
            return __init__

        cls.__init__ = _make_init(patched)


_disable_legacy_autostyle()

# ── Design tokens ──────────────────────────────────────────────
BG         = "#F4F7F8"   # page background（冷灰）
BG_WHITE   = "#FFFFFF"
BG_CARD    = "#FFFFFF"
BG_CENTER  = "#D9E6F2"   # center layer(s)/Core: soft steel blue
BG_EDGE    = "#DDF0E7"   # first/last layer(SR): soft resist green
BG_EVEN    = "#F8E9DC"   # even/conductor layers: faint copper tint
FG         = "#212529"   # primary text
FG_WHITE   = "#FFFFFF"
FG_MUTED   = "#7B8A8B"   # secondary / hint text
ACCENT     = "#18BC9C"   # action teal（同 flatly success）
DANGER     = "#E74C3C"   # 錯誤提示（同 flatly danger）
BORDER     = "#DDE3E6"
HDR_BG     = "#2C3E50"   # header slate（同 flatly primary）

FONT_FAMILY = "Microsoft JhengHei UI"
CODE_FONT_FAMILY = "Consolas"    # 腳本預覽

# make_button(style=...) → ttkbootstrap bootstyle 對應。
# 層級：每頁最多一顆實心石板（主要動作）、實心湖水綠留給輸出 CTA，其餘 outline。
_BOOTSTYLE = {
    "primary": "primary",
    "success": "success",
    "dark":    "outline-primary",
    "ghost":   "outline-secondary",
}

_BTN_FONT_BOLD = {"success", "primary"}

# 舊 tk.Button/tk.Entry 介面殘留的參數，ttk 元件不支援，直接濾掉
_TK_ONLY_KEYS = {
    "font", "relief", "bd", "padx", "pady", "height",
    "bg", "fg", "activebackground", "activeforeground",
    "highlightthickness", "highlightcolor", "highlightbackground",
    "insertbackground",
}

_configured_styles: set[str] = set()


def _ensure_button_style(widget: tb.Button, bootstyle: str):
    """ttkbootstrap 的樣式是首次使用時才建立，之後補上字型與內距。"""
    style_name = widget.cget("style") or "TButton"
    if style_name in _configured_styles:
        return
    weight = ("bold",) if bootstyle in _BTN_FONT_BOLD else ()
    tb.Style().configure(
        style_name,
        font=(FONT_FAMILY, 10, *weight),
        padding=(14, 7),
    )
    _configured_styles.add(style_name)


# ── Widget helpers ─────────────────────────────────────────────

def make_button(parent, text, command, style="primary", **kw):
    kw = {k: v for k, v in kw.items() if k not in _TK_ONLY_KEYS}
    bootstyle = _BOOTSTYLE.get(style, "primary")
    btn = tb.Button(parent, text=text, command=command,
                    bootstyle=bootstyle, cursor="hand2", **kw)
    _ensure_button_style(btn, bootstyle)
    return btn


def make_entry(parent, width=10, **kw):
    kw = {k: v for k, v in kw.items() if k not in _TK_ONLY_KEYS}
    return tb.Entry(parent, width=width, font=(FONT_FAMILY, 11), **kw)


def set_invalid(widget, invalid: bool):
    """Entry / Combobox 標紅框（danger 樣式需先由 apply_theme 建立）。"""
    base = widget.winfo_class()                 # "TEntry" / "TCombobox"
    widget.configure(style=f"danger.{base}" if invalid else base)


def apply_theme(root):
    """全域樣式：Combobox 下拉清單配色與字型。在 App 初始化時呼叫一次。"""
    root.configure(bg=BG)
    root.option_add("*TCombobox*Listbox.font", (FONT_FAMILY, 10))
    root.option_add("*TCombobox*Listbox.background", BG_WHITE)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", FG_WHITE)

    # ttkbootstrap 在首次建立元件時才建構樣式（會蓋掉先前設定），
    # 先用暫時元件強制建構（含 set_invalid 用的 danger 樣式），再覆寫。
    from tkinter import ttk
    for dummy in (ttk.Combobox(root), tb.Entry(root, bootstyle="danger"),
                  tb.Combobox(root, bootstyle="danger")):
        dummy.destroy()
    style = tb.Style()
    # 表格內大量唯讀 Combobox，灰底太重，改白底維持簡約。
    for name in ("TCombobox", "danger.TCombobox"):
        style.map(name, fieldbackground=[("readonly", BG_WHITE)])

    # 滑鼠停在下拉選單上滾動時，Tk 內建會切換選項（頁面同時也在捲），
    # 很容易誤改顏色。類別綁定換成不做事、也不 "break"，滾輪只捲頁面。
    root.bind_class("TCombobox", "<MouseWheel>", lambda e: None)
