"""Test Guard - Cheating Tracking & Alert System (Tkinter desktop app)."""
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import cv2
from PIL import Image, ImageTk

import config as C
import demo_seats
from database import AlertDB
from roster import read_roster, export_report
from detector import CheatingDetector
from icon import ensure_icon
from education import badge, study_art

APP_NAME = "Test Guard"
__author__ = "Samuel Nguyen"

# ---------- Theme ----------
BG, CARD, CARD2, BORDER = "#F1F5F8", "#FFFFFF", "#EAF0F5", "#CDDAE4"
TEXT, MUTED = "#193552", "#516981"
ACCENT, ACCENT_H = "#08796F", "#055F58"
DANGER, DANGER_H = "#BA4051", "#983447"
OK, WARN = "#067161", "#995702"
VIEW_BG = "#050a14"
FONT = "Helvetica Neue" if sys.platform == "darwin" else ("Segoe UI" if sys.platform == "win32" else "DejaVu Sans")


def fmt_time(sec):
    sec = max(0, int(sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


class App:
    def __init__(self, root):
        self.root = root
        root.title(APP_NAME)
        root.geometry(f"{min(1380, root.winfo_screenwidth() - 40)}x{min(820, root.winfo_screenheight() - 90)}")
        root.minsize(1120, 680)
        root.configure(bg=BG)
        self.icon_png, _ = ensure_icon()
        self._set_icon()

        self.db = AlertDB()
        self.active_demo = False
        self.active_session = next((r[0] for r in self.db.sessions()), 0)
        self.session = self.active_session if self.active_session or not self.db.list_alerts(-1) else -1
        self.detector = CheatingDetector()
        self.q = queue.Queue()
        self.stop_event = threading.Event()
        self.worker = None
        self.rows = {}
        self.toasts = []

        # canvas state
        self._frame = None
        self._photo = None
        self._canvas_title = "Start an exam review"
        self._canvas_sub = "Select a classroom video to track students and review activity."

        # run state
        self.mode = tk.StringVar(value="live")
        self.show_raw = tk.BooleanVar(value=False)
        self._run_mode = "live"
        self._t0 = 0.0
        self.alert_count = 0

        # playback state
        self.pb_cap = None
        self.pb_fps = 25.0
        self.pb_total = 0
        self.pb_idx = 0
        self.playing = False
        self.pb_ended = False
        self._tick_id = None
        self._prog_set = False

        self._build_style()
        self._build_ui()
        self.refresh_history()
        self._render()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(30, self.poll)

    # ------------------------------------------------------------------ style
    def _set_icon(self):
        try:
            self._icon_img = ImageTk.PhotoImage(Image.open(self.icon_png))
            self.root.iconphoto(True, self._icon_img)
            if sys.platform.startswith("win"):
                self.root.iconbitmap(str(self.icon_png.with_suffix(".ico")))
        except Exception as e:
            print("Icon error:", e)

    def _button_style(self, name, bg, hover, fg="white", pad=(12, 8), bold=True):
        s = self.style
        s.configure(name, background=bg, foreground=fg, borderwidth=0, focusthickness=0,
                    focuscolor=fg, bordercolor=bg, lightcolor=bg, darkcolor=bg, padding=pad,
                    font=(FONT, 10, "bold" if bold else "normal"))
        s.map(name,
              background=[("disabled", CARD2), ("active", hover)],
              bordercolor=[("disabled", CARD2), ("active", hover)],
              lightcolor=[("disabled", CARD2), ("active", hover)],
              darkcolor=[("disabled", CARD2), ("active", hover)],
              foreground=[("disabled", MUTED)])

    def _build_style(self):
        s = self.style = ttk.Style()
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=TEXT, font=(FONT, 10), borderwidth=0)
        s.configure("TFrame", background=BG)
        s.configure("Card.TFrame", background=CARD)
        s.configure("TLabel", background=BG, foreground=TEXT)
        s.configure("Card.TLabel", background=CARD, foreground=TEXT)
        s.configure("Muted.TLabel", background=CARD, foreground=MUTED, font=(FONT, 9))
        s.configure("Title.TLabel", background=CARD, font=(FONT, 17, "bold"))
        s.configure("Sub.TLabel", background=BG, foreground=MUTED, font=(FONT, 9))
        s.configure("H2.TLabel", background=CARD, font=(FONT, 12, "bold"))

        self._button_style("Accent.TButton", ACCENT, ACCENT_H)
        self._button_style("Danger.TButton", DANGER, DANGER_H)
        self._button_style("Ghost.TButton", CARD2, BORDER, fg=TEXT, pad=(10, 8), bold=False)

        s.configure("Seg.Toolbutton", background=CARD2, foreground=MUTED, padding=(14, 8),
                    borderwidth=0, focusthickness=0, font=(FONT, 10, "bold"))
        s.map("Seg.Toolbutton",
              background=[("disabled", CARD2), ("selected", ACCENT), ("active", BORDER)],
              foreground=[("disabled", MUTED), ("selected", "white"), ("active", TEXT)])

        s.configure("Card.TCheckbutton", background=CARD, foreground=TEXT, focuscolor=CARD)
        s.configure("Card.TCheckbutton", indicatorbackground=CARD2, indicatorforeground=TEXT)
        s.map("Card.TCheckbutton", background=[("active", CARD)], indicatorcolor=[("selected", ACCENT)],
              indicatorbackground=[("selected", ACCENT)])

        s.configure("Accent.Horizontal.TProgressbar", troughcolor=CARD2, background=ACCENT,
                    bordercolor=CARD, lightcolor=ACCENT, darkcolor=ACCENT, thickness=8)
        s.configure("Seek.Horizontal.TScale", background=ACCENT, troughcolor=CARD2,
                    bordercolor=CARD, lightcolor=ACCENT, darkcolor=ACCENT, sliderthickness=14)
        s.map("Seek.Horizontal.TScale",
              background=[("disabled", BORDER), ("active", ACCENT_H)],
              lightcolor=[("disabled", BORDER)], darkcolor=[("disabled", BORDER)])

        s.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT,
                    rowheight=32, borderwidth=0, font=(FONT, 10))
        s.configure("Treeview.Heading", background=CARD2, foreground=MUTED, relief="flat",
                    font=(FONT, 9, "bold"), padding=(6, 7))
        s.map("Treeview", background=[("selected", ACCENT)], foreground=[("selected", "white")])
        s.map("Treeview.Heading", background=[("active", BORDER)])
        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

        s.configure("Vertical.TScrollbar", background=CARD2, troughcolor=CARD, bordercolor=CARD,
                    arrowcolor=MUTED, lightcolor=CARD2, darkcolor=CARD2, gripcount=0)
        s.map("Vertical.TScrollbar", background=[("active", BORDER)])
        s.configure("Horizontal.TScrollbar", background=CARD2, troughcolor=CARD, bordercolor=CARD,
                    arrowcolor=MUTED, lightcolor=CARD2, darkcolor=CARD2, gripcount=0)
        s.map("Horizontal.TScrollbar", background=[("active", BORDER)])

        s.configure("TCombobox", fieldbackground=CARD2, background=CARD2, foreground=TEXT,
                    arrowcolor=TEXT, bordercolor=CARD2, lightcolor=CARD2, darkcolor=CARD2,
                    selectbackground=CARD2, selectforeground=TEXT, padding=4)
        s.map("TCombobox", fieldbackground=[("readonly", CARD2)], foreground=[("readonly", TEXT)])
        self.root.option_add("*TCombobox*Listbox.background", CARD2)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)

    # --------------------------------------------------------------------- UI
    def _build_ui(self):
        root = self.root

        # ----- header
        hdr = ttk.Frame(root, padding=(22, 13, 22, 12), style="Card.TFrame")
        hdr.pack(fill="x")
        logo = Image.open(self.icon_png).resize((44, 44), Image.LANCZOS)
        self._logo = ImageTk.PhotoImage(logo)
        ttk.Label(hdr, image=self._logo, style="Card.TLabel").pack(side="left")
        tf = ttk.Frame(hdr, style="Card.TFrame")
        tf.pack(side="left", padx=14)
        ttk.Label(tf, text=APP_NAME, style="Title.TLabel").pack(anchor="w")
        ttk.Label(tf, text="Exam monitoring  /  Seat review", style="Muted.TLabel").pack(anchor="w")
        self.pill = tk.Label(hdr, text="●  Ready", bg="#E2F6F0", fg=ACCENT, font=(FONT, 10, "bold"), padx=16, pady=7)
        self.pill.pack(side="right")
        ttk.Label(hdr, text=f"v1.2.1   •   Author/Developer: {__author__}", style="Muted.TLabel").pack(
            side="right", padx=16
        )

        # ----- toolbar
        bar = ttk.Frame(root, style="Card.TFrame", padding=(14, 10))
        bar.pack(fill="x", padx=24, pady=(12, 0))
        self.btn_upload = ttk.Button(bar, text="Upload Video", style="Accent.TButton", command=self.upload_video)
        self.btn_upload.pack(side="left")
        self.btn_stop = ttk.Button(bar, text="Stop", style="Danger.TButton", command=self.stop, state="disabled")
        self.btn_stop.pack(side="left", padx=(8, 0))

        ttk.Label(bar, text="Review mode", style="Muted.TLabel").pack(side="left", padx=(28, 8))
        seg = ttk.Frame(bar, style="Card.TFrame")
        seg.pack(side="left")
        self.seg_buttons = [
            ttk.Radiobutton(seg, text="Live preview", value="live", variable=self.mode, style="Seg.Toolbutton"),
            ttk.Radiobutton(seg, text="Process first, then play", value="offline", variable=self.mode,
                            style="Seg.Toolbutton"),
        ]
        for b in self.seg_buttons:
            b.pack(side="left", padx=1)
        ttk.Checkbutton(bar, text="Show AI overlay", variable=self.show_raw,
                        style="Card.TCheckbutton").pack(side="right")

        # ----- body
        body = ttk.Frame(root)
        body.pack(fill="both", expand=True, padx=24, pady=14)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=0, minsize=548)
        body.rowconfigure(0, weight=1)

        left = ttk.Frame(body, style="Card.TFrame", padding=12)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew")
        self._build_left(left)
        self._build_right(right)

        # ----- status bar
        sb = tk.Frame(root, bg=CARD)
        sb.pack(fill="x", side="bottom")
        self.status = tk.StringVar(value="Ready")
        tk.Label(sb, textvariable=self.status, bg=CARD, fg=MUTED, font=(FONT, 9), anchor="w",
                 padx=16, pady=6).pack(side="left")
        tk.Label(sb, text=self.db.status, bg=CARD, fg=MUTED, font=(FONT, 9), padx=16).pack(side="right")

    def _build_left(self, left):
        heading = ttk.Frame(left, style="Card.TFrame")
        heading.pack(fill="x", pady=(0, 10))
        ttk.Label(heading, text="Exam video", style="H2.TLabel").pack(side="left")
        ttk.Label(heading, text="Classroom view", style="Muted.TLabel").pack(side="right")
        self.art = ImageTk.PhotoImage(study_art())
        self.canvas = tk.Canvas(left, bg=VIEW_BG, highlightthickness=0, width=1, height=1)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self._choose_video)
        self.canvas.bind("<Configure>", lambda e: self._render())

        # playback controls
        pb = ttk.Frame(left, style="Card.TFrame")
        pb.pack(fill="x", pady=(12, 0))
        self.btn_play = ttk.Button(pb, text="▶  Play", style="Ghost.TButton", width=8,
                                   command=self.toggle_play, state="disabled")
        self.btn_play.pack(side="left")
        self.seek = ttk.Scale(pb, from_=0, to=1, orient="horizontal", style="Seek.Horizontal.TScale",
                              command=self._on_seek)
        self.seek.pack(side="left", fill="x", expand=True, padx=14)
        self.seek.state(["disabled"])
        self.time_lbl = ttk.Label(pb, text="00:00 / 00:00", style="Muted.TLabel")
        self.time_lbl.pack(side="left")
        self.speed = ttk.Combobox(pb, values=["0.5x", "1x", "1.5x", "2x"], width=5, state="readonly")
        self.speed.set("1x")
        self.speed.pack(side="left", padx=(12, 0))

        # processing progress
        pr = ttk.Frame(left, style="Card.TFrame")
        pr.pack(fill="x", pady=(14, 0))
        top = ttk.Frame(pr, style="Card.TFrame")
        top.pack(fill="x")
        self.phase_lbl = ttk.Label(top, text="No video loaded", style="Muted.TLabel")
        self.phase_lbl.pack(side="left")
        self.pct_lbl = ttk.Label(top, text="", style="Card.TLabel", font=(FONT, 10, "bold"))
        self.pct_lbl.pack(side="right")
        self.progress = ttk.Progressbar(pr, mode="determinate", style="Accent.Horizontal.TProgressbar")
        self.progress.pack(fill="x", pady=(6, 0))

    def _stat_card(self, parent, col, caption, color):
        tint = ("#DDF5EE", "#FDE8EB", "#FFF0D5")[col]
        f = tk.Frame(parent, bg=tint, padx=12, pady=10)
        f.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 10, 0))
        parent.columnconfigure(col, weight=1, uniform="stat")
        line = tk.Frame(f, bg=tint)
        line.pack(fill="x")
        symbol = tk.Label(line, bg=tint)
        symbol.image = ImageTk.PhotoImage(badge(col, color))
        symbol.configure(image=symbol.image)
        symbol.pack(side="right")
        val = tk.Label(line, text="0", bg=tint, fg=color, font=(FONT, 21, "bold"))
        val.pack(side="left")
        tk.Label(f, text=caption, bg=tint, fg=TEXT, font=(FONT, 9), anchor="w").pack(fill="x")
        return val

    def _build_right(self, right):
        stats = ttk.Frame(right)
        stats.pack(fill="x")
        self.stat_students = self._stat_card(stats, 0, "Visible in frame", ACCENT)
        self.stat_flagged = self._stat_card(stats, 1, "Flagged now", DANGER)
        self.stat_alerts = self._stat_card(stats, 2, "Video alerts", WARN)

        self._build_roster(right)
        self.history_panel = card = ttk.Frame(right, style="Card.TFrame", padding=14)
        card.pack(fill="both", expand=True, pady=(12, 0))
        head = ttk.Frame(card, style="Card.TFrame")
        head.pack(fill="x", pady=(0, 10))
        ttk.Label(head, text="Events for review", style="H2.TLabel").pack(side="left")
        self.hist_count = ttk.Label(head, text="", style="Muted.TLabel")
        self.hist_count.pack(side="right")

        wrap = ttk.Frame(card, style="Card.TFrame")
        wrap.pack(fill="both", expand=True)
        cols = ("id", "time", "student", "behavior", "conf", "vt")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse", height=3)
        for c, t, w in [("id", "#", 38), ("time", "Date / Time", 132), ("student", "Student / ID", 155),
                        ("behavior", "Behavior", 96), ("conf", "Conf.", 52), ("vt", "Video", 56)]:
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="center", stretch=(c == "student"))
        sc = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sc.set)
        horizontal = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree.xview)
        self.tree.configure(xscrollcommand=horizontal.set)
        horizontal.pack(side="bottom", fill="x")
        self.tree.pack(side="left", fill="both", expand=True)
        sc.pack(side="right", fill="y")
        self.empty = tk.Label(wrap, text="No events to review", bg=CARD, fg=MUTED,
                              font=(FONT, 11, "bold"), compound="top", pady=8)
        self.empty.image = ImageTk.PhotoImage(badge(3, ACCENT))
        self.empty.configure(image=self.empty.image)
        self.tree.tag_configure("odd", background=CARD2)
        self.tree.bind("<Double-1>", lambda e: self.view_screenshot())

        btns = ttk.Frame(card, style="Card.TFrame")
        btns.pack(fill="x", pady=(12, 0))
        ttk.Button(btns, text="View Screenshot", style="Accent.TButton", command=self.view_screenshot).pack(side="left")
        ttk.Button(btns, text="Open Folder", style="Ghost.TButton", command=self.open_folder).pack(side="left", padx=8)
        ttk.Button(btns, text="Refresh", style="Ghost.TButton", command=self.refresh_history).pack(side="left")

        self.show_panel(False)

    def _build_roster(self, right):
        selector = ttk.Frame(right)
        selector.pack(fill="x", pady=(10, 0))
        self.session_box = ttk.Combobox(selector, state="readonly", width=24)
        self.session_box.pack(side="left", fill="x", expand=True)
        self.session_box.bind("<<ComboboxSelected>>", self.select_session)
        self._button_style("Small.TButton", CARD, BORDER, fg=TEXT, pad=(10, 6), bold=False)
        ttk.Button(selector, text="Export Report", style="Small.TButton",
                   command=self.export_excel).pack(side="right", padx=(8, 0))

        bar = ttk.Frame(right)
        bar.pack(fill="x", pady=(8, 0))
        self.history_tab = ttk.Button(bar, text="Alert History", command=lambda: self.show_panel(False))
        self.history_tab.pack(side="left")
        self.student_tab = ttk.Button(bar, text="Student List", command=lambda: self.show_panel(True))
        self.student_tab.pack(side="left", padx=6)
        self._button_style("Tab.TButton", ACCENT, ACCENT_H, pad=(10, 6), bold=False)
        ttk.Button(bar, text="Import Students", style="Small.TButton",
                   command=self.import_students).pack(side="right")
        self.student_panel = panel = ttk.Frame(right, style="Card.TFrame", padding=12)
        self.student_hint = ttk.Label(panel, style="Muted.TLabel", wraplength=475)
        self.student_hint.pack(fill="x", pady=(0, 8))
        buttons = ttk.Frame(panel, style="Card.TFrame")
        buttons.pack(fill="x", side="bottom", pady=(8, 0))
        ttk.Button(buttons, text="Assign Student", style="Accent.TButton",
                   command=self.assign_student).pack(side="left")
        ttk.Button(buttons, text="Unassign", style="Ghost.TButton",
                   command=self.unassign).pack(side="left", padx=8)
        self.demo_button = ttk.Button(buttons, text="Auto-assign demo", style="Small.TButton",
                                      command=self.assign_demo)
        table = self.student_tree = ttk.Treeview(panel, columns=("code","name","seat","track","alerts"),
                                               show="headings", selectmode="browse", height=5)
        for col, title, width in zip(table["columns"], ["Code","Student","Seat","Track","Alerts"],
                                    [78,148,137,57,56]):
            table.heading(col, text=title)
            table.column(col, width=width, stretch=col in ("name","seat"))
        scroll = ttk.Scrollbar(panel, command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        table.pack(fill="both", expand=True)
        table.tag_configure("odd", background=CARD2)
        table.bind("<<TreeviewSelect>>", self._show_student_details)
        table.bind("<Double-1>", lambda e: self.assign_student())
        self.load_sessions()

    def _show_student_details(self, event=None):
        selected = self.student_tree.selection()
        if selected:
            values = self.student_tree.item(selected[0], "values")
            text = "   •   ".join(str(value) for value in values[:3] if value)
        else:
            text = self.roster_hint
        self.student_hint.configure(text=text)

    def load_sessions(self):
        self.sessions = {sid: f"#{sid}   {video}   ·   {started}" for sid, video, started in self.db.sessions()}
        self.sessions[0] = "Roster for next video"
        if self.db.list_alerts(-1):
            self.sessions[-1] = "Earlier alerts • version 1.0"
        self.session_box["values"] = list(self.sessions.values())
        self.session_box.current(list(self.sessions).index(self.session))
        self.refresh_students()

    def select_session(self, event):
        self.session = list(self.sessions)[self.session_box.current()]
        self.refresh_students()
        self.refresh_history()
        if self.session == -1:
            self.show_panel(False)

    def show_panel(self, students):
        self.history_panel.pack_forget()
        self.student_panel.pack_forget()
        (self.student_panel if students else self.history_panel).pack(fill="both", expand=True, pady=(8,0))
        self.history_tab.configure(style="Small.TButton" if students else "Tab.TButton")
        self.student_tab.configure(style="Tab.TButton" if students else "Small.TButton")

    def assign_demo(self):
        count = self.db.match_saved_demo(self.session)
        self.refresh_students()
        self.refresh_history()
        self.status.set(f"Demo 2.1  •  {count} seats assigned. Existing assignments preserved.")

    def refresh_students(self):
        tree = self.student_tree
        selected = tree.selection()
        tree.delete(*tree.get_children())
        students = self.db.students(self.session)
        self.student_tab.configure(text=f"Student List ({len(students)})")
        for n, s in enumerate(students):
            tree.insert("", "end", iid=s["code"], tags=("odd",) if n%2 else (),
                        values=(s["code"], s["name"], s["seat"], s["track"] or "—", s["alerts"]))
        if selected and tree.exists(selected[0]):
            tree.selection_set(selected[0])
        assigned = sum(s["track"] is not None for s in students)
        hint = f"{assigned} of {len(students)} assigned  •  Select a student and match the track by seat."
        if len(students) == 14 and assigned < 14 and self.db.match_saved_demo(self.session, preview=True):
            self.demo_button.pack(side="left")
            hint = f"{assigned}/14 assigned  •  Auto-assign demo fills empty seats only."
        else:
            self.demo_button.pack_forget()
        if assigned == 14 and demo_seats.matches((s["code"],s["name"],s["seat"]) for s in students):
            hint = "Demo 2.1  •  14/14 assigned by seat  •  Simulated names"
        if self.session == -1:
            hint = "Version 1.0 alerts have no session information. Select another session to assign students."
        elif not students:
            hint = "Import CSV or Excel (.xlsx) with Student ID, Name and optional Seat."
        elif not self.session:
            hint = "Ready for the next video. Upload a video to assign tracks."
        self.roster_hint = hint
        self._show_student_details()

    def import_students(self):
        path = filedialog.askopenfilename(title="Import Students", filetypes=[
            ("Student lists", "*.csv *.xlsx"), ("CSV", "*.csv"), ("Excel", "*.xlsx")])
        if not path:
            return
        try:
            students = read_roster(path)
            target = self.session if self.session >= 0 else 0
            if target:
                choice = messagebox.askyesnocancel("Import Students",
                    f"Apply {len(students)} students to {self.sessions[target]}?\n\n"
                    "Yes — replace this session’s roster and clear its assignments.\n"
                    "No — prepare a roster for the next upload only.")
                if choice is None:
                    return
                if not choice:
                    target = 0
            if not target and self.db.students(0) and not messagebox.askyesno(
                    "Import Students", "Replace the prepared roster for the next video?"):
                return
            self.db.replace_students(target, students)
            self.session = target
            self.load_sessions()
            self.refresh_history()
            self.show_panel(True)
            self.status.set(f"Imported {len(students)} students")
        except Exception as exc:
            messagebox.showerror("Import Students", str(exc))

    def selected_code(self):
        choice = self.student_tree.selection()
        if not choice:
            messagebox.showinfo("Student List", "Select a student first.")
            return None
        return choice[0]

    def set_track(self, code, track):
        self.db.assign(self.session, code, track)
        self.refresh_students()
        self.refresh_history()
        self.status.set(f"{code}  •  Track {track}" if track else f"{code} unassigned")

    def unassign(self):
        code = self.selected_code()
        if code:
            self.set_track(code, None)

    def assign_student(self):
        code = self.selected_code()
        if not code:
            return
        tracks = self.db.tracks(self.session)
        if not tracks:
            messagebox.showinfo("Assign Student", "Upload a video and wait for the first tracked person.")
            return
        students = self.db.students(self.session)
        student = next(s for s in students if s["code"] == code)
        taken = {s["track"]:s["code"] for s in students if s["track"] is not None}
        win = tk.Toplevel(self.root)
        win.title("Assign Student")
        win.configure(bg=CARD, padx=18, pady=18)
        win.transient(self.root)
        ttk.Label(win, text=f"{code}   {student['name']}", style="Title.TLabel").pack(anchor="w")
        ttk.Label(win, text=f"Seat: {student['seat'] or '—'}     •     {self.sessions[self.session]}",
                  style="Card.TLabel", wraplength=580).pack(anchor="w", pady=6)
        ttk.Label(win, text="First position in the video  •  Teal = available, blue = current, gray = assigned",
                  style="Muted.TLabel").pack(anchor="w")
        board = tk.Canvas(win, width=580, height=310, bg=CARD2, highlightthickness=0)
        board.pack(pady=10)
        for x in range(1,4):
            board.create_line(x*145, 0, x*145, 310, fill=CARD)
            board.create_line(0, x*77, 580, x*77, fill=CARD)
        options = {}
        for tid,x,y in tracks:
            owner = taken.get(tid)
            options[tid] = f"ID {tid}  •  x {x:.0%}, y {y:.0%}" + (f"  •  {owner}" if owner else "")
        combo = ttk.Combobox(win, state="readonly", width=38, values=list(options.values()))
        combo.pack(side="left")
        if student["track"] in options:
            combo.set(options[student["track"]])
        for tid,x,y in tracks:
            px, py = 24 + x*532, 18 + y*274
            color = "#285DB3" if taken.get(tid) == code else (MUTED if tid in taken else ACCENT)
            tag = f"track{tid}"
            board.create_oval(px-17,py-17,px+17,py+17,fill=color,outline="",tags=tag)
            board.create_text(px,py,text=str(tid),fill="white",tags=tag)
            board.tag_bind(tag, "<Button-1>", lambda e, t=tid: combo.set(options[t]))
        def save():
            if combo.current() < 0:
                messagebox.showinfo("Track", "Choose a numbered position or track ID.", parent=win)
                return
            tid = list(options)[combo.current()]
            if tid in taken and taken[tid] != code:
                messagebox.showerror("Track in use", f"Unassign {taken[tid]} first.", parent=win)
                return
            self.set_track(code, tid)
            win.destroy()
        ttk.Button(win, text="Save assignment", style="Accent.TButton", command=save).pack(side="right")
        win.grab_set()

    def export_excel(self):
        sid = self.session
        path = filedialog.asksaveasfilename(title="Export Report", defaultextension=".xlsx",
            initialfile=f"Test-Guard-{sid}.xlsx", filetypes=[("Excel", "*.xlsx")])
        if path:
            try:
                export_report(path, self.db.students(sid), self.db.list_alerts(sid), self.sessions[sid])
                self.status.set(f"Saved {Path(path).name}")
            except Exception as exc:
                messagebox.showerror("Export Report", str(exc))

    # ---------------------------------------------------------------- helpers
    def set_pill(self, text, color):
        self.pill.config(text=f"●  {text}", fg=color, bg=CARD2)

    def _choose_video(self, event):
        if self._frame is None and not self.btn_upload.instate(["disabled"]):
            self.btn_upload.invoke()

    def _render(self):
        c = self.canvas
        c.delete("all")
        w, h = max(c.winfo_width(), 2), max(c.winfo_height(), 2)
        if self._frame is not None:
            if c.cget("background") != VIEW_BG:
                c.configure(bg=VIEW_BG, cursor="")
            fh, fw = self._frame.shape[:2]
            s = min(w / fw, h / fh)
            nw, nh = max(1, int(fw * s)), max(1, int(fh * s))
            rgb = cv2.cvtColor(cv2.resize(self._frame, (nw, nh)), cv2.COLOR_BGR2RGB)
            self._photo = ImageTk.PhotoImage(Image.fromarray(rgb))
            c.create_image(w // 2, h // 2, image=self._photo)
        else:
            c.configure(bg="#E7F7F3", cursor="" if self.btn_upload.instate(["disabled"]) else "hand2")
            for x in range(12, w, 28):
                for y in range(12, h, 28):
                    c.create_oval(x,y,x+2,y+2,fill="#C8E7DF",outline="")
            mid = h // 2
            if h >= 265:
                c.create_image(w // 2, mid - 46, image=self.art)
                mid += 49
            c.create_text(w // 2, mid, text=self._canvas_title, fill=TEXT, font=(FONT, 17, "bold"))
            c.create_text(w // 2, mid + 24, anchor="n", text=self._canvas_sub, fill=MUTED,
                          font=(FONT, 10), width=max(w - 62, 200), justify="center")

    def _set_busy(self, busy):
        self.canvas.configure(cursor="" if busy or self._frame is not None else "hand2")
        self.btn_upload.config(state="disabled" if busy else "normal")
        self.btn_stop.config(state="normal" if busy else "disabled")
        for b in self.seg_buttons:
            b.config(state="disabled" if busy else "normal")

    # ------------------------------------------------------------ run / worker
    def upload_video(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A video is already being processed.")
            return
        path = filedialog.askopenfilename(
            title="Select exam video",
            filetypes=[("Video files", "*.mp4 *.avi *.mov *.mkv"), ("All files", "*.*")])
        if not path:
            return
        self.start_processing(path)

    def start_processing(self, path):
        self.close_playback()
        previous = max(0, self.session)
        self.active_demo = demo_seats.is_demo(path)
        if not self.active_demo and previous and self.db.students(0) and messagebox.askyesno(
                "Student List", "Use the prepared roster for this video instead of the selected session’s list?"):
            previous = 0
        self.session = self.active_session = self.db.start_session(Path(path).name, previous, demo=self.active_demo)
        self.load_sessions()
        self.refresh_history()
        self.stop_event = threading.Event()
        self._run_mode = self.mode.get()
        self._frame = None
        self.alert_count = 0
        self.stat_students.config(text="0")
        self.stat_flagged.config(text="0")
        self.stat_alerts.config(text="0")
        self.progress["value"] = 0
        self.pct_lbl.config(text="0%")
        self._t0 = time.time()
        self._set_busy(True)
        self.set_pill("Processing", WARN)
        if self._run_mode == "offline":
            self._canvas_title = "Processing video…  0%"
            self._canvas_sub = ("The whole video is analysed first. Alerts appear on the right as they are found, "
                                "then the annotated video plays automatically.")
        else:
            self._canvas_title = "Starting…"
            self._canvas_sub = "Loading models"
        self._render()
        self.worker = threading.Thread(target=self._work, args=(path, self.show_raw.get(), self._run_mode),
                                       daemon=True)
        self.worker.start()

    def stop(self):
        self.stop_event.set()
        self.status.set("Stopping…")

    def _save_tracks(self, tracks):
        if self.db.save_tracks(self.active_session, tracks, demo=self.active_demo):
            self.q.put(("assigned", self.active_session))

    def _work(self, path, raw, mode):
        try:
            self.q.put(("status", "Checking / downloading models…"))
            from download_models import ensure_models
            ensure_models(lambda m: self.q.put(("status", m)))
            self.q.put(("status", "Loading models…"))
            self.detector.load()
            self.q.put(("status", f"Processing: {os.path.basename(path)}"))
            C.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
            out = C.PROCESSED_DIR / f"{Path(path).stem}_processed_{datetime.now():%Y%m%d_%H%M%S}.mp4"
            saved = self.detector.run(
                path, lambda f, i, t, s: self._on_frame(f, i, t, s, mode),
                self._on_alert, self.stop_event, raw, str(out),
                on_tracks=self._save_tracks)
            self.q.put(("done", saved))
        except Exception as e:
            self.q.put(("error", str(e)))

    def _on_frame(self, frame, idx, total, stats, mode):
        if self.q.qsize() < 3:  # drop updates if the UI is slower than the model
            self.q.put(("frame", (frame if mode == "live" else None, idx, total, stats)))

    def _on_alert(self, info):
        info["session"] = self.active_session
        info["id"] = self.db.add_alert(**info)
        self.q.put(("alert", info))

    # ---------------------------------------------------------------- polling
    def poll(self):
        last = None
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "frame":
                    last = data
                elif kind == "assigned" and data == self.session:
                    self.refresh_students()
                    self.refresh_history()
                elif kind == "status":
                    self.status.set(data)
                elif kind == "alert":
                    self.on_alert_ui(data)
                elif kind == "done":
                    if last:
                        self.apply_progress(*last)
                        last = None
                    self.on_done(data)
                elif kind == "error":
                    self.set_pill("Error", DANGER)
                    self._set_busy(False)
                    self._canvas_title = "Something went wrong"
                    self._canvas_sub = data
                    self._frame = None
                    self._render()
                    self.status.set("Error")
                    messagebox.showerror("Error", data)
        except queue.Empty:
            pass
        if last:
            self.apply_progress(*last)
        self.root.after(30, self.poll)

    def apply_progress(self, frame, idx, total, stats):
        if frame is not None:
            self._frame = frame
            self._render()
        self.stat_students.config(text=str(stats["visible"]))
        self.stat_flagged.config(text=str(stats["flagged"]))
        if total:
            pct = 100.0 * idx / total
            self.progress["value"] = pct
            self.pct_lbl.config(text=f"{pct:.0f}%")
            el = max(time.time() - self._t0, 1e-6)
            eta = el * (total - idx) / max(idx, 1)
            self.phase_lbl.config(text=f"Analysing frame {idx}/{total}   •   {idx / el:.1f} fps   •   ETA {fmt_time(eta)}")
            if self._run_mode == "offline":
                self._canvas_title = f"Processing video…  {pct:.0f}%"
                self._render()

    def on_done(self, saved):
        stopped = self.stop_event.is_set()
        self._set_busy(False)
        if not stopped:
            self.progress["value"] = 100
            self.pct_lbl.config(text="100%")
        self.phase_lbl.config(text=f"{'Stopped' if stopped else 'Finished'} - {self.alert_count} alert(s) found")
        self.status.set("Stopped." if stopped else f"Finished. {self.alert_count} alert(s) found.")
        self.set_pill("Stopped" if stopped else "Done", MUTED if stopped else OK)
        if saved and os.path.exists(saved):
            self.load_playback(saved, autoplay=(self._run_mode == "offline" and not stopped))
        else:
            self._canvas_title = "Finished"
            self._canvas_sub = "No output video was produced."
            if self._run_mode == "offline":
                self._frame = None
                self._render()

    # --------------------------------------------------------------- playback
    def close_playback(self):
        self.playing = False
        if self._tick_id:
            self.root.after_cancel(self._tick_id)
            self._tick_id = None
        if self.pb_cap is not None:
            self.pb_cap.release()
            self.pb_cap = None
        self.btn_play.config(text="▶  Play", state="disabled")
        self.seek.state(["disabled"])
        self.time_lbl.config(text="00:00 / 00:00")

    def load_playback(self, path, autoplay):
        self.close_playback()
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            return
        self.pb_cap = cap
        self.pb_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        self.pb_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
        self.pb_idx = 0
        self.pb_ended = False
        self._prog_set = True
        self.seek.config(to=max(self.pb_total - 1, 1))
        self.seek.set(0)
        self._prog_set = False
        self.seek.state(["!disabled"])
        self.btn_play.config(state="normal", text="▶  Play result")
        self.time_lbl.config(text=f"00:00 / {fmt_time(self.pb_total / self.pb_fps)}")
        if autoplay:
            self.toggle_play()
        elif self._frame is None:
            self._show_pb_frame(0)

    def _show_pb_frame(self, idx):
        self.pb_cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = self.pb_cap.read()
        if ok:
            self.pb_idx = idx + 1
            self._frame = frame
            self._render()
            self._update_seek_ui()
        return ok

    def toggle_play(self):
        if self.pb_cap is None:
            return
        if self.playing:
            self.playing = False
            self.btn_play.config(text="▶  Play")
            self.set_pill("Paused", MUTED)
            return
        if self.pb_ended:
            self.pb_cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self.pb_idx = 0
            self.pb_ended = False
        elif self.pb_idx == 0:
            self.pb_cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        self.playing = True
        self.btn_play.config(text="⏸  Pause")
        self.set_pill("Playing", ACCENT)
        if self._tick_id:
            self.root.after_cancel(self._tick_id)
        self._tick()

    def _tick(self):
        self._tick_id = None
        if not self.playing or self.pb_cap is None:
            return
        t0 = time.time()
        ok, frame = self.pb_cap.read()
        if not ok:
            self.playing = False
            self.pb_ended = True
            self.btn_play.config(text="↻  Replay")
            self.set_pill("Done", OK)
            return
        self.pb_idx += 1
        self._frame = frame
        self._render()
        self._update_seek_ui()
        try:
            speed = float(self.speed.get().rstrip("x"))
        except ValueError:
            speed = 1.0
        delay = int(1000 / (self.pb_fps * speed) - (time.time() - t0) * 1000)
        self._tick_id = self.root.after(max(1, delay), self._tick)

    def _update_seek_ui(self):
        self._prog_set = True
        self.seek.set(self.pb_idx)
        self._prog_set = False
        self.time_lbl.config(text=f"{fmt_time(self.pb_idx / self.pb_fps)} / {fmt_time(self.pb_total / self.pb_fps)}")

    def _on_seek(self, value):
        if self._prog_set or self.pb_cap is None:
            return
        self.pb_ended = False
        self._show_pb_frame(int(float(value)))

    # ---------------------------------------------------------------- alerts
    def on_alert_ui(self, info):
        self.alert_count += 1
        self.stat_alerts.config(text=str(self.alert_count))
        self.refresh_history()
        self.refresh_students()
        self.show_toast(info)

    def show_toast(self, info):
        self.root.bell()
        self.toasts = [t for t in self.toasts if t.winfo_exists()][-2:]
        t = tk.Toplevel(self.root)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        t.configure(bg=DANGER)
        inner = tk.Frame(t, bg=CARD)
        inner.pack(fill="both", expand=True, padx=(6, 0))
        tk.Label(inner, text="⚠  Review video event", bg=CARD, fg=DANGER,
                 font=(FONT, 12, "bold"), anchor="w").pack(fill="x", padx=16, pady=(14, 6))
        name = next((r["name"] for r in self.db.students(info["session"])
                     if r["track"] == info["student_id"]), "Unassigned")
        lines = [f"Behavior: {info['behavior']} detected",
                 f"{name}  •  ID: {info['student_id']}   •   Confidence: {info['confidence']:.0%}",
                 f"Time: {info['clock']}"]
        for ln in lines:
            tk.Label(inner, text=ln, bg=CARD, fg=TEXT, font=(FONT, 10), anchor="w").pack(fill="x", padx=16)
        tk.Label(inner, text="✔  Screenshot saved successfully.", bg=CARD, fg=OK,
                 font=(FONT, 10, "bold"), anchor="w").pack(fill="x", padx=16, pady=(6, 14))
        t.update_idletasks()
        w, h = 380, t.winfo_reqheight()
        x = self.root.winfo_screenwidth() - w - 24
        y = self.root.winfo_screenheight() - (h + 12) * (len(self.toasts) + 1) - 60
        t.geometry(f"{w}x{h}+{x}+{y}")
        t.bind("<Button-1>", lambda e: t.destroy())
        inner.bind("<Button-1>", lambda e: t.destroy())
        t.after(6500, lambda: t.winfo_exists() and t.destroy())
        self.toasts.append(t)

    # --------------------------------------------------------------- history
    def refresh_history(self):
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        alerts = self.db.list_alerts(self.session)
        for n, r in enumerate(alerts):
            iid = self.tree.insert("", "end", tags=("odd",) if n % 2 else (), values=(
                r["id"], r["event_time"], f"{r['name'] or 'Unassigned'} · {r['student_id']}", r["behavior"],
                f"{r['confidence']:.2f}", r["video_time"] or "-"))
            self.rows[iid] = r
        self.hist_count.config(text=f"{len(alerts)} total")
        if alerts:
            self.empty.place_forget()
        else:
            self.empty.place(relx=.5, rely=.55, anchor="center")

    def _selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select an alert", "Please select an alert from the list first.")
            return None
        return self.rows[sel[0]]

    def view_screenshot(self):
        r = self._selected()
        if not r:
            return
        if not os.path.exists(r["screenshot_path"]):
            messagebox.showerror("Missing", "Screenshot file not found.")
            return
        win = tk.Toplevel(self.root)
        win.title(f"Alert #{r['id']}  -  {r['name'] or 'Unassigned'} · ID {r['student_id']}  -  {r['behavior']}")
        win.configure(bg=BG)
        img = Image.open(r["screenshot_path"])
        img.thumbnail((1100, 720))
        win._photo = ImageTk.PhotoImage(img)
        tk.Label(win, image=win._photo, bg=BG).pack(padx=16, pady=(16, 8))
        info = (f"{r['event_time']}   •   video time {r['video_time']}   •   "
                f"confidence {r['confidence']:.2f}   •   {r['video_name']}")
        tk.Label(win, text=info, bg=BG, fg=MUTED, font=(FONT, 10)).pack(pady=(0, 14))

    def open_folder(self):
        C.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        p = str(C.SCREENSHOTS_DIR)
        if sys.platform.startswith("win"):
            os.startfile(p)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", p])
        else:
            subprocess.Popen(["xdg-open", p])

    def on_close(self):
        self.stop_event.set()
        self.close_playback()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
