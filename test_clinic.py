"""Tests for the TA-feedback version: concurrency, medical records, vets/rooms/duration,
file upgrades, plus the older rules. Usage (from the pet.clinic folder): python test_clinic.py ."""
import builtins, contextlib, csv, io, os, shutil, subprocess, sys, tempfile, textwrap, time
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT / "clinic"))
sys.stdout.reconfigure(encoding="utf-8")
import main as app                      # noqa: E402
import csv_handler as ch                # noqa: E402  (same module objects the managers use)
from csv_handler import CSVHandler      # noqa: E402

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def fresh_data():
    """New temp data folder with the sample data loaded."""
    tmp = Path(tempfile.mkdtemp())
    app.DATA_DIRECTORY = tmp / "data"
    import sample_data
    sample_data.create_managers = app.create_managers
    with contextlib.redirect_stdout(io.StringIO()):
        sample_data.create_sample_data()
    return tmp


def managers():
    ms = app.create_managers()
    with contextlib.redirect_stdout(io.StringIO()):
        assert app.load_all(ms)
    return ms


def run(*inputs, hook=None):
    it = iter(inputs)
    old = builtins.input

    def fake(prompt=""):
        if hook:
            hook(prompt)
        return next(it)
    builtins.input = fake
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            app.main()
    finally:
        builtins.input = old
    left = list(it)
    assert not left, f"unused inputs {left}"
    return buf.getvalue()


def rows(name):
    with open(app.DATA_DIRECTORY / name, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


sys.path.insert(0, str(ROOT))
tmp = fresh_data()

# ============================== 3. two staff at once ==============================
owners_file = app.DATA_DIRECTORY / "owners.csv"
a = CSVHandler(owners_file, ["owner_id", "name", "phone"])
b = CSVHandler(owners_file, ["owner_id", "name", "phone"])
ra, rb = a.read_all(), b.read_all()
check("A saves first", a.write_all(ra + [{"owner_id": "OW900", "name": "A", "phone": "0811111111"}]))
check("B's stale save is refused as a conflict",
      b.write_all(rb + [{"owner_id": "OW901", "name": "B", "phone": "0822222222"}]) is False and b.last_error == "conflict")
ids = [r["owner_id"] for r in rows("owners.csv")]
check("A's record survives, B overwrote nothing", "OW900" in ids and "OW901" not in ids)
check("B sees the change on disk", b.changed_on_disk())
check("no temp or lock file left behind", not list(app.DATA_DIRECTORY.glob("*.tmp")) and not list(app.DATA_DIRECTORY.glob("*.lock")))

# Busy lock: another program is saving right now
ch.LOCK_WAIT_SECONDS = 0.3
lock = owners_file.with_name("owners.csv.lock")
lock.write_text("123")
fresh = CSVHandler(owners_file, ["owner_id", "name", "phone"])
rr = fresh.read_all()
check("save waits, then reports busy while another program holds the lock",
      fresh.write_all(rr) is False and fresh.last_error == "busy")
old = time.time() - 120
os.utime(lock, (old, old))
check("a stale lock from a crashed program is cleared", fresh.write_all(rr) and not lock.exists())

# Two users through the program's own Managers
user1, user2 = managers(), managers()
o1, o2 = user1[0], user2[0]
new1 = o1.item_from_data(o1.next_id(), {"name": "User One", "phone": "0811111111"})
check("user 1 adds an owner", o1.add(new1))
new2 = o2.item_from_data(o2.next_id(), {"name": "User Two", "phone": "0822222222"})
check("user 2 gets the same next ID from stale data, but the save is refused",
      new2.owner_id == new1.owner_id and o2.add(new2) is False and o2.csv_handler.last_error == "conflict")
check("user 2's failed add is rolled back in memory", all(x.name != "User Two" for x in o2.items))
check("refresh() loads user 1's change", o2.refresh() and o2.find_by_id(new1.owner_id) is not None)
retry = o2.item_from_data(o2.next_id(), {"name": "User Two", "phone": "0822222222"})
check("after reloading, user 2's retry gets a new ID and saves", retry.owner_id != new1.owner_id and o2.add(retry))

# Message in the menu when another user saved first
def other_user_saves(prompt):
    if prompt.startswith("Phone number"):
        other = managers()[0]
        other.add(other.item_from_data(other.next_id(), {"name": "Sneaky", "phone": "0833333333"}))
out = run("1", "1", "Late Writer", "0844444444", "0", "0", hook=other_user_saves)
check("menu explains the conflict and nothing is overwritten",
      app.SAVE_CONFLICT in out and any(r["name"] == "Sneaky" for r in rows("owners.csv"))
      and not any(r["name"] == "Late Writer" for r in rows("owners.csv")))

# Real processes: two programs each add 15 owners at the same time
script = textwrap.dedent(f"""
    import sys, contextlib, io
    sys.path.insert(0, r"{ROOT / 'clinic'}")
    import main as app
    from pathlib import Path
    app.DATA_DIRECTORY = Path(r"{app.DATA_DIRECTORY}")
    ms = app.create_managers()
    with contextlib.redirect_stdout(io.StringIO()):
        app.load_all(ms)
    owners = ms[0]
    added = 0
    while added < 15:
        item = owners.item_from_data(owners.next_id(), {{"name": sys.argv[1] + str(added), "phone": "0811111111"}})
        if owners.add(item):
            added += 1
        else:
            owners.load()   # conflict or busy: take the other program's changes, then retry
    print("done")
""")
worker = tmp / "worker.py"
worker.write_text(script, encoding="utf-8")
before = len(rows("owners.csv"))
procs = [subprocess.Popen([sys.executable, "-B", str(worker), tag], stdout=subprocess.PIPE, text=True) for tag in ("P", "Q")]
outs = [p.communicate(timeout=120)[0] for p in procs]
after = rows("owners.csv")
ids = [r["owner_id"] for r in after]
check("two real programs saving at once: all 30 owners kept, no lost update",
      len(after) == before + 30 and all("done" in o for o in outs))
check("two real programs saving at once: every ID unique", len(ids) == len(set(ids)))

# ============================== 1. medical records ==============================
shutil.rmtree(tmp)
tmp = fresh_data()
ms = managers()
owner_m, pet_m, appt_m, rec_m, vet_m, room_m = ms
check("sample data: 3 vets, 3 rooms, 24 pets, 25 appointments, 12 records",
      (len(vet_m.items), len(room_m.items), len(pet_m.items), len(appt_m.items), len(rec_m.items)) == (3, 3, 24, 25, 12))
mochi = pet_m.find_by_id("PT001")
check("pet stores drug allergies", mochi.allergies == "Penicillin" and "Allergies: Penicillin" in str(mochi))
check("pet without allergies shows '-'", "Allergies: -" in str(pet_m.find_by_id("PT002")))
good = {"pet_id": "PT002", "vet_id": "VT001", "date": "2026-12-01", "record_type": "vaccine", "details": "Rabies booster"}
check("valid vaccine record passes (type is case-insensitive)", rec_m.validate(good) == [])
check("type is stored as Vaccine", rec_m.item_from_data("MR999", good).record_type == "Vaccine")
bad = {"pet_id": "PT999", "vet_id": "VT999", "date": "2026-13-01", "record_type": "Surgery", "details": ""}
errs = rec_m.validate(bad)
check("record checks pet, vet, date, type and details",
      all(e in errs for e in ["Pet ID not found.", "Vet ID not found.", "Invalid date.",
                              "Type must be one of: Vaccine, Medication, Treatment.", "Please enter the details."]))
allergic = {"pet_id": "PT001", "vet_id": "VT001", "date": "2026-12-01", "record_type": "Medication", "details": "PENICILLIN G 2 ml"}
check("medication the pet is allergic to is blocked",
      rec_m.validate(allergic) == ["Pet PT001 is allergic to penicillin. Choose a different medication."])
check("allergy rule applies only to medications", rec_m.validate(dict(allergic, record_type="Treatment")) == [])
bella = pet_m.find_by_id("PT013") if pet_m.find_by_id("PT013").name == "Bella" else next(p for p in pet_m.items if p.name == "Bella")
two = rec_m.validate({"pet_id": bella.pet_id, "vet_id": "VT001", "date": "2026-12-01", "record_type": "Medication", "details": "Carprofen 25 mg"})
check("several allergies are each checked", two == [f"Pet {bella.pet_id} is allergic to carprofen. Choose a different medication."])
out = run("4", "4", "PT001", "0", "0")
check("pet history: search medical records by pet ID", "Found 2 matching record(s):" in out and "Rabies vaccine" in out)
out = run("2", "1", "Kiki", "Cat", "OW001", "none", "0", "0")
check("'none' allergies are stored empty", rows("pets.csv")[-1]["allergies"] == "" and "Record added successfully!" in out)
# PT001 has appointments AND records; remove its appointments first, then deleting must still be blocked
ms = managers()
for ap in [x for x in ms[2].items if x.pet_id == "PT001"]:
    ms[2].delete(ap.appointment_id)
allowed, reason = ms[1].can_delete("PT001")
check("pet with medical records cannot be deleted", not allowed and reason == "This pet still has medical records.")

# ============================== 2. vets, rooms, duration ==============================
shutil.rmtree(tmp)
tmp = fresh_data()
ms = managers()
owner_m, pet_m, appt_m, rec_m, vet_m, room_m = ms
# AP001: PT001, 2026-12-01 09:00-09:30, VT001, RM001
base = {"pet_id": "PT005", "date": "2026-12-01", "time": "09:15", "duration": "30", "vet_id": "VT001", "room_id": "RM003", "reason": "x"}
check("same vet, overlapping time -> vet busy", appt_m.validate(base) == ["Vet VT001 already has an appointment at that time."])
check("same room, overlapping time -> room busy",
      appt_m.validate(dict(base, vet_id="VT003", room_id="RM001")) == ["Room RM001 is already in use at that time."])
check("same pet, overlapping time -> pet busy",
      appt_m.validate(dict(base, pet_id="PT001", vet_id="VT003", room_id="RM003")) == ["Pet PT001 already has an appointment at that time."])
check("other vet, other room, same time -> allowed", appt_m.validate(dict(base, vet_id="VT003", room_id="RM003")) == [])
check("back-to-back (starts when the other ends) -> allowed", appt_m.validate(dict(base, time="09:30")) == [])
# AP003: PT002, 2026-12-01 10:30-11:00, VT003, RM003
check("ends exactly when the other starts -> allowed",
      appt_m.validate(dict(base, time="10:00", duration="30", vet_id="VT003", room_id="RM001")) == [])
check("long appointment overlapping a later one is caught",
      appt_m.validate(dict(base, time="09:30", duration="120", vet_id="VT003", room_id="RM002"))
      == ["Vet VT003 already has an appointment at that time."])
check("must start at or after opening time",
      appt_m.validate(dict(base, time="08:45", vet_id="VT003")) == ["The appointment must fit inside clinic hours (09:00-18:00)."])
check("must end by closing time",
      appt_m.validate(dict(base, time="17:45", vet_id="VT003")) == ["The appointment must fit inside clinic hours (09:00-18:00)."])
check("ending exactly at closing time is fine", appt_m.validate(dict(base, time="17:30", vet_id="VT003")) == [])
for d in ["20", "0", "135", "abc", "", "๓๐"]:
    check(f"duration {d!r} rejected",
          appt_m.validate(dict(base, duration=d, vet_id="VT003")) == ["Duration must be 15 to 120 minutes, in steps of 15."])
check("unknown vet and room rejected",
      appt_m.validate(dict(base, vet_id="VT999", room_id="RM999")) == ["Vet ID not found.", "Room ID not found."])
ap1 = appt_m.find_by_id("AP001")
check("editing an appointment does not clash with itself",
      appt_m.validate(ap1.to_row() | {"reason": "changed"}, exclude_id="AP001") == [])
check("vet with appointments cannot be deleted", vet_m.can_delete("VT001") == (False, "This vet still has appointments."))
check("room with appointments cannot be deleted", room_m.can_delete("RM001") == (False, "This room still has appointments."))
check("room names must be unique", room_m.validate({"name": "exam room 1"}) == ["A room with this name already exists."])
check("vet phone uses the same rule as owners", vet_m.validate({"name": "X", "phone": "12345", "specialty": "General"}) == ["Invalid phone number."])
out = run("3", "1", "PT005", "2026-12-01", "09:15", "30", "VT001", "RM003", "Check", "0", "0")
check("menu shows the vet clash", "* Vet VT001 already has an appointment at that time." in out)
out = run("3", "1", "PT005", "2026-12-01", "09:15", "30", "VT003", "RM003", "Check", "0", "0")
check("menu books a free vet and room at the same time", "Record added successfully! (ID: AP026)" in out)
check("appointment saved with vet, room and duration",
      rows("appointments.csv")[-1] | {} == {"appointment_id": "AP026", "pet_id": "PT005", "date": "2026-12-01", "time": "09:15",
                                            "reason": "Check", "vet_id": "VT003", "room_id": "RM003", "duration": "30"})
out = run("5", "5", "0", "6", "5", "0", "0")
check("vet and room menus list the resources", "Dr. Sarah Kim" in out and "RM003 | Surgery Room" in out)

# ============================== file upgrades ==============================
shutil.rmtree(tmp)
tmp = Path(tempfile.mkdtemp())
app.DATA_DIRECTORY = tmp / "data"
app.DATA_DIRECTORY.mkdir()
(app.DATA_DIRECTORY / "owners.csv").write_text("owner_id,name,phone\nOW001,Ann,0811111111\n", encoding="utf-8-sig")
(app.DATA_DIRECTORY / "pets.csv").write_text("pet_id,name,species,owner_id\nPT001,Mochi,Cat,OW001\n", encoding="utf-8-sig")
(app.DATA_DIRECTORY / "appointments.csv").write_text("appointment_id,pet_id,date,time,reason\n", encoding="utf-8-sig")
out = run("2", "5", "0", "0")
check("old pets.csv (no allergies column) still loads", "PT001 | Name: Mochi" in out and "added new column(s) allergies" in out)
run("2", "2", "PT001", "", "", "", "Sulfa", "0", "0")
check("first save writes the new header and keeps the row",
      list(rows("pets.csv")[0].keys()) == app.PetManager.item_class.FIELDNAMES and rows("pets.csv")[0]["allergies"] == "Sulfa")
(app.DATA_DIRECTORY / "appointments.csv").write_text("appointment_id,pet_id,date,time,reason\nAP001,PT001,2026-12-01,09:00,Old\n", encoding="utf-8-sig")
out = run()
check("old appointment without vet/room/duration is reported, program does not start",
      "appointments.csv AP001: Vet ID not found." in out and "Please fix the files" in out)

# ============================== older rules still hold ==============================
shutil.rmtree(tmp)
tmp = fresh_data()
out = run("9", "0")
check("main menu offers 0-6", "Invalid option. Please enter a number between 0 and 6." in out and "6. Manage Rooms" in out)
out = run("1", "3", "OW001", "0", "1", "1", "X", "123", "0", "0")
check("owner with pets still cannot be deleted", "!! Cannot delete this record: This owner still has pets." in out)
check("owner phone still validated", "* Invalid phone number." in out)
shutil.rmtree(tmp)
tmp = Path(tempfile.mkdtemp())
app.DATA_DIRECTORY = tmp / "data"
app.DATA_DIRECTORY.mkdir()
(app.DATA_DIRECTORY / "rooms.csv").write_bytes(b"")
run("0")
check("0-byte file still gets a header (rooms.csv)", (app.DATA_DIRECTORY / "rooms.csv").read_bytes().startswith(b"\xef\xbb\xbfroom_id,name"))
(app.DATA_DIRECTORY / "vets.csv").write_text("vet_id,name\nVT001,X\n", encoding="utf-8-sig")
check("wrong header still rejected", "The header of vets.csv is incorrect." in run())
h = CSVHandler(tmp, ["a"])
check("a folder path cannot be read or written", h.read_all() is None and h.write_all([]) is False and h.last_error == "locked")
shutil.rmtree(tmp)

print("FAILED:" if fails else "ALL PASSED", fails or "", f"({sum(1 for _ in [0])})" if False else "")
