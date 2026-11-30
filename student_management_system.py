"""
CampusFlow — Student Registration & Management
Python 3.10+ | Tkinter + Python standard library

Features:
- Add, view, search, edit and delete student records
- Course filtering, sortable directory, live academic statistics
- JSON persistence with atomic writes and automatic backup
- CSV export
- Keyboard navigation and shortcuts
- Compatible with the earlier students.json fields:
  name, age, gender, course, email, phone, marks
"""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import tempfile
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


APP_DIR = Path(__file__).resolve().parent
LOCAL_DATA = APP_DIR / "students.json"
CWD_DATA = Path.cwd() / "students.json"
# If the script was moved but the user launches it from the old project folder,
# reuse that existing JSON file instead of silently opening an empty database.
DATA_FILE = LOCAL_DATA if LOCAL_DATA.exists() or not CWD_DATA.exists() else CWD_DATA

FONT = "Segoe UI"
COLORS = {
    "background": "#101923",
    "surface": "#172634",
    "surface_2": "#1D3040",
    "panel": "#145477",
    "panel_dark": "#10435F",
    "panel_border": "#286D91",
    "white": "#FFFFFF",
    "text": "#F3F7FA",
    "muted": "#AFC2CF",
    "ink": "#172B3A",
    "input": "#FBFDFF",
    "input_border": "#C8D8E2",
    "blue": "#287EAE",
    "blue_hover": "#21698F",
    "teal": "#15998F",
    "teal_hover": "#117D76",
    "green": "#368A68",
    "green_hover": "#2B7357",
    "purple": "#6257B5",
    "purple_hover": "#51469A",
    "red": "#C94F5B",
    "red_hover": "#A93D49",
    "orange": "#B66C4F",
    "orange_hover": "#98563F",
    "line": "#30495A",
    "pass": "#18845B",
    "fail": "#B83F4B",
    "gold": "#E8BC70",
}

FIELDS = ("name", "age", "gender", "course", "email", "phone", "marks")
GENDERS = ("Male", "Female", "Other")
COURSES = (
    "Computer Science",
    "Software Engineering",
    "Information Technology",
    "Data Science",
    "Business Administration",
    "Mathematics",
    "Other",
)


def grade_for(marks: float) -> str:
    if marks >= 90:
        return "A+"
    if marks >= 80:
        return "A"
    if marks >= 70:
        return "B"
    if marks >= 60:
        return "C"
    if marks >= 50:
        return "D"
    return "F"


def next_student_id(students: dict) -> str:
    highest = 0
    for student_id in students:
        match = re.fullmatch(r"STD(\d+)", str(student_id).upper())
        if match:
            highest = max(highest, int(match.group(1)))
    candidate = highest + 1
    while f"STD{candidate:03d}" in students:
        candidate += 1
    return f"STD{candidate:03d}"


def load_students() -> tuple[dict, int]:
    """Load old and current records without silently discarding incomplete rows."""
    if not DATA_FILE.exists():
        return {}, 0

    with DATA_FILE.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)

    if not isinstance(raw, dict):
        raise ValueError("The database must be a JSON object keyed by student ID.")

    students = {}
    repaired = 0
    for student_id, source in raw.items():
        if not isinstance(source, dict):
            repaired += 1
            continue

        # Optional fields receive safe defaults so older/incomplete records
        # remain visible and can be corrected from the form.
        name = str(source.get("name", "") or "").strip() or "Unnamed student"
        try:
            age = int(source.get("age", 0))
        except (TypeError, ValueError):
            age = 0
        try:
            marks = float(source.get("marks", 0))
        except (TypeError, ValueError):
            marks = 0.0
        if not 0 <= marks <= 100:
            marks = 0.0
        if not 0 <= age <= 120:
            age = 0

        students[str(student_id)] = {
            "name": name,
            "age": age,
            "gender": str(source.get("gender", "Other") or "Other"),
            "course": str(source.get("course", "Other") or "Other"),
            "email": str(source.get("email", "") or "").strip(),
            "phone": str(source.get("phone", "") or "").strip(),
            "marks": marks,
            "photo": str(source.get("photo", "") or ""),
            "father_name": str(source.get("father_name", "") or ""),
            "father_occupation": str(source.get("father_occupation", "") or ""),
            "mother_name": str(source.get("mother_name", "") or ""),
            "mother_occupation": str(source.get("mother_occupation", "") or ""),
        }

    return students, repaired


def save_students(students: dict) -> None:
    """Write atomically; retain a one-time backup before replacing existing data."""
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)

    if DATA_FILE.exists():
        backup = DATA_FILE.with_name("students.backup.json")
        if not backup.exists():
            shutil.copy2(DATA_FILE, backup)

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=DATA_FILE.parent,
            prefix="students_",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temp_path = Path(handle.name)
            json.dump(students, handle, indent=2, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        temp_path.replace(DATA_FILE)
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink(missing_ok=True)


class CampusFlowApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("CampusFlow | Student Registration & Management")
        self.root.geometry("1320x900")
        self.root.minsize(1120, 760)
        self.root.configure(bg=COLORS["background"])
        self.root.option_add("*Font", (FONT, 9))

        self.students: dict = {}
        self.current_id: str | None = None
        self.photo_path = ""
        self.photo_image = None
        self.search_var = tk.StringVar()
        self.course_var = tk.StringVar(value="All Courses")
        self.status_var = tk.StringVar(value="Ready — add a student or select a record.")
        self.sort_column = "name"
        self.sort_reverse = False
        self._loading_form = False

        try:
            self.students, repaired = load_students()
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            messagebox.showerror(
                "Database could not be opened",
                f"File: {DATA_FILE}\n\n{exc}\n\n"
                "Your original file has not been changed. Correct the JSON file and restart.",
            )
            self.students = {}
            self.database_error = True
        else:
            self.database_error = False
            if repaired:
                self.status_var.set(
                    f"{repaired} malformed row(s) were skipped. Original JSON remains backed up."
                )

        self._configure_styles()
        self._build_interface()
        self.refresh_table()
        self._bind_shortcuts()
        self.set_new_mode()
        self.root.after(150, self.inputs["name"].focus_set)

    # ---------- UI helpers ----------
    def label(self, parent, text, size=9, color=None, weight="normal", **kwargs):
        return tk.Label(
            parent,
            text=text,
            bg=kwargs.pop("bg", parent.cget("bg")),
            fg=color or COLORS["text"],
            font=(FONT, size, weight),
            **kwargs,
        )

    def button(self, parent, text, command, color, hover, **kwargs):
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            bg=color,
            fg=COLORS["white"],
            activebackground=hover,
            activeforeground=COLORS["white"],
            disabledforeground="#D2DCE3",
            relief="flat",
            bd=0,
            cursor="hand2",
            font=(FONT, 9, "bold"),
            padx=13,
            pady=9,
            highlightthickness=0,
            **kwargs,
        )
        btn.bind(
            "<Enter>",
            lambda _e: btn.configure(bg=hover)
            if str(btn["state"]) != "disabled" else None,
        )
        btn.bind(
            "<Leave>",
            lambda _e: btn.configure(bg=color)
            if str(btn["state"]) != "disabled" else None,
        )
        return btn

    def titled_panel(self, parent, title):
        outer = tk.Frame(
            parent,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=COLORS["panel_border"],
            bd=0,
        )
        heading = tk.Frame(outer, bg=COLORS["panel_dark"], padx=13, pady=8)
        heading.pack(fill="x")
        self.label(
            heading, title.upper(), 9, COLORS["white"], "bold",
            bg=COLORS["panel_dark"],
        ).pack(anchor="w")
        return outer

    def _configure_styles(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "Campus.Treeview",
            background="#FBFDFF",
            foreground=COLORS["ink"],
            fieldbackground="#FBFDFF",
            rowheight=30,
            borderwidth=0,
            font=(FONT, 9),
        )
        style.configure(
            "Campus.Treeview.Heading",
            background="#E7F0F5",
            foreground="#34546A",
            relief="flat",
            padding=(9, 9),
            font=(FONT, 8, "bold"),
        )
        style.map(
            "Campus.Treeview",
            background=[("selected", "#C8E7F2")],
            foreground=[("selected", COLORS["ink"])],
        )
        style.configure(
            "Campus.TCombobox",
            padding=5,
            fieldbackground=COLORS["input"],
            background=COLORS["input"],
            foreground=COLORS["ink"],
            arrowcolor="#456174",
        )
        style.map(
            "Campus.TCombobox",
            fieldbackground=[("readonly", COLORS["input"])],
            foreground=[("readonly", COLORS["ink"])],
        )
        style.configure(
            "Campus.Vertical.TScrollbar",
            background="#DCE6ED",
            troughcolor="#F4F7FA",
            arrowcolor="#526C7D",
            bordercolor="#F4F7FA",
        )

    def _build_interface(self):
        # Permanent navigation + independently sized content pages.
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(1, weight=1)

        self.sidebar = tk.Frame(self.root, bg="#122331", width=218)
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.grid_propagate(False)

        brand = tk.Frame(self.sidebar, bg="#122331", padx=17, pady=20)
        brand.pack(fill="x")
        tk.Label(
            brand, text="CAMPUS", bg="#122331", fg="#FFFFFF",
            font=(FONT, 16, "bold")
        ).pack(anchor="w")
        tk.Label(
            brand, text="FLOW  /  ACADEMIC", bg="#122331", fg="#83B9D0",
            font=(FONT, 8, "bold")
        ).pack(anchor="w", pady=(1, 0))
        tk.Frame(self.sidebar, bg="#30495A", height=1).pack(fill="x", padx=13, pady=(0, 12))

        self.nav_buttons = {}
        nav_items = [
            ("dashboard", "▦   Dashboard", self.show_dashboard),
            ("new", "＋   New Student", self.show_new_student),
            ("records", "▤   Student Records", self.show_records),
        ]
        for key, caption, command in nav_items:
            btn = tk.Button(
                self.sidebar, text=caption, command=command,
                anchor="w", padx=17, pady=12,
                bg="#122331", fg="#D8E5EC",
                activebackground="#1D4054", activeforeground="#FFFFFF",
                relief="flat", bd=0, cursor="hand2",
                font=(FONT, 9, "bold"),
            )
            btn.pack(fill="x", padx=9, pady=3)
            self.nav_buttons[key] = btn

        tk.Frame(self.sidebar, bg="#30495A", height=1).pack(fill="x", padx=13, pady=13)
        tk.Label(
            self.sidebar, text="RECORD ACTIONS", bg="#122331", fg="#83B9D0",
            font=(FONT, 7, "bold"), anchor="w"
        ).pack(fill="x", padx=18, pady=(0, 7))

        action_items = [
            ("edit", "✎   Edit Selected", self.edit_selected_from_nav),
            ("delete", "▣   Delete Selected", self.delete_record),
            ("export", "⇩   Export Records", self.export_csv),
        ]
        for key, caption, command in action_items:
            btn = tk.Button(
                self.sidebar, text=caption, command=command,
                anchor="w", padx=17, pady=10,
                bg="#122331", fg="#C0D1DB",
                activebackground="#1D4054", activeforeground="#FFFFFF",
                relief="flat", bd=0, cursor="hand2",
                font=(FONT, 8, "bold"),
            )
            btn.pack(fill="x", padx=9, pady=2)
            self.nav_buttons[key] = btn

        tk.Frame(self.sidebar, bg="#30495A", height=1).pack(fill="x", padx=13, pady=13)
        tk.Button(
            self.sidebar, text="✕   Exit Application", command=self.root.destroy,
            anchor="w", padx=17, pady=10,
            bg="#122331", fg="#E99A9F",
            activebackground="#5A303A", activeforeground="#FFFFFF",
            relief="flat", bd=0, cursor="hand2", font=(FONT, 8, "bold"),
        ).pack(fill="x", padx=9, side="bottom", pady=12)

        self.content_host = tk.Frame(self.root, bg=COLORS["background"])
        self.content_host.grid(row=0, column=1, sticky="nsew")
        self.content_host.grid_rowconfigure(0, weight=1)
        self.content_host.grid_columnconfigure(0, weight=1)

        self.dashboard_page = tk.Frame(self.content_host, bg=COLORS["background"])
        self.records_page = tk.Frame(self.content_host, bg=COLORS["background"])
        for page in (self.dashboard_page, self.records_page):
            page.grid(row=0, column=0, sticky="nsew")

        # Dashboard/registration page: form remains uncluttered.
        self.shell = tk.Frame(self.dashboard_page, bg=COLORS["background"])
        self.shell.pack(fill="both", expand=True, padx=16, pady=13)
        self._build_header()
        self._build_registration_meta()
        self._build_statistics()
        self._build_form()

        # Records page gets the entire available height and width.
        self.records_shell = tk.Frame(self.records_page, bg=COLORS["background"])
        self.records_shell.pack(fill="both", expand=True, padx=16, pady=13)
        self._build_records_header()
        self._build_directory(self.records_shell)

        footer = tk.Frame(self.content_host, bg=COLORS["background"])
        footer.grid(row=1, column=0, sticky="ew")
        self.label(
            footer, "●", 8, COLORS["teal"], bg=COLORS["background"]
        ).pack(side="left", padx=(17, 0))
        tk.Label(
            footer, textvariable=self.status_var,
            bg=COLORS["background"], fg=COLORS["muted"],
            font=(FONT, 8), anchor="w",
        ).pack(side="left", padx=6, pady=6)
        self.label(
            footer, f"LOCAL DATABASE  ·  {DATA_FILE.name}",
            7, COLORS["muted"], "bold", bg=COLORS["background"],
        ).pack(side="right", padx=17)

        self.show_dashboard()

    def _build_records_header(self):
        header = tk.Frame(
            self.records_shell, bg=COLORS["surface"],
            padx=17, pady=15,
            highlightthickness=1, highlightbackground=COLORS["line"],
        )
        header.pack(fill="x", pady=(0, 12))
        title = tk.Frame(header, bg=COLORS["surface"])
        title.pack(side="left", fill="x", expand=True)
        self.label(
            title, "STUDENT RECORDS", 17, COLORS["white"], "bold",
            bg=COLORS["surface"],
        ).pack(anchor="w")
        self.label(
            title, "Search, select and manage registered students",
            8, COLORS["muted"], bg=COLORS["surface"],
        ).pack(anchor="w", pady=(3, 0))
        search_box = tk.Frame(
            header, bg=COLORS["white"],
            highlightthickness=1, highlightbackground="#B6C8D5",
        )
        search_box.pack(side="right", padx=(10, 0))
        self.search_entry = tk.Entry(
            search_box, textvariable=self.search_var, width=25,
            bg=COLORS["white"], fg=COLORS["ink"],
            insertbackground=COLORS["ink"], relief="flat", font=(FONT, 9),
        )
        self.search_entry.pack(side="left", ipady=7, padx=(9, 4))
        tk.Label(
            search_box, text="⌕", bg=COLORS["white"],
            fg=COLORS["blue"], font=(FONT, 16, "bold"),
        ).pack(side="left", padx=(2, 9))
        self.search_entry.bind(
            "<Return>", lambda _e: self._select_first_search_result()
        )

    def _set_active_nav(self, active):
        for key, button in self.nav_buttons.items():
            if key == active:
                button.configure(bg="#1D526D", fg="#FFFFFF")
            else:
                button.configure(bg="#122331", fg="#D8E5EC")

    def _show_page(self, page, active):
        page.tkraise()
        self._set_active_nav(active)

    def show_dashboard(self):
        self._show_page(self.dashboard_page, "dashboard")

    def show_new_student(self):
        self.reset_form()
        self._show_page(self.dashboard_page, "new")
        self.inputs["name"].focus_set()

    def show_records(self):
        self.refresh_table()
        self._show_page(self.records_page, "records")

    def edit_selected_from_nav(self):
        selection = self.table.selection()
        if not selection:
            messagebox.showinfo(
                "Select a student",
                "Open Student Records and select a student first.",
                parent=self.root,
            )
            self.show_records()
            return
        self.load_selected()
        self.show_dashboard()
        self.inputs["name"].focus_set()

    def _build_header(self):
        header = tk.Frame(
            self.shell,
            bg=COLORS["surface"],
            padx=14,
            pady=11,
            highlightthickness=1,
            highlightbackground=COLORS["line"],
        )
        header.pack(fill="x")

        # Hidden state controls are retained for the form-mode logic;
        # visible Edit/Delete actions live only in the left navigation.
        self.update_btn = tk.Button(header)
        self.delete_btn = tk.Button(header)

        title_box = tk.Frame(header, bg=COLORS["surface"])
        title_box.pack(side="left", fill="x", expand=True, padx=12)
        self.label(
            title_box, "STUDENT REGISTRATION", 17, COLORS["white"], "bold",
            bg=COLORS["surface"],
        ).pack(anchor="center")
        self.label(
            title_box, "ACADEMIC RECORDS MANAGEMENT", 7, COLORS["muted"], "bold",
            bg=COLORS["surface"],
        ).pack(anchor="center", pady=(2, 0))

        self.search_var.trace_add("write", lambda *_: self.refresh_table())

    def _build_registration_meta(self):
        row = tk.Frame(self.shell, bg=COLORS["background"])
        row.pack(fill="x", pady=(10, 8))
        self.label(
            row, "Registration No.", 9, COLORS["muted"], bg=COLORS["background"]
        ).pack(side="left", padx=(3, 8))
        self.reg_value = tk.Label(
            row, text="NEW", bg=COLORS["white"], fg=COLORS["ink"],
            font=(FONT, 9, "bold"), anchor="w", padx=9, pady=5, width=15,
        )
        self.reg_value.pack(side="left")
        self.label(
            row, "Date:", 9, COLORS["muted"], bg=COLORS["background"]
        ).pack(side="left", padx=(38, 8))
        tk.Label(
            row, text=date.today().strftime("%d-%m-%Y"),
            bg=COLORS["white"], fg=COLORS["ink"], font=(FONT, 9),
            padx=9, pady=5, width=14, anchor="w",
        ).pack(side="left")
        self.mode_label = self.label(
            row, "NEW REGISTRATION", 8, "#83D9D0", "bold",
            bg=COLORS["background"],
        )
        self.mode_label.pack(side="right", padx=4)

    def _build_statistics(self):
        strip = tk.Frame(self.shell, bg=COLORS["background"])
        strip.pack(fill="x", pady=(0, 9))
        self.stat_total = self._stat(strip, "TOTAL STUDENTS", "0", COLORS["blue"])
        self.stat_average = self._stat(strip, "AVERAGE MARKS", "0.0%", COLORS["teal"])
        self.stat_pass = self._stat(strip, "PASS RATE", "0%", "#54C99A")
        self.stat_topper = self._stat(strip, "TOP PERFORMER", "—", COLORS["gold"])

    def _stat(self, parent, heading, value, accent):
        card = tk.Frame(
            parent,
            bg=COLORS["surface"],
            padx=13,
            pady=9,
            highlightthickness=1,
            highlightbackground=COLORS["line"],
        )
        card.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.label(
            card, heading, 7, COLORS["muted"], "bold", bg=COLORS["surface"]
        ).pack(anchor="w")
        result = self.label(
            card, value, 13, accent, "bold", bg=COLORS["surface"]
        )
        result.pack(anchor="w", pady=(3, 0))
        return result

    def _build_form(self):
        area = tk.Frame(self.shell, bg=COLORS["background"])
        area.pack(fill="x", pady=(0, 9))
        area.grid_columnconfigure(0, weight=5, uniform="form")
        area.grid_columnconfigure(1, weight=5, uniform="form")
        area.grid_columnconfigure(2, weight=2, uniform="form")

        left = tk.Frame(area, bg=COLORS["background"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        middle = tk.Frame(area, bg=COLORS["background"])
        middle.grid(row=0, column=1, sticky="nsew", padx=6)
        right = tk.Frame(area, bg=COLORS["background"])
        right.grid(row=0, column=2, sticky="nsew", padx=(6, 0))

        student_panel = self.titled_panel(left, "Student's Information")
        student_panel.pack(fill="both", expand=True)
        body = tk.Frame(student_panel, bg=COLORS["panel"], padx=13, pady=9)
        body.pack(fill="both", expand=True)

        parent_panel = self.titled_panel(middle, "Additional Information")
        parent_panel.pack(fill="both", expand=True)
        parent_body = tk.Frame(parent_panel, bg=COLORS["panel"], padx=13, pady=9)
        parent_body.pack(fill="both", expand=True)

        self.inputs = {}
        self._add_field(body, "name", "Full Name *", "entry", 0, 0)
        self._add_field(body, "age", "Age *", "entry", 1, 0)
        self._add_field(body, "gender", "Gender *", "combo", 2, 0, GENDERS)
        self._add_field(body, "course", "Class / Course *", "combo", 0, 1, COURSES)
        self._add_field(body, "email", "Email Address", "entry", 1, 1)
        self._add_field(body, "phone", "Phone Number", "entry", 2, 1)

        self._add_field(parent_body, "father_name", "Father's Name", "entry", 0, 0)
        self._add_field(parent_body, "father_occupation", "Father's Occupation", "entry", 1, 0)
        self._add_field(parent_body, "mother_name", "Mother's Name", "entry", 0, 1)
        self._add_field(parent_body, "mother_occupation", "Mother's Occupation", "entry", 1, 1)
        self._add_field(parent_body, "marks", "Marks (0–100) *", "entry", 2, 0)

        for col in range(2):
            body.grid_columnconfigure(col, weight=1)
            parent_body.grid_columnconfigure(col, weight=1)

        academic = tk.Frame(parent_body, bg=COLORS["panel"])
        academic.grid(row=2, column=1, sticky="nsew", padx=(10, 0), pady=5)
        self.grade_value = self.label(
            academic, "Grade: —", 9, COLORS["white"], "bold", bg=COLORS["panel"]
        )
        self.grade_value.pack(anchor="w", pady=(2, 4))
        self.result_value = self.label(
            academic, "Result: —", 9, COLORS["white"], "bold", bg=COLORS["panel"]
        )
        self.result_value.pack(anchor="w")
        self.inputs["marks"].bind("<KeyRelease>", self._preview_result)

        photo_panel = self.titled_panel(right, "Student Profile")
        photo_panel.pack(fill="both", expand=True)
        photo_body = tk.Frame(photo_panel, bg=COLORS["panel"], padx=10, pady=9)
        photo_body.pack(fill="both", expand=True)
        self.photo_box = tk.Frame(
            photo_body, bg=COLORS["white"], width=118, height=100,
            highlightthickness=2, highlightbackground="#8AAFC2",
        )
        self.photo_box.pack(pady=(0, 6))
        self.photo_box.pack_propagate(False)
        self.photo_label = tk.Label(
            self.photo_box, text="●", bg=COLORS["white"],
            fg="#86B5D4", font=(FONT, 47, "bold"),
        )
        self.photo_label.place(relx=.5, rely=.48, anchor="center")
        self.photo_hint = self.label(
            photo_body, "No photo selected", 7, "#D0E0E9", bg=COLORS["panel"]
        )
        self.photo_hint.pack(pady=(0, 5))
        self.button(
            photo_body, "▣  Upload Photo", self.upload_photo,
            COLORS["green"], COLORS["green_hover"],
        ).pack(fill="x", pady=2)
        self.save_btn = self.button(
            photo_body, "＋  Save Student", self.save_new_record,
            COLORS["purple"], COLORS["purple_hover"],
        )
        self.save_btn.pack(fill="x", pady=2)
        self.button(
            photo_body, "⟲  Reset Form", self.reset_form,
            COLORS["red"], COLORS["red_hover"],
        ).pack(fill="x", pady=2)
        self.button(
            photo_body, "✕  Exit", self.root.destroy,
            COLORS["orange"], COLORS["orange_hover"],
        ).pack(fill="x", pady=2)

    def _add_field(self, parent, key, caption, kind, row, col, values=()):
        cell = tk.Frame(parent, bg=COLORS["panel"])
        cell.grid(
            row=row, column=col, sticky="nsew",
            padx=(0, 9) if col == 0 else (9, 0), pady=5,
        )
        self.label(
            cell, caption, 8, "#DCEAF1", "bold", bg=COLORS["panel"]
        ).pack(anchor="w", pady=(0, 4))
        if kind == "combo":
            widget = ttk.Combobox(
                cell, values=values, state="readonly",
                style="Campus.TCombobox", width=25,
            )
        else:
            widget = tk.Entry(
                cell,
                bg=COLORS["input"],
                fg=COLORS["ink"],
                insertbackground=COLORS["ink"],
                relief="flat",
                font=(FONT, 9),
                highlightthickness=1,
                highlightbackground=COLORS["input_border"],
                highlightcolor=COLORS["teal"],
                bd=0,
            )
        widget.pack(fill="x", ipady=5)
        self.inputs[key] = widget

    def _build_directory(self, parent):
        outer = tk.Frame(
            parent,
            bg=COLORS["white"],
            highlightthickness=1,
            highlightbackground="#C8D6E0",
        )
        outer.pack(fill="both", expand=True)

        heading = tk.Frame(outer, bg="#E8F0F5", padx=12, pady=8)
        heading.pack(fill="x")
        self.label(
            heading, "REGISTERED STUDENTS", 8, "#29475B", "bold",
            bg="#E8F0F5",
        ).pack(side="left")
        self.count_label = self.label(
            heading, "0 records", 8, "#60798A", bg="#E8F0F5"
        )
        self.count_label.pack(side="right")

        tools = tk.Frame(outer, bg=COLORS["white"], padx=10, pady=7)
        tools.pack(fill="x")
        self.label(
            tools, "Course filter", 8, "#526C7D", bg=COLORS["white"]
        ).pack(side="left", padx=(0, 7))
        self.course_box = ttk.Combobox(
            tools,
            textvariable=self.course_var,
            values=("All Courses",) + COURSES,
            state="readonly",
            width=23,
            style="Campus.TCombobox",
        )
        self.course_box.pack(side="left")
        self.course_box.bind(
            "<<ComboboxSelected>>", lambda _e: self.refresh_table()
        )
        self.button(
            tools, "Export CSV", self.export_csv,
            COLORS["blue"], COLORS["blue_hover"],
        ).pack(side="right")

        hint = tk.Label(
            outer,
            text="Select a row, then use Edit Selected or Delete Selected in the left menu. Double-click a row to edit.",
            bg="#F3F7FA", fg="#526C7D", anchor="w",
            padx=12, pady=7, font=(FONT, 8),
        )
        hint.pack(fill="x", padx=8, pady=(0, 6))

        table_wrap = tk.Frame(outer, bg=COLORS["white"])
        table_wrap.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        columns = (
            "student_id", "name", "course", "age", "gender",
            "phone", "marks", "grade", "result",
        )
        self.table = ttk.Treeview(
            table_wrap,
            columns=columns,
            show="headings",
            style="Campus.Treeview",
            selectmode="browse",
            height=20,
        )
        headings = {
            "student_id": ("REGISTRATION NO.", 112),
            "name": ("STUDENT NAME", 170),
            "course": ("CLASS / COURSE", 175),
            "age": ("AGE", 48),
            "gender": ("GENDER", 72),
            "phone": ("PHONE", 112),
            "marks": ("MARKS", 68),
            "grade": ("GRADE", 60),
            "result": ("RESULT", 70),
        }
        for key, (caption, width) in headings.items():
            self.table.heading(
                key, text=caption, command=lambda col=key: self.sort_by(col)
            )
            self.table.column(
                key,
                width=width,
                minwidth=42,
                anchor="center" if key in ("age", "marks", "grade", "result") else "w",
            )
        self.table.tag_configure("pass", foreground=COLORS["pass"])
        self.table.tag_configure("fail", foreground=COLORS["fail"])
        self.table.tag_configure("odd", background="#F0F5F8")
        self.table.pack(side="left", fill="both", expand=True)

        scrollbar = ttk.Scrollbar(
            table_wrap,
            orient="vertical",
            command=self.table.yview,
            style="Campus.Vertical.TScrollbar",
        )
        scrollbar.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=scrollbar.set)

        # Selection loads the record into the form; actions stay in one place.
        self.table.bind("<<TreeviewSelect>>", self._on_table_select)
        self.table.bind("<Double-1>", lambda _e: self.edit_selected_from_nav())
        self.table.bind("<Return>", lambda _e: self.load_selected())
        self.table.bind("<Delete>", lambda _e: self.delete_record())

    # ---------- mode and form ----------
    def set_new_mode(self):
        self.current_id = None
        self.mode_label.config(text="NEW REGISTRATION", fg="#83D9D0")
        self.reg_value.config(text=next_student_id(self.students))
        self.save_btn.config(state="normal")
        self.update_btn.config(state="disabled")
        self.delete_btn.config(state="disabled")

    def set_edit_mode(self):
        self.mode_label.config(text="EDITING SELECTED RECORD", fg="#FFD28C")
        self.reg_value.config(text=self.current_id or "—")
        self.save_btn.config(state="disabled")
        self.update_btn.config(state="normal")
        self.delete_btn.config(state="normal")

    def _read_form(self):
        values = {key: widget.get().strip() for key, widget in self.inputs.items()}
        required = ("name", "age", "gender", "course", "marks")
        if any(not values[key] for key in required):
            messagebox.showwarning(
                "Required information",
                "Please complete all fields marked with *.",
                parent=self.root,
            )
            return None

        try:
            age = int(values["age"])
            marks = float(values["marks"])
        except ValueError:
            messagebox.showwarning(
                "Invalid information",
                "Age must be a whole number and marks must be numeric.",
                parent=self.root,
            )
            return None

        if not 1 <= age <= 120:
            messagebox.showwarning(
                "Invalid age", "Age must be between 1 and 120.", parent=self.root
            )
            self.inputs["age"].focus_set()
            return None
        if not 0 <= marks <= 100:
            messagebox.showwarning(
                "Invalid marks", "Marks must be between 0 and 100.", parent=self.root
            )
            self.inputs["marks"].focus_set()
            return None

        email = values["email"]
        if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            messagebox.showwarning(
                "Invalid email", "Please enter a valid email address.", parent=self.root
            )
            self.inputs["email"].focus_set()
            return None

        phone = values["phone"]
        if phone and not re.fullmatch(r"[0-9+\-\s()]{7,20}", phone):
            messagebox.showwarning(
                "Invalid phone",
                "Enter a phone number containing 7–20 valid characters.",
                parent=self.root,
            )
            self.inputs["phone"].focus_set()
            return None

        return {
            "name": values["name"],
            "age": age,
            "gender": values["gender"],
            "course": values["course"],
            "email": email,
            "phone": phone,
            "marks": marks,
            "photo": self.photo_path,
            "father_name": values["father_name"],
            "father_occupation": values["father_occupation"],
            "mother_name": values["mother_name"],
            "mother_occupation": values["mother_occupation"],
        }

    def _save_to_disk(self) -> bool:
        if self.database_error:
            messagebox.showerror(
                "Database is read-only",
                f"Fix the database file before saving changes:\n{DATA_FILE}",
                parent=self.root,
            )
            return False
        try:
            save_students(self.students)
            return True
        except (OSError, TypeError, ValueError) as exc:
            messagebox.showerror(
                "Save failed", f"Could not save records:\n{exc}", parent=self.root
            )
            return False

    def save_new_record(self):
        if self.current_id:
            messagebox.showinfo(
                "Record selected",
                "This is an existing record. Use Update, or Reset Form to start a new registration.",
                parent=self.root,
            )
            return
        record = self._read_form()
        if record is None:
            return
        student_id = next_student_id(self.students)
        self.students[student_id] = record
        if not self._save_to_disk():
            self.students.pop(student_id, None)
            return
        self.refresh_table()
        self.reset_form(keep_status=True)
        self.status_var.set(f"{student_id} registered successfully.")
        self.show_records()

    def update_record(self):
        if not self.current_id or self.current_id not in self.students:
            messagebox.showinfo(
                "Select a record",
                "Select a student from the directory, then edit the form and press Update.",
                parent=self.root,
            )
            return
        record = self._read_form()
        if record is None:
            return
        student_id = self.current_id
        previous = self.students[student_id].copy()
        self.students[student_id] = record
        if not self._save_to_disk():
            self.students[student_id] = previous
            return
        self.refresh_table()
        self.status_var.set(f"{student_id} updated successfully.")
        self.show_records()

    def delete_record(self):
        student_id = self.current_id
        if not student_id:
            selection = self.table.selection()
            student_id = selection[0] if selection else None
        if not student_id or student_id not in self.students:
            messagebox.showinfo(
                "Select a record",
                "Select a student from the directory before deleting.",
                parent=self.root,
            )
            return

        name = self.students[student_id]["name"]
        if not messagebox.askyesno(
            "Confirm deletion",
            f"Delete {name} ({student_id}) permanently?\n\nThis action cannot be undone.",
            parent=self.root,
        ):
            return

        removed = self.students.pop(student_id)
        if not self._save_to_disk():
            self.students[student_id] = removed
            return
        self.refresh_table()
        self.reset_form(keep_status=True)
        self.status_var.set(f"{student_id} deleted successfully.")
        self.show_records()

    def reset_form(self, keep_status=False):
        for widget in self.inputs.values():
            if isinstance(widget, ttk.Combobox):
                widget.set("")
            else:
                widget.delete(0, "end")
        self.photo_path = ""
        self._show_photo()
        self.grade_value.config(text="Grade: —", fg=COLORS["white"])
        self.result_value.config(text="Result: —", fg=COLORS["white"])
        if hasattr(self, "table"):
            selection = self.table.selection()
            if selection:
                self.table.selection_remove(selection)
        self.set_new_mode()
        self.inputs["name"].focus_set()
        if not keep_status:
            self.status_var.set("Form cleared. Ready for a new registration.")

    def load_selected(self):
        selection = self.table.selection()
        if not selection:
            return
        student_id = selection[0]
        record = self.students.get(student_id)
        if not record:
            return

        self.current_id = student_id
        self._loading_form = True
        for key, widget in self.inputs.items():
            value = record.get(key, "")
            if isinstance(widget, ttk.Combobox):
                widget.set(value if value else "")
            else:
                widget.delete(0, "end")
                if value not in ("", None):
                    widget.insert(0, str(value))
        self._loading_form = False

        self.photo_path = record.get("photo", "")
        self._show_photo(self.photo_path)
        self._preview_result()
        self.set_edit_mode()
        self.status_var.set(
            f"{student_id} loaded — edit the fields and press Update, or Delete to remove it."
        )

    def _on_table_select(self, _event=None):
        if not self._loading_form:
            self.load_selected()

    def _select_row(self, student_id, load=False):
        if self.table.exists(student_id):
            self.table.selection_set(student_id)
            self.table.focus(student_id)
            self.table.see(student_id)
            if load:
                self.load_selected()

    def _preview_result(self, _event=None):
        try:
            marks = float(self.inputs["marks"].get().strip())
        except (ValueError, AttributeError):
            self.grade_value.config(text="Grade: —", fg=COLORS["white"])
            self.result_value.config(text="Result: —", fg=COLORS["white"])
            return
        if not 0 <= marks <= 100:
            self.grade_value.config(text="Grade: —", fg=COLORS["white"])
            self.result_value.config(text="Result: Check marks", fg=COLORS["gold"])
            return
        passed = marks >= 50
        self.grade_value.config(text=f"Grade: {grade_for(marks)}", fg=COLORS["white"])
        self.result_value.config(
            text=f"Result: {'PASS' if passed else 'FAIL'}",
            fg="#72E0AE" if passed else "#FF9AA1",
        )

    # ---------- profile image ----------
    def upload_photo(self):
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Select student photo",
            filetypes=[
                ("Tkinter-supported images", "*.png *.gif *.ppm *.pgm"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return
        try:
            image = tk.PhotoImage(file=path)
        except (tk.TclError, OSError):
            messagebox.showwarning(
                "Unsupported image",
                "For photo preview, choose PNG, GIF, PPM or PGM. "
                "Other formats require Pillow.",
                parent=self.root,
            )
            return
        self.photo_path = path
        self._show_photo(path, image)
        self.status_var.set("Photo selected. Save or Update the student to store its path.")

    def _show_photo(self, path=None, image=None):
        self.photo_image = None
        if image is None and path and Path(path).is_file():
            try:
                image = tk.PhotoImage(file=path)
            except (tk.TclError, OSError):
                image = None
        if image is not None:
            max_width, max_height = 108, 86
            factor = max(
                1,
                (image.width() + max_width - 1) // max_width,
                (image.height() + max_height - 1) // max_height,
            )
            image = image.subsample(factor, factor)
            self.photo_image = image
            self.photo_label.configure(image=image, text="")
            self.photo_hint.config(text=Path(path).name if path else "Photo selected")
        else:
            self.photo_label.configure(image="", text="●")
            self.photo_hint.config(
                text="No photo selected" if not path else "Photo unavailable"
            )

    # ---------- directory, filtering, sorting, stats ----------
    def refresh_table(self):
        if not hasattr(self, "table"):
            return
        query = self.search_var.get().strip().casefold()
        selected_course = self.course_var.get()
        for item in self.table.get_children():
            self.table.delete(item)

        visible = []
        for student_id, student in self.students.items():
            if selected_course != "All Courses" and student.get("course") != selected_course:
                continue
            searchable = (
                student_id,
                student.get("name", ""),
                student.get("course", ""),
                student.get("email", ""),
                student.get("phone", ""),
                student.get("gender", ""),
            )
            if query and not any(query in str(value).casefold() for value in searchable):
                continue
            visible.append((student_id, student))

        def sort_value(pair):
            student_id, student = pair
            value = student.get(self.sort_column, student_id)
            if isinstance(value, (int, float)):
                return value
            return str(value).casefold()

        visible.sort(key=sort_value, reverse=self.sort_reverse)
        for index, (student_id, student) in enumerate(visible):
            marks = float(student.get("marks", 0) or 0)
            tags = ["pass" if marks >= 50 else "fail"]
            if index % 2:
                tags.append("odd")
            self.table.insert(
                "",
                "end",
                iid=student_id,
                values=(
                    student_id,
                    student.get("name", ""),
                    student.get("course", ""),
                    student.get("age", ""),
                    student.get("gender", ""),
                    student.get("phone", ""),
                    f"{marks:g}%",
                    grade_for(marks),
                    "PASS" if marks >= 50 else "FAIL",
                ),
                tags=tuple(tags),
            )

        self.count_label.config(
            text=f"Showing {len(visible)} of {len(self.students)} records"
        )
        self._update_statistics()

    def _update_statistics(self):
        count = len(self.students)
        self.stat_total.config(text=str(count))
        if not count:
            self.stat_average.config(text="0.0%")
            self.stat_pass.config(text="0%")
            self.stat_topper.config(text="—")
            return
        average = sum(float(s.get("marks", 0) or 0) for s in self.students.values()) / count
        passed = sum(float(s.get("marks", 0) or 0) >= 50 for s in self.students.values())
        _student_id, topper = max(
            self.students.items(),
            key=lambda pair: float(pair[1].get("marks", 0) or 0),
        )
        self.stat_average.config(text=f"{average:.1f}%")
        self.stat_pass.config(text=f"{passed / count * 100:.0f}%")
        name = topper.get("name", "—")
        self.stat_topper.config(
            text=f"{name[:14]}{'…' if len(name) > 14 else ''} · {topper.get('marks', 0):g}%"
        )

    def sort_by(self, column):
        if self.sort_column == column:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_column = column
            self.sort_reverse = False
        self.refresh_table()

    def export_csv(self):
        if not self.students:
            messagebox.showinfo(
                "Nothing to export", "There are no student records to export.",
                parent=self.root,
            )
            return
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export student records",
            defaultextension=".csv",
            filetypes=[("CSV file", "*.csv")],
            initialfile="student_records.csv",
        )
        if not path:
            return
        headers = (
            "Student ID", "Full Name", "Age", "Gender", "Course",
            "Email", "Phone", "Marks", "Grade", "Result",
        )
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(headers)
                for student_id, student in sorted(self.students.items()):
                    marks = float(student.get("marks", 0) or 0)
                    writer.writerow(
                        (
                            student_id, student.get("name", ""), student.get("age", ""),
                            student.get("gender", ""), student.get("course", ""),
                            student.get("email", ""), student.get("phone", ""),
                            marks, grade_for(marks), "PASS" if marks >= 50 else "FAIL",
                        )
                    )
        except OSError as exc:
            messagebox.showerror("Export failed", str(exc), parent=self.root)
            return
        self.status_var.set(f"Exported {len(self.students)} student records.")
        messagebox.showinfo(
            "Export complete", f"Records exported successfully:\n{path}",
            parent=self.root,
        )

    # ---------- keyboard ----------
    def _bind_shortcuts(self):
        self.root.bind("<Control-s>", self._shortcut_save)
        self.root.bind("<Control-f>", lambda _e: self._focus_search())
        self.root.bind("<Control-e>", lambda _e: self.export_csv())
        self.root.bind("<Control-n>", lambda _e: self.reset_form())
        self.root.bind("<Control-u>", lambda _e: self.update_record())
        self.root.bind("<Escape>", lambda _e: self.reset_form())

        # Form order is deliberate; Enter advances and the final field saves.
        order = (
            "name", "age", "gender", "course", "email", "phone",
            "father_name", "father_occupation", "mother_name",
            "mother_occupation", "marks",
        )
        for index, key in enumerate(order):
            widget = self.inputs[key]
            next_action = (
                self.inputs[order[index + 1]].focus_set
                if index < len(order) - 1
                else self._submit_current_form
            )
            widget.bind(
                "<Return>",
                lambda _e, action=next_action: (action(), "break")[1],
            )
            if index:
                widget.bind(
                    "<Shift-Tab>",
                    lambda _e, previous=order[index - 1]:
                    (self.inputs[previous].focus_set(), "break")[1],
                )

        self.search_entry.bind(
            "<Return>",
            lambda _e: self._select_first_search_result(),
        )

    def _submit_current_form(self):
        if self.current_id:
            self.update_record()
        else:
            self.save_new_record()

    def _shortcut_save(self, _event=None):
        self._submit_current_form()
        return "break"

    def _focus_search(self):
        self.show_records()
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")
        return "break"

    def _select_first_search_result(self):
        children = self.table.get_children()
        if children:
            self._select_row(children[0], load=True)
        return "break"


def main():
    root = tk.Tk()
    app = CampusFlowApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
