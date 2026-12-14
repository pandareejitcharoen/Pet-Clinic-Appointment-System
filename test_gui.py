"""Checks for gui.py: drives the real windows on a copy of the sample data.

Usage (from the pet.clinic folder):  python test_gui.py
Add --shots to also save screenshots into design/screenshots/.
Windows appear on screen for a short time while the checks run.
"""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "clinic"))
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

import gui                      # noqa: E402
import main as core             # noqa: E402
import csv_handler              # noqa: E402  (the module the Managers use)
import sample_data              # noqa: E402

SHOTS = "--shots" in sys.argv
SHOT_DIR = ROOT / "design" / "screenshots"
fails = []
asked = []          # every dialog the app tried to show: (kind, title, text)


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


# Dialogs answer themselves and are recorded
answers = {"askyesno": False, "askretrycancel": False}
for kind in ("askyesno", "askretrycancel", "showerror", "showinfo"):
    def fake(title, text="", _kind=kind, **kw):
        asked.append((_kind, title, text))
        return answers.get(_kind)
    setattr(messagebox, kind, fake)


def pump(seconds=0.05):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.01)


def shot(name, widget):
    if not SHOTS:
        return
    from PIL import ImageGrab
    top = widget.winfo_toplevel()
    top.lift()
    top.attributes("-topmost", True)
    pump(0.4)
    x, y = top.winfo_rootx(), top.winfo_rooty()
    image = ImageGrab.grab(bbox=(x, y, x + top.winfo_width(), y + top.winfo_height()), all_screens=True)
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    image.save(SHOT_DIR / f"{name}.png")
    top.attributes("-topmost", False)


def dialogs(cls):
    return [w for w in root.winfo_children() if isinstance(w, cls) and w.winfo_exists()]


def close_dialogs():
    for w in root.winfo_children():
        if isinstance(w, tk.Toplevel):
            w.destroy()
    pump()


# ---- a fresh copy of the sample data -------------------------------------------
tmp = Path(tempfile.mkdtemp())
core.DATA_DIRECTORY = tmp / "data"
sample_data.create_managers = core.create_managers
with contextlib.redirect_stdout(io.StringIO()):
    sample_data.create_sample_data()
managers = core.create_managers()
with contextlib.redirect_stdout(io.StringIO()):
    assert core.load_all(managers)

gui.make_dpi_aware()   # same as the real program, so screenshots capture the whole window
root = tk.Tk()
root.geometry("1280x860+40+20")
app = gui.App(root, managers)
pump(0.5)

# ---- Today schedule ------------------------------------------------------------
page = app.page
check("opens on the schedule", isinstance(page, gui.TodayPage))
check("jumps to the first day with appointments (2026-12-01)", page.day.isoformat() == "2026-12-01")
blocks = {t for item in page.canvas.find_withtag("block") for t in page.canvas.gettags(item) if t.startswith("ap:")}
check("one block per appointment that day (AP001, AP003)", blocks == {"ap:AP001", "ap:AP003"})
check("columns are the 3 vets", len(app.vets.items) == 3 and "2 appointments" in page.summary.cget("text"))
shot("today_light", root)
page.mode.set("room")
page.render()
blocks = {t for item in page.canvas.find_withtag("block") for t in page.canvas.gettags(item) if t.startswith("ap:")}
check("room view shows the same appointments", blocks == {"ap:AP001", "ap:AP003"})
page.mode.set("vet")
page.move(1)
check("next day button moves the date", page.day.isoformat() == "2026-12-02")
page.move(-1)

# ---- Book appointment: free and busy start times come from validate() ------------
form = gui.AppointmentForm(app, app.appointments, preset={"date": "2026-12-01"}, title="Book appointment")
form.vars["pet_id"].set(app.label_for("pets", "PT005"))
form.vars["vet_id"].set(app.label_for("vets", "VT001"))
form.vars["room_id"].set(app.label_for("rooms", "RM003"))
form.vars["duration"].set("30")
pump()
slots = {slot: free for slot, free, timing in form.slots}
check("09:00 and 09:15 are busy (Dr. VT001 sees AP001 09:00-09:30)", slots["09:00"] is False and slots["09:15"] is False)
check("09:30 is free (back-to-back)", slots["09:30"] is True)
check("17:45 is busy (would end after 18:00)", slots["17:45"] is False)
check("allergy note hidden for a pet without allergies", not form.allergy_note.winfo_ismapped())
form.vars["pet_id"].set(app.label_for("pets", "PT001"))
pump()
check("allergy note shown for Mochi (Penicillin)", form.allergy_note.winfo_ismapped() and "Penicillin" in form.allergy_note.cget("text"))
form.vars["pet_id"].set(app.label_for("pets", "PT005"))
index = [s for s, f, t in form.slots].index("09:00")
form.slot_list.selection_clear(0, "end")
form.slot_list.selection_set(index)
form.pick_slot()
form.vars["reason"].set("Check-up")
pump()
shot("book_busy_slot", form)
form.on_save()
pump()
check("choosing a busy slot shows the vet clash under the time list",
      "Vet VT001 already has an appointment at that time." in form.error_labels["time"].cget("text")
      and form.winfo_exists())
index = [s for s, f, t in form.slots].index("09:30")
form.slot_list.selection_clear(0, "end")
form.slot_list.selection_set(index)
form.pick_slot()
form.on_save()
pump()
saved = app.appointments.find_by_id("AP026")
check("booking a free slot saves AP026 with vet, room and duration",
      saved is not None and (saved.time, saved.vet_id, saved.room_id, saved.duration) == ("09:30", "VT001", "RM003", "30")
      and not form.winfo_exists())
check("a toast confirms the save", "Saved AP026" in app.toast_label.cget("text"))

# ---- Move (edit) keeps the appointment from clashing with itself -----------------
form = gui.AppointmentForm(app, app.appointments, "AP001")
pump()
own = {slot: free for slot, free, timing in form.slots}
check("editing AP001: its own 09:00 slot is free", own["09:00"] is True)
form.vars["reason"].set("Annual vaccination + weight check")
form.on_save()
pump()
check("edit saved without a false clash", app.appointments.find_by_id("AP001").reason.endswith("weight check"))

# ---- Medical record: allergy checked while typing ---------------------------------
form = gui.MedicalRecordForm(app, app.records, preset={"pet_id": "PT001"})
form.vars["vet_id"].set(app.label_for("vets", "VT001"))
form.vars["record_type"].set("Medication")
form.vars["details"].set("Penicillin G 2 ml")
pump()
shot("record_allergy_block", form)
check("allergy banner on the form", "Penicillin" in form.allergy_banner.cget("text"))
check("typing an allergen blocks Save", str(form.save_button.cget("state")) == "disabled"
      and "allergic to penicillin" in form.error_labels["details"].cget("text"))
form.vars["details"].set("Doxycycline 25 mg, 5 days")
pump()
check("a safe medicine enables Save again", str(form.save_button.cget("state")) == "normal"
      and form.error_labels["details"].cget("text") == "")
form.on_save()
pump()
check("record saved", any(r.details.startswith("Doxycycline 25 mg, 5 days") and r.record_id == "MR013" for r in app.records.items))

# ---- Validation messages land next to their fields ------------------------------
form = gui.OwnerForm(app, app.owners)
form.vars["name"].set("")
form.vars["phone"].set("12ab")
form.on_save()
pump()
shot("owner_errors", form)
check("name and phone errors shown under their fields",
      "Please enter a name." in form.error_labels["name"].cget("text")
      and "Invalid phone number." in form.error_labels["phone"].cget("text") and form.banner.winfo_ismapped())
check("nothing saved and the form keeps its values", form.vars["phone"].get() == "12ab" and len(app.owners.items) == 20)
form.destroy()

# ---- Conflict: another user saves while this form is open ------------------------
form = gui.OwnerForm(app, app.owners)
form.vars["name"].set("Late Writer")
form.vars["phone"].set("0844444444")
other = core.create_managers()
with contextlib.redirect_stdout(io.StringIO()):
    core.load_all(other)
other[0].add(other[0].item_from_data(other[0].next_id(), {"name": "Quick User", "phone": "0833333333"}))
form.on_save()
pump()
shot("save_conflict", form)
check("conflict: warning banner, form stays open with the typed values",
      form.winfo_exists() and "Another user changed this data" in form.banner.cget("text")
      and form.vars["name"].get() == "Late Writer")
check("conflict: the other user's record is now loaded", any(o.name == "Quick User" for o in app.owners.items))
form.on_save()
pump()
check("conflict: pressing Save again works and both records exist",
      not form.winfo_exists() and {"Quick User", "Late Writer"} <= {o.name for o in app.owners.items})

# ---- Busy: another program holds the lock ----------------------------------------
csv_handler.LOCK_WAIT_SECONDS = 0.3
lock = core.DATA_DIRECTORY / "rooms.csv.lock"
lock.write_text("999")
asked.clear()
form = gui.RoomForm(app, app.rooms)
form.vars["name"].set("Exam Room 3")
form.on_save()
pump()
check("busy: asks to retry, nothing saved", asked and asked[-1][0] == "askretrycancel"
      and all(r.name != "Exam Room 3" for r in app.rooms.items) and form.winfo_exists())
lock.unlink()
form.on_save()
pump()
check("busy: after the other program finishes, Save works", any(r.name == "Exam Room 3" for r in app.rooms.items))

# ---- Locked: the file cannot be written (open in Excel) ---------------------------
real_replace = os.replace
def refuse(*a, **k):
    raise PermissionError("locked by Excel")
csv_handler.os.replace = refuse
asked.clear()
form = gui.VetForm(app, app.vets)
form.vars["name"].set("New Vet")
form.vars["phone"].set("0812345678")
form.vars["specialty"].set("Dentistry")
form.on_save()
pump()
check("locked: explains the file is open in Excel", asked and asked[-1][0] == "showerror" and "Excel" in asked[-1][2])
check("locked: nothing saved, no temp file left", len(app.vets.items) == 3 and not list(core.DATA_DIRECTORY.glob("*.tmp")))
csv_handler.os.replace = real_replace
form.destroy()

# ---- Delete: blocked with a reason, or confirmed by name ---------------------------
asked.clear()
answers["askyesno"] = False
app.show_page("owners")
pump()
app.page.tree.selection_set("OW001")
app.page.delete()
check("delete blocked: shows the reason", asked and "This owner still has pets." in asked[-1][2])
answers["askyesno"] = True
app.show_page("appointments")
pump()
app.page.tree.selection_set("AP026")
asked.clear()
app.page.delete()
pump()
check("delete asks for confirmation naming the record, then deletes",
      asked and "AP026" in asked[-1][2] and app.appointments.find_by_id("AP026") is None)
answers["askyesno"] = False
close_dialogs()

# ---- Lists: filter, sort, empty state ---------------------------------------------
app.show_page("pets")
pump(0.3)
app.page.filter_var.set("penicillin")
pump()
check("filter narrows the pet list", set(app.page.tree.get_children()) == {"PT001", "PT012"})
app.page.filter_var.set("zzzz")
pump()
check("empty filter result shows a message", app.page.empty_label.winfo_ismapped())
app.page.filter_var.set("")
app.page.sort_by("Name")
pump()
names = [app.page.tree.item(i, "values")[1] for i in app.page.tree.get_children()]
check("clicking a heading sorts", names == sorted(names, key=str.lower))
shot("pets_list", root)

# ---- Pet profile ---------------------------------------------------------------------
app.open_pet("PT001")
pump(0.3)
profile = dialogs(gui.PetProfile)[-1]
texts = [w.cget("text") for w in profile.winfo_children() if isinstance(w, tk.Label)]
check("profile starts with the allergy banner", texts and "DRUG ALLERGIES: Penicillin" in texts[0])
shot("pet_profile", profile)
profile.filter.set("Vaccine")
profile.render()
pump()
profile.destroy()

# ---- Global search ---------------------------------------------------------------------
app.global_search("Mochi")
pump(0.2)
results = dialogs(gui.SearchResults)[-1]
kinds = {r[0].title for r in results.results}
check("search finds the pet", "Pets" in kinds and any(r[1] == "PT001" for r in results.results))
shot("search", results)
results.destroy()

# ---- Another user's change appears without restarting ----------------------------------
app.show_page("owners")
pump()
other = core.create_managers()
with contextlib.redirect_stdout(io.StringIO()):
    core.load_all(other)
other[0].add(other[0].item_from_data(other[0].next_id(), {"name": "From Other PC", "phone": "0899999999"}))
check("refresh picks up another user's save", app.refresh_data() is True)
app.rerender()
pump()
check("the list shows it", any(app.page.tree.item(i, "values")[1] == "From Other PC" for i in app.page.tree.get_children()))

# ---- Dark theme --------------------------------------------------------------------------
app.show_page("today")
app.toggle_theme()
pump(0.5)
check("dark theme rebuilds the window", app.theme == "dark" and isinstance(app.page, gui.TodayPage))
shot("today_dark", root)
form = gui.AppointmentForm(app, app.appointments, preset={"date": "2026-12-01", "pet_id": "PT001"}, title="Book appointment")
pump(0.2)
shot("book_dark", form)
form.destroy()
app.toggle_theme()
pump()

# ---- Start-up with a broken file shows a clear message -----------------------------------
root.destroy()
(core.DATA_DIRECTORY / "vets.csv").write_text("vet_id,name\nVT001,X\n", encoding="utf-8-sig")
asked.clear()
gui.main()
check("broken data file: error dialog instead of a crash",
      asked and asked[-1][0] == "showerror" and "vets.csv" in asked[-1][2])

shutil.rmtree(tmp)
print("FAILED:" if fails else "ALL PASSED", fails or "")
