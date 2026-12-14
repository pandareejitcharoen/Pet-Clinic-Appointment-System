"""Fill appointments.csv with 25 sample appointments.

How to run: python sample_appointments.py

Needs pets PT001 to PT024 in pets.csv, and at least one vet and one room,
because every appointment must belong to a pet, a vet and a room that exist.
Each appointment goes through the program's own validate() and add(), so it
follows the same rules as user input. The script only runs when
appointments.csv is empty, so it never duplicates or overwrites real appointments.
"""

import sys
from pathlib import Path

# main.py may sit next to this file or inside the clinic folder
sys.path.insert(0, str(Path(__file__).resolve().parent / "clinic"))

from main import SAVE_FAILED, create_managers, load_all  # noqa: E402 (needs sys.path above)

# Every sample appointment lasts 30 minutes; the vets and rooms in the files take turns
APPOINTMENT_MINUTES = "30"

# (pet_id, date, time, reason) - IDs AP001 to AP025 are created in this order
SAMPLE_APPOINTMENTS = [
    ("PT001", "2026-12-01", "09:00", "Annual vaccination"),
    ("PT001", "2026-12-15", "09:00", "Booster shot"),
    ("PT002", "2026-12-01", "10:30", "Skin rash check"),
    ("PT003", "2026-12-02", "13:00", "Dental cleaning"),
    ("PT004", "2026-12-03", "15:30", "Follow-up after surgery"),
    ("PT005", "2026-12-04", "09:30", "Vaccination"),
    ("PT006", "2026-12-04", "11:00", "Ear infection"),
    ("PT007", "2026-12-04", "11:30", "Nail trimming"),
    ("PT008", "2026-12-05", "10:00", "Fin rot check"),
    ("PT009", "2026-12-05", "14:00", "Neutering"),
    ("PT010", "2026-12-07", "09:00", "Beak check"),
    ("PT011", "2026-12-07", "13:30", "Limping"),
    ("PT012", "2026-12-08", "10:30", "Vaccination"),
    ("PT013", "2026-12-08", "15:00", "Weight check"),
    ("PT014", "2026-12-09", "09:00", "Shell care"),
    ("PT015", "2026-12-09", "11:30", "Dental cleaning"),
    ("PT016", "2026-12-10", "10:00", "Skin allergy"),
    ("PT017", "2026-12-10", "16:00", "General check-up"),
    ("PT018", "2026-12-11", "09:30", "Deworming"),
    ("PT019", "2026-12-11", "10:00", "Deworming"),
    ("PT020", "2026-12-14", "14:30", "Teeth trimming"),
    ("PT021", "2026-12-14", "16:00", "Vaccination"),
    ("PT022", "2026-12-16", "10:30", "Eye infection"),
    ("PT023", "2026-12-16", "13:00", "Annual check-up"),
    ("PT024", "2026-12-17", "11:00", "Weight loss"),
]


def create_sample_appointments():
    # AppointmentManager checks pets, vets and rooms, so create every Manager like main() does
    managers = create_managers()
    appointment_manager, vet_manager, room_manager = managers[2], managers[4], managers[5]

    # Same loading and checking as main(): stop if any file is broken
    if not load_all(managers):
        return

    # Never mix sample data with appointments that are already there
    if appointment_manager.items:
        print("appointments.csv already contains records. Empty it first to load sample data.")
        return
    if not vet_manager.items or not room_manager.items:
        print("Add at least one vet and one room first (or run sample_data.py on empty files).")
        return

    for number, (pet_id, date, time, reason) in enumerate(SAMPLE_APPOINTMENTS):
        # The vets and rooms in the files take turns
        vet = vet_manager.items[number % len(vet_manager.items)]
        room = room_manager.items[number % len(room_manager.items)]
        data = {"pet_id": pet_id, "date": date, "time": time, "duration": APPOINTMENT_MINUTES,
                "vet_id": vet.vet_id, "room_id": room.room_id, "reason": reason}

        # Same steps as handle_add(): validate, create an ID, build the object, save
        errors = appointment_manager.validate(data)
        if errors:
            print(f"Stopped at {pet_id} {date} {time}: {', '.join(errors)}")
            return

        item_id = appointment_manager.next_id()
        appointment = appointment_manager.item_from_data(item_id, data)
        if not appointment_manager.add(appointment):
            print(SAVE_FAILED)
            return

    print(f"Added {len(appointment_manager.items)} appointments.")


if __name__ == "__main__":
    create_sample_appointments()
