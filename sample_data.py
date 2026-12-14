"""Fill the CSV files with sample data: 3 vets, 3 rooms, 20 owners, 24 pets,
25 appointments and 12 medical records.

How to run: python sample_data.py

Every record goes through the program's own validate() and add(),
so the sample data follows the same rules as data typed in by a user.
The script only runs when all the files are empty, so it never
duplicates or overwrites real records.
"""

import sys
from pathlib import Path

# main.py may sit next to this file or inside the clinic folder
sys.path.insert(0, str(Path(__file__).resolve().parent / "clinic"))

from main import SAVE_FAILED, create_managers, load_all  # noqa: E402 (needs sys.path above)

# (name, phone, specialty) -> VT001, VT002, VT003
VETS = [
    ("Sarah Kim", "0811110001", "General practice"),
    ("Daniel Brooks", "0811110002", "Surgery"),
    ("Mei Lin", "0811110003", "Exotic animals"),
]

# Room names -> RM001, RM002, RM003
ROOMS = ["Exam Room 1", "Exam Room 2", "Surgery Room"]

# Every sample appointment lasts 30 minutes; vets and rooms take turns
APPOINTMENT_MINUTES = "30"

# Known drug allergies, by pet name (other pets have none)
PET_ALLERGIES = {
    "Mochi": "Penicillin",
    "Max": "Sulfa",
    "Bella": "Penicillin, Carprofen",
}

# (pet_id, vet_id, date, type, details); pet IDs follow the order of SAMPLE_DATA below
MEDICAL_RECORDS = [
    ("PT001", "VT001", "2026-11-01", "Vaccine", "Rabies vaccine"),
    ("PT001", "VT001", "2026-11-01", "Medication", "Doxycycline 25 mg, 5 days"),
    ("PT002", "VT001", "2026-11-02", "Vaccine", "DHPP vaccine"),
    ("PT003", "VT003", "2026-11-03", "Treatment", "Teeth trimming"),
    ("PT004", "VT002", "2026-11-04", "Treatment", "Wound stitched after surgery"),
    ("PT004", "VT002", "2026-11-04", "Medication", "Amoxicillin 100 mg, 7 days"),
    ("PT005", "VT001", "2026-11-05", "Vaccine", "FVRCP vaccine"),
    ("PT008", "VT003", "2026-11-06", "Treatment", "Fin rot salt bath"),
    ("PT010", "VT003", "2026-11-07", "Treatment", "Beak trim"),
    ("PT012", "VT001", "2026-11-08", "Vaccine", "Rabies vaccine"),
    ("PT012", "VT002", "2026-11-08", "Medication", "Meloxicam 1 mg, 3 days"),
    ("PT014", "VT003", "2026-11-09", "Treatment", "Shell cleaning"),
]

# One entry per owner: (name, phone, pets)
# Each pet: (pet name, species, [(date, time, reason), ...])

SAMPLE_DATA = [
    ("Hiroshi Tanaka", "0812345678", [
        ("Mochi", "Cat", [("2026-12-01", "09:00", "Annual vaccination"),
                          ("2026-12-15", "09:00", "Booster shot")]),
        ("Lucky", "Dog", [("2026-12-01", "10:30", "Skin rash check")]),
    ]),
    ("Emily Carter", "0898765432", [
        ("Pudding", "Rabbit", [("2026-12-02", "13:00", "Dental cleaning")]),
    ]),
    ("Alexander Bernardette", "021234567", [
        ("Max", "Dog", [("2026-12-03", "15:30", "Follow-up after surgery")]),
    ]),
    ("Lukas Müller", "0861112233", [
        ("Snow", "Cat", [("2026-12-04", "09:30", "Vaccination")]),
    ]),
    ("Sofia Rossi", "0823344556", [
        ("Bobby", "Dog", [("2026-12-04", "11:00", "Ear infection")]),
        ("Coco", "Dog", [("2026-12-04", "11:30", "Nail trimming")]),
    ]),
    ("Mateo González", "0835566778", [
        ("Nemo", "Fish", [("2026-12-05", "10:00", "Fin rot check")]),
    ]),
    ("Jack Thompson", "0847788990", [
        ("Tiger", "Cat", [("2026-12-05", "14:00", "Neutering")]),
    ]),
    ("Wang Yi Bo", "0859900112", [
        ("Kiwi", "Bird", [("2026-12-07", "09:00", "Beak check")]),
    ]),
    ("Priya Sharma", "0611223344", [
        ("Rocky", "Dog", [("2026-12-07", "13:30", "Limping")]),
        ("Bella", "Dog", [("2026-12-08", "10:30", "Vaccination")]),
    ]),
    ("Camille Dubois", "0622334455", [
        ("Milo", "Cat", [("2026-12-08", "15:00", "Weight check")]),
    ]),
    ("Erik Johnson", "0633445566", [
        ("Shell", "Turtle", [("2026-12-09", "09:00", "Shell care")]),
    ]),
    ("Anna Kowalska", "0644556677", [
        ("Luna", "Cat", [("2026-12-09", "11:30", "Dental cleaning")]),
    ]),
    ("Jack Thompson", "0655667788", [
        ("Buddy", "Dog", [("2026-12-10", "10:00", "Skin allergy")]),
    ]),
    ("Maxine Johnson", "0666778899", [
        ("Hammy", "Hamster", [("2026-12-10", "16:00", "General check-up")]),
    ]),
    ("Robert Hansen", "0677889900", [
        ("Simba", "Cat", [("2026-12-11", "09:30", "Deworming")]),
        ("Nala", "Cat", [("2026-12-11", "10:00", "Deworming")]),
    ]),
    ("James Wilson", "0688990011", [
        ("Oreo", "Rabbit", [("2026-12-14", "14:30", "Teeth trimming")]),
    ]),
    ("Olivia Martinez", "0699001122", [
        ("Duke", "Dog", [("2026-12-14", "16:00", "Vaccination")]),
    ]),
    ("Emma Devis", "0911223344", [
        ("Ginger", "Cat", [("2026-12-16", "10:30", "Eye infection")]),
    ]),
    ("Liam Johnson", "0922334455", [
        ("Charlie", "Dog", [("2026-12-16", "13:00", "Annual check-up")]),
    ]),
    ("Ava Thompson", "0933445566", [
        ("Peanut", "Guinea pig", [("2026-12-17", "11:00", "Weight loss")]),
    ]),
]


def add_record(manager, data):
    """Validate data, create a new ID, then add and save the record.

    Returns the new object, or None if the data is invalid or could not be saved.
    """
    errors = manager.validate(data)
    if errors:
        print(f"Skipped {data}: {', '.join(errors)}")
        return None

    item = manager.item_from_data(manager.next_id(), data)
    if not manager.add(item):
        print(SAVE_FAILED)
        return None
    return item


def create_sample_data():
    # Create and link the Managers the same way main() does
    managers = create_managers()
    (owner_manager, pet_manager, appointment_manager,
     medical_record_manager, vet_manager, room_manager) = managers

    # Same loading and checking as main(): stop if any file is broken
    if not load_all(managers):
        return

    # Never mix sample data with records that are already there
    if any(manager.items for manager in managers):
        print("The data files already contain records. Empty them first to load sample data.")
        return

    # Resources first, because appointments and medical records refer to them
    for vet_name, phone, specialty in VETS:
        if add_record(vet_manager, {"name": vet_name, "phone": phone, "specialty": specialty}) is None:
            return
    for room_name in ROOMS:
        if add_record(room_manager, {"name": room_name}) is None:
            return

    appointment_count = 0
    for owner_name, phone, pets in SAMPLE_DATA:
        owner = add_record(owner_manager, {"name": owner_name, "phone": phone})
        if owner is None:
            return

        for pet_name, species, appointments in pets:
            # The owner ID comes from the owner just created, e.g. OW001
            pet = add_record(pet_manager, {
                "name": pet_name,
                "species": species,
                "owner_id": owner.owner_id,
                "allergies": PET_ALLERGIES.get(pet_name, ""),
            })
            if pet is None:
                return

            for date, time, reason in appointments:
                # Vets and rooms take turns: VT001/RM001, VT002/RM002, VT003/RM003, ...
                turn = appointment_count % len(VETS)
                appointment = add_record(appointment_manager, {
                    "pet_id": pet.pet_id,
                    "date": date,
                    "time": time,
                    "duration": APPOINTMENT_MINUTES,
                    "vet_id": vet_manager.items[turn].vet_id,
                    "room_id": room_manager.items[turn].room_id,
                    "reason": reason,
                })
                if appointment is None:
                    return
                appointment_count += 1

    for pet_id, vet_id, date, record_type, details in MEDICAL_RECORDS:
        if add_record(medical_record_manager, {
            "pet_id": pet_id, "vet_id": vet_id, "date": date,
            "record_type": record_type, "details": details,
        }) is None:
            return

    print(f"Added {len(vet_manager.items)} vets, {len(room_manager.items)} rooms, "
          f"{len(owner_manager.items)} owners, {len(pet_manager.items)} pets, "
          f"{len(appointment_manager.items)} appointments "
          f"and {len(medical_record_manager.items)} medical records.")


if __name__ == "__main__":
    create_sample_data()