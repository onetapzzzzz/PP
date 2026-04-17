"""
app.py — графический интерфейс АРМ Сотрудника СИЗО
Стек: CustomTkinter + tkinter.ttk + Font Awesome (через Pillow)
"""
import tkinter as tk
from tkinter import ttk, messagebox
import customtkinter as ctk
from datetime import date
import threading

import database as db
from icons import get_icon, preload

# ══════════════════════════════════════════════════════════════════════════
# ЦВЕТОВАЯ СХЕМА
# ══════════════════════════════════════════════════════════════════════════
C = {
    "bg":        "#0d1117",
    "sidebar":   "#161b27",
    "card":      "#1c2333",
    "card2":     "#242d3f",
    "border":    "#2a3550",
    "accent":    "#3b82f6",
    "accent2":   "#6366f1",
    "success":   "#22c55e",
    "warning":   "#f59e0b",
    "danger":    "#ef4444",
    "text":      "#e2e8f0",
    "text_dim":  "#64748b",
    "text_head": "#94a3b8",
    "green":     "#10b981",
    "orange":    "#f97316",
    "purple":    "#a855f7",
    "teal":      "#14b8a6",
}

STATUS_DOT = {
    "содержится":    ("●", C["accent"]),
    "освобождён":    ("●", C["success"]),
    "этапирован":    ("●", C["warning"]),
    "в суде":        ("●", C["orange"]),
    "запланировано": ("●", C["accent"]),
    "проведено":     ("●", C["success"]),
    "отменено":      ("●", C["danger"]),
    "принята":       ("●", C["accent"]),
    "выдана":        ("●", C["success"]),
    "конфискована":  ("●", C["danger"]),
}

TENDENCY_COLORS = {
    "К сотрудничеству":      C["success"],
    "К нарушению режима":    C["warning"],
    "К агрессии":            C["danger"],
    "К побегу":              C["danger"],
    "К манипуляциям":        C["purple"],
    "К жалобам":             C["text_head"],
    "К торговле":            C["orange"],
    "К самоповреждению":     "#ff6b6b",
    "К сотрудничеству со следствием": C["teal"],
}

BEHAVIOR_RANKS = [
    (90, "Образцовый арестант",   C["success"],   "trophy"),
    (70, "Примерное поведение",   C["teal"],      "thumbs-up"),
    (50, "Удовлетворительно",     C["accent"],    "chart-bar"),
    (30, "Нарушитель",            C["warning"],   "exclamation"),
    (0,  "Злостный нарушитель",   C["danger"],    "skull"),
]

def score_rank(score: int) -> tuple:
    for threshold, label, color, icon_name in BEHAVIOR_RANKS:
        if score >= threshold:
            return label, color, icon_name
    return BEHAVIOR_RANKS[-1][1], BEHAVIOR_RANKS[-1][2], BEHAVIOR_RANKS[-1][3]

def status_label(status: str) -> str:
    dot, _ = STATUS_DOT.get(status, ("", ""))
    return f"{dot} {status}" if dot else status

# ══════════════════════════════════════════════════════════════════════════
# СТИЛЬ TREEVIEW
# ══════════════════════════════════════════════════════════════════════════
def _setup_styles():
    style = ttk.Style()
    style.theme_use("clam")

    style.configure("SIZO.Treeview",
        background=C["card"], foreground=C["text"],
        rowheight=30, fieldbackground=C["card"],
        borderwidth=0, relief="flat",
        font=("Segoe UI", 10),
    )
    style.configure("SIZO.Treeview.Heading",
        background=C["card2"], foreground=C["text_head"],
        relief="flat", borderwidth=0,
        font=("Segoe UI", 10, "bold"), padding=(10, 7),
    )
    style.map("SIZO.Treeview",
        background=[("selected", C["accent"])],
        foreground=[("selected", "#ffffff")],
    )
    style.map("SIZO.Treeview.Heading",
        background=[("active", C["border"])],
        foreground=[("active", C["text"])],
    )

    # Тонкие тёмные скроллбары
    for orient in ("Vertical", "Horizontal"):
        style.configure(
            f"SIZO.{orient}.TScrollbar",
            background=C["card2"], troughcolor=C["card"],
            bordercolor=C["card"], arrowcolor=C["border"],
            relief="flat", borderwidth=0, arrowsize=10,
        )
        style.map(
            f"SIZO.{orient}.TScrollbar",
            background=[("active", C["border"]), ("disabled", C["card"])],
            arrowcolor=[("active", C["text_dim"])],
        )

# ══════════════════════════════════════════════════════════════════════════
# ВСПОМОГАТЕЛЬНЫЕ ВИДЖЕТЫ
# ══════════════════════════════════════════════════════════════════════════
def _lbl(parent, text, size=10, weight="normal", color=None, **kw):
    return ctk.CTkLabel(parent, text=text,
                        font=ctk.CTkFont(family="Segoe UI", size=size, weight=weight),
                        text_color=color or C["text"], **kw)

def _entry(parent, **kw):
    return ctk.CTkEntry(parent, fg_color=C["card2"], border_color=C["border"],
                        text_color=C["text"],
                        font=ctk.CTkFont(family="Segoe UI", size=11), **kw)

def _btn(parent, text, cmd=None, color=None, hover=None, icon=None, width=120, **kw):
    b = ctk.CTkButton(
        parent, text=text, command=cmd,
        fg_color=color or C["accent"],
        hover_color=hover or "#2563eb",
        font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        corner_radius=8, width=width,
        image=icon, compound="left" if icon else "center",
        **kw,
    )
    return b

def _combo(parent, values, **kw):
    return ctk.CTkComboBox(
        parent, values=values,
        fg_color=C["card2"], border_color=C["border"],
        button_color=C["accent"], button_hover_color="#2563eb",
        dropdown_fg_color=C["card2"], dropdown_text_color=C["text"],
        dropdown_hover_color=C["border"],
        text_color=C["text"],
        font=ctk.CTkFont(family="Segoe UI", size=11), **kw,
    )

def _sep(parent, padx=16, pady=4):
    tk.Frame(parent, bg=C["border"], height=1).pack(fill="x", padx=padx, pady=pady)

# ══════════════════════════════════════════════════════════════════════════
# TREEVIEW с тёмной прокруткой
# ══════════════════════════════════════════════════════════════════════════
def _sort_col(tree, col, rev):
    items = [(tree.set(k, col), k) for k in tree.get_children("")]
    items.sort(reverse=rev, key=lambda x: x[0].lower() if x[0] else "")
    for i, (_, k) in enumerate(items):
        tree.move(k, "", i)
    tree.heading(col, command=lambda: _sort_col(tree, col, not rev))

def make_tree(parent, columns: list[tuple]) -> ttk.Treeview:
    """columns = [(key, header, width), ...] — возвращает tree"""
    wrap = tk.Frame(parent, bg=C["card"])
    wrap.pack(fill="both", expand=True)

    vs = ttk.Scrollbar(wrap, orient="vertical",   style="SIZO.Vertical.TScrollbar")
    hs = ttk.Scrollbar(wrap, orient="horizontal", style="SIZO.Horizontal.TScrollbar")

    keys = [c[0] for c in columns]
    tree = ttk.Treeview(
        wrap, columns=keys, show="headings",
        style="SIZO.Treeview",
        yscrollcommand=vs.set, xscrollcommand=hs.set,
        selectmode="browse",
    )
    for key, header, width in columns:
        tree.heading(key, text=header, command=lambda c=key: _sort_col(tree, c, False))
        tree.column(key, width=width, minwidth=40, anchor="w")

    vs.config(command=tree.yview)
    hs.config(command=tree.xview)

    vs.pack(side="right",  fill="y")
    hs.pack(side="bottom", fill="x")
    tree.pack(side="left", fill="both", expand=True)

    tree.tag_configure("even", background=C["card"])
    tree.tag_configure("odd",  background="#182030")
    tree.tag_configure("warn", background="#2a1f0a")
    tree.tag_configure("danger_row", background="#2a0f0f")
    tree.tag_configure("good_row",   background="#0a2a18")

    # Колёсико мыши
    def _wheel(event):
        tree.yview_scroll(int(-1 * (event.delta / 120)), "units")
    tree.bind("<MouseWheel>", _wheel)
    tree.bind("<Button-4>", lambda e: tree.yview_scroll(-1, "units"))
    tree.bind("<Button-5>", lambda e: tree.yview_scroll( 1, "units"))

    return tree

def fill_tree(tree: ttk.Treeview, rows: list, keys: list[str], row_tag_fn=None):
    tree.delete(*tree.get_children())
    for i, row in enumerate(rows):
        vals = [str(row.get(k) or "") for k in keys]
        base = "even" if i % 2 == 0 else "odd"
        tag  = row_tag_fn(row, i) if row_tag_fn else base
        tree.insert("", "end", values=vals, tags=(tag,))

# ══════════════════════════════════════════════════════════════════════════
# БАЗОВЫЙ КЛАСС СЕКЦИИ
# ══════════════════════════════════════════════════════════════════════════
class SectionFrame(ctk.CTkFrame):
    def __init__(self, parent, title: str, icon_name: str = "bars", **kw):
        super().__init__(parent, fg_color=C["bg"], corner_radius=0, **kw)
        self._rows: list = []

        # Заголовок
        hdr = ctk.CTkFrame(self, fg_color=C["bg"])
        hdr.pack(fill="x", padx=24, pady=(20, 6))
        ico = get_icon(icon_name, 22, C["accent"])
        if ico:
            ctk.CTkLabel(hdr, text="", image=ico).pack(side="left", padx=(0, 8))
        _lbl(hdr, title, size=20, weight="bold").pack(side="left")

        # Тулбар
        self.toolbar = ctk.CTkFrame(self, fg_color=C["bg"])
        self.toolbar.pack(fill="x", padx=24, pady=(0, 8))

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._on_search())
        srch = _entry(self.toolbar, textvariable=self.search_var,
                      placeholder_text="   Поиск...", width=260, height=36)
        srch.pack(side="left")

        self._build_filters()

        add_ico = get_icon("plus", 13, "#ffffff")
        _btn(self.toolbar, "  Добавить", cmd=self._on_add,
             icon=add_ico, color=C["accent"], width=140, height=36
             ).pack(side="right", padx=(6, 0))

        # Карточка таблицы
        card = ctk.CTkFrame(self, fg_color=C["card"], corner_radius=12,
                            border_width=1, border_color=C["border"])
        card.pack(fill="both", expand=True, padx=24, pady=(0, 8))
        card.pack_propagate(False)

        inner = tk.Frame(card, bg=C["card"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        self.tree = make_tree(inner, self._columns())

        # Нижняя панель
        bot = ctk.CTkFrame(self, fg_color=C["bg"])
        bot.pack(fill="x", padx=24, pady=(0, 16))

        edit_ico = get_icon("pen",   13, C["text"])
        del_ico  = get_icon("trash", 13, "#ef4444")
        _btn(bot, "  Изменить", cmd=self._on_edit,
             icon=edit_ico, color=C["card2"], hover=C["border"],
             width=140, height=34).pack(side="left", padx=(0, 6))
        _btn(bot, "  Удалить", cmd=self._on_delete,
             icon=del_ico, color="#2d1010", hover=C["danger"],
             width=140, height=34).pack(side="left")
        self._status_lbl = _lbl(bot, "", color=C["text_dim"], size=10)
        self._status_lbl.pack(side="right")

        self.refresh()

    # ── переопределяется ──────────────────────────────────────────────
    def _columns(self) -> list[tuple]: return []
    def _build_filters(self): pass
    def _load_rows(self) -> list: return []
    def _row_keys(self) -> list[str]: return [c[0] for c in self._columns()]
    def _row_tag(self, row, i): return "even" if i % 2 == 0 else "odd"
    def _on_add(self): pass
    def _on_edit(self): pass
    def _on_delete(self): pass
    def _on_search(self): self.refresh()

    def refresh(self):
        self._rows = self._load_rows()
        fill_tree(self.tree, self._rows, self._row_keys(), self._row_tag)
        self._status_lbl.configure(text=f"  Записей: {len(self._rows)}")

    def selected_row(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Выбор", "Выберите запись в таблице")
            return None
        return self._rows[self.tree.index(sel[0])]

# ══════════════════════════════════════════════════════════════════════════
# БАЗОВЫЙ ДИАЛОГ
# ══════════════════════════════════════════════════════════════════════════
class BaseDialog(ctk.CTkToplevel):
    def __init__(self, parent, title: str, width=560, height=640):
        super().__init__(parent)
        self.title(title)
        self.geometry(f"{width}x{height}")
        self.resizable(False, False)
        self.configure(fg_color=C["card"])
        self.grab_set()
        self.result = None

        # Заголовок
        top = ctk.CTkFrame(self, fg_color=C["card2"], corner_radius=0, height=70)
        top.pack(fill="x")
        top.pack_propagate(False)
        _lbl(top, title, size=14, weight="bold").pack(side="left", padx=20, pady=18)

        # Форма
        self.form = ctk.CTkScrollableFrame(
            self, fg_color=C["card"], corner_radius=0,
            scrollbar_button_color=C["card2"],
            scrollbar_button_hover_color=C["border"],
        )
        self.form.pack(fill="both", expand=True, padx=0)

        # Кнопки
        bot = ctk.CTkFrame(self, fg_color=C["card2"], corner_radius=0, height=62)
        bot.pack(fill="x", side="bottom")
        bot.pack_propagate(False)
        save_ico   = get_icon("check", 13, "#ffffff")
        cancel_ico = get_icon("times", 13, C["text"])
        _btn(bot, "  Сохранить", cmd=self._on_save,
             icon=save_ico, width=150, height=40
             ).pack(side="right", padx=(6, 16), pady=11)
        _btn(bot, "  Отмена", cmd=self.destroy,
             icon=cancel_ico, color=C["card"], hover=C["border"],
             width=120, height=40
             ).pack(side="right", pady=11)

    def _field(self, label, factory, required=False):
        row = ctk.CTkFrame(self.form, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(10, 0))
        _lbl(row, label + (" *" if required else ""), size=10, color=C["text_head"]).pack(anchor="w")
        w = factory(row)
        w.pack(fill="x", pady=(4, 0))
        return w

    def _entry_field(self, label, placeholder="", required=False):
        return self._field(label, lambda p: _entry(p, placeholder_text=placeholder, height=38), required)

    def _combo_field(self, label, values, required=False):
        return self._field(label, lambda p: _combo(p, values, state="readonly", height=38), required)

    def _text_field(self, label):
        def f(p):
            t = ctk.CTkTextbox(p, height=76, fg_color=C["card2"],
                               border_color=C["border"], text_color=C["text"],
                               font=ctk.CTkFont(family="Segoe UI", size=11),
                               scrollbar_button_color=C["card2"])
            return t
        return self._field(label, f)

    def _get_text(self, w) -> str:
        if isinstance(w, ctk.CTkTextbox):
            return w.get("1.0", "end").strip()
        return w.get().strip()

    def _on_save(self): pass

    @staticmethod
    def _parse_date(s: str) -> str:
        from datetime import datetime
        s = s.strip()
        if not s: return ""
        for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
            try: return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
            except ValueError: pass
        raise ValueError(f"Неверный формат даты: «{s}». Используйте ДД.ММ.ГГГГ")

# ══════════════════════════════════════════════════════════════════════════
# ДАШБОРД
# ══════════════════════════════════════════════════════════════════════════
class DashboardFrame(ctk.CTkFrame):
    def __init__(self, parent, **kw):
        super().__init__(parent, fg_color=C["bg"], corner_radius=0, **kw)
        self._build()

    def _build(self):
        # Заголовок
        hdr = ctk.CTkFrame(self, fg_color=C["bg"])
        hdr.pack(fill="x", padx=24, pady=(20, 14))
        ico = get_icon("home", 22, C["accent"])
        if ico:
            ctk.CTkLabel(hdr, text="", image=ico).pack(side="left", padx=(0, 8))
        _lbl(hdr, "Рабочий стол", size=20, weight="bold").pack(side="left")
        _lbl(hdr, date.today().strftime("  %d.%m.%Y"), color=C["text_dim"]).pack(side="right")

        self._cards_row = ctk.CTkFrame(self, fg_color=C["bg"])
        self._cards_row.pack(fill="x", padx=18, pady=(0, 12))
        self._info_row = ctk.CTkFrame(self, fg_color=C["bg"])
        self._info_row.pack(fill="both", expand=True, padx=18, pady=(0, 18))
        self.refresh()

    def _stat_card(self, parent, title, value, color, icon_name):
        card = ctk.CTkFrame(parent, fg_color=C["card"], corner_radius=12,
                            border_width=1, border_color=C["border"])
        card.pack(side="left", fill="both", expand=True, padx=5)
        ico = get_icon(icon_name, 20, color)
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(14, 6))
        if ico:
            ctk.CTkLabel(top, text="", image=ico).pack(side="left")
        _lbl(top, title, size=9, color=C["text_dim"]).pack(side="right", anchor="n", pady=2)
        ctk.CTkLabel(card, text=str(value),
                     font=ctk.CTkFont("Segoe UI", 28, "bold"),
                     text_color=color).pack(padx=14, pady=(0, 14), anchor="w")

    def _info_card(self, parent, title, icon_name, rows: list[tuple]):
        card = ctk.CTkFrame(parent, fg_color=C["card"], corner_radius=12,
                            border_width=1, border_color=C["border"])
        card.pack(side="left", fill="both", expand=True, padx=5)
        # заголовок карточки
        ch = ctk.CTkFrame(card, fg_color=C["card2"], corner_radius=0, height=40)
        ch.pack(fill="x")
        ch.pack_propagate(False)
        ico = get_icon(icon_name, 14, C["text_head"])
        if ico:
            ctk.CTkLabel(ch, text="", image=ico).pack(side="left", padx=(12, 4), pady=10)
        _lbl(ch, title, size=11, weight="bold").pack(side="left", pady=10)
        # строки
        for label, value, color in rows:
            r = ctk.CTkFrame(card, fg_color="transparent")
            r.pack(fill="x", padx=14, pady=5)
            _lbl(r, label[:28], size=10, color=C["text_dim"]).pack(side="left")
            _lbl(r, value[:20], size=10, color=color, weight="bold").pack(side="right")

    def refresh(self):
        for w in self._cards_row.winfo_children(): w.destroy()
        for w in self._info_row.winfo_children():  w.destroy()
        s = db.get_dashboard_stats()
        self._stat_card(self._cards_row, "Содержится",     s["total_detainees"], C["accent"],  "user")
        self._stat_card(self._cards_row, "Камер занято",   f"{s['busy_cells']}/{s['total_cells']}", C["accent2"], "building")
        self._stat_card(self._cards_row, "Посещений сегодня", s["today_visits"],  C["green"],  "users")
        self._stat_card(self._cards_row, "Передач к выдаче",  s["pending_parcels"], C["warning"], "box")
        self._stat_card(self._cards_row, "В суде",         s["in_court"],        C["orange"], "gavel")
        self._stat_card(self._cards_row, "Низкий рейтинг", s["low_score"],       C["danger"],  "skull")

        cells   = db.get_all_cells()
        c_rows  = [(f"№{c['number']} (Блок {c['block']})",
                    f"{c['current_count']}/{c['capacity']}",
                    C["danger"] if c["current_count"] >= c["capacity"]
                    else C["warning"] if c["current_count"] >= c["capacity"] * 0.75
                    else C["success"])
                   for c in cells[:7]]
        self._info_card(self._info_row, "Заполненность камер", "building", c_rows or [("—","",C["text_dim"])])

        visits  = db.get_all_visits(status="запланировано")[:6]
        v_rows  = [(v["detainee_name"][:24], v["visit_date"], C["accent"]) for v in visits]
        self._info_card(self._info_row, "Ближайшие посещения", "calendar", v_rows or [("—","",C["text_dim"])])

        bbd     = db.get_behavior_leaderboard()
        bad     = [(r["full_name"][:22],
                    f"★ {r['behavior_score']}",
                    C["danger"] if r["behavior_score"] < 30 else C["warning"])
                   for r in bbd if r["behavior_score"] < 40][:5]
        self._info_card(self._info_row, "Нарушители (рейтинг)", "skull",
                        bad or [("Нарушителей нет", "", C["success"])])

# ══════════════════════════════════════════════════════════════════════════
# ЗАКЛЮЧЁННЫЕ
# ══════════════════════════════════════════════════════════════════════════
class DetaineeDialog(BaseDialog):
    def __init__(self, parent, row=None):
        super().__init__(parent, "Карточка заключённого", width=580, height=720)
        cells = db.get_cell_options()
        self._cell_ids    = [None] + [c[0] for c in cells]
        self._cell_labels = ["— не назначена —"] + [c[1] for c in cells]
        statuses          = ["содержится","освобождён","этапирован","в суде"]
        self.e_last  = self._entry_field("Фамилия *", required=True)
        self.e_first = self._entry_field("Имя *",     required=True)
        self.e_mid   = self._entry_field("Отчество")
        self.e_dob   = self._entry_field("Дата рождения * (ДД.ММ.ГГГГ)", required=True)
        self.c_gen   = self._combo_field("Пол *", ["М","Ж"], required=True)
        self.e_arr   = self._entry_field("Дата ареста * (ДД.ММ.ГГГГ)",   required=True)
        self.e_rel   = self._entry_field("Дата освобождения (ДД.ММ.ГГГГ)")
        self.c_stat  = self._combo_field("Статус *", statuses, required=True)
        self.c_cell  = self._combo_field("Камера",   self._cell_labels)
        self.e_case  = self._entry_field("Номер дела")
        self.e_art   = self._entry_field("Статья УК РФ")
        self.e_inv   = self._entry_field("Следователь")
        self.t_notes = self._text_field("Примечание")
        if row:
            self._fill(row)

    def _fill(self, r):
        def _s(w, v): w.delete(0,"end"); w.insert(0, v or "")
        _s(self.e_last,  r["last_name"]); _s(self.e_first, r["first_name"])
        _s(self.e_mid,   r.get("middle_name") or "")
        _s(self.e_dob,   r["dob"]);       _s(self.e_arr, r["arrest_date"])
        _s(self.e_rel,   r.get("release_date") or "")
        self.c_gen.set(r["gender"]); self.c_stat.set(r["status"])
        if r.get("cell_id") and r["cell_id"] in self._cell_ids:
            self.c_cell.set(self._cell_labels[self._cell_ids.index(r["cell_id"])])
        else:
            self.c_cell.set(self._cell_labels[0])
        _s(self.e_case, r.get("case_number") or "")
        _s(self.e_art,  r.get("article")     or "")
        _s(self.e_inv,  r.get("investigator") or "")
        self.t_notes.insert("1.0", r.get("notes") or "")

    def _on_save(self):
        try:
            last  = self.e_last.get().strip()
            first = self.e_first.get().strip()
            if not last or not first:
                messagebox.showerror("Ошибка", "Фамилия и имя обязательны", parent=self); return
            dob = self._parse_date(self.e_dob.get())
            arr = self._parse_date(self.e_arr.get())
            if not dob or not arr:
                messagebox.showerror("Ошибка", "Укажите даты рождения и ареста", parent=self); return
            rel_s = self.e_rel.get().strip()
            rel   = self._parse_date(rel_s) if rel_s else None
            lbl   = self.c_cell.get()
            cell_id = self._cell_ids[self._cell_labels.index(lbl)] if lbl in self._cell_labels else None
            self.result = dict(
                last_name=last, first_name=first,
                middle_name=self.e_mid.get().strip() or None,
                dob=dob, gender=self.c_gen.get(),
                arrest_date=arr, release_date=rel,
                status=self.c_stat.get(), cell_id=cell_id,
                case_number=self.e_case.get().strip() or None,
                article=self.e_art.get().strip() or None,
                investigator=self.e_inv.get().strip() or None,
                notes=self._get_text(self.t_notes) or None,
            )
            self.destroy()
        except ValueError as e:
            messagebox.showerror("Ошибка ввода", str(e), parent=self)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e), parent=self)

class DetaineesFrame(SectionFrame):
    def __init__(self, parent, **kw):
        self._status_filter = tk.StringVar(value="")
        super().__init__(parent, "Заключённые", icon_name="user", **kw)

    def _columns(self):
        return [
            ("id",          "№",          50),
            ("full_name",   "ФИО",        200),
            ("dob",         "Дата рожд.", 100),
            ("gender",      "Пол",        45),
            ("arrest_date", "Арест",      100),
            ("status",      "Статус",     130),
            ("cell_info",   "Камера",     95),
            ("score_label", "Рейтинг",   80),
            ("case_number", "Дело",       110),
            ("article",     "Статья",     145),
            ("investigator","Следователь",150),
        ]

    def _build_filters(self):
        c = _combo(self.toolbar,
                   ["","содержится","освобождён","этапирован","в суде"],
                   variable=self._status_filter, width=170, height=36, state="readonly")
        c.set("— Все статусы —")
        c.pack(side="left", padx=(8,0))
        self._status_filter.trace_add("write", lambda *_: self.refresh())

    def _load_rows(self):
        st = self._status_filter.get()
        if st == "— Все статусы —": st = ""
        rows = db.get_all_detainees(search=self.search_var.get(), status=st)
        result = []
        for r in rows:
            r["full_name"]  = (f"{r['last_name']} {r['first_name']}"
                               + (f" {r['middle_name']}" if r.get("middle_name") else ""))
            r["cell_info"]  = f"№{r['cell_number']} / {r['cell_block']}" if r.get("cell_number") else "—"
            r["status"]     = status_label(r["status"])
            rank_lbl, _, _ = score_rank(r.get("behavior_score", 50))
            r["score_label"] = f"★{r.get('behavior_score',50)}"
            result.append(r)
        return result

    def _row_keys(self):
        return ["id","full_name","dob","gender","arrest_date","status",
                "cell_info","score_label","case_number","article","investigator"]

    def _row_tag(self, row, i):
        score = int(str(row.get("score_label") or "50").replace("★","") or "50")
        if score < 30:  return "danger_row"
        if score >= 85: return "good_row"
        return "even" if i % 2 == 0 else "odd"

    def _on_add(self):
        dlg = DetaineeDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            try:
                db.add_detainee(**dlg.result)
                self.refresh()
            except Exception as e:
                messagebox.showerror("Ошибка", str(e))

    def _on_edit(self):
        row = self.selected_row()
        if not row: return
        raw = next((r for r in db.get_all_detainees() if r["id"] == row["id"]), None)
        if not raw: return
        dlg = DetaineeDialog(self, row=raw)
        self.wait_window(dlg)
        if dlg.result:
            try:
                db.update_detainee(row["id"], **dlg.result)
                self.refresh()
            except Exception as e:
                messagebox.showerror("Ошибка", str(e))

    def _on_delete(self):
        row = self.selected_row()
        if not row: return
        if messagebox.askyesno("Подтверждение", f"Удалить: {row.get('full_name','?')}?"):
            try:
                db.delete_detainee(row["id"])
                self.refresh()
            except Exception as e:
                messagebox.showerror("Ошибка", str(e))

# ══════════════════════════════════════════════════════════════════════════
# КАМЕРЫ
# ══════════════════════════════════════════════════════════════════════════
class CellDialog(BaseDialog):
    def __init__(self, parent, row=None):
        super().__init__(parent, "Карточка камеры", height=500)
        types = ["общая","одиночная","карантин","следственная","медицинская"]
        self.e_num   = self._entry_field("Номер камеры *", required=True)
        self.e_block = self._entry_field("Блок/Корпус *",  required=True)
        self.e_cap   = self._entry_field("Вместимость *",  "4", required=True)
        self.c_type  = self._combo_field("Тип камеры",     types)
        self.t_notes = self._text_field("Примечание")
        if row:
            self.e_num.insert(0, row["number"]); self.e_block.insert(0, row["block"])
            self.e_cap.insert(0, str(row["capacity"])); self.c_type.set(row["cell_type"])
            self.t_notes.insert("1.0", row.get("notes") or "")

    def _on_save(self):
        num = self.e_num.get().strip(); block = self.e_block.get().strip()
        try:
            cap = int(self.e_cap.get().strip())
            assert cap > 0
        except Exception:
            messagebox.showerror("Ошибка", "Вместимость — целое число > 0", parent=self); return
        if not num or not block:
            messagebox.showerror("Ошибка", "Номер и блок обязательны", parent=self); return
        self.result = dict(number=num, block=block, capacity=cap,
                           cell_type=self.c_type.get(),
                           notes=self._get_text(self.t_notes) or None)
        self.destroy()

class CellsFrame(SectionFrame):
    def __init__(self, parent, **kw):
        self._block_filter = tk.StringVar(value="")
        super().__init__(parent, "Камеры", icon_name="building", **kw)

    def _columns(self):
        return [("number","Номер",80),("block","Блок",60),("cell_type","Тип",120),
                ("capacity","Вместимость",100),("current_count","Занято",80),
                ("free","Свободно",80),("fill_bar","Заполнено",140),("notes","Примечание",200)]

    def _build_filters(self):
        c = _combo(self.toolbar, [""]+db.get_cell_blocks(), variable=self._block_filter,
                   width=130, height=36, state="readonly")
        c.set("— Все блоки —"); c.pack(side="left", padx=(8,0))
        self._block_filter.trace_add("write", lambda *_: self.refresh())

    def _load_rows(self):
        bl = self._block_filter.get()
        if bl == "— Все блоки —": bl = ""
        rows = db.get_all_cells(search=self.search_var.get(), block=bl)
        for r in rows:
            r["free"]     = r["capacity"] - r["current_count"]
            pct           = r["current_count"] / r["capacity"] * 100 if r["capacity"] else 0
            bar_filled    = int(pct / 10)
            r["fill_bar"] = "█" * bar_filled + "░" * (10 - bar_filled) + f" {pct:.0f}%"
        return rows

    def _row_keys(self):
        return ["number","block","cell_type","capacity","current_count","free","fill_bar","notes"]

    def _row_tag(self, row, i):
        if row.get("current_count", 0) >= row.get("capacity", 1): return "danger_row"
        if row.get("free", 99) == 0: return "warn"
        return "even" if i % 2 == 0 else "odd"

    def _on_add(self):
        dlg = CellDialog(self); self.wait_window(dlg)
        if dlg.result:
            try: db.add_cell(**dlg.result); self.refresh()
            except Exception as e: messagebox.showerror("Ошибка", str(e))

    def _on_edit(self):
        row = self.selected_row()
        if not row: return
        dlg = CellDialog(self, row=row); self.wait_window(dlg)
        if dlg.result:
            try: db.update_cell(row["id"], **dlg.result); self.refresh()
            except Exception as e: messagebox.showerror("Ошибка", str(e))

    def _on_delete(self):
        row = self.selected_row()
        if not row: return
        if messagebox.askyesno("Подтверждение", f"Удалить камеру №{row['number']}?"):
            try: db.delete_cell(row["id"]); self.refresh()
            except Exception as e: messagebox.showerror("Ошибка", str(e))

# ══════════════════════════════════════════════════════════════════════════
# ПОСЕЩЕНИЯ
# ══════════════════════════════════════════════════════════════════════════
class VisitDialog(BaseDialog):
    def __init__(self, parent, row=None):
        super().__init__(parent, "Посещение", height=660)
        det  = db.get_detainee_options()
        self._det_ids    = [o[0] for o in det]
        self._det_labels = [o[1] for o in det]
        stf  = db.get_all_staff()
        self._stf_ids    = [None] + [s["id"]      for s in stf]
        self._stf_labels = ["— не выбран —"] + [s["full_name"] for s in stf]
        statuses  = ["запланировано","проведено","отменено"]
        relations = ["супруг/а","родитель","ребёнок","брат/сестра","адвокат","иное"]
        self.c_det   = self._combo_field("Заключённый *",   self._det_labels, required=True)
        self.e_vis   = self._entry_field("Посетитель (ФИО) *", required=True)
        self.c_rel   = self._combo_field("Степень родства *",  relations, required=True)
        self.e_date  = self._entry_field("Дата посещения * (ДД.ММ.ГГГГ)", required=True)
        self.e_dur   = self._entry_field("Длительность (мин)", "60")
        self.c_stat  = self._combo_field("Статус *", statuses)
        self.c_appr  = self._combo_field("Утвердил", self._stf_labels)
        self.t_notes = self._text_field("Примечание")
        self.c_stat.set("запланировано"); self.c_appr.set("— не выбран —")
        if row: self._fill(row)

    def _fill(self, r):
        if r["detainee_id"] in self._det_ids:
            self.c_det.set(self._det_labels[self._det_ids.index(r["detainee_id"])])
        self.e_vis.insert(0, r["visitor_name"]); self.c_rel.set(r["visitor_relation"])
        self.e_date.insert(0, r["visit_date"]); self.e_dur.delete(0,"end"); self.e_dur.insert(0, str(r["duration"]))
        self.c_stat.set(r["status"])
        if r.get("approved_by") and r["approved_by"] in self._stf_ids:
            self.c_appr.set(self._stf_labels[self._stf_ids.index(r["approved_by"])])
        self.t_notes.insert("1.0", r.get("notes") or "")

    def _on_save(self):
        det = self.c_det.get(); vis = self.e_vis.get().strip()
        if not det or det not in self._det_labels:
            messagebox.showerror("Ошибка","Выберите заключённого",parent=self); return
        if not vis:
            messagebox.showerror("Ошибка","Укажите посетителя",parent=self); return
        try: dur = int(self.e_dur.get().strip() or "60")
        except: messagebox.showerror("Ошибка","Длительность — целое число",parent=self); return
        try: d = self._parse_date(self.e_date.get())
        except ValueError as e: messagebox.showerror("Ошибка",str(e),parent=self); return
        appr = self.c_appr.get()
        appr_id = self._stf_ids[self._stf_labels.index(appr)] if appr in self._stf_labels else None
        self.result = dict(
            detainee_id=self._det_ids[self._det_labels.index(det)],
            visitor_name=vis, visitor_relation=self.c_rel.get(),
            visit_date=d, duration=dur, status=self.c_stat.get(),
            approved_by=appr_id, notes=self._get_text(self.t_notes) or None,
        )
        self.destroy()

class VisitsFrame(SectionFrame):
    def __init__(self, parent, **kw):
        self._sf = tk.StringVar(value="")
        super().__init__(parent, "Посещения", icon_name="users", **kw)

    def _columns(self):
        return [("id","№",50),("detainee_name","Заключённый",180),
                ("visitor_name","Посетитель",160),("visitor_relation","Родство",110),
                ("visit_date","Дата",100),("duration","Мин",55),("status","Статус",130)]

    def _build_filters(self):
        c = _combo(self.toolbar, ["","запланировано","проведено","отменено"],
                   variable=self._sf, width=160, height=36, state="readonly")
        c.set("— Все статусы —"); c.pack(side="left", padx=(8,0))
        self._sf.trace_add("write", lambda *_: self.refresh())

    def _load_rows(self):
        st = self._sf.get()
        if st == "— Все статусы —": st = ""
        rows = db.get_all_visits(search=self.search_var.get(), status=st)
        for r in rows: r["status"] = status_label(r["status"])
        return rows

    def _row_keys(self):
        return ["id","detainee_name","visitor_name","visitor_relation","visit_date","duration","status"]

    def _on_add(self):
        dlg = VisitDialog(self); self.wait_window(dlg)
        if dlg.result:
            try: db.add_visit(**dlg.result); self.refresh()
            except Exception as e: messagebox.showerror("Ошибка", str(e))

    def _on_edit(self):
        row = self.selected_row()
        if not row: return
        raw_rows = db.get_all_visits()
        raw = next((r for r in raw_rows if r["id"] == row["id"]), None)
        if not raw: return
        dlg = VisitDialog(self, row=raw); self.wait_window(dlg)
        if dlg.result:
            try: db.update_visit(row["id"], **dlg.result); self.refresh()
            except Exception as e: messagebox.showerror("Ошибка", str(e))

    def _on_delete(self):
        row = self.selected_row()
        if not row: return
        if messagebox.askyesno("Подтверждение", f"Удалить посещение #{row['id']}?"):
            try: db.delete_visit(row["id"]); self.refresh()
            except Exception as e: messagebox.showerror("Ошибка", str(e))

# ══════════════════════════════════════════════════════════════════════════
# ПЕРЕДАЧИ
# ══════════════════════════════════════════════════════════════════════════
class ParcelDialog(BaseDialog):
    def __init__(self, parent, row=None):
        super().__init__(parent, "Передача", height=640)
        det  = db.get_detainee_options()
        self._det_ids    = [o[0] for o in det]
        self._det_labels = [o[1] for o in det]
        stf  = db.get_all_staff()
        self._stf_ids    = [None] + [s["id"]      for s in stf]
        self._stf_labels = ["— не выбран —"] + [s["full_name"] for s in stf]
        statuses = ["принята","выдана","конфискована"]
        self.c_det    = self._combo_field("Заключённый *",       self._det_labels, required=True)
        self.e_sender = self._entry_field("Отправитель (ФИО) *", required=True)
        self.e_date   = self._entry_field("Дата получения * (ДД.ММ.ГГГГ)", required=True)
        self.e_cont   = self._entry_field("Содержимое *",        required=True)
        self.e_weight = self._entry_field("Вес (кг)")
        self.c_stat   = self._combo_field("Статус *",  statuses)
        self.c_staff  = self._combo_field("Принял сотрудник", self._stf_labels)
        self.t_notes  = self._text_field("Примечание")
        self.c_stat.set("принята"); self.c_staff.set("— не выбран —")
        if row: self._fill(row)

    def _fill(self, r):
        if r["detainee_id"] in self._det_ids:
            self.c_det.set(self._det_labels[self._det_ids.index(r["detainee_id"])])
        self.e_sender.insert(0, r["sender_name"]); self.e_date.insert(0, r["received_date"])
        self.e_cont.insert(0, r["contents"])
        if r.get("weight"): self.e_weight.insert(0, str(r["weight"]))
        self.c_stat.set(r["status"])
        if r.get("processed_by") and r["processed_by"] in self._stf_ids:
            self.c_staff.set(self._stf_labels[self._stf_ids.index(r["processed_by"])])
        self.t_notes.insert("1.0", r.get("notes") or "")

    def _on_save(self):
        det = self.c_det.get(); snd = self.e_sender.get().strip(); cont = self.e_cont.get().strip()
        if not det or det not in self._det_labels:
            messagebox.showerror("Ошибка","Выберите заключённого",parent=self); return
        if not snd or not cont:
            messagebox.showerror("Ошибка","Отправитель и содержимое обязательны",parent=self); return
        try: d = self._parse_date(self.e_date.get())
        except ValueError as e: messagebox.showerror("Ошибка",str(e),parent=self); return
        ws = self.e_weight.get().strip(); w = float(ws) if ws else None
        stf = self.c_staff.get()
        stf_id = self._stf_ids[self._stf_labels.index(stf)] if stf in self._stf_labels else None
        self.result = dict(
            detainee_id=self._det_ids[self._det_labels.index(det)],
            sender_name=snd, received_date=d, contents=cont, weight=w,
            status=self.c_stat.get(), processed_by=stf_id,
            notes=self._get_text(self.t_notes) or None,
        )
        self.destroy()

class ParcelsFrame(SectionFrame):
    def __init__(self, parent, **kw):
        self._sf = tk.StringVar(value="")
        super().__init__(parent, "Передачи", icon_name="box", **kw)

    def _columns(self):
        return [("id","№",50),("detainee_name","Заключённый",180),
                ("sender_name","Отправитель",160),("received_date","Дата",100),
                ("contents","Содержимое",200),("weight","Вес кг",70),("status","Статус",120)]

    def _build_filters(self):
        c = _combo(self.toolbar, ["","принята","выдана","конфискована"],
                   variable=self._sf, width=160, height=36, state="readonly")
        c.set("— Все статусы —"); c.pack(side="left", padx=(8,0))
        self._sf.trace_add("write", lambda *_: self.refresh())

    def _load_rows(self):
        st = self._sf.get()
        if st == "— Все статусы —": st = ""
        rows = db.get_all_parcels(search=self.search_var.get(), status=st)
        for r in rows: r["status"] = status_label(r["status"])
        return rows

    def _row_keys(self):
        return ["id","detainee_name","sender_name","received_date","contents","weight","status"]

    def _row_tag(self, row, i):
        s = row.get("status","")
        if "конфисков" in s: return "danger_row"
        return "even" if i % 2 == 0 else "odd"

    def _on_add(self):
        dlg = ParcelDialog(self); self.wait_window(dlg)
        if dlg.result:
            try: db.add_parcel(**dlg.result); self.refresh()
            except Exception as e: messagebox.showerror("Ошибка", str(e))

    def _on_edit(self):
        row = self.selected_row()
        if not row: return
        raw = next((r for r in db.get_all_parcels() if r["id"] == row["id"]), None)
        if not raw: return
        dlg = ParcelDialog(self, row=raw); self.wait_window(dlg)
        if dlg.result:
            try: db.update_parcel(row["id"], **dlg.result); self.refresh()
            except Exception as e: messagebox.showerror("Ошибка", str(e))

    def _on_delete(self):
        row = self.selected_row()
        if not row: return
        if messagebox.askyesno("Подтверждение", f"Удалить передачу #{row['id']}?"):
            try: db.delete_parcel(row["id"]); self.refresh()
            except Exception as e: messagebox.showerror("Ошибка", str(e))

# ══════════════════════════════════════════════════════════════════════════
# ПЕРЕМЕЩЕНИЯ
# ══════════════════════════════════════════════════════════════════════════
class MovementDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, "Перемещение заключённого", height=580)
        det  = db.get_detainee_options()
        self._det_ids    = [o[0] for o in det]
        self._det_labels = [o[1] for o in det]
        cells = db.get_cell_options()
        self._cell_ids   = [None] + [c[0] for c in cells]
        self._cell_labels= ["— камера —"] + [c[1] for c in cells]
        stf  = db.get_all_staff()
        self._stf_ids    = [None] + [s["id"]      for s in stf]
        self._stf_labels = ["— не выбран —"] + [s["full_name"] for s in stf]
        reasons = ["Плановый перевод","Следственные действия","Карантин",
                   "Нарушение режима","Медицинские показания","Выезд в суд","Иное"]
        self.c_det    = self._combo_field("Заключённый *",   self._det_labels, required=True)
        self.c_from   = self._combo_field("Из камеры",       self._cell_labels)
        self.c_to     = self._combo_field("В камеру *",      self._cell_labels, required=True)
        self.c_reason = self._combo_field("Причина *",       reasons, required=True)
        self.e_date   = self._entry_field("Дата * (ДД.ММ.ГГГГ)", required=True)
        self.c_escort = self._combo_field("Конвоир",         self._stf_labels)
        self.t_notes  = self._text_field("Примечание")
        self.c_from.set("— камера —"); self.c_to.set("— камера —"); self.c_escort.set("— не выбран —")
        self.e_date.insert(0, date.today().strftime("%d.%m.%Y"))
        self.c_det.configure(command=self._auto_from)

    def _auto_from(self, val):
        if val not in self._det_labels: return
        did = self._det_ids[self._det_labels.index(val)]
        for r in db.get_all_detainees():
            if r["id"] == did and r.get("cell_id") and r["cell_id"] in self._cell_ids:
                self.c_from.set(self._cell_labels[self._cell_ids.index(r["cell_id"])]); break

    def _on_save(self):
        det = self.c_det.get(); to = self.c_to.get()
        if not det or det not in self._det_labels:
            messagebox.showerror("Ошибка","Выберите заключённого",parent=self); return
        if not to or to == "— камера —":
            messagebox.showerror("Ошибка","Выберите камеру назначения",parent=self); return
        try: d = self._parse_date(self.e_date.get())
        except ValueError as e: messagebox.showerror("Ошибка",str(e),parent=self); return
        frm   = self.c_from.get()
        from_id = self._cell_ids[self._cell_labels.index(frm)] if frm in self._cell_labels else None
        to_id   = self._cell_ids[self._cell_labels.index(to)]
        esc     = self.c_escort.get()
        esc_id  = self._stf_ids[self._stf_labels.index(esc)] if esc in self._stf_labels else None
        self.result = dict(
            detainee_id=self._det_ids[self._det_labels.index(det)],
            from_cell_id=from_id, to_cell_id=to_id,
            reason=self.c_reason.get(), move_date=d, escorted_by=esc_id,
            notes=self._get_text(self.t_notes) or None,
        )
        self.destroy()

class MovementsFrame(SectionFrame):
    def __init__(self, parent, **kw):
        super().__init__(parent, "Перемещения", icon_name="exchange", **kw)

    def _columns(self):
        return [("id","№",50),("detainee_name","Заключённый",180),
                ("from_cell_num","Из камеры",90),("to_cell_num","В камеру",90),
                ("reason","Причина",180),("move_date","Дата",100),("escort_name","Конвоир",160)]

    def _load_rows(self):
        return db.get_all_movements(search=self.search_var.get())

    def _row_keys(self):
        return ["id","detainee_name","from_cell_num","to_cell_num","reason","move_date","escort_name"]

    def _on_add(self):
        dlg = MovementDialog(self); self.wait_window(dlg)
        if dlg.result:
            try: db.add_movement(**dlg.result); self.refresh()
            except Exception as e: messagebox.showerror("Ошибка", str(e))

    def _on_edit(self):
        messagebox.showinfo("Информация", "Записи о перемещениях не редактируются — создайте новое.")

    def _on_delete(self):
        messagebox.showinfo("Информация", "Записи о перемещениях не удаляются (аудиторский след).")

# ══════════════════════════════════════════════════════════════════════════
# РЕЙТИНГ ПОВЕДЕНИЯ
# ══════════════════════════════════════════════════════════════════════════
BEHAVIOR_PRESETS_POS = [
    ("Помог при уборке корпуса",            +8),
    ("Соблюдал распорядок дня (неделя)",    +10),
    ("Участие в трудовых работах",          +12),
    ("Примерное поведение (месяц)",         +20),
    ("Участие в культурном мероприятии",    +7),
    ("Помог предотвратить нарушение",       +15),
    ("Сотрудничество со следствием",        +10),
]
BEHAVIOR_PRESETS_NEG = [
    ("Нарушение распорядка дня",            -5),
    ("Нарушение тишины в ночное время",     -7),
    ("Конфликт с сокамерником",             -10),
    ("Порча казённого имущества",           -15),
    ("Попытка передачи запрещённого",       -20),
    ("Словесное оскорбление сотрудника",    -15),
    ("Объявил голодовку",                   -10),
    ("Попытка побега или порчи решётки",    -30),
    ("Отказ от выполнения законных требований", -12),
    ("Организовал самодеятельность без разрешения", -8),
]

TENDENCIES_ALL = list(TENDENCY_COLORS.keys())

class BehaviorEventDialog(BaseDialog):
    def __init__(self, parent, detainee_name: str):
        super().__init__(parent, f"Событие поведения: {detainee_name[:30]}", height=520)
        self._type = tk.StringVar(value="positive")

        # Тип
        type_row = ctk.CTkFrame(self.form, fg_color="transparent")
        type_row.pack(fill="x", padx=20, pady=(14, 4))
        _lbl(type_row, "Тип события *", size=10, color=C["text_head"]).pack(anchor="w")
        tr = ctk.CTkFrame(type_row, fg_color="transparent")
        tr.pack(fill="x", pady=(6,0))
        pos_ico = get_icon("thumbs-up",   14, C["success"])
        self._pos_btn = ctk.CTkButton(
            tr, text="  Положительное", image=pos_ico, compound="left",
            command=lambda: self._set_type("positive"),
            fg_color=C["success"], hover_color="#16a34a",
            font=ctk.CTkFont("Segoe UI", 11, "bold"), height=38, corner_radius=8)
        self._pos_btn.pack(side="left", expand=True, fill="x", padx=(0,4))
        neg_ico2 = get_icon("thumbs-down", 14, C["danger"])
        self._neg_btn = ctk.CTkButton(
            tr, text="  Отрицательное", image=neg_ico2, compound="left",
            command=lambda: self._set_type("negative"),
            fg_color=C["card2"], hover_color=C["danger"],
            font=ctk.CTkFont("Segoe UI", 11, "bold"), height=38, corner_radius=8)
        self._neg_btn.pack(side="left", expand=True, fill="x")

        # Шаблон
        self._preset_var = tk.StringVar(value="")
        all_presets = [f"{p[0]}  ({p[1]:+d})" for p in BEHAVIOR_PRESETS_POS]
        self.c_preset = self._combo_field("Выбрать шаблон (необязательно)", all_presets)
        self.c_preset.configure(command=self._apply_preset)

        # Описание и очки
        self.e_desc   = self._entry_field("Описание события *", required=True)
        self.e_points = self._entry_field("Очки (от -30 до +20) *", required=True)

        # Дата
        self.e_date = self._entry_field("Дата события (ДД.ММ.ГГГГ) *", required=True)
        self.e_date.insert(0, date.today().strftime("%d.%m.%Y"))

    def _set_type(self, t):
        self._type.set(t)
        presets = BEHAVIOR_PRESETS_POS if t == "positive" else BEHAVIOR_PRESETS_NEG
        self.c_preset.configure(values=[f"{p[0]}  ({p[1]:+d})" for p in presets])
        if t == "positive":
            self._pos_btn.configure(fg_color=C["success"])
            self._neg_btn.configure(fg_color=C["card2"])
        else:
            self._pos_btn.configure(fg_color=C["card2"])
            self._neg_btn.configure(fg_color=C["danger"])

    def _apply_preset(self, val):
        presets = BEHAVIOR_PRESETS_POS if self._type.get() == "positive" else BEHAVIOR_PRESETS_NEG
        for desc, pts in presets:
            if val.startswith(desc):
                self.e_desc.delete(0, "end"); self.e_desc.insert(0, desc)
                self.e_points.delete(0, "end"); self.e_points.insert(0, str(pts))
                break

    def _on_save(self):
        desc = self.e_desc.get().strip()
        if not desc:
            messagebox.showerror("Ошибка","Введите описание",parent=self); return
        try: pts = int(self.e_points.get().strip())
        except: messagebox.showerror("Ошибка","Очки — целое число",parent=self); return
        if not (-50 <= pts <= 50):
            messagebox.showerror("Ошибка","Очки: от -50 до +50",parent=self); return
        try: d = self._parse_date(self.e_date.get())
        except ValueError as e: messagebox.showerror("Ошибка",str(e),parent=self); return
        self.result = dict(
            event_type=self._type.get(), points=pts,
            description=desc, event_date=d,
        )
        self.destroy()

class BehaviorFrame(ctk.CTkFrame):
    """Рейтинг поведения заключённых — главная «рофельная» секция."""

    def __init__(self, parent, **kw):
        super().__init__(parent, fg_color=C["bg"], corner_radius=0, **kw)
        self._selected_det_id: int | None = None
        self._tendencies: list[str] = []
        self._build()

    def _build(self):
        # Заголовок
        hdr = ctk.CTkFrame(self, fg_color=C["bg"])
        hdr.pack(fill="x", padx=24, pady=(20, 10))
        ico = get_icon("trophy", 22, C["warning"])
        if ico: ctk.CTkLabel(hdr, text="", image=ico).pack(side="left", padx=(0,8))
        _lbl(hdr, "Рейтинг поведения", size=20, weight="bold").pack(side="left")

        # Выбор заключённого
        sel_row = ctk.CTkFrame(self, fg_color=C["bg"])
        sel_row.pack(fill="x", padx=24, pady=(0, 10))
        _lbl(sel_row, "Заключённый:", size=11, color=C["text_head"]).pack(side="left", padx=(0,8))
        opts = db.get_detainee_options()
        self._det_ids    = [o[0] for o in opts]
        self._det_labels = [o[1] for o in opts]
        all_det = db.get_all_detainees()
        all_labels = [f"{r['last_name']} {r['first_name']}" + (f" {r['middle_name']}" if r.get("middle_name") else "")
                      for r in all_det]
        self._all_det_ids = [r["id"] for r in all_det]
        self._all_labels  = all_labels
        self.c_det = _combo(self, self._all_labels, width=280, height=36, state="readonly")
        self.c_det.pack(in_=sel_row, side="left")
        self.c_det.configure(command=self._on_det_change)
        _btn(sel_row, "  Обновить", cmd=self.refresh,
             icon=get_icon("sync", 12, "#ffffff"),
             color=C["card2"], hover=C["border"], width=120, height=36).pack(side="left", padx=(8,0))

        # Основная область: слева — профиль, справа — таблица событий
        main = ctk.CTkFrame(self, fg_color=C["bg"])
        main.pack(fill="both", expand=True, padx=24, pady=(0, 16))

        # Левая колонка
        left = ctk.CTkFrame(main, fg_color=C["bg"], width=320)
        left.pack(side="left", fill="y", padx=(0, 12))
        left.pack_propagate(False)

        # Карточка рейтинга
        self.score_card = ctk.CTkFrame(left, fg_color=C["card"], corner_radius=12,
                                       border_width=1, border_color=C["border"])
        self.score_card.pack(fill="x", pady=(0, 10))

        self._score_ico_lbl  = ctk.CTkLabel(self.score_card, text="", font=ctk.CTkFont("Segoe UI", 40))
        self._score_ico_lbl.pack(pady=(20, 4))
        self._score_num_lbl  = ctk.CTkLabel(self.score_card, text="—",
                                             font=ctk.CTkFont("Segoe UI", 38, "bold"),
                                             text_color=C["accent"])
        self._score_num_lbl.pack()
        self._score_rank_lbl = ctk.CTkLabel(self.score_card, text="Выберите заключённого",
                                             font=ctk.CTkFont("Segoe UI", 12),
                                             text_color=C["text_dim"])
        self._score_rank_lbl.pack(pady=(2, 4))

        # Прогресс-бар
        self._prog = ctk.CTkProgressBar(self.score_card, width=260, height=12,
                                         fg_color=C["card2"], progress_color=C["accent"],
                                         corner_radius=6)
        self._prog.set(0.5)
        self._prog.pack(padx=20, pady=(6, 20))

        # Склонности (кнопки-теги)
        tend_card = ctk.CTkFrame(left, fg_color=C["card"], corner_radius=12,
                                  border_width=1, border_color=C["border"])
        tend_card.pack(fill="x", pady=(0, 10))
        tend_hdr = ctk.CTkFrame(tend_card, fg_color=C["card2"], corner_radius=0, height=38)
        tend_hdr.pack(fill="x")
        tend_hdr.pack_propagate(False)
        _lbl(tend_hdr, "  Склонности", size=11, weight="bold").pack(side="left", padx=12, pady=8)

        self._tend_inner = ctk.CTkFrame(tend_card, fg_color="transparent")
        self._tend_inner.pack(fill="x", padx=10, pady=8)
        _lbl(self._tend_inner, "—", color=C["text_dim"], size=10).pack()

        # Кнопки добавления события и редактирования склонностей
        btns_left = ctk.CTkFrame(left, fg_color="transparent")
        btns_left.pack(fill="x")
        pos_ico  = get_icon("thumbs-up", 13, "#ffffff")
        tend_ico = get_icon("brain",     13, "#ffffff")
        _btn(btns_left, "  + Событие", cmd=self._add_event,
             icon=pos_ico, color=C["accent"], width=140, height=36).pack(side="left", padx=(0,6))
        _btn(btns_left, "  Склонности", cmd=self._edit_tendencies,
             icon=tend_ico, color=C["accent2"], width=140, height=36).pack(side="left")

        # Правая колонка — история событий
        right = ctk.CTkFrame(main, fg_color=C["card"], corner_radius=12,
                              border_width=1, border_color=C["border"])
        right.pack(side="left", fill="both", expand=True)

        rh = ctk.CTkFrame(right, fg_color=C["card2"], corner_radius=0, height=40)
        rh.pack(fill="x")
        rh.pack_propagate(False)
        _lbl(rh, "  История событий", size=11, weight="bold").pack(side="left", padx=12, pady=10)

        inner = tk.Frame(right, bg=C["card"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        self.hist_tree = make_tree(inner, [
            ("event_date","Дата",   100), ("event_type","Тип",80),
            ("points",   "Очки",    70),  ("description","Событие",300),
            ("staff_name","Сотрудник",160),
        ])

    def _on_det_change(self, val):
        if val in self._all_labels:
            self._selected_det_id = self._all_det_ids[self._all_labels.index(val)]
            self._update_profile()
            self._update_history()

    def _update_profile(self):
        if not self._selected_det_id: return
        rows = db.get_all_detainees()
        r = next((x for x in rows if x["id"] == self._selected_det_id), None)
        if not r: return
        score = r.get("behavior_score") or 50
        rank_lbl, color, icon_name = score_rank(score)
        ico = get_icon(icon_name, 36, color)
        if ico:
            self._score_ico_lbl.configure(image=ico, text="")
        self._score_num_lbl.configure(text=str(score), text_color=color)
        self._score_rank_lbl.configure(text=rank_lbl, text_color=color)
        self._prog.configure(progress_color=color)
        self._prog.set(score / 100)

        # Склонности
        for w in self._tend_inner.winfo_children(): w.destroy()
        tend_str = r.get("tendencies") or ""
        self._tendencies = [t.strip() for t in tend_str.split(",") if t.strip()]
        if self._tendencies:
            wrap = ctk.CTkFrame(self._tend_inner, fg_color="transparent")
            wrap.pack(fill="x")
            for t in self._tendencies:
                color = TENDENCY_COLORS.get(t, C["text_dim"])
                tag = ctk.CTkLabel(
                    wrap, text=f"  {t}  ",
                    font=ctk.CTkFont("Segoe UI", 9, "bold"),
                    text_color="#ffffff", fg_color=color,
                    corner_radius=10)
                tag.pack(side="left", padx=3, pady=3)
        else:
            _lbl(self._tend_inner, "Не определены", color=C["text_dim"], size=10).pack()

    def _update_history(self):
        if not self._selected_det_id: return
        recs = db.get_behavior_records(self._selected_det_id)
        for r in recs:
            pts = r.get("points", 0)
            r["points"] = f"{pts:+d}"
            r["event_type"] = "Позитивное" if r["event_type"] == "positive" else "Негативное"
        keys = ["event_date","event_type","points","description","staff_name"]
        def tag_fn(row, i):
            if "Позит" in row.get("event_type",""):  return "good_row"
            if "Негат" in row.get("event_type",""):  return "danger_row"
            return "even" if i % 2 == 0 else "odd"
        fill_tree(self.hist_tree, recs, keys, tag_fn)

    def _add_event(self):
        if not self._selected_det_id:
            messagebox.showinfo("Выбор","Сначала выберите заключённого"); return
        name = self.c_det.get()
        dlg  = BehaviorEventDialog(self, name)
        self.wait_window(dlg)
        if dlg.result:
            try:
                u = db.get_current_user()
                db.add_behavior_record(
                    self._selected_det_id,
                    dlg.result["event_type"], dlg.result["points"],
                    dlg.result["description"], u["id"] if u else None,
                    dlg.result["event_date"],
                )
                self._update_profile(); self._update_history()
            except Exception as e:
                messagebox.showerror("Ошибка", str(e))

    def _edit_tendencies(self):
        if not self._selected_det_id:
            messagebox.showinfo("Выбор","Сначала выберите заключённого"); return
        dlg = TendenciesDialog(self, self._tendencies)
        self.wait_window(dlg)
        if dlg.result is not None:
            db.update_tendencies(self._selected_det_id, ",".join(dlg.result))
            self._update_profile()

    def refresh(self):
        # Переобновить список заключённых
        all_det = db.get_all_detainees()
        self._all_det_ids = [r["id"] for r in all_det]
        self._all_labels  = [f"{r['last_name']} {r['first_name']}"
                              + (f" {r['middle_name']}" if r.get("middle_name") else "")
                              for r in all_det]
        self.c_det.configure(values=self._all_labels)
        if self._selected_det_id:
            self._update_profile(); self._update_history()

class TendenciesDialog(ctk.CTkToplevel):
    def __init__(self, parent, current: list[str]):
        super().__init__(parent)
        self.title("Редактировать склонности")
        self.geometry("480x520")
        self.resizable(False, False)
        self.configure(fg_color=C["card"])
        self.grab_set()
        self.result = None
        self._vars: dict[str, tk.BooleanVar] = {}

        _lbl(self, "Отметьте актуальные склонности:", size=12, weight="bold"
             ).pack(padx=20, pady=(18,8), anchor="w")
        _lbl(self, "Используется для оценки риска и планирования работы с арестантом.",
             size=9, color=C["text_dim"]).pack(padx=20, anchor="w")

        frame = ctk.CTkScrollableFrame(self, fg_color=C["card2"], corner_radius=10)
        frame.pack(fill="both", expand=True, padx=20, pady=12)

        for t in TENDENCIES_ALL:
            var = tk.BooleanVar(value=t in current)
            self._vars[t] = var
            color = TENDENCY_COLORS.get(t, C["text_dim"])
            row = ctk.CTkFrame(frame, fg_color="transparent")
            row.pack(fill="x", pady=3, padx=8)
            ctk.CTkCheckBox(
                row, text=f"  {t}", variable=var,
                font=ctk.CTkFont("Segoe UI", 11),
                text_color=C["text"], checkmark_color="#ffffff",
                fg_color=color, hover_color=color, border_color=C["border"],
                corner_radius=4,
            ).pack(side="left")

        btns = ctk.CTkFrame(self, fg_color=C["card"], corner_radius=0)
        btns.pack(fill="x", padx=20, pady=(0,16))
        _btn(btns, "  Сохранить", cmd=self._save,
             icon=get_icon("check",13,"#fff"), width=150, height=38).pack(side="right", padx=(6,0))
        _btn(btns, "  Отмена", cmd=self.destroy,
             icon=get_icon("times",13,C["text"]),
             color=C["card2"], hover=C["border"], width=120, height=38).pack(side="right")

    def _save(self):
        self.result = [t for t, v in self._vars.items() if v.get()]
        self.destroy()

# ══════════════════════════════════════════════════════════════════════════
# СОТРУДНИКИ (только для администратора)
# ══════════════════════════════════════════════════════════════════════════
class StaffDialog(BaseDialog):
    def __init__(self, parent, row=None):
        super().__init__(parent, "Карточка сотрудника", height=520)
        self._row = row
        roles     = ["user","admin"]
        positions = ["Инспектор","Дежурный помощник начальника","Начальник отдела",
                     "Оперуполномоченный","Медицинский работник","Юрист",
                     "Начальник ИТ-отдела","Иное"]
        self.e_name = self._entry_field("Полное имя (ФИО) *", required=True)
        self.e_log  = self._entry_field("Логин *", required=True)
        hint = " (оставьте пустым — без изменений)" if row else " *"
        self.e_pass = self._entry_field("Пароль" + hint, required=(row is None))
        self.c_role = self._combo_field("Роль *", roles)
        self.c_pos  = self._combo_field("Должность *", positions)
        if row:
            self.e_name.insert(0, row["full_name"]); self.e_log.insert(0, row["login"])
            self.c_role.set(row["role"]); self.c_pos.set(row["position"])

    def _on_save(self):
        name = self.e_name.get().strip(); log = self.e_log.get().strip()
        pwd  = self.e_pass.get().strip()
        if not name or not log:
            messagebox.showerror("Ошибка","Имя и логин обязательны",parent=self); return
        if not self._row and not pwd:
            messagebox.showerror("Ошибка","Укажите пароль для нового сотрудника",parent=self); return
        self.result = dict(full_name=name, login=log, password=pwd,
                           role=self.c_role.get(), position=self.c_pos.get())
        self.destroy()

class StaffFrame(SectionFrame):
    def __init__(self, parent, **kw):
        super().__init__(parent, "Сотрудники", icon_name="shield", **kw)

    def _columns(self):
        return [("id","№",50),("full_name","ФИО",220),("login","Логин",130),
                ("role","Роль",80),("position","Должность",220),
                ("is_active","Активен",80),("created_at","Создан",130)]

    def _load_rows(self):
        rows = db.get_all_staff(search=self.search_var.get())
        for r in rows: r["is_active"] = "Да" if r["is_active"] else "Нет"
        return rows

    def _row_keys(self):
        return ["id","full_name","login","role","position","is_active","created_at"]

    def _on_add(self):
        dlg = StaffDialog(self); self.wait_window(dlg)
        if dlg.result:
            try: db.add_staff(**dlg.result); self.refresh()
            except Exception as e: messagebox.showerror("Ошибка", str(e))

    def _on_edit(self):
        row = self.selected_row()
        if not row: return
        raw = next((r for r in db.get_all_staff() if r["id"] == row["id"]), None)
        if not raw: return
        dlg = StaffDialog(self, row=raw); self.wait_window(dlg)
        if dlg.result:
            try: db.update_staff(row["id"], **dlg.result); self.refresh()
            except Exception as e: messagebox.showerror("Ошибка", str(e))

    def _on_delete(self):
        row = self.selected_row()
        if not row: return
        if db.get_current_user() and db.get_current_user()["id"] == row["id"]:
            messagebox.showerror("Ошибка","Нельзя удалить себя"); return
        if messagebox.askyesno("Подтверждение", f"Удалить сотрудника {row['full_name']}?"):
            try: db.delete_staff(row["id"]); self.refresh()
            except Exception as e: messagebox.showerror("Ошибка", str(e))

# ══════════════════════════════════════════════════════════════════════════
# ЖУРНАЛ АУДИТА
# ══════════════════════════════════════════════════════════════════════════
class AuditLogFrame(ctk.CTkFrame):
    def __init__(self, parent, **kw):
        super().__init__(parent, fg_color=C["bg"], corner_radius=0, **kw)
        self._rows: list = []
        self._af = tk.StringVar(value="")
        self._tf = tk.StringVar(value="")
        self._build()

    def _build(self):
        hdr = ctk.CTkFrame(self, fg_color=C["bg"])
        hdr.pack(fill="x", padx=24, pady=(20, 8))
        ico = get_icon("clipboard", 22, C["accent"])
        if ico: ctk.CTkLabel(hdr, text="", image=ico).pack(side="left", padx=(0,8))
        _lbl(hdr, "Журнал операций", size=20, weight="bold").pack(side="left")

        tb = ctk.CTkFrame(self, fg_color=C["bg"])
        tb.pack(fill="x", padx=24, pady=(0,8))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh())
        _entry(tb, textvariable=self.search_var, placeholder_text="   Поиск...",
               width=240, height=36).pack(side="left")

        ca = _combo(tb, ["","INSERT","UPDATE","DELETE","SELECT"],
                    variable=self._af, width=120, height=36, state="readonly")
        ca.set("— Операция —"); ca.pack(side="left", padx=(8,0))
        self._af.trace_add("write", lambda *_: self.refresh())

        ct = _combo(tb, ["","detainees","cells","visits","parcels","movements","staff"],
                    variable=self._tf, width=140, height=36, state="readonly")
        ct.set("— Таблица —"); ct.pack(side="left", padx=(8,0))
        self._tf.trace_add("write", lambda *_: self.refresh())

        ref_ico = get_icon("sync", 13, "#ffffff")
        _btn(tb, "  Обновить", cmd=self.refresh,
             icon=ref_ico, color=C["card2"], hover=C["border"],
             width=130, height=36).pack(side="right")

        cols = [("id","№",50),("timestamp","Время",135),("username","Пользователь",130),
                ("action_type","Операция",80),("table_name","Таблица",110),
                ("record_id","ID",60),("details","Детали",400)]
        card = ctk.CTkFrame(self, fg_color=C["card"], corner_radius=12,
                            border_width=1, border_color=C["border"])
        card.pack(fill="both", expand=True, padx=24, pady=(0,20))
        inner = tk.Frame(card, bg=C["card"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        self.tree = make_tree(inner, cols)
        self._keys = [c[0] for c in cols]

        self._cnt = _lbl(self, "", color=C["text_dim"], size=10)
        self._cnt.pack(anchor="e", padx=28, pady=(0,8))
        self.refresh()

    def refresh(self):
        af = self._af.get(); tf = self._tf.get()
        if af in ("— Операция —",""): af = ""
        if tf in ("— Таблица —",""): tf = ""
        self._rows = db.get_audit_log(action_type=af, table_name=tf,
                                       search=self.search_var.get())
        def tag_fn(row, i):
            a = row.get("action_type","")
            if a == "DELETE": return "danger_row"
            if a == "INSERT": return "good_row"
            return "even" if i % 2 == 0 else "odd"
        fill_tree(self.tree, self._rows, self._keys, tag_fn)
        self._cnt.configure(text=f"  Записей: {len(self._rows)}")

# ══════════════════════════════════════════════════════════════════════════
# ГЛАВНОЕ ОКНО
# ══════════════════════════════════════════════════════════════════════════
class MainApp(ctk.CTkFrame):
    PAGES = [
        ("home",       "Рабочий стол",  "dashboard"),
        ("user",       "Заключённые",   "detainees"),
        ("building",   "Камеры",        "cells"),
        ("users",      "Посещения",     "visits"),
        ("box",        "Передачи",      "parcels"),
        ("exchange",   "Перемещения",   "movements"),
        ("trophy",     "Рейтинг поведения", "behavior"),
    ]
    ADMIN_PAGES = [
        ("shield",     "Сотрудники",    "staff"),
        ("clipboard",  "Журнал",        "audit"),
    ]

    def __init__(self, parent, user: dict, **kw):
        super().__init__(parent, fg_color=C["bg"], corner_radius=0, **kw)
        self._user = user
        self._frames: dict[str, ctk.CTkFrame] = {}
        self._nav_btns: dict[str, ctk.CTkButton] = {}
        self._nav_icons: dict[str, tuple] = {}  # (dim_ico, white_ico)
        self._build()

    def _build(self):
        # ── Боковая панель ───────────────────────────────────────────
        sb = ctk.CTkFrame(self, fg_color=C["sidebar"], corner_radius=0, width=220)
        sb.pack(side="left", fill="y")
        sb.pack_propagate(False)

        # Лого
        logo = ctk.CTkFrame(sb, fg_color=C["sidebar"])
        logo.pack(fill="x", pady=(18, 0))
        gavel_ico = get_icon("gavel", 20, C["accent"])
        if gavel_ico:
            ctk.CTkLabel(logo, text="", image=gavel_ico).pack(side="left", padx=(14,6))
        _lbl(logo, "АРМ СИЗО", size=16, weight="bold", color="#e2e8f0").pack(side="left")
        tk.Frame(sb, bg=C["border"], height=1).pack(fill="x", padx=12, pady=12)

        # Навигация
        all_pages = self.PAGES + (self.ADMIN_PAGES if self._user["role"] == "admin" else [])
        for icon_name, label, key in all_pages:
            dim_ico   = get_icon(icon_name, 15, C["text_dim"])
            white_ico = get_icon(icon_name, 15, "#ffffff")
            self._nav_icons[key] = (dim_ico, white_ico)
            btn = ctk.CTkButton(
                sb, text=f"   {label}",
                anchor="w",
                font=ctk.CTkFont("Segoe UI", 12),
                fg_color="transparent",
                hover_color=C["border"],
                text_color=C["text_dim"],
                corner_radius=8, height=40,
                image=dim_ico, compound="left",
                command=lambda k=key: self.show_page(k),
            )
            btn.pack(fill="x", padx=8, pady=2)
            self._nav_btns[key] = btn

        # Юзер-карточка + кнопка выхода
        tk.Frame(sb, bg=C["border"], height=1).pack(fill="x", padx=12, pady=8, side="bottom")
        usr_card = ctk.CTkFrame(sb, fg_color=C["card2"], corner_radius=8)
        usr_card.pack(fill="x", padx=8, pady=(0,8), side="bottom")
        uid_ico = get_icon("id-card", 13, C["text_head"])
        row0 = ctk.CTkFrame(usr_card, fg_color="transparent")
        row0.pack(fill="x", padx=10, pady=(10,2))
        if uid_ico:
            ctk.CTkLabel(row0, text="", image=uid_ico).pack(side="left", padx=(0,6))
        _lbl(row0, self._user["full_name"][:20], size=10, weight="bold").pack(side="left")
        role_text = "Администратор" if self._user["role"] == "admin" else "Сотрудник"
        _lbl(usr_card, role_text, size=9, color=C["text_dim"]).pack(padx=10, anchor="w")
        out_ico = get_icon("sign-out", 12, "#ffffff")
        ctk.CTkButton(usr_card, text="  Выйти", command=self._logout,
                      image=out_ico, compound="left",
                      fg_color=C["danger"], hover_color="#b91c1c",
                      font=ctk.CTkFont("Segoe UI", 10), height=28, corner_radius=6,
                      ).pack(padx=8, pady=8, fill="x")

        # ── Контентная область ────────────────────────────────────────
        self._content = ctk.CTkFrame(self, fg_color=C["bg"], corner_radius=0)
        self._content.pack(side="right", fill="both", expand=True)

        # Создать фреймы
        self._frames["dashboard"] = DashboardFrame(self._content)
        self._frames["detainees"] = DetaineesFrame(self._content)
        self._frames["cells"]     = CellsFrame(self._content)
        self._frames["visits"]    = VisitsFrame(self._content)
        self._frames["parcels"]   = ParcelsFrame(self._content)
        self._frames["movements"] = MovementsFrame(self._content)
        self._frames["behavior"]  = BehaviorFrame(self._content)
        if self._user["role"] == "admin":
            self._frames["staff"] = StaffFrame(self._content)
            self._frames["audit"] = AuditLogFrame(self._content)

        # Предзагрузить иконки в фоне
        threading.Thread(
            target=lambda: preload(
                list({n for n,_,_ in self.PAGES+self.ADMIN_PAGES}),
                15, [C["text_dim"], "#ffffff", C["accent"]]),
            daemon=True
        ).start()

        self.show_page("dashboard")

    def show_page(self, key: str):
        for f in self._frames.values(): f.place_forget()
        frame = self._frames.get(key)
        if frame:
            frame.place(x=0, y=0, relwidth=1, relheight=1)
            if hasattr(frame, "refresh"): frame.refresh()
        for k, btn in self._nav_btns.items():
            dim_ico, white_ico = self._nav_icons.get(k, (None, None))
            if k == key:
                btn.configure(fg_color=C["accent"], text_color="#ffffff", image=white_ico)
            else:
                btn.configure(fg_color="transparent", text_color=C["text_dim"], image=dim_ico)

    def _logout(self):
        db.set_current_user(None)
        self.winfo_toplevel().show_login()

# ══════════════════════════════════════════════════════════════════════════
# ЭКРАН АВТОРИЗАЦИИ
# ══════════════════════════════════════════════════════════════════════════
class LoginFrame(ctk.CTkFrame):
    def __init__(self, parent, **kw):
        super().__init__(parent, fg_color=C["bg"], corner_radius=0, **kw)
        self._build()

    def _build(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        card = ctk.CTkFrame(self, fg_color=C["card"], corner_radius=20,
                            border_width=1, border_color=C["border"])
        card.grid(row=0, column=0)
        card.configure(width=440, height=500)
        card.grid_propagate(False)

        # Иконка + заголовок
        top = ctk.CTkFrame(card, fg_color=C["card2"], corner_radius=0, height=130)
        top.pack(fill="x")
        top.pack_propagate(False)
        logo_ico = get_icon("lock", 36, C["accent"])
        if logo_ico:
            ctk.CTkLabel(top, text="", image=logo_ico).pack(pady=(22, 4))
        else:
            ctk.CTkLabel(top, text="🔒", font=ctk.CTkFont(size=40)).pack(pady=(22,4))
        _lbl(top, "АРМ Сотрудника СИЗО", size=15, weight="bold").pack()

        form = ctk.CTkFrame(card, fg_color="transparent")
        form.pack(fill="x", padx=36, pady=(24,0))

        _lbl(form, "Логин", size=10, color=C["text_head"]).pack(anchor="w")
        self.e_login = _entry(form, placeholder_text="Введите логин", height=44)
        self.e_login.pack(fill="x", pady=(4, 14))

        _lbl(form, "Пароль", size=10, color=C["text_head"]).pack(anchor="w")
        self.e_pass = _entry(form, placeholder_text="Введите пароль", show="●", height=44)
        self.e_pass.pack(fill="x", pady=(4, 0))

        self.err_lbl = _lbl(form, "", size=10, color=C["danger"])
        self.err_lbl.pack(pady=(8,0))

        login_ico = get_icon("key", 14, "#ffffff")
        _btn(card, "   Войти в систему", cmd=self._on_login,
             icon=login_ico, width=368, height=46).pack(pady=(10, 0), padx=36)

        _lbl(card, "По умолчанию: admin / admin123",
             size=9, color=C["text_dim"]).pack(pady=(12, 20))

        self.e_pass.bind("<Return>", lambda _: self._on_login())
        self.e_login.bind("<Return>", lambda _: self.e_pass.focus())
        self.after(300, self.e_login.focus)

    def _on_login(self):
        login = self.e_login.get().strip()
        pwd   = self.e_pass.get()
        if not login or not pwd:
            self.err_lbl.configure(text="Введите логин и пароль"); return
        user = db.authenticate(login, pwd)
        if user:
            db.set_current_user(user)
            self.winfo_toplevel().show_main(user)
        else:
            self.err_lbl.configure(text="Неверный логин или пароль")
            self.e_pass.delete(0, "end")

# ══════════════════════════════════════════════════════════════════════════
# КОРНЕВОЕ ОКНО
# ══════════════════════════════════════════════════════════════════════════
class SIZOApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        _setup_styles()
        self.title("АРМ Сотрудника СИЗО")
        self.geometry("1480x880")
        self.minsize(1100, 700)
        self.configure(fg_color=C["bg"])
        self._center()
        self.show_login()

    def _center(self):
        self.update_idletasks()
        x = (self.winfo_screenwidth()  - 1480) // 2
        y = (self.winfo_screenheight() - 880)  // 2
        self.geometry(f"1480x880+{x}+{y}")

    def _clear(self):
        for w in self.winfo_children(): w.destroy()

    def show_login(self):
        self._clear(); LoginFrame(self).pack(fill="both", expand=True)

    def show_main(self, user: dict):
        self._clear(); MainApp(self, user).pack(fill="both", expand=True)
