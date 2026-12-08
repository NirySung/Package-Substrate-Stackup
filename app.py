"""
app.py
tkinter UI：Config 頁（基板層數）→ Stackup 頁（基板尺寸、每層名稱 / 厚度 / 顏色 → SpaceClaim 建模腳本）
版面沿用 Material Generator：深色頁首、白色卡片、Quick Actions、功能色堆疊表、頁尾 CTA。
"""

import os
import tkinter as tk
from datetime import datetime
from tkinter import ttk, messagebox, filedialog, simpledialog

import ttkbootstrap as tb

from paths import base_dir, create_output_folder
from stackup_script import (
    COLOR_CHOICES, DEFAULT_SUBSTRATE_MM, MAX_LAYERS, NET_COLORS,
    apply_auto_names, build_script, default_stackup, extract_layers_from_script,
    fill_copper_thickness, fmt_num, layer_role, mirror_symmetric, normalize_color,
    parse_thickness, read_text, validate_layers, validate_substrate,
)
from ui_theme import (
    BG, BG_WHITE, BG_CARD, BG_CENTER, BG_EDGE, BG_EVEN,
    FG, FG_WHITE, FG_MUTED, ACCENT, DANGER, BORDER, HDR_BG,
    FONT_FAMILY, CODE_FONT_FAMILY,
    make_button, make_entry, set_invalid, apply_theme,
)

# 堆疊列底色：同 Material Generator（Core 淡藍 > SR 淡綠 > Cu 淡銅 > PP 白）
ROLE_BG = {"Core": BG_CENTER, "SR": BG_EDGE, "Cu": BG_EVEN, "PP": BG_WHITE}

DEFAULT_PER_SIDE = 4                       # 4 → 9 層（SR1 … Core … SR2）
MAX_PER_SIDE = (MAX_LAYERS - 1) // 2
NAME, THICK, COLOR = range(3)              # self._rows 欄位


# ──────────────────────────────────────────────────────────────
class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("SpaceClaim SBT Stackup Builder")
        self.root.geometry("1280x820")
        self.root.configure(bg=BG)
        self.root.minsize(1000, 600)

        apply_theme(self.root)

        # 疊構資料：[[name, thickness, color], ...]，切換頁面時保留
        self._rows = default_stackup(2 * DEFAULT_PER_SIDE + 1)
        # 基板尺寸與建模選項（同 (Copilot)SBT_generate_in one file.py 的 User settings）
        self._sx_var = tk.StringVar(value=DEFAULT_SUBSTRATE_MM)
        self._sy_var = tk.StringVar(value=DEFAULT_SUBSTRATE_MM)
        self._center_var = tk.BooleanVar(value=True)
        self._clear_var = tk.BooleanVar(value=False)
        for var in (self._sx_var, self._sy_var):
            var.trace_add("write", lambda *_: self._schedule_refresh())
        self._script_text = None
        self._refresh_job = None
        self._calc_rows: list[dict] = []
        self._substrate_entries: dict[str, tk.Widget] = {}

        self._setup_config_page()

    # ── Page utilities ─────────────────────────────────────────

    def _clear(self):
        # 上一頁的捲動綁定指向已刪除的 canvas，先解除
        self.root.unbind_all("<MouseWheel>")
        self.root.unbind_all("<Shift-MouseWheel>")
        if self._refresh_job is not None:
            self.root.after_cancel(self._refresh_job)
            self._refresh_job = None
        for w in self.root.winfo_children():
            w.destroy()
        self._calc_rows = []
        self._substrate_entries = {}

    def _make_header(self, page_title: str):
        """Slim dark header with single prominent page title."""
        wrapper = tk.Frame(self.root, bg=HDR_BG)
        wrapper.pack(fill="x")

        bar = tk.Frame(wrapper, bg=HDR_BG, height=48)
        bar.pack(fill="x")
        bar.pack_propagate(False)

        title = tk.Frame(bar, bg=HDR_BG)
        title.place(relx=0, rely=0.5, anchor="w", x=28)
        tk.Label(title, text=page_title,
                 font=(FONT_FAMILY, 13, "bold"), fg=FG_WHITE, bg=HDR_BG).pack(side="left")

        tk.Frame(wrapper, bg=ACCENT, height=2).pack(fill="x")
        return wrapper

    def _make_scrollable(self, parent):
        """Returns (canvas, inner_frame). Bind your content to inner_frame."""
        outer = tk.Frame(parent, bg=BG)
        outer.pack(fill="both", expand=True, padx=20, pady=10)

        canvas = tk.Canvas(outer, bg=BG, highlightthickness=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        hb = ttk.Scrollbar(outer, orient="horizontal", command=canvas.xview)
        inner = tk.Frame(canvas, bg=BG)

        inner.bind("<Configure>",
                   lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set, xscrollcommand=hb.set)
        # 卡片至少撐滿視窗寬度（腳本預覽跟著變寬）；視窗比內容窄時仍可橫向捲動。
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(
            win, width=max(e.width, inner.winfo_reqwidth())))

        # 先排捲軸再排 canvas，canvas 才不會把捲軸擠出視窗外。
        sb.pack(side="right", fill="y")
        hb.pack(side="bottom", fill="x")
        canvas.pack(side="left", fill="both", expand=True)

        canvas.bind_all("<MouseWheel>",
                        lambda e: canvas.yview_scroll(-1 * (e.delta // 120), "units"))
        canvas.bind_all("<Shift-MouseWheel>",
                        lambda e: canvas.xview_scroll(-1 * (e.delta // 120), "units"))
        return canvas, inner

    def _make_footer(self):
        """White footer bar separated from content by a thin border line.
        先 pack 在底部，視窗縮小時頁尾按鈕不會被擠掉。"""
        footer = tk.Frame(self.root, bg=BG_WHITE, pady=10)
        footer.pack(side="bottom", fill="x")
        tk.Frame(self.root, bg=BORDER, height=1).pack(side="bottom", fill="x")
        return footer

    # ── Config page ────────────────────────────────────────────

    def _setup_config_page(self):
        self._clear()
        self.root.configure(bg=BG)

        outer = tk.Frame(self.root, bg=BG)
        outer.place(relx=0.5, rely=0.46, anchor="center")

        tk.Label(outer, text="SpaceClaim SBT Stackup Builder",
                 font=(FONT_FAMILY, 22, "bold"),
                 bg=BG, fg=FG).pack(pady=(0, 6))
        tk.Label(outer, text="Set substrate build-up layers, then build, name and color them in SpaceClaim 2022 R2",
                 font=(FONT_FAMILY, 10), bg=BG, fg=FG_MUTED).pack(pady=(0, 28))

        card = tk.Frame(outer, bg=BG_WHITE, padx=48, pady=32,
                        highlightbackground=BORDER, highlightthickness=1)
        card.pack()

        tk.Label(card, text="Substrate / PCB Layers",
                 font=(FONT_FAMILY, 11), bg=BG_WHITE, fg=FG
                 ).grid(row=0, column=0, sticky="e", padx=(0, 24), pady=6)

        self._n_sbt_entry = make_entry(card, width=8, justify="center")
        self._n_sbt_entry.insert(0, str(self._current_per_side()))
        self._n_sbt_entry.grid(row=0, column=1, sticky="w")

        self._n_sbt_hint = tk.Label(card, text="", width=22, anchor="w",
                                    font=(FONT_FAMILY, 10), bg=BG_WHITE, fg=FG_MUTED)
        self._n_sbt_hint.grid(row=0, column=2, sticky="w", padx=(10, 0))

        tk.Label(card, text="Build-up layers per side.  Total = 2 × N + 1, center layer = Core.",
                 font=(FONT_FAMILY, 9), bg=BG_WHITE, fg=FG_MUTED
                 ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(10, 0))

        self._n_sbt_entry.bind("<KeyRelease>", lambda e: self._update_layer_hint())
        self._n_sbt_entry.bind("<Return>", lambda e: self._go_next_from_config())
        self._update_layer_hint()
        self._n_sbt_entry.focus_set()
        self._n_sbt_entry.select_range(0, tk.END)

        outer.update_idletasks()
        next_row = tk.Frame(outer, bg=BG, width=card.winfo_reqwidth(), height=44)
        next_row.pack(pady=(20, 0))
        next_row.pack_propagate(False)
        make_button(next_row, "Next  →", self._go_next_from_config,
                    style="primary").pack(fill="both", expand=True)

    def _current_per_side(self) -> int:
        return max(1, (len(self._rows) - 1) // 2)

    def _update_layer_hint(self):
        try:
            n = int(self._n_sbt_entry.get().strip())
        except ValueError:
            n = 0
        if 1 <= n <= MAX_PER_SIDE:
            total = 2 * n + 1
            self._n_sbt_hint.config(text=f"→ {total} layers (L01–L{total:02d})", fg=FG_MUTED)
        else:
            self._n_sbt_hint.config(text=f"enter 1–{MAX_PER_SIDE}", fg=DANGER)

    def _go_next_from_config(self):
        try:
            n_per_side = int(self._n_sbt_entry.get().strip())
        except ValueError:
            messagebox.showerror("Error", "Please enter an integer value.")
            return
        if not 1 <= n_per_side <= MAX_PER_SIDE:
            messagebox.showerror("Error", f"Substrate / PCB Layers must be 1–{MAX_PER_SIDE}.")
            return

        total = 2 * n_per_side + 1
        # 層數沒變就保留已輸入的內容；層數改變則依層位置重新產生預設疊構
        if len(self._rows) != total:
            self._rows = default_stackup(total)
        self._setup_stackup_page()

    # ── Stackup page ───────────────────────────────────────────

    def _setup_stackup_page(self):
        self._clear()
        self._make_header("SBT Stackup  →  SpaceClaim Script")

        footer = self._make_footer()
        make_button(footer, "← Back", self._setup_config_page,
                    style="ghost").pack(side="left", padx=(20, 0))
        make_button(footer, "\U0001f4c2  Load Script", self._load_script,
                    style="ghost").pack(side="left", padx=(8, 0))
        make_button(footer, "Generate SpaceClaim Script (.py)", self._export,
                    style="success").pack(side="right", padx=(0, 20))

        _, inner = self._make_scrollable(self.root)
        self._build_stackup_card(inner)
        self._refresh()

    def _build_stackup_card(self, parent: tk.Frame):
        card = tk.Frame(parent, bg=BG_CARD, padx=20, pady=20,
                        highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x", padx=8, pady=8)

        # ── Section title ──────────────────────────────────────
        title_row = tk.Frame(card, bg=BG_CARD)
        title_row.pack(fill="x", pady=(0, 14))
        tk.Label(title_row, text="Substrate / PCB Stackup",
                 font=(FONT_FAMILY, 15, "bold"), bg=BG_CARD, fg=FG).pack(side="left")
        self._total_label = tk.Label(title_row, text="", font=(FONT_FAMILY, 11),
                                     bg=BG_CARD, fg=FG_MUTED)
        self._total_label.pack(side="left", padx=(16, 0), pady=(4, 0))

        # ── Substrate size / options ───────────────────────────
        sub = tk.Frame(card, bg=BG_CARD)
        sub.pack(fill="x", pady=(0, 10))
        tk.Label(sub, text="Substrate", font=(FONT_FAMILY, 11, "bold"),
                 bg=BG_CARD, fg=FG_MUTED).pack(side="left")
        for key, label, var in (("x", "X", self._sx_var), ("y", "Y", self._sy_var)):
            tk.Label(sub, text=label, font=(FONT_FAMILY, 11),
                     bg=BG_CARD, fg=FG).pack(side="left", padx=(16, 6))
            entry = make_entry(sub, width=8, justify="center", textvariable=var)
            entry.pack(side="left")
            tk.Label(sub, text="mm", font=(FONT_FAMILY, 10),
                     bg=BG_CARD, fg=FG_MUTED).pack(side="left", padx=(4, 0))
            self._substrate_entries[key] = entry
        tb.Checkbutton(sub, text="Center at origin", variable=self._center_var,
                       command=self._refresh).pack(side="left", padx=(28, 0))
        tb.Checkbutton(sub, text="Clear existing geometry", variable=self._clear_var,
                       bootstyle="danger", command=self._refresh).pack(side="left", padx=(16, 0))

        # ── Quick actions ──────────────────────────────────────
        qa = tk.Frame(card, bg=BG_CARD)
        qa.pack(fill="x", pady=(0, 10))
        tk.Label(qa, text="Quick Actions", font=(FONT_FAMILY, 11, "bold"),
                 bg=BG_CARD, fg=FG_MUTED).pack(side="left")
        make_button(qa, "Auto Name Pattern", self._auto_name_pattern,
                    style="dark").pack(side="left", padx=(10, 0))
        make_button(qa, "Mirror Symmetric", self._mirror_symmetric,
                    style="dark").pack(side="left", padx=(8, 0))
        make_button(qa, "Fill Copper Thickness", self._fill_copper_thickness,
                    style="dark").pack(side="left", padx=(8, 0))

        # ── Table ─────────────────────────────────────────────
        tk.Frame(card, bg=BORDER, height=1).pack(fill="x", pady=(2, 6))

        table = tk.Frame(card, bg=BG_CARD)
        table.pack(anchor="w")
        table.columnconfigure(0, minsize=62)    # Layer
        table.columnconfigure(1, minsize=200)   # Name
        table.columnconfigure(2, minsize=130)   # Thickness
        table.columnconfigure(3, minsize=220)   # SpaceClaim color
        table.columnconfigure(4, minsize=56)    # swatch

        for ci, txt in enumerate(["Layer", "Name", "Thickness (µm)", "SpaceClaim Color", ""]):
            tk.Label(table, text=txt, anchor="w", font=(FONT_FAMILY, 11, "bold"),
                     bg=BG_CARD, fg=FG_MUTED).grid(row=0, column=ci, sticky="w",
                                                   padx=(4, 0), pady=(0, 4))

        self._calc_rows = []
        for i in range(len(self._rows)):
            self._add_layer_row(table, i)

        tk.Frame(card, bg=BORDER, height=1).pack(fill="x", pady=(2, 2))

        # ── Script area（同 Material Generator 的 Results 區塊）────
        tk.Frame(card, bg=BORDER, height=1).pack(fill="x", pady=(10, 8))
        self._build_script_area(card)

    def _add_layer_row(self, host: tk.Frame, i: int):
        n = len(self._rows)
        g_row = i + 1
        bg = ROLE_BG[layer_role(i, n)]
        name, thick, color = self._rows[i]

        stripe = tk.Frame(host, bg=bg)
        stripe.grid(row=g_row, column=0, columnspan=5, sticky="nsew")
        stripe.lower()

        tk.Label(host, text=f"L{i + 1:02d}", anchor="w", bg=bg, fg=FG,
                 font=(FONT_FAMILY, 11)).grid(row=g_row, column=0, sticky="w",
                                              padx=(8, 0), pady=4)

        vars_ = (tk.StringVar(value=name), tk.StringVar(value=thick), tk.StringVar(value=color))
        name_entry = make_entry(host, width=16, textvariable=vars_[NAME])
        name_entry.grid(row=g_row, column=1, sticky="w", padx=(4, 0), pady=4)

        thick_entry = make_entry(host, width=10, justify="center", textvariable=vars_[THICK])
        thick_entry.grid(row=g_row, column=2, sticky="w", padx=(4, 0), pady=4)

        color_cb = ttk.Combobox(host, values=COLOR_CHOICES, state="readonly", width=18,
                                height=20, font=(FONT_FAMILY, 11), textvariable=vars_[COLOR])
        color_cb.grid(row=g_row, column=3, sticky="w", padx=(4, 0), pady=4)

        swatch = tk.Frame(host, width=34, height=24, bg=BG_WHITE,
                          highlightbackground=BORDER, highlightthickness=1)
        swatch.grid(row=g_row, column=4, sticky="w", padx=(8, 12), pady=4)

        for field, var in enumerate(vars_):
            var.trace_add("write", lambda *_, i=i, f=field, v=var: self._on_cell(i, f, v.get()))

        row = {"vars": vars_, "name": name_entry, "thick": thick_entry,
               "color": color_cb, "swatch": swatch, "bad": set()}
        self._calc_rows.append(row)

        # Tab 往下一列同一欄（同 Material Generator 的厚度欄行為）
        for key in ("name", "thick"):
            row[key].bind("<Tab>", lambda e, i=i, k=key: self._focus_next_row(i, k))

    def _focus_next_row(self, i: int, key: str):
        if i + 1 < len(self._calc_rows):
            w = self._calc_rows[i + 1][key]
            w.focus_set()
            w.select_range(0, tk.END)
        return "break"

    def _build_script_area(self, card: tk.Frame):
        res_card = tk.Frame(card, bg=BG, padx=16, pady=14,
                            highlightbackground=BORDER, highlightthickness=1)
        res_card.pack(fill="x")

        res_header = tk.Frame(res_card, bg=BG)
        res_header.pack(fill="x", pady=(0, 8))
        tk.Label(res_header, text="SpaceClaim Script",
                 font=(FONT_FAMILY, 14, "bold"), bg=BG, fg=FG).pack(side="left")
        self._status_label = tk.Label(res_header, text="", font=(FONT_FAMILY, 10, "bold"),
                                      bg=BG, fg=ACCENT)
        self._status_label.pack(side="left", padx=(16, 0), pady=(3, 0))

        tk.Label(res_header,
                 text="Creates each layer bottom → top as an independent body, then names and colors it",
                 font=(FONT_FAMILY, 9), bg=BG, fg=FG_MUTED).pack(side="left", padx=(16, 0), pady=(4, 0))
        make_button(res_header, "Copy Script", self._copy_script,
                    style="dark").pack(side="right")

        text_host = tk.Frame(res_card, bg=BG)
        text_host.pack(fill="x")
        self._preview = tk.Text(
            text_host, height=18, wrap="none",
            font=(CODE_FONT_FAMILY, 10), bg=BG_WHITE, fg=FG,
            selectbackground="#B9EDE1", selectforeground=FG,
            relief="flat", bd=0, highlightthickness=1,
            highlightbackground=BORDER, highlightcolor=ACCENT,
            insertwidth=0, padx=10, pady=8,
        )
        ysb = ttk.Scrollbar(text_host, orient="vertical", command=self._preview.yview)
        self._preview.configure(yscrollcommand=ysb.set)
        ysb.pack(side="right", fill="y")
        self._preview.pack(side="left", fill="x", expand=True)
        self._preview.bind("<Key>", self._on_preview_key)
        # 滾輪在預覽框內只捲預覽，不捲整頁
        self._preview.bind("<MouseWheel>", lambda e: (
            self._preview.yview_scroll(-1 * (e.delta // 120), "units"), "break")[1])

    def _on_preview_key(self, event):
        # 唯讀，但允許 Ctrl+A / Ctrl+C
        ctrl_pressed = bool(event.state & 0x4)
        key = event.keysym.lower()
        if ctrl_pressed and key == "a":
            event.widget.tag_add("sel", "1.0", "end-1c")
        elif ctrl_pressed and key == "c":
            try:
                selected = event.widget.get("sel.first", "sel.last")
            except tk.TclError:
                selected = ""
            if selected:
                self.root.clipboard_clear()
                self.root.clipboard_append(selected)
        return "break"

    # ── Live refresh ───────────────────────────────────────────

    def _on_cell(self, i: int, field: int, value: str):
        if i < len(self._rows):
            self._rows[i][field] = value
            self._schedule_refresh()

    def _schedule_refresh(self):
        if self._refresh_job is not None:
            self.root.after_cancel(self._refresh_job)
        self._refresh_job = self.root.after(150, self._refresh)

    def _refresh(self):
        if self._refresh_job is not None:
            self.root.after_cancel(self._refresh_job)
        self._refresh_job = None
        if not self._calc_rows:
            return

        layers, errors, bad = validate_layers(self._rows)
        size, size_errors, size_bad = validate_substrate(self._sx_var.get(), self._sy_var.get())
        errors = size_errors + errors
        for key, entry in self._substrate_entries.items():
            set_invalid(entry, key in size_bad)

        for i, row in enumerate(self._calc_rows):
            row_bad = {f for (r, f) in bad if r == i}
            if row_bad != row["bad"]:
                set_invalid(row["name"], NAME in row_bad)
                set_invalid(row["thick"], THICK in row_bad)
                set_invalid(row["color"], COLOR in row_bad)
                row["bad"] = row_bad
            c = normalize_color(self._rows[i][COLOR])
            row["swatch"].config(bg=NET_COLORS[c] if c else BG_WHITE)

        thick = [parse_thickness(r[THICK]) for r in self._rows]
        total = fmt_num(round(sum(t for t in thick if t), 6))
        self._total_label.config(text=f"{len(self._rows)} layers  ·  total {total} µm")

        if errors:
            more = f"  (+{len(errors) - 1} more)" if len(errors) > 1 else ""
            self._status_label.config(text=f"⚠ {errors[0]}{more}", fg=DANGER)
            text = "# Fix these before the script can be generated:\n#\n" + \
                   "\n".join(f"#   - {e}" for e in errors) + "\n"
            self._script_text = None
        else:
            self._status_label.config(text="✔ Ready", fg=ACCENT)
            text = build_script(layers, *size,
                                center=self._center_var.get(), clear=self._clear_var.get())
            self._script_text = text

        y = self._preview.yview()[0]
        self._preview.delete("1.0", tk.END)
        self._preview.insert("1.0", text)
        self._preview.yview_moveto(y)

    def _require_script(self, title: str) -> str | None:
        """產生前檢查；有錯誤時同 Material Generator 用對話框列出。"""
        self._refresh()
        if self._script_text:
            return self._script_text
        _, errors, _ = validate_layers(self._rows)
        errors = validate_substrate(self._sx_var.get(), self._sy_var.get())[1] + errors
        shown = "\n".join(errors[:12])
        if len(errors) > 12:
            shown += f"\n… and {len(errors) - 12} more."
        messagebox.showerror(title, shown)
        return None

    # ── Quick actions ──────────────────────────────────────────

    def _apply_rows(self):
        """把 self._rows 寫回表格（traces 會再觸發預覽更新）。"""
        snapshot = [list(r) for r in self._rows]
        for row, values in zip(self._calc_rows, snapshot):
            for field, var in enumerate(row["vars"]):
                if var.get() != values[field]:
                    var.set(values[field])

    def _auto_name_pattern(self):
        apply_auto_names(self._rows)
        self._apply_rows()
        messagebox.showinfo(
            "Done",
            "Names and colors set by layer position.\n"
            "L01 / LN = SR, center = Core, even layers = CuL, other odd layers = PP.\n"
            "Thickness unchanged.")

    def _mirror_symmetric(self):
        if len(self._rows) <= 1:
            return
        mirror_symmetric(self._rows)
        self._apply_rows()
        messagebox.showinfo(
            "Done",
            "Thickness and color mirrored from top half to bottom half.\n"
            "Names are kept (each layer needs a unique name).")

    def _fill_copper_thickness(self):
        n = len(self._rows)
        if n < 3:
            messagebox.showwarning("Fill Copper Thickness", "This quick action needs at least 3 layers.")
            return
        common = simpledialog.askfloat(
            "Fill Copper Thickness",
            "Copper thickness for Cu layers\n(excluding center-1 and center+1), in µm:",
            parent=self.root, minvalue=0.0)
        if common is None:
            return
        special = simpledialog.askfloat(
            "Fill Copper Thickness",
            "Copper thickness for center-1 and center+1 layers, in µm:",
            parent=self.root, minvalue=0.0)
        if special is None:
            return
        changed = fill_copper_thickness(self._rows, common, special)
        self._apply_rows()
        messagebox.showinfo(
            "Done",
            f"Copper layer thickness filled ({changed} layers).\n"
            "Special value applied at center-1 and center+1.")

    # ── Output ─────────────────────────────────────────────────

    def _copy_script(self):
        script = self._require_script("Copy Script")
        if not script:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(script)
        self.root.update()
        messagebox.showinfo("Copied", "Script copied to clipboard.\n"
                                      "Paste it into SpaceClaim Script Editor (Ctrl+V) and run.")

    def _export(self):
        """
        輸出到 EXE / 程式同層的 SBT_Script_<時間>\\sbt_stackup_<N>L_<時間>.py；
        該位置不可寫入時改請使用者選資料夾（同 Material Generator）。
        """
        script = self._require_script("Generate SpaceClaim Script")
        if not script:
            return
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M")
            folder_name = f"SBT_Script_{timestamp}"
            folder_path = create_output_folder(folder_name)
            if folder_path is None:
                chosen = filedialog.askdirectory(
                    title="Output folder is not writable - choose another location",
                    initialdir=os.path.expanduser("~"),
                )
                if not chosen:
                    return
                folder_path = create_output_folder(folder_name, parent=chosen)
                if folder_path is None:
                    messagebox.showerror("Export Failed", f"Cannot write to the selected folder:\n{chosen}")
                    return

            filename = f"sbt_stackup_{len(self._rows)}L_{timestamp}.py"
            # UTF-8 無 BOM、LF（腳本內容全 ASCII）
            with open(os.path.join(folder_path, filename), "w", encoding="utf-8", newline="\n") as f:
                f.write(script)
            messagebox.showinfo("Success", f"Saved to:\n{folder_path}\n\n{filename}\n\n"
                                           "Open it in SpaceClaim Script Editor and run.")
        except Exception as e:
            messagebox.showerror("Failed", f"Generation error:\n{e}")

    def _load_script(self):
        filepath = filedialog.askopenfilename(
            title="Load Script (generated / sbt_name.py / sbt_slice.py)",
            defaultextension=".py",
            filetypes=[("Python script", "*.py"), ("All files", "*.*")],
            initialdir=base_dir,
        )
        if filepath:
            self.load_script_file(filepath)

    def load_script_file(self, filepath: str) -> bool:
        try:
            rows, settings = extract_layers_from_script(read_text(filepath))
        except Exception as e:
            messagebox.showerror("Load Script Failed", f"{filepath}\n\n{e}")
            return False
        if len(rows) > MAX_LAYERS:
            messagebox.showerror("Load Script Failed", f"More than {MAX_LAYERS} layers.")
            return False
        self._rows = rows
        # 舊格式（sbt_name.py / sbt_slice.py）沒有這些設定，保留目前值
        if "substrate_x_mm" in settings:
            self._sx_var.set(fmt_num(settings["substrate_x_mm"]))
        if "substrate_y_mm" in settings:
            self._sy_var.set(fmt_num(settings["substrate_y_mm"]))
        if "center_at_origin" in settings:
            self._center_var.set(bool(settings["center_at_origin"]))
        if "clear_existing_geometry" in settings:
            self._clear_var.set(bool(settings["clear_existing_geometry"]))
        self._setup_stackup_page()
        return True
