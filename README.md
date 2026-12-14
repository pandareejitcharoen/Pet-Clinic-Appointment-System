# Pet Clinic Appointment System

CPE 102 group project. Register owners and pets, book appointments with a vet and a room,
and keep each pet's medical record (vaccines, medications, treatments, drug allergies).
Several staff can use it at the same time on the same `data/` folder.

| Member | Part |
|---|---|
| อลิซ | BaseManager, AppointmentManager |
| รวงข้าว | main.py, PetManager |
| ผักบุ้ง | OwnerManager |

## Files

```
clinic/
  csv_handler.py   read/write CSV, version check, lock file, safe write
  models.py        Owner, Pet, Appointment, Vet, Room, MedicalRecord
  managers.py      one Manager per record type (all rules live here)
  main.py          terminal menu
gui.py             desktop window (Tkinter), uses the same Managers
sample_data.py     fills data/ with example records
test_clinic.py     62 checks of the rules and saving
test_gui.py        40 checks of the window
design/ui_design.html   user flows, wireframes, design system, screenshots
data/              CSV files (UTF-8 with BOM)
```

## How to run

Python 3.10 or newer. Nothing to install (Tkinter comes with Python on Windows).
Run each command from the project folder.

Terminal program:

```powershell
python clinic/main.py
```

Desktop window:

```powershell
python gui.py
```

Fill `data/` with example records (3 vets, 3 rooms, 20 owners, 24 pets, 25 appointments,
12 medical records). Run it on an empty `data/` folder:

```powershell
python sample_data.py
```

Tests (both work on temporary copies, so `data/` is not changed):

```powershell
python test_clinic.py .
```

```powershell
python test_gui.py
```

`python test_gui.py --shots` also saves screenshots to `design/screenshots/`.

### Using the window

- **Today**: schedule for one day, one column per vet (switch to rooms). Click a block to
  edit, move or cancel it. The red line is the current time.
- **+ Book appointment**: choose the pet, date, duration, vet and room. Busy start times are
  greyed out with the reason, so a clash is shown before you save.
- **Pets → Open profile**: allergy banner, owner phone (Copy), upcoming appointments and
  medical history with filters.
- **+ Medical record**: for Medication, the details are checked against the pet's
  allergies while you type, and Save stays disabled until it is safe.
- Keys: `Ctrl+K` search, `Enter` save, `Esc` cancel, `Delete` delete the selected row.

## Two staff at the same time

Every file remembers a fingerprint (SHA-256) from when it was read. Saving first takes
`<file>.lock`, checks that the fingerprint has not changed, writes a temporary file and then
swaps it in. So:

| Situation | What happens |
|---|---|
| Someone else saved first (`conflict`) | Nothing is overwritten. The latest data is loaded, your form keeps what you typed, and you save again. |
| Someone else is saving right now (`busy`) | Waits up to 3 seconds, then asks "Try again?". |
| File cannot be written (`locked`) | Asks you to close the file (usually open in Excel). |
| A program crashed while saving | Its lock is removed after 30 seconds; the CSV is never half written. |

## Test checklist

Automatic checks: `test_clinic.py` (rules) and `test_gui.py` (window). Tick by hand when
showing the project.

### Owners
- [ ] Empty name is refused.
- [ ] Phone with letters, or not 9-10 digits, is refused.
- [ ] Owner who still has pets cannot be deleted; the message names the pets.

### Pets
- [ ] Empty name or species is refused.
- [ ] Owner ID that does not exist is refused.
- [ ] Allergies may be empty or comma separated (`Penicillin, Sulfa`).
- [ ] Pet with appointments or medical records cannot be deleted.

### Appointments
- [ ] Pet, vet or room that does not exist is refused.
- [ ] Wrong date (`2026-02-30`) or time (`25:00`) is refused.
- [ ] Duration 10, 130 or 20 is refused; 15, 30 ... 120 are accepted.
- [ ] 17:45 for 30 minutes (ends after 18:00) and 08:30 are refused.
- [ ] Same vet at an overlapping time is refused.
- [ ] Same room at an overlapping time is refused.
- [ ] Same pet at an overlapping time is refused.
- [ ] Back-to-back (09:00-09:30 then 09:30) is accepted.
- [ ] Editing an appointment does not clash with itself.
- [ ] In the window, busy times are greyed out with the reason.

### Medical records
- [ ] Pet or vet that does not exist is refused.
- [ ] Type other than Vaccine, Medication or Treatment is refused (`vaccine` is accepted as Vaccine).
- [ ] Empty details are refused.
- [ ] Medication containing a drug the pet is allergic to is refused
      ("Pet PT001 is allergic to penicillin...").
- [ ] The same text as a Vaccine or Treatment is accepted.
- [ ] In the window, the warning appears while typing and Save is disabled.

### Vets and rooms
- [ ] Vet with empty name, phone or specialty, or a wrong phone, is refused.
- [ ] Vet with appointments or medical records cannot be deleted.
- [ ] Room with an empty or duplicate name is refused.
- [ ] Room with appointments cannot be deleted.

### Saving and files
- [ ] Saved: the record appears and a toast says "Saved ...".
- [ ] Conflict: run two copies, save in both; the second is refused, reloads and keeps its input.
- [ ] Busy: while another copy holds the lock, the save waits, then asks to try again.
- [ ] Locked: open a CSV in Excel and save; the message asks to close it.
- [ ] Data changed by another copy appears after switching back to the window.
- [ ] Wrong CSV header or unreadable file: the program stops at start with a message
      instead of overwriting the data.
- [ ] Old CSV files (without allergies, vet, room, duration) open and get the new columns.
- [ ] Deleting asks for confirmation naming the record.
- [ ] `python clinic/main.py` still works after using the window.
