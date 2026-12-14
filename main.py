"""
Pet Clinic Appointment System: program entry point.

Shows the main menu, sends each choice to a sub-menu, and runs the commands
that add, update, delete, search and show owners, pets and appointments.

How to run: python main.py
main.py works from either place:
    pet.clinic/main.py          (next to the clinic folder)
    pet.clinic/clinic/main.py   (inside the clinic folder)
The data folder is always pet.clinic/data.
"""

import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Find the project folders
# ---------------------------------------------------------------------------
# The folder that holds main.py, whichever folder you run from
PROJECT_DIRECTORY = Path(__file__).resolve().parent
# managers.py, models.py and csv_handler.py live in the clinic folder
CLINIC_DIRECTORY = PROJECT_DIRECTORY / "clinic"

# If main.py was moved inside the clinic folder, there is no clinic folder next
# to it: the folder that holds main.py IS the clinic folder, one level down.
if not CLINIC_DIRECTORY.is_dir():
    CLINIC_DIRECTORY = PROJECT_DIRECTORY
    PROJECT_DIRECTORY = PROJECT_DIRECTORY.parent

# Python's search path (sys.path) needs both folders, before the import below:
#   - the clinic folder, because managers.py imports its neighbors without a dot
#     (from csv_handler import ...)
#   - the project folder, so "from clinic.managers import" can find the clinic package
if str(CLINIC_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(CLINIC_DIRECTORY))
if str(PROJECT_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIRECTORY))

from clinic.managers import (  # noqa: E402 (needs sys.path above)
    AppointmentManager, MedicalRecordManager, OwnerManager, PetManager, RoomManager, VetManager,
)

# The CSV files always live in pet.clinic/data
DATA_DIRECTORY = PROJECT_DIRECTORY / "data"

# Shown by every command when saving fails, so the messages are written in one place only
SAVE_FAILED = "!! Save failed. (Please close the CSV file in Excel and try again)"
SAVE_CONFLICT = ("!! Another user changed this data while you were working. "
                 "Nothing was overwritten; the latest data has been loaded, please try again.")
SAVE_BUSY = "!! Another user is saving this data right now. Please try again in a moment."


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------
def show_errors(errors):
    """Show every error message returned by validate(), one per line."""
    print("!! Errors found. Please check your input !! :")
    for error in errors:
        print(f" * {error}")


def show_items(items):
    """Show records one per line; print(item) uses the class's __str__()."""
    if not items:
        print("No records yet.")
        return
    for item in items:
        print(item)


def report_save_failed(manager):
    """Explain why a save failed. Nothing was written in any of these cases.

    "conflict": another user saved first, so reload their version before trying again
    "busy":     another user is saving at this moment
    otherwise:  the file is locked, usually because it is open in Excel
    """
    reason = manager.csv_handler.last_error
    if reason == "conflict":
        manager.load()
        print(SAVE_CONFLICT)
    elif reason == "busy":
        print(SAVE_BUSY)
    else:
        print(SAVE_FAILED)


# ---------------------------------------------------------------------------
# Commands of the sub-menu (one function per menu option)
# ---------------------------------------------------------------------------
def handle_add(manager):
    """Add a record: ask for the data, validate it, create a new ID, then save."""
    print(f"\n[Add New {manager.title}]")
    data = manager.prompt_data()

    errors = manager.validate(data)
    if errors:
        show_errors(errors)
        return   # invalid data: nothing is saved

    item_id = manager.next_id()
    item = manager.item_from_data(item_id, data)
    if manager.add(item):
        print(f"Record added successfully! (ID: {item_id})")
    else:
        report_save_failed(manager)


def handle_update(manager):
    """Update a record's details. The ID stays the same; only the other fields change."""
    print(f"\n[Update {manager.title} Information]")
    target_id = input("Enter the ID to update: ").strip()
    old_item = manager.find_by_id(target_id)
    if old_item is None:
        print("ID not found in the system.")
        return

    print("Current information:", old_item)
    print("(Press Enter to skip any field you do not want to change)")
    updated_data = manager.prompt_data(old_item)

    # exclude_id: a record must not count as clashing with itself
    errors = manager.validate(updated_data, exclude_id=target_id)
    if errors:
        show_errors(errors)
        return

    if manager.update(target_id, updated_data):
        print("Information updated successfully.")
    else:
        report_save_failed(manager)


def handle_delete(manager):
    """Delete a record after three checks: the ID exists, the rules allow it, the user types yes."""
    print(f"\n[Delete {manager.title} Information]")
    target_id = input("Enter the ID to delete: ").strip()
    target_item = manager.find_by_id(target_id)
    if target_item is None:
        print("ID not found in the system.")
        return

    # can_delete() says no when other records still refer to this one
    can_remove, reason = manager.can_delete(target_id)
    if not can_remove:
        print(f"!! Cannot delete this record: {reason}")
        return

    print("Record to be deleted:", target_item)
    confirm = input("Are you sure you want to delete this record? (Yes/No): ").strip().lower()
    if confirm != "yes":
        print("Deletion canceled.")
        return

    if manager.delete(target_id):
        print("Record deleted from the system.")
    else:
        report_save_failed(manager)


def handle_search(manager):
    """Search every column for a keyword and show the matching records."""
    print(f"\n[Search {manager.title} Information]")
    keyword = input("Enter search keyword (Name or ID): ").strip()
    if keyword == "":
        print("Please enter a search keyword.")
        return

    matched_items = manager.search(keyword)
    if len(matched_items) == 0:
        print("No matching records found.")
    else:
        print(f"Found {len(matched_items)} matching record(s):")
        show_items(matched_items)


# ---------------------------------------------------------------------------
# Menus
# ---------------------------------------------------------------------------
def refresh_all(all_managers):
    """Reload any file another user saved since we last read it.

    Called before every menu, so each user works on the latest data.
    Returns False if a newer file cannot be loaded.
    """
    for manager in all_managers:
        if not manager.refresh():
            return False
    return True


def manager_menu(manager, all_managers):
    """Sub-menu for one kind of record: add, update, delete, search or show all.

    The same menu works for every kind of record, because every
    Manager inherits the same methods from BaseManager (polymorphism).
    """
    while True:
        # Another user may have saved while this menu was open: load their changes first
        if not refresh_all(all_managers):
            print("!! The data files changed and could not be reloaded. Please restart the program.")
            break
        print(f"\n=== {manager.title} Menu ===")
        print("[1] Add New Record")
        print("[2] Update Record")
        print("[3] Delete Record")
        print("[4] Search Record")
        print("[5] Show All Records")
        print("[0] Back to Main Menu")
        menu_choice = input("Select an option (0-5): ").strip()

        if menu_choice == "1":
            handle_add(manager)
        elif menu_choice == "2":
            handle_update(manager)
        elif menu_choice == "3":
            handle_delete(manager)
        elif menu_choice == "4":
            handle_search(manager)
        elif menu_choice == "5":
            show_items(manager.items)
        elif menu_choice == "0":
            break   # leave the sub-menu; main() shows the main menu again
        else:
            print("Please enter a number between 0 and 5 only.")


# ---------------------------------------------------------------------------
# Start-up
# ---------------------------------------------------------------------------
def load_all(all_managers):
    """Load every CSV file, then check the records against each other.

    Returns True only when every file loads and every record follows the rules.
    main(), sample_data.py and sample_appointments.py all use this function.
    """
    # Pass 1: read each file; a broken row or a repeated ID stops the load
    error_files = []
    for manager in all_managers:
        if not manager.load():
            error_files.append(manager.csv_handler.file_path.name)
    if len(error_files) > 0:
        print("!! Error loading files:", ", ".join(error_files))
        print("Please check the files before starting the program.")
        return False

    # Pass 2: check links between files (pets need owners, appointments need
    # pets, vets and rooms), which is only possible once every file is loaded
    problems = []
    for manager in all_managers:
        problems.extend(manager.check_items())
    if len(problems) > 0:
        print("!! Invalid data found in the files:")
        for problem in problems:
            print(f" * {problem}")
        print("Please fix the files before starting the program.")
        return False
    return True


def create_managers():
    """Create every Manager and link them to each other.

    Returns them in main-menu order:
    [owners, pets, appointments, medical records, vets, rooms].
    main(), sample_data.py and sample_appointments.py all use this function,
    so the links are set up in one place only.
    """
    owner_manager = OwnerManager(DATA_DIRECTORY / "owners.csv")
    vet_manager = VetManager(DATA_DIRECTORY / "vets.csv")
    room_manager = RoomManager(DATA_DIRECTORY / "rooms.csv")
    pet_manager = PetManager(DATA_DIRECTORY / "pets.csv", owner_manager)
    appointment_manager = AppointmentManager(DATA_DIRECTORY / "appointments.csv",
                                             pet_manager, vet_manager, room_manager)
    medical_record_manager = MedicalRecordManager(DATA_DIRECTORY / "medical_records.csv",
                                                  pet_manager, vet_manager)

    # Link back the other way; can_delete() uses these to find related records
    owner_manager.pet_manager = pet_manager
    pet_manager.appointment_manager = appointment_manager
    pet_manager.medical_record_manager = medical_record_manager
    vet_manager.appointment_manager = appointment_manager
    vet_manager.medical_record_manager = medical_record_manager
    room_manager.appointment_manager = appointment_manager

    return [owner_manager, pet_manager, appointment_manager,
            medical_record_manager, vet_manager, room_manager]


def main():
    """Create and link the Managers, load the CSV files, then run the main menu."""
    all_managers = create_managers()
    (owner_manager, pet_manager, appointment_manager,
     medical_record_manager, vet_manager, room_manager) = all_managers

    # Stop before showing the menu if any file is broken, so no data is overwritten
    if not load_all(all_managers):
        return

    while True:
        print("\n==========================================")
        print("      Pet Clinic Management System        ")
        print("==========================================")
        print("1. Manage Pet Owners")
        print("2. Manage Pets")
        print("3. Manage Appointments")
        print("4. Manage Medical Records")
        print("5. Manage Vets")
        print("6. Manage Rooms")
        print("0. Exit Program")
        main_choice = input("Please select a main menu option (0-6): ").strip()

        if main_choice == "1":
            manager_menu(owner_manager, all_managers)
        elif main_choice == "2":
            manager_menu(pet_manager, all_managers)
        elif main_choice == "3":
            manager_menu(appointment_manager, all_managers)
        elif main_choice == "4":
            manager_menu(medical_record_manager, all_managers)
        elif main_choice == "5":
            manager_menu(vet_manager, all_managers)
        elif main_choice == "6":
            manager_menu(room_manager, all_managers)
        elif main_choice == "0":
            print("Thank you for using the Pet Clinic Management System. Goodbye!")
            break
        else:
            print("Invalid option. Please enter a number between 0 and 6.")


# Run main() only when started with "python main.py", not when another file imports main
if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        # Ctrl+C (or closing the input) during a demo ends the program quietly,
        # without a long error message. Every saved change is already in the CSV files.
        print("\nProgram closed.")
