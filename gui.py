"""
Pet Clinic Appointment System: desktop interface (Tkinter).

How to run (from the pet.clinic folder):
    python gui.py
The terminal version keeps working:
    python clinic/main.py

This window only shows data and collects input. Every rule (required fields,
clashes, clinic hours, drug allergies, what may be deleted) is checked by the
existing Managers through validate() and can_delete(). This file never repeats
a rule; it only shows the Managers' messages next to the right field.

Keyboard: Ctrl+K search, Enter save, Esc cancel, Tab moves through each form.
"""

import contextlib
import io
import sys
import tkinter as tk
import tkinter.font as tkfont
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import messagebox, ttk

PROJECT_DIRECTORY = Path(__file__).resolve().parent
# main.py may sit next to this file or inside the clinic folder
sys.path.insert(0, str(PROJECT_DIRECTORY / "clinic"))

import main as core  # noqa: E402  create_managers() and load_all() set everything up
from clinic.managers import (  # noqa: E402  (main.py put the clinic package on the path)
    CLINIC_CLOSE, CLINIC_OPEN, DURATION_STEP, MAX_DURATION, MIN_DURATION, RECORD_TYPES, to_minutes,
)

APP_TITLE = "Pet Clinic"
READABLE_NAMES = {"Owner": "owner", "Pet": "pet", "Appointment": "appointment",
                  "MedicalRecord": "medical record", "Vet": "vet", "Room": "room"}
SEP = "  ·  "          # separates a readable label from the ID in pick lists: "Mochi (Cat)  ·  PT001"
FONT = "Segoe UI"      # Windows UI font; Thai text falls back to Leelawadee UI automatically

# ---------------------------------------------------------------------------
# Design tokens (see design/ui_design.html for the design system)
# ---------------------------------------------------------------------------
PALETTES = {
    "light": dict(
        bg="#f3f5f7", surface="#ffffff", raised="#f8fafb", text="#1c2530", muted="#5a6573",
        border="#d4dae0", sidebar="#0f3d3e", sidebar_text="#d9ecea", sidebar_active="#1b5c5d",
        primary="#0f766e", primary_hover="#0b5f58", on_primary="#ffffff",
        danger="#b42318", danger_bg="#fdeceb", warn="#7a4a00", warn_bg="#fff2d1",
        ok="#106237", ok_bg="#e3f4ea", info_bg="#e6f0fb", info="#1d4f91",
        grid="#eceff2", grid_hour="#c8d0d8", now="#d92d20", select="#cfe8e4",
        blocks=["#d5efe9", "#e0e6fb", "#fbe6d3", "#ecdff7", "#ddf1d4", "#f8dde5"],
    ),
    "dark": dict(
        bg="#10171e", surface="#17212b", raised="#1d2934", text="#e5ecf2", muted="#9aa6b2",
        border="#2d3b48", sidebar="#0a1e1f", sidebar_text="#cfe3e1", sidebar_active="#164849",
        primary="#2bb3a4", primary_hover="#41c7b8", on_primary="#062420",
        danger="#ff8c82", danger_bg="#3a1714", warn="#f4c66a", warn_bg="#382a0c",
        ok="#7fdca6", ok_bg="#11301f", info_bg="#16283d", info="#9cc3f5",
        grid="#1e2a35", grid_hour="#34444f", now="#ff6b5e", select="#1f4d49",
        blocks=["#1f4a44", "#2a3560", "#5a3c1f", "#47305a", "#2e4a24", "#5a2a37"],
    ),
}

# Which form field a Manager message belongs to (first match wins).
# Only used to place the message next to a field; the message text is shown unchanged.
FIELD_HINTS = [
    # Clashes are solved by choosing another time, so they sit next to the time list
    ("at that time", "time"),
    ("allergic", "details"), ("Pet ID", "pet_id"), ("Pet PT", "pet_id"), ("Vet ID", "vet_id"),
    ("Vet VT", "vet_id"), ("Room ID", "room_id"), ("Room RM", "room_id"), ("room name", "name"),
    ("A room with", "name"), ("Owner ID", "owner_id"), ("Invalid date", "date"),
    ("Invalid time", "time"), ("clinic hours", "time"), ("Duration", "duration"),
    ("phone", "phone"), ("pet's name", "name"), ("species", "species"), ("specialty", "specialty"),
    ("Type must", "record_type"), ("details", "details"), ("a name", "name"),
]


def field_for(message, keys):
    """Return the form field a validate() message is about, or None for a general message."""
    for hint, key in FIELD_HINTS:
        if hint in message and key in keys:
            return key
    return None


def ref_id(text):
    """Turn a pick-list label like "Mochi (Cat)  ·  PT001" back into its ID "PT001"."""
    return text.rsplit(SEP, 1)[-1].strip() if SEP in text else text.strip()


def nice_date(iso_text):
    """2026-12-01 -> Tue 1 Dec 2026 (falls back to the raw text if it is not a date)."""
    try:
        d = datetime.strptime(iso_text, "%Y-%m-%d")
        return f"{d:%a} {d.day} {d:%b %Y}"
    except ValueError:
        return iso_text


def minutes_to_text(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def fit_text(text, font, max_width):
    """Shorten text with "…" until it fits max_width pixels in the given font."""
    measure = tkfont.Font(font=font).measure
    if measure(text) <= max_width:
        return text
    while text and measure(text + "…") > max_width:
        text = text[:-1]
    return text.rstrip() + "…"


# ---------------------------------------------------------------------------
# Application shell
# ---------------------------------------------------------------------------
class App:
    """Main window: top bar with search, sidebar navigation, one page at a time, toasts."""

    PAGES = [("today", "Today"), ("appointments", "Appointments"), ("pets", "Pets"), ("owners", "Owners"),
             ("records", "Medical Records"), ("vets", "Vets"), ("rooms", "Rooms")]

    def __init__(self, root, managers, start_messages=""):
        self.root = root
        self.managers = managers
        (self.owners, self.pets, self.appointments,
         self.records, self.vets, self.rooms) = managers
        self.theme = "light"
        self.page_name = "today"
        self.page = None
        self.toast_job = None
        root.title(APP_TITLE)
        root.geometry("1280x860")
        root.minsize(1060, 680)
        self.style = ttk.Style(root)
        self.style.theme_use("clam")
        self.build()
        root.bind_all("<Control-k>", self.focus_search)
        root.bind_all("<Control-K>", self.focus_search)
        root.bind("<FocusIn>", self.on_focus)
        self.root.after(4000, self.poll_for_changes)
        if start_messages.strip():
            self.toast(start_messages.strip().splitlines()[0], "info")

    # ----- colours ------------------------------------------------------
    @property
    def c(self):
        return PALETTES[self.theme]

    def apply_style(self):
        c, s = self.c, self.style
        self.root.configure(bg=c["bg"])
        self.root.option_add("*TCombobox*Listbox.background", c["surface"])
        self.root.option_add("*TCombobox*Listbox.foreground", c["text"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", c["primary"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", c["on_primary"])
        self.root.option_add("*TCombobox*Listbox.font", (FONT, 10))
        s.configure(".", background=c["bg"], foreground=c["text"], font=(FONT, 10), bordercolor=c["border"],
                    focuscolor=c["primary"], lightcolor=c["surface"], darkcolor=c["border"])
        s.configure("TFrame", background=c["bg"])
        s.configure("Card.TFrame", background=c["surface"])
        s.configure("TLabel", background=c["bg"], foreground=c["text"])
        s.configure("Card.TLabel", background=c["surface"], foreground=c["text"])
        s.configure("Muted.TLabel", background=c["bg"], foreground=c["muted"])
        s.configure("CardMuted.TLabel", background=c["surface"], foreground=c["muted"])
        s.configure("Title.TLabel", background=c["bg"], foreground=c["text"], font=(FONT, 17, "bold"))
        s.configure("CardTitle.TLabel", background=c["surface"], foreground=c["text"], font=(FONT, 15, "bold"))
        s.configure("Section.TLabel", background=c["surface"], foreground=c["text"], font=(FONT, 11, "bold"))
        s.configure("Error.TLabel", background=c["surface"], foreground=c["danger"], font=(FONT, 9))
        s.configure("Help.TLabel", background=c["surface"], foreground=c["muted"], font=(FONT, 9))
        s.configure("TButton", background=c["raised"], foreground=c["text"], padding=(12, 6),
                    bordercolor=c["border"], relief="flat")
        s.map("TButton", background=[("active", c["grid"]), ("disabled", c["bg"])],
              foreground=[("disabled", c["muted"])])
        s.configure("Primary.TButton", background=c["primary"], foreground=c["on_primary"],
                    bordercolor=c["primary"], font=(FONT, 10, "bold"))
        s.map("Primary.TButton", background=[("active", c["primary_hover"]), ("disabled", c["border"])],
              foreground=[("disabled", c["muted"])])
        s.configure("Danger.TButton", background=c["surface"], foreground=c["danger"], bordercolor=c["danger"])
        s.map("Danger.TButton", background=[("active", c["danger_bg"])])
        s.configure("TEntry", fieldbackground=c["surface"], foreground=c["text"], insertcolor=c["text"],
                    bordercolor=c["border"], padding=5)
        s.map("TEntry", bordercolor=[("focus", c["primary"])])
        s.configure("TCombobox", fieldbackground=c["surface"], background=c["raised"], foreground=c["text"],
                    arrowcolor=c["text"], padding=4)
        s.map("TCombobox", fieldbackground=[("readonly", c["surface"])], foreground=[("readonly", c["text"])],
              bordercolor=[("focus", c["primary"])])
        s.configure("Treeview", background=c["surface"], fieldbackground=c["surface"], foreground=c["text"],
                    rowheight=28, bordercolor=c["border"], font=(FONT, 10))
        s.map("Treeview", background=[("selected", c["select"])], foreground=[("selected", c["text"])])
        s.configure("Treeview.Heading", background=c["raised"], foreground=c["muted"], relief="flat",
                    font=(FONT, 9, "bold"), padding=(8, 6))
        s.map("Treeview.Heading", background=[("active", c["grid"])])
        s.configure("TRadiobutton", background=c["bg"], foreground=c["text"])
        s.configure("Card.TRadiobutton", background=c["surface"], foreground=c["text"])
        for orient in ("Vertical", "Horizontal"):
            s.configure(f"{orient}.TScrollbar", background=c["border"], troughcolor=c["surface"],
                        bordercolor=c["surface"], lightcolor=c["border"], darkcolor=c["border"], arrowcolor=c["muted"])

    # ----- layout ---------------------------------------------------------
    def build(self):
        for child in self.root.winfo_children():
            if not isinstance(child, tk.Toplevel):
                child.destroy()
        self.apply_style()
        c = self.c

        self.sidebar = tk.Frame(self.root, bg=c["sidebar"], width=250)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        tk.Label(self.sidebar, text="🐾  Pet Clinic", bg=c["sidebar"], fg="#ffffff",
                 font=(FONT, 15, "bold"), anchor="w", padx=20, pady=22).pack(fill="x")
        self.nav_buttons = {}
        for name, label in self.PAGES:
            button = tk.Label(self.sidebar, text=label, bg=c["sidebar"], fg=c["sidebar_text"], font=(FONT, 11),
                              anchor="w", padx=22, pady=9, cursor="hand2", takefocus=1)
            button.pack(fill="x")
            button.bind("<Button-1>", lambda e, n=name: self.show_page(n))
            button.bind("<Return>", lambda e, n=name: self.show_page(n))
            self.nav_buttons[name] = button
        tk.Label(self.sidebar, text="Ctrl+K  search\nEnter  save   ·   Esc  cancel", bg=c["sidebar"],
                 fg=c["sidebar_text"], font=(FONT, 8), justify="left", anchor="w", padx=22).pack(side="bottom", fill="x", pady=16)

        right = ttk.Frame(self.root)
        right.pack(side="left", fill="both", expand=True)
        top = tk.Frame(right, bg=c["surface"], highlightthickness=1, highlightbackground=c["border"])
        top.pack(fill="x")
        search_box = tk.Frame(top, bg=c["surface"])
        search_box.pack(side="left", padx=20, pady=12)
        tk.Label(search_box, text="🔍", bg=c["surface"], fg=c["muted"], font=(FONT, 11)).pack(side="left")
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(search_box, textvariable=self.search_var, width=40, font=(FONT, 10))
        self.search_entry.pack(side="left", padx=(6, 6))
        self.search_entry.bind("<Return>", lambda e: self.global_search(self.search_var.get()))
        ttk.Label(search_box, text="Search by name, phone or ID   (Ctrl+K, then Enter)",
                  style="CardMuted.TLabel").pack(side="left", padx=6)
        ttk.Button(top, text="☾  Dark" if self.theme == "light" else "☀  Light",
                   command=self.toggle_theme).pack(side="right", padx=20)

        self.content = ttk.Frame(right, padding=(24, 18, 24, 18))
        self.content.pack(fill="both", expand=True)

        self.toast_label = tk.Label(self.root, font=(FONT, 10, "bold"), padx=16, pady=10)
        self.show_page(self.page_name)

    def toggle_theme(self):
        self.theme = "dark" if self.theme == "light" else "light"
        self.build()

    def show_page(self, name):
        self.page_name = name
        self.refresh_data()
        for page_name, button in self.nav_buttons.items():
            active = page_name == name
            button.configure(bg=self.c["sidebar_active"] if active else self.c["sidebar"],
                             fg="#ffffff" if active else self.c["sidebar_text"],
                             font=(FONT, 11, "bold" if active else "normal"))
        for child in self.content.winfo_children():
            child.destroy()
        page_class = {"today": TodayPage, "appointments": AppointmentsPage, "pets": PetsPage,
                      "owners": OwnersPage, "records": RecordsPage, "vets": VetsPage, "rooms": RoomsPage}[name]
        self.page = page_class(self.content, self)
        self.page.pack(fill="both", expand=True)

    def rerender(self):
        """Redraw the current page with the latest data, keeping its state where possible."""
        if self.page is not None and self.page.winfo_exists():
            self.page.render()

    # ----- data freshness -------------------------------------------------
    def refresh_data(self):
        """Load any file another user saved. Returns True if something changed."""
        changed = False
        for manager in self.managers:
            if manager.csv_handler.changed_on_disk():
                changed = True
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    ok = manager.load()
                if not ok:
                    messagebox.showerror("Data could not be reloaded",
                                         f"{out.getvalue().strip()}\n\nPlease fix the file and restart the program.")
        return changed

    def on_focus(self, event):
        if event.widget is self.root and self.refresh_data():
            self.rerender()

    def poll_for_changes(self):
        """Every few seconds, show changes saved by other users (skipped while a dialog is open)."""
        try:
            if self.root.grab_current() is None and self.refresh_data():
                self.rerender()
                self.toast("Updated with changes saved by another user.", "info")
        finally:
            self.root.after(4000, self.poll_for_changes)

    # ----- saving ---------------------------------------------------------
    def save(self, manager, action):
        """Run add/update/delete through the Manager and handle every outcome.

        Returns "saved", "conflict", "locked" or "cancelled". On "conflict" the
        latest data has already been loaded; the caller keeps the user's input.
        """
        while True:
            if action():
                return "saved"
            reason = manager.csv_handler.last_error
            if reason == "busy":
                # write_all() already waited a few seconds for the other user
                if messagebox.askretrycancel("Another user is saving",
                                             "Another user is saving this data right now.\nTry again?"):
                    continue
                return "cancelled"
            if reason == "conflict":
                for m in self.managers:
                    with contextlib.redirect_stdout(io.StringIO()):
                        m.load()
                return "conflict"
            messagebox.showerror("Could not save",
                                 f"{manager.csv_handler.file_path.name} cannot be written.\n"
                                 "It is probably open in Excel. Close it and try again.")
            return "locked"

    def delete_record(self, manager, item_id, parent=None):
        """Delete after can_delete() and an explicit confirmation naming the record."""
        item = manager.find_by_id(item_id)
        if item is None:
            return False
        allowed, reason = manager.can_delete(item_id)
        if not allowed:
            if messagebox.askyesno("Cannot delete", f"{item}\n\n{reason}\n\nShow the related records?",
                                   icon="warning", parent=parent or self.root):
                self.global_search(item_id)
            return False
        if not messagebox.askyesno("Delete record", f"Delete this record?\n\n{item}\n\nThis cannot be undone.",
                                   icon="warning", parent=parent or self.root):
            return False
        outcome = self.save(manager, lambda: manager.delete(item_id))
        if outcome == "saved":
            self.toast(f"Deleted {item_id}.")
            self.rerender()
            return True
        if outcome == "conflict":
            messagebox.showinfo("Data changed", "Another user changed this data. The latest data is now shown; "
                                "please check and try again.", parent=parent or self.root)
            self.rerender()
        return False

    # ----- feedback -------------------------------------------------------
    def toast(self, text, kind="ok"):
        colours = {"ok": ("ok_bg", "ok"), "info": ("info_bg", "info"), "warn": ("warn_bg", "warn")}[kind]
        icon = {"ok": "✓", "info": "ℹ", "warn": "⚠"}[kind]
        self.toast_label.configure(text=f"{icon}  {text}", bg=self.c[colours[0]], fg=self.c[colours[1]])
        self.toast_label.place(relx=1.0, rely=1.0, x=-24, y=-24, anchor="se")
        self.toast_label.lift()
        if self.toast_job:
            self.root.after_cancel(self.toast_job)
        # Look the label up when the timer fires: switching theme rebuilds it
        self.toast_job = self.root.after(3500, lambda: self.toast_label.place_forget())

    # ----- search ---------------------------------------------------------
    def focus_search(self, event=None):
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")
        return "break"

    def global_search(self, keyword):
        keyword = keyword.strip()
        if keyword:
            SearchResults(self, keyword)

    # ----- pick lists for forms -------------------------------------------
    def pet_label(self, pet):
        owner = self.owners.find_by_id(pet.owner_id)
        owner_name = owner.name if owner else "unknown owner"
        return f"{pet.name} ({pet.species}), owner {owner_name}{SEP}{pet.pet_id}"

    def choices(self, kind):
        if kind == "pets":
            return [self.pet_label(p) for p in self.pets.items]
        if kind == "owners":
            return [f"{o.name}, {o.phone}{SEP}{o.owner_id}" for o in self.owners.items]
        if kind == "vets":
            return [f"Dr. {v.name} ({v.specialty}){SEP}{v.vet_id}" for v in self.vets.items]
        if kind == "rooms":
            return [f"{r.name}{SEP}{r.room_id}" for r in self.rooms.items]
        return []

    def label_for(self, kind, item_id):
        for label in self.choices(kind):
            if ref_id(label) == item_id:
                return label
        return item_id

    def open_pet(self, pet_id):
        if self.pets.find_by_id(pet_id):
            PetProfile(self, pet_id)


# ---------------------------------------------------------------------------
# Forms
# ---------------------------------------------------------------------------
class FormDialog(tk.Toplevel):
    """A modal form. Fields come from FIELDS; validate() decides what is valid.

    Each field: (key, label, kind, extra). kind is "entry", "pick" (searchable
    list of records, extra = which list) or "select" (fixed list, extra = values).
    """

    FIELDS = []
    WIDTH = 560

    def __init__(self, app, manager, item_id=None, preset=None, title=None):
        super().__init__(app.root)
        self.app, self.manager, self.item_id = app, manager, item_id
        self.current = manager.find_by_id(item_id) if item_id else None
        self.preset = preset or {}
        self.vars, self.widgets, self.error_labels = {}, {}, {}
        c = app.c
        self.configure(bg=c["surface"], padx=26, pady=20)
        self.title(title or (f"Edit {item_id}" if item_id else
                             f"New {READABLE_NAMES.get(manager.item_class.__name__, manager.item_class.__name__)}"))
        self.transient(app.root)
        self.resizable(False, False)

        kind = READABLE_NAMES.get(manager.item_class.__name__, manager.item_class.__name__.lower())
        heading = title or (f"Edit {kind} {item_id}" if item_id else f"New {kind}")
        ttk.Label(self, text=heading, style="CardTitle.TLabel").pack(anchor="w")
        self.banner = tk.Label(self, bg=c["danger_bg"], fg=c["danger"], font=(FONT, 10), justify="left",
                               anchor="w", padx=12, pady=8, wraplength=self.WIDTH - 40)
        self.body = ttk.Frame(self, style="Card.TFrame")
        self.body.pack(fill="both", expand=True, pady=(14, 6))
        self.build_fields()

        buttons = ttk.Frame(self, style="Card.TFrame")
        buttons.pack(fill="x", pady=(14, 0))
        self.save_button = ttk.Button(buttons, text="Save", style="Primary.TButton", command=self.on_save)
        self.save_button.pack(side="right")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=8)
        self.bind("<Return>", lambda e: self.on_save() if not isinstance(e.widget, tk.Listbox) else None)
        self.bind("<Escape>", lambda e: self.destroy())

        self.after_build()
        self.update_idletasks()
        x = app.root.winfo_rootx() + (app.root.winfo_width() - self.winfo_width()) // 2
        y = app.root.winfo_rooty() + max(40, (app.root.winfo_height() - self.winfo_height()) // 3)
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        try:
            # Modal: the main window waits until this form is closed
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass
        first = next(iter(self.widgets.values()), None)
        if first is not None:
            first.focus_set()

    # ----- building ---------------------------------------------------------
    def initial_value(self, key):
        if key in self.preset:
            return self.preset[key]
        if self.current is not None:
            return self.current.to_row().get(key, "")
        return ""

    def build_fields(self):
        for key, label, kind, extra in self.FIELDS:
            self.add_field(key, label, kind, extra)

    def add_field(self, key, label, kind="entry", extra=None, help_text="", parent=None):
        parent = parent or self.body
        box = ttk.Frame(parent, style="Card.TFrame")
        box.pack(fill="x", pady=5)
        ttk.Label(box, text=label, style="Card.TLabel", font=(FONT, 10, "bold")).pack(anchor="w")
        value = self.initial_value(key)
        var = tk.StringVar()
        if kind == "pick":
            all_values = self.app.choices(extra)
            widget = ttk.Combobox(box, textvariable=var, values=all_values, width=60)
            var.set(self.app.label_for(extra, value) if value else "")

            def narrow(event, w=widget, v=var, everything=all_values):
                # Type part of a name, phone or ID to narrow the list
                if event.keysym in ("Up", "Down", "Return", "Escape", "Tab"):
                    return
                text = v.get().lower()
                w["values"] = [x for x in everything if text in x.lower()] or everything
            widget.bind("<KeyRelease>", narrow)
        elif kind == "select":
            widget = ttk.Combobox(box, textvariable=var, values=extra, state="readonly", width=60)
            var.set(value if value in extra else (extra[0] if extra else ""))
        else:
            widget = ttk.Entry(box, textvariable=var, width=62)
            var.set(value)
        widget.pack(fill="x", pady=(3, 0))
        if help_text:
            ttk.Label(box, text=help_text, style="Help.TLabel").pack(anchor="w")
        error = ttk.Label(box, text="", style="Error.TLabel", wraplength=self.WIDTH - 40)
        error.pack(anchor="w")
        var.trace_add("write", lambda *a: self.on_change())
        self.vars[key], self.widgets[key], self.error_labels[key] = var, widget, error
        return widget

    def after_build(self):
        """Hook for subclasses (e.g. compute free time slots)."""

    def on_change(self):
        """Hook for live checks while typing."""

    # ----- data -------------------------------------------------------------
    def collect(self):
        """The dict validate() expects, with IDs taken out of pick-list labels."""
        data = {}
        for key, var in self.vars.items():
            text = var.get().strip()
            data[key] = ref_id(text) if isinstance(self.widgets[key], ttk.Combobox) and SEP in text else text
        return data

    def show_errors(self, errors):
        for label in self.error_labels.values():
            label.configure(text="")
        general = []
        for message in errors:
            key = field_for(message, self.error_labels.keys())
            if key:
                old = self.error_labels[key].cget("text")
                self.error_labels[key].configure(text=(old + "\n" if old else "") + "⚠ " + message)
            else:
                general.append(message)
        if errors:
            self.show_banner(f"Please fix {len(errors)} problem{'s' if len(errors) > 1 else ''} below."
                             + ("\n" + "\n".join("• " + m for m in general) if general else ""), "danger")
            for key in self.vars:
                if self.error_labels[key].cget("text"):
                    self.widgets[key].focus_set()
                    break
        else:
            self.hide_banner()

    def show_banner(self, text, kind="danger"):
        c = self.app.c
        self.banner.configure(text=text, bg=c[f"{kind}_bg"], fg=c[kind])
        self.banner.pack(fill="x", pady=(10, 0), after=self.winfo_children()[0])

    def hide_banner(self):
        self.banner.pack_forget()

    # ----- saving -------------------------------------------------------------
    def on_save(self):
        data = self.collect()
        errors = self.manager.validate(data, exclude_id=self.item_id)
        self.show_errors(errors)
        if errors:
            return
        if self.item_id is None:
            new_id = self.manager.next_id()
            item = self.manager.item_from_data(new_id, data)
            outcome = self.app.save(self.manager, lambda: self.manager.add(item))
            done_text = f"Saved {new_id}."
        else:
            outcome = self.app.save(self.manager, lambda: self.manager.update(self.item_id, data))
            done_text = f"Updated {self.item_id}."
        if outcome == "saved":
            self.app.toast(done_text)
            self.destroy()
            self.app.rerender()
            self.saved()
        elif outcome == "conflict":
            # The latest data is loaded; the form keeps what the user typed
            self.show_banner("Another user changed this data while you were editing. Nothing was overwritten. "
                             "The latest data is now loaded and your input is kept: check it and press Save again.",
                             "warn")
            self.after_build()
            self.app.rerender()

    def saved(self):
        """Hook after a successful save."""


class OwnerForm(FormDialog):
    FIELDS = [("name", "Owner name", "entry", None), ("phone", "Phone number", "entry", None)]


class VetForm(FormDialog):
    FIELDS = [("name", "Vet name", "entry", None), ("phone", "Phone number", "entry", None),
              ("specialty", "Specialty", "entry", None)]


class RoomForm(FormDialog):
    FIELDS = [("name", "Room name", "entry", None)]


class PetForm(FormDialog):
    def build_fields(self):
        self.add_field("name", "Pet name")
        self.add_field("species", "Species", "entry", help_text="For example Cat, Dog, Rabbit")
        self.add_field("owner_id", "Owner", "pick", "owners", help_text="Type part of the owner's name or phone")
        self.add_field("allergies", "Drug allergies", "entry",
                       help_text="Comma separated, e.g. Penicillin, Sulfa. Leave empty if none are known.")


class AppointmentForm(FormDialog):
    """Book or move an appointment. Free start times come from validate() itself."""

    WIDTH = 760

    def build_fields(self):
        c = self.app.c
        columns = ttk.Frame(self.body, style="Card.TFrame")
        columns.pack(fill="both", expand=True)
        left = ttk.Frame(columns, style="Card.TFrame")
        left.pack(side="left", fill="both", expand=True, padx=(0, 18))
        right = ttk.Frame(columns, style="Card.TFrame")
        right.pack(side="left", fill="y")

        pet = self.add_field("pet_id", "Pet", "pick", "pets", "Type part of the pet's or owner's name", parent=left)
        pet.configure(width=52)
        self.allergy_note = tk.Label(left, text="", bg=c["warn_bg"], fg=c["warn"], font=(FONT, 9, "bold"),
                                     anchor="w", padx=8, pady=4)

        date_box = ttk.Frame(left, style="Card.TFrame")
        date_box.pack(fill="x", pady=5)
        ttk.Label(date_box, text="Date (YYYY-MM-DD)", style="Card.TLabel", font=(FONT, 10, "bold")).pack(anchor="w")
        row = ttk.Frame(date_box, style="Card.TFrame")
        row.pack(fill="x", pady=(3, 0))
        ttk.Button(row, text="◀", width=3, command=lambda: self.shift_day(-1)).pack(side="left")
        self.vars["date"] = tk.StringVar(value=self.initial_value("date") or date.today().isoformat())
        self.widgets["date"] = ttk.Entry(row, textvariable=self.vars["date"], width=14)
        self.widgets["date"].pack(side="left", padx=4)
        ttk.Button(row, text="▶", width=3, command=lambda: self.shift_day(1)).pack(side="left")
        ttk.Button(row, text="Today", command=lambda: self.vars["date"].set(date.today().isoformat())).pack(side="left", padx=6)
        self.date_label = ttk.Label(row, text="", style="CardMuted.TLabel")
        self.date_label.pack(side="left", padx=4)
        self.error_labels["date"] = ttk.Label(date_box, text="", style="Error.TLabel")
        self.error_labels["date"].pack(anchor="w")
        self.vars["date"].trace_add("write", lambda *a: self.on_change())

        durations = [str(m) for m in range(MIN_DURATION, MAX_DURATION + 1, DURATION_STEP)]
        self.add_field("duration", "Duration (minutes)", "select", durations, parent=left)
        if not self.initial_value("duration"):
            self.vars["duration"].set("30")
        self.add_field("vet_id", "Vet", "pick", "vets", parent=left)
        self.add_field("room_id", "Room", "pick", "rooms", parent=left)
        self.add_field("reason", "Reason for visit", parent=left)

        ttk.Label(right, text="Start time", style="Card.TLabel", font=(FONT, 10, "bold")).pack(anchor="w")
        ttk.Label(right, text="Busy times are greyed out", style="Help.TLabel").pack(anchor="w")
        frame = ttk.Frame(right, style="Card.TFrame")
        frame.pack(fill="y", expand=True, pady=(4, 0))
        self.slot_list = tk.Listbox(frame, width=34, height=17, activestyle="none", exportselection=False,
                                    font=("Consolas", 10), bg=c["surface"], fg=c["text"], highlightthickness=1,
                                    highlightbackground=c["border"], highlightcolor=c["primary"],
                                    selectbackground=c["primary"], selectforeground=c["on_primary"], relief="flat")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.slot_list.yview)
        self.slot_list.configure(yscrollcommand=scroll.set)
        self.slot_list.pack(side="left", fill="y")
        scroll.pack(side="left", fill="y")
        self.slot_list.bind("<<ListboxSelect>>", self.pick_slot)
        self.vars["time"] = tk.StringVar(value=self.initial_value("time"))
        self.widgets["time"] = self.slot_list
        self.error_labels["time"] = ttk.Label(right, text="", style="Error.TLabel", wraplength=260)
        self.error_labels["time"].pack(anchor="w")
        self.slot_reason = ttk.Label(right, text="", style="Help.TLabel", wraplength=260)
        self.slot_reason.pack(anchor="w")
        self.slots = []

    def shift_day(self, days):
        try:
            d = datetime.strptime(self.vars["date"].get(), "%Y-%m-%d").date()
        except ValueError:
            d = date.today()
        self.vars["date"].set((d + timedelta(days=days)).isoformat())

    def after_build(self):
        self.on_change()

    def on_change(self):
        if not hasattr(self, "slot_list"):
            return
        data = self.collect()
        self.date_label.configure(text=nice_date(data["date"]) if data.get("date") else "")
        pet = self.app.pets.find_by_id(data.get("pet_id", ""))
        if pet is not None and pet.allergies:
            self.allergy_note.configure(text=f"⚠  Drug allergies: {pet.allergies}")
            self.allergy_note.pack(fill="x", after=self.widgets["pet_id"].master, pady=(0, 4))
        else:
            self.allergy_note.pack_forget()
        self.fill_slots(data)

    def fill_slots(self, data):
        """Ask validate() about every 15-minute start time; mark the ones it rejects for timing reasons."""
        c = self.app.c
        chosen = self.vars["time"].get()
        self.slot_list.delete(0, "end")
        self.slots = []
        try:
            length = int(data.get("duration") or 0)
        except ValueError:
            length = 0
        start, close = to_minutes(CLINIC_OPEN), to_minutes(CLINIC_CLOSE)
        for minute in range(start, close, DURATION_STEP):
            slot = minutes_to_text(minute)
            errors = self.manager.validate(dict(data, time=slot), exclude_id=self.item_id)
            timing = [e for e in errors if "at that time" in e or "clinic hours" in e]
            free = not timing
            end = minutes_to_text(minute + length) if length else "--:--"
            text = f" {slot}-{end}   {'free' if free else 'busy'}"
            self.slot_list.insert("end", text)
            self.slot_list.itemconfigure("end", foreground=c["text"] if free else c["muted"],
                                         background=c["surface"] if free else c["grid"])
            self.slots.append((slot, free, timing))
            if slot == chosen:
                self.slot_list.selection_set("end")
                self.slot_list.see("end")
        self.show_slot_reason()

    def pick_slot(self, event=None):
        selection = self.slot_list.curselection()
        if not selection:
            return
        slot, free, timing = self.slots[selection[0]]
        self.vars["time"].set(slot)
        self.show_slot_reason()

    def show_slot_reason(self):
        for slot, free, timing in self.slots:
            if slot == self.vars["time"].get():
                self.slot_reason.configure(text=("Selected: " + slot) if free else "Busy: " + " ".join(timing))
                return
        self.slot_reason.configure(text="Choose a start time.")

    def collect(self):
        data = super().collect()
        data["time"] = self.vars["time"].get()
        return data


class MedicalRecordForm(FormDialog):
    """Add a vaccine, medication or treatment. Allergies are checked while typing."""

    WIDTH = 620

    def build_fields(self):
        c = self.app.c
        self.add_field("pet_id", "Pet", "pick", "pets", "Type part of the pet's or owner's name")
        self.allergy_banner = tk.Label(self.body, text="", font=(FONT, 10, "bold"), anchor="w", padx=10, pady=6,
                                       bg=c["warn_bg"], fg=c["warn"])
        self.add_field("vet_id", "Vet", "pick", "vets")
        self.add_field("date", "Date (YYYY-MM-DD)")
        if not self.vars["date"].get():
            self.vars["date"].set(date.today().isoformat())
        self.add_field("record_type", "Type", "select", RECORD_TYPES)
        self.add_field("details", "Details", "entry",
                       help_text="Vaccine name, or medicine with dose and days, or the treatment given")

    def after_build(self):
        self.on_change()

    def on_change(self):
        if "details" not in self.vars:
            return
        data = self.collect()
        pet = self.app.pets.find_by_id(data.get("pet_id", ""))
        if pet is not None:
            text = f"⚠  Drug allergies: {pet.allergies}" if pet.allergies else "No known drug allergies"
            self.allergy_banner.configure(text=text, bg=self.app.c["warn_bg" if pet.allergies else "ok_bg"],
                                          fg=self.app.c["warn" if pet.allergies else "ok"])
            self.allergy_banner.pack(fill="x", after=self.widgets["pet_id"].master, pady=(0, 6))
        else:
            self.allergy_banner.pack_forget()
        # Live check: ask validate() and show only its allergy message while typing
        allergy = [e for e in self.manager.validate(data) if "allergic" in e]
        self.error_labels["details"].configure(text="⛔ " + allergy[0] if allergy else "")
        self.save_button.configure(state="disabled" if allergy else "normal") if hasattr(self, "save_button") else None


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
class Page(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.build()
        self.render()

    def build(self):
        pass

    def render(self):
        pass


class TablePage(Page):
    """Searchable, sortable list of one kind of record with add, edit and delete."""

    TITLE = ""
    COLUMNS = []          # (heading, width, function(item) -> text)
    FORM = None
    ADD_LABEL = "+ Add"

    @property
    def manager(self):
        raise NotImplementedError

    def build(self):
        header = ttk.Frame(self)
        header.pack(fill="x")
        ttk.Label(header, text=self.TITLE, style="Title.TLabel").pack(side="left")
        self.count_label = ttk.Label(header, text="", style="Muted.TLabel")
        self.count_label.pack(side="left", padx=12, pady=(6, 0))
        ttk.Button(header, text=self.ADD_LABEL, style="Primary.TButton", command=self.add).pack(side="right")

        tools = ttk.Frame(self)
        tools.pack(fill="x", pady=(14, 8))
        ttk.Label(tools, text="Filter").pack(side="left")
        self.filter_var = tk.StringVar()
        entry = ttk.Entry(tools, textvariable=self.filter_var, width=40)
        entry.pack(side="left", padx=8)
        self.filter_var.trace_add("write", lambda *a: self.render())
        self.extra_tools(tools)
        self.delete_button = ttk.Button(tools, text="Delete", style="Danger.TButton", command=self.delete)
        self.delete_button.pack(side="right")
        ttk.Button(tools, text="Edit", command=self.edit).pack(side="right", padx=8)

        holder = tk.Frame(self, bg=self.app.c["border"], padx=1, pady=1)
        holder.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(holder, columns=[h for h, w, f in self.COLUMNS], show="headings", selectmode="browse")
        for heading, width, func in self.COLUMNS:
            self.tree.heading(heading, text=heading, anchor="w", command=lambda h=heading: self.sort_by(h))
            self.tree.column(heading, width=width, anchor="w", stretch=True)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.open_selected())
        self.tree.bind("<Return>", lambda e: self.open_selected())
        self.tree.bind("<Delete>", lambda e: self.delete())
        self.empty_label = tk.Label(holder, text="", bg=self.app.c["surface"], fg=self.app.c["muted"], font=(FONT, 11))
        self.sort_column, self.sort_reverse = None, False

    def extra_tools(self, tools):
        pass

    def rows(self):
        keyword = self.filter_var.get().strip()
        items = self.manager.search(keyword) if keyword else list(self.manager.items)
        return items

    def render(self):
        selected = self.selected_id()
        self.tree.delete(*self.tree.get_children())
        items = self.rows()
        values = [[func(item) for h, w, func in self.COLUMNS] for item in items]
        if self.sort_column is not None:
            index = [h for h, w, f in self.COLUMNS].index(self.sort_column)
            pairs = sorted(zip(values, items), key=lambda p: str(p[0][index]).lower(), reverse=self.sort_reverse)
            values, items = [p[0] for p in pairs], [p[1] for p in pairs]
        for row, item in zip(values, items):
            item_id = self.manager.get_id(item)
            self.tree.insert("", "end", iid=item_id, values=row)
        if selected and self.tree.exists(selected):
            self.tree.selection_set(selected)
        total = len(self.manager.items)
        self.count_label.configure(text=f"{len(items)} of {total}" if len(items) != total else f"{total} records")
        if not items:
            message = (f"No {self.TITLE.lower()} yet. Press “{self.ADD_LABEL}” to create one." if not total
                       else "Nothing matches this filter.")
            self.empty_label.configure(text=message)
            self.empty_label.place(relx=0.5, rely=0.35, anchor="center")
        else:
            self.empty_label.place_forget()

    def sort_by(self, heading):
        self.sort_reverse = (self.sort_column == heading) and not self.sort_reverse
        self.sort_column = heading
        self.render()

    def selected_id(self):
        selection = self.tree.selection()
        return selection[0] if selection else None

    def add(self):
        self.FORM(self.app, self.manager)

    def edit(self):
        item_id = self.selected_id()
        if item_id:
            self.FORM(self.app, self.manager, item_id)
        else:
            self.app.toast("Select a record first.", "info")

    def open_selected(self):
        self.edit()

    def delete(self):
        item_id = self.selected_id()
        if item_id:
            self.app.delete_record(self.manager, item_id)
        else:
            self.app.toast("Select a record first.", "info")


class OwnersPage(TablePage):
    TITLE = "Owners"
    FORM = OwnerForm
    ADD_LABEL = "+ New owner"
    COLUMNS = [("ID", 80, lambda o: o.owner_id), ("Name", 260, lambda o: o.name), ("Phone", 160, lambda o: o.phone)]

    @property
    def manager(self):
        return self.app.owners

    def build(self):
        self.COLUMNS = self.COLUMNS + [("Pets", 320, lambda o: ", ".join(
            p.name for p in self.app.pets.items if p.owner_id == o.owner_id) or "-")]
        super().build()


class VetsPage(TablePage):
    TITLE = "Vets"
    FORM = VetForm
    ADD_LABEL = "+ New vet"
    COLUMNS = [("ID", 80, lambda v: v.vet_id), ("Name", 240, lambda v: "Dr. " + v.name),
               ("Phone", 150, lambda v: v.phone), ("Specialty", 220, lambda v: v.specialty)]

    @property
    def manager(self):
        return self.app.vets


class RoomsPage(TablePage):
    TITLE = "Rooms"
    FORM = RoomForm
    ADD_LABEL = "+ New room"
    COLUMNS = [("ID", 80, lambda r: r.room_id), ("Room", 300, lambda r: r.name)]

    @property
    def manager(self):
        return self.app.rooms


class PetsPage(TablePage):
    TITLE = "Pets"
    FORM = PetForm
    ADD_LABEL = "+ New pet"

    @property
    def manager(self):
        return self.app.pets

    def build(self):
        owner_name = lambda p: (self.app.owners.find_by_id(p.owner_id).name  # noqa: E731
                                if self.app.owners.find_by_id(p.owner_id) else p.owner_id)
        self.COLUMNS = [("ID", 70, lambda p: p.pet_id), ("Name", 150, lambda p: p.name),
                        ("Species", 110, lambda p: p.species), ("Owner", 200, owner_name),
                        ("Drug allergies", 220, lambda p: ("⚠ " + p.allergies) if p.allergies else "-")]
        super().build()

    def extra_tools(self, tools):
        ttk.Button(tools, text="Open profile", command=self.open_selected).pack(side="right", padx=(8, 0))

    def open_selected(self):
        item_id = self.selected_id()
        if item_id:
            self.app.open_pet(item_id)


class RecordsPage(TablePage):
    TITLE = "Medical Records"
    FORM = MedicalRecordForm
    ADD_LABEL = "+ New record"

    @property
    def manager(self):
        return self.app.records

    def build(self):
        pet_name = lambda r: (self.app.pets.find_by_id(r.pet_id).name if self.app.pets.find_by_id(r.pet_id)  # noqa: E731
                              else "") + f" ({r.pet_id})"
        vet_name = lambda r: ("Dr. " + self.app.vets.find_by_id(r.vet_id).name  # noqa: E731
                              if self.app.vets.find_by_id(r.vet_id) else r.vet_id)
        self.COLUMNS = [("ID", 70, lambda r: r.record_id), ("Date", 100, lambda r: r.date), ("Pet", 160, pet_name),
                        ("Type", 100, lambda r: r.record_type), ("Details", 300, lambda r: r.details),
                        ("Vet", 160, vet_name)]
        super().build()
        self.sort_column, self.sort_reverse = "Date", True


class AppointmentsPage(TablePage):
    TITLE = "Appointments"
    FORM = AppointmentForm
    ADD_LABEL = "+ Book appointment"

    @property
    def manager(self):
        return self.app.appointments

    def build(self):
        app = self.app
        pet_name = lambda a: (app.pets.find_by_id(a.pet_id).name if app.pets.find_by_id(a.pet_id) else a.pet_id)  # noqa: E731
        vet_name = lambda a: ("Dr. " + app.vets.find_by_id(a.vet_id).name if app.vets.find_by_id(a.vet_id) else a.vet_id)  # noqa: E731
        room_name = lambda a: (app.rooms.find_by_id(a.room_id).name if app.rooms.find_by_id(a.room_id) else a.room_id)  # noqa: E731
        self.COLUMNS = [("ID", 70, lambda a: a.appointment_id), ("Date", 100, lambda a: a.date),
                        ("Time", 110, lambda a: f"{a.time} ({a.duration} min)"), ("Pet", 120, pet_name),
                        ("Vet", 150, vet_name), ("Room", 120, room_name), ("Reason", 220, lambda a: a.reason)]
        super().build()
        self.sort_column = "Date"

    def rows(self):
        return sorted(super().rows(), key=lambda a: (a.date, a.time))

    def add(self):
        AppointmentForm(self.app, self.manager, title="Book appointment")

    def edit(self):
        item_id = self.selected_id()
        if item_id:
            AppointmentForm(self.app, self.manager, item_id, title=f"Move or edit appointment {item_id}")
        else:
            self.app.toast("Select a record first.", "info")


class TodayPage(Page):
    """Day schedule: one column per vet (or room), blocks sized by duration."""

    ROW = 28          # pixels per 15 minutes
    HEADER = 50
    LEFT = 64

    def build(self):
        self.day = date.today()
        if not any(a.date == self.day.isoformat() for a in self.app.appointments.items):
            upcoming = sorted(a.date for a in self.app.appointments.items if a.date >= self.day.isoformat())
            if upcoming:
                self.day = datetime.strptime(upcoming[0], "%Y-%m-%d").date()
        self.mode = tk.StringVar(value="vet")

        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Label(bar, text="Schedule", style="Title.TLabel").pack(side="left")
        ttk.Button(bar, text="+ Book appointment", style="Primary.TButton",
                   command=lambda: AppointmentForm(self.app, self.app.appointments,
                                                   preset={"date": self.day.isoformat()},
                                                   title="Book appointment")).pack(side="right")

        nav = ttk.Frame(self)
        nav.pack(fill="x", pady=(12, 10))
        ttk.Button(nav, text="◀", width=3, command=lambda: self.move(-1)).pack(side="left")
        ttk.Button(nav, text="Today", command=self.go_today).pack(side="left", padx=4)
        ttk.Button(nav, text="▶", width=3, command=lambda: self.move(1)).pack(side="left")
        self.day_label = ttk.Label(nav, text="", font=(FONT, 13, "bold"))
        self.day_label.pack(side="left", padx=14)
        self.summary = ttk.Label(nav, text="", style="Muted.TLabel")
        self.summary.pack(side="left")
        ttk.Radiobutton(nav, text="By room", value="room", variable=self.mode, command=self.render).pack(side="right")
        ttk.Radiobutton(nav, text="By vet", value="vet", variable=self.mode, command=self.render).pack(side="right", padx=10)

        holder = tk.Frame(self, bg=self.app.c["border"], padx=1, pady=1)
        holder.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(holder, bg=self.app.c["surface"], highlightthickness=0)
        vbar = ttk.Scrollbar(holder, orient="vertical", command=self.canvas.yview)
        hbar = ttk.Scrollbar(holder, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)
        hbar.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)
        vbar.pack(side="left", fill="y")
        self.canvas.bind("<Configure>", lambda e: self.render())
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 * (e.delta // 120), "units"))

    def move(self, days):
        self.day += timedelta(days=days)
        self.render()

    def go_today(self):
        self.day = date.today()
        self.render()

    def render(self):
        app, c, cv = self.app, self.app.c, self.canvas
        cv.delete("all")
        day_text = self.day.isoformat()
        self.day_label.configure(text=nice_date(day_text) + ("   (today)" if self.day == date.today() else ""))
        columns = app.vets.items if self.mode.get() == "vet" else app.rooms.items
        todays = sorted((a for a in app.appointments.items if a.date == day_text), key=lambda a: a.time)
        self.summary.configure(text=f"{len(todays)} appointment{'s' if len(todays) != 1 else ''}")

        width = max(cv.winfo_width(), 600)
        if not columns:
            cv.create_text(width // 2, 120, text=f"Add {'vets' if self.mode.get() == 'vet' else 'rooms'} first "
                           "(sidebar → Vets / Rooms).", fill=c["muted"], font=(FONT, 12))
            return
        opening, closing = to_minutes(CLINIC_OPEN), to_minutes(CLINIC_CLOSE)
        rows = (closing - opening) // DURATION_STEP
        col_w = max(180, (width - self.LEFT - 8) // len(columns))
        total_w = self.LEFT + col_w * len(columns)
        total_h = self.HEADER + rows * self.ROW + 8
        cv.configure(scrollregion=(0, 0, total_w, total_h))

        # Grid: a line every 15 minutes, stronger every hour, labels on the left
        for r in range(rows + 1):
            y = self.HEADER + r * self.ROW
            minute = opening + r * DURATION_STEP
            hour_line = minute % 60 == 0
            cv.create_line(self.LEFT, y, total_w, y, fill=c["grid_hour"] if hour_line else c["grid"])
            if hour_line:
                cv.create_text(self.LEFT - 10, y, text=minutes_to_text(minute), anchor="e",
                               fill=c["muted"], font=(FONT, 9))
        # Column headers
        for i, column in enumerate(columns):
            x = self.LEFT + i * col_w
            cv.create_line(x, 0, x, total_h, fill=c["grid_hour"])
            if self.mode.get() == "vet":
                title, sub = "Dr. " + column.name, column.specialty
            else:
                title, sub = column.name, column.room_id
            cv.create_rectangle(x, 0, x + col_w, self.HEADER, fill=c["raised"], outline=c["grid_hour"])
            cv.create_text(x + 12, 16, text=title, anchor="w", fill=c["text"], font=(FONT, 10, "bold"))
            cv.create_text(x + 12, 34, text=sub, anchor="w", fill=c["muted"], font=(FONT, 9))

        # Appointment blocks
        ids = [app.vets.get_id(v) if self.mode.get() == "vet" else app.rooms.get_id(v) for v in columns]
        for appointment in todays:
            key = appointment.vet_id if self.mode.get() == "vet" else appointment.room_id
            if key not in ids:
                continue
            i = ids.index(key)
            try:
                start = to_minutes(appointment.time)
                length = int(appointment.duration)
            except ValueError:
                continue
            x1 = self.LEFT + i * col_w + 6
            x2 = x1 + col_w - 12
            y1 = self.HEADER + (start - opening) / DURATION_STEP * self.ROW + 2
            y2 = y1 + length / DURATION_STEP * self.ROW - 4
            colour_index = (app.vets.find_index(appointment.vet_id) or 0) if self.mode.get() == "room" else i
            colour = c["blocks"][colour_index % len(c["blocks"])]
            tag = f"ap:{appointment.appointment_id}"
            cv.create_rectangle(x1, y1, x2, y2, fill=colour, outline=c["primary"], width=1, tags=(tag, "block"))
            cv.create_rectangle(x1, y1, x1 + 4, y2, fill=c["primary"], outline="", tags=(tag, "block"))
            pet = app.pets.find_by_id(appointment.pet_id)
            pet_name = pet.name if pet else appointment.pet_id
            allergy = "  ⚠" if pet is not None and pet.allergies else ""
            other = app.rooms.find_by_id(appointment.room_id) if self.mode.get() == "vet" else app.vets.find_by_id(appointment.vet_id)
            other_name = (other.name if self.mode.get() == "vet" else "Dr. " + other.name) if other else ""
            line1 = f"{appointment.time}-{minutes_to_text(start + length)}  {pet_name}{allergy}"
            cv.create_text(x1 + 12, y1 + 4, text=line1, anchor="nw", fill=c["text"], font=(FONT, 9, "bold"),
                           width=col_w - 30, tags=(tag, "block"))
            if y2 - y1 > 40:
                # One line only, shortened to the block width, so text never spills outside the block
                detail = fit_text(f"{appointment.reason} · {other_name}", (FONT, 9), x2 - x1 - 20)
                cv.create_text(x1 + 12, y1 + 26, text=detail, anchor="nw", fill=c["text"], font=(FONT, 9),
                               tags=(tag, "block"))
            cv.tag_bind(tag, "<Button-1>", lambda e, a=appointment.appointment_id: self.block_menu(e, a))
            cv.tag_bind(tag, "<Double-1>", lambda e, a=appointment.appointment_id: self.edit(a))

        # "Now" line on today's schedule
        if self.day == date.today():
            now = datetime.now()
            minute = now.hour * 60 + now.minute
            if opening <= minute <= closing:
                y = self.HEADER + (minute - opening) / DURATION_STEP * self.ROW
                cv.create_line(self.LEFT, y, total_w, y, fill=c["now"], width=2)
                cv.create_oval(self.LEFT - 5, y - 5, self.LEFT + 5, y + 5, fill=c["now"], outline="")
        if not todays:
            cv.create_text(self.LEFT + (total_w - self.LEFT) // 2, self.HEADER + 90,
                           text="No appointments on this day.\nPress “+ Book appointment” to add one.",
                           fill=c["muted"], font=(FONT, 11), justify="center")

    def block_menu(self, event, appointment_id):
        appointment = self.app.appointments.find_by_id(appointment_id)
        if appointment is None:
            return
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Open pet profile", command=lambda: self.app.open_pet(appointment.pet_id))
        menu.add_command(label="Move / edit…", command=lambda: self.edit(appointment_id))
        menu.add_separator()
        menu.add_command(label="Cancel appointment…",
                         command=lambda: self.app.delete_record(self.app.appointments, appointment_id))
        menu.tk_popup(event.x_root, event.y_root)

    def edit(self, appointment_id):
        AppointmentForm(self.app, self.app.appointments, appointment_id,
                        title=f"Move or edit appointment {appointment_id}")


# ---------------------------------------------------------------------------
# Pet profile and search results
# ---------------------------------------------------------------------------
class PetProfile(tk.Toplevel):
    """Everything about one pet: allergies first, owner, upcoming visits, medical history."""

    def __init__(self, app, pet_id):
        super().__init__(app.root)
        self.app, self.pet_id = app, pet_id
        self.configure(bg=app.c["surface"], padx=26, pady=20)
        self.title(f"Pet profile {pet_id}")
        self.geometry("1000x720")
        self.transient(app.root)
        self.bind("<Escape>", lambda e: self.destroy())
        self.filter = tk.StringVar(value="All")
        self.render()

    def render(self):
        app, c = self.app, self.app.c
        for child in self.winfo_children():
            child.destroy()
        pet = app.pets.find_by_id(self.pet_id)
        if pet is None:
            ttk.Label(self, text="This pet no longer exists.", style="Card.TLabel").pack()
            return
        owner = app.owners.find_by_id(pet.owner_id)

        # Allergy banner: always visible at the top, with text and an icon, not colour alone
        if pet.allergies:
            tk.Label(self, text=f"⚠  DRUG ALLERGIES: {pet.allergies}", bg=c["danger_bg"], fg=c["danger"],
                     font=(FONT, 11, "bold"), anchor="w", padx=14, pady=10).pack(fill="x")
        else:
            tk.Label(self, text="✓  No known drug allergies", bg=c["ok_bg"], fg=c["ok"],
                     font=(FONT, 10, "bold"), anchor="w", padx=14, pady=8).pack(fill="x")

        head = ttk.Frame(self, style="Card.TFrame")
        head.pack(fill="x", pady=(14, 4))
        ttk.Label(head, text=f"{pet.name}", style="CardTitle.TLabel").pack(side="left")
        ttk.Label(head, text=f"   {pet.species}  ·  {pet.pet_id}", style="CardMuted.TLabel").pack(side="left", pady=(4, 0))
        ttk.Button(head, text="Edit pet", command=lambda: PetForm(app, app.pets, pet.pet_id)).pack(side="right")
        ttk.Button(head, text="+ Medical record", command=lambda: MedicalRecordForm(
            app, app.records, preset={"pet_id": pet.pet_id}, title=f"New medical record for {pet.name}")).pack(side="right", padx=8)
        ttk.Button(head, text="+ Book appointment", style="Primary.TButton", command=lambda: AppointmentForm(
            app, app.appointments, preset={"pet_id": pet.pet_id}, title=f"Book appointment for {pet.name}")).pack(side="right")

        owner_row = ttk.Frame(self, style="Card.TFrame")
        owner_row.pack(fill="x", pady=(2, 12))
        if owner:
            ttk.Label(owner_row, text=f"Owner: {owner.name}  ·  {owner.phone}  ·  {owner.owner_id}",
                      style="Card.TLabel").pack(side="left")
            ttk.Button(owner_row, text="Copy phone", command=lambda: self.copy(owner.phone)).pack(side="left", padx=10)

        ttk.Label(self, text="Upcoming appointments", style="Section.TLabel").pack(anchor="w", pady=(6, 4))
        today = date.today().isoformat()
        upcoming = sorted((a for a in app.appointments.items if a.pet_id == pet.pet_id and a.date >= today),
                          key=lambda a: (a.date, a.time))
        self.table(["Date", "Time", "Vet", "Room", "Reason"],
                   [(nice_date(a.date), f"{a.time} ({a.duration} min)",
                     "Dr. " + app.vets.find_by_id(a.vet_id).name if app.vets.find_by_id(a.vet_id) else a.vet_id,
                     app.rooms.find_by_id(a.room_id).name if app.rooms.find_by_id(a.room_id) else a.room_id,
                     a.reason) for a in upcoming], "No upcoming appointments.", height=4)

        history_head = ttk.Frame(self, style="Card.TFrame")
        history_head.pack(fill="x", pady=(16, 4))
        ttk.Label(history_head, text="Medical history", style="Section.TLabel").pack(side="left")
        for option in ["Treatment", "Medication", "Vaccine", "All"]:
            ttk.Radiobutton(history_head, text=option, value=option, variable=self.filter, style="Card.TRadiobutton",
                            command=self.render).pack(side="right", padx=4)
        records = sorted((r for r in app.records.items if r.pet_id == pet.pet_id
                          and self.filter.get() in ("All", r.record_type)), key=lambda r: r.date, reverse=True)
        icons = {"Vaccine": "💉", "Medication": "💊", "Treatment": "🩺"}
        self.table(["Date", "Type", "Details", "Vet"],
                   [(nice_date(r.date), f"{icons.get(r.record_type, '')} {r.record_type}", r.details,
                     "Dr. " + app.vets.find_by_id(r.vet_id).name if app.vets.find_by_id(r.vet_id) else r.vet_id)
                    for r in records], "No medical records yet.", height=8)

    def table(self, headings, rows, empty_text, height):
        holder = tk.Frame(self, bg=self.app.c["border"], padx=1, pady=1)
        holder.pack(fill="both", expand=True)
        tree = ttk.Treeview(holder, columns=headings, show="headings", height=height)
        widths = {"Date": 160, "Time": 130, "Type": 140, "Details": 340, "Reason": 240}
        for h in headings:
            tree.heading(h, text=h, anchor="w")
            tree.column(h, width=widths.get(h, 150), anchor="w")
        for row in rows:
            tree.insert("", "end", values=row)
        tree.pack(fill="both", expand=True)
        if not rows:
            tk.Label(holder, text=empty_text, bg=self.app.c["surface"], fg=self.app.c["muted"],
                     font=(FONT, 10)).place(relx=0.5, rely=0.6, anchor="center")

    def copy(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.app.toast(f"Copied {text}.")


class SearchResults(tk.Toplevel):
    """Global search across owners, pets, appointments, records, vets and rooms."""

    def __init__(self, app, keyword):
        super().__init__(app.root)
        self.app = app
        self.configure(bg=app.c["surface"], padx=22, pady=18)
        self.title(f"Search: {keyword}")
        self.geometry("820x480")
        self.transient(app.root)
        self.bind("<Escape>", lambda e: self.destroy())
        ttk.Label(self, text=f"Results for “{keyword}”", style="CardTitle.TLabel").pack(anchor="w")
        self.results = []
        for manager in app.managers:
            for item in manager.search(keyword):
                self.results.append((manager, manager.get_id(item), str(item)))
        ttk.Label(self, text=f"{len(self.results)} found · double-click or Enter to open",
                  style="CardMuted.TLabel").pack(anchor="w", pady=(2, 10))
        holder = tk.Frame(self, bg=app.c["border"], padx=1, pady=1)
        holder.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(holder, columns=("Kind", "Record"), show="headings")
        self.tree.heading("Kind", text="Kind", anchor="w")
        self.tree.heading("Record", text="Record", anchor="w")
        self.tree.column("Kind", width=140)
        self.tree.column("Record", width=640)
        for index, (manager, item_id, text) in enumerate(self.results):
            self.tree.insert("", "end", iid=str(index), values=(manager.title, text))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.open())
        self.tree.bind("<Return>", lambda e: self.open())
        if self.results:
            self.tree.selection_set("0")
            self.tree.focus("0")
            self.tree.focus_set()
        else:
            tk.Label(holder, text="Nothing found. Try a name, phone number or ID.", bg=app.c["surface"],
                     fg=app.c["muted"], font=(FONT, 11)).place(relx=0.5, rely=0.4, anchor="center")

    def open(self):
        selection = self.tree.selection()
        if not selection:
            return
        manager, item_id, text = self.results[int(selection[0])]
        app = self.app
        if manager is app.pets:
            app.open_pet(item_id)
        elif manager is app.appointments:
            AppointmentForm(app, manager, item_id, title=f"Move or edit appointment {item_id}")
        else:
            form = {app.owners: OwnerForm, app.vets: VetForm, app.rooms: RoomForm, app.records: MedicalRecordForm}[manager]
            form(app, manager, item_id)


# ---------------------------------------------------------------------------
# Start-up
# ---------------------------------------------------------------------------
def make_dpi_aware():
    """On Windows with display scaling (125%, 150% ...), draw sharp text instead of a blurry bitmap."""
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass   # not Windows, or an old Windows version: nothing to do


def main():
    make_dpi_aware()
    managers = core.create_managers()
    messages = io.StringIO()
    with contextlib.redirect_stdout(messages):
        loaded = core.load_all(managers)
    root = tk.Tk()
    if not loaded:
        root.withdraw()
        messagebox.showerror("Data files could not be loaded",
                             messages.getvalue().strip() + "\n\nFix the files in the data folder, then start again.")
        root.destroy()
        return
    App(root, managers, messages.getvalue())
    root.mainloop()


if __name__ == "__main__":
    main()
