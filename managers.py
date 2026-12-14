"""
# Alice -- BaseManager, AppointmentManager
# Pakbung -- OwnerManager
# Ruangkhaow -- PetManager

# Added after TA feedback:
#   MedicalRecordManager -- vaccines, medications and treatments (with drug-allergy check)
#   VetManager, RoomManager -- clinic resources used by appointments

Manager classes: BaseManager and one Manager for each kind of record.

BaseManager holds the methods every kind of record shares: load, save, add, update, delete and search.
Every other Manager inherits them and writes only what differs:
prompt_data, validate, item_from_data and can_delete.
"""

from datetime import datetime

# csv_handler.py and models.py sit in this same folder (clinic/).
# main.py puts this folder on Python's search path, so they import without a dot.
from csv_handler import CSVHandler
from models import Appointment, MedicalRecord, Owner, Pet, Room, Vet

# Clinic rules for appointments
CLINIC_OPEN = "09:00"        # first possible start time
CLINIC_CLOSE = "18:00"       # every appointment must end by this time
MIN_DURATION = 15            # minutes
MAX_DURATION = 120           # minutes
DURATION_STEP = 15           # durations go up in 15-minute steps: 15, 30, 45 ...

# Kinds of medical record
RECORD_TYPES = ["Vaccine", "Medication", "Treatment"]


def ask(label, current_value = None):
    """Ask the user for one value.

    When adding, current_value is None, so the question is asked as usual.
    When editing, the old value is shown in [ ]; pressing Enter keeps it.
    """
    if current_value is None:
        return input(f"{label}: ").strip()
    value = input(f"{label} [{current_value}]: ").strip()
    return value if value else current_value


def is_valid_datetime(value, fmt):
    """Check that value matches fmt and is a real date or time.

    strptime turns the text into a datetime and raises ValueError if the
    format is wrong or the date does not exist. strftime turns it back into
    text, which is compared with the original to require leading zeros:
    "2026-1-5" becomes "2026-01-05", which does not match, so it fails.
    """
    try:
        return datetime.strptime(value, fmt).strftime(fmt) == value
    except ValueError:
        return False


def is_valid_phone(phone):
    """A phone number is 9 or 10 digits, 0-9 only.

    isascii() rejects Thai digits such as ๐๘๑, which isdigit() accepts.
    Used by both OwnerManager and VetManager, so the rule lives in one place.
    """
    return phone.isascii() and phone.isdigit() and 9 <= len(phone) <= 10


def to_minutes(time_text):
    """Turn "HH:MM" into minutes after midnight, e.g. "09:30" -> 570."""
    hours, minutes = time_text.split(":")
    return int(hours) * 60 + int(minutes)


def is_valid_duration(duration):
    """A duration is a whole number of minutes from 15 to 120, in 15-minute steps."""
    if not (duration.isascii() and duration.isdigit()):
        return False
    minutes = int(duration)
    return MIN_DURATION <= minutes <= MAX_DURATION and minutes % DURATION_STEP == 0


class BaseManager:
    # Child classes must set these values
    title = ""          # name shown in the menu, e.g. "Owners"
    item_class = None   # data class, e.g. Owner
    id_field = ""       # ID column, e.g. "owner_id"
    prefix = ""         # ID prefix, e.g. "OW"

    def __init__(self, file_path):
        self.items = []   # every record, kept in memory
        # OLD_FIELDNAMES (only some classes have it) lets files from an older version be upgraded
        self.csv_handler = CSVHandler(file_path, self.item_class.FIELDNAMES,
                                      getattr(self.item_class, "OLD_FIELDNAMES", None))

    def get_id(self, item):
        """Return the ID of item. Works for every class because it reads to_row()."""
        return item.to_row()[self.id_field]

    def find_index(self, item_id):
        """Return the position of a record in self.items, or None if not found."""
        for index, item in enumerate(self.items):
            if self.get_id(item) == item_id:
                return index
        return None

    def load(self):
        """Load records from the file into self.items. Returns True on success."""
        rows = self.csv_handler.read_all()
        if rows is None:
            return False

        file_name = self.csv_handler.file_path.name
        items = []
        seen_ids = set()   # IDs found so far, to catch the same ID used twice
        # Row 1 of the file is the header, so data starts at row 2
        for row_number, row in enumerate(rows, start=2):
            try:
                item = self.item_class.from_row(row)
            except ValueError as error:
                # Stop here: skipping the row would delete it on the next save
                print(f"{file_name} row {row_number} is invalid: {error}")
                return False

            item_id = self.get_id(item)
            # Two records with one ID would make find_by_id, update and delete pick the wrong one
            if item_id in seen_ids:
                print(f"{file_name} row {row_number} is invalid: ID {item_id} is used more than once")
                return False
            seen_ids.add(item_id)
            items.append(item)

        # Replace self.items only when every row is valid
        self.items = items
        return True

    def refresh(self):
        """Reload the file if another program saved it since we last read it.

        main.py calls this before showing a menu, so each user works on the
        latest data. Returns False only if the newer file cannot be loaded.
        """
        if self.csv_handler.changed_on_disk():
            return self.load()
        return True

    def check_items(self):
        """Check every loaded record with the same rules as the menu (validate).

        A CSV file can be edited outside the program, so a record may break a
        rule even though its row loaded fine, e.g. a pet whose owner does not
        exist or two appointments at the same time.
        Call this only after all three files are loaded, because the rules
        look up records in the other Managers.
        Returns a list of problem messages; an empty list means every record is valid.
        """
        problems = []
        for item in self.items:
            item_id = self.get_id(item)
            # exclude_id=item_id so a record is not counted as clashing with itself
            for error in self.validate(item.to_row(), exclude_id=item_id):
                problems.append(f"{self.csv_handler.file_path.name} {item_id}: {error}")
        return problems

    def save(self):
        """Write every record in self.items to the file. Returns True on success."""
        rows = [item.to_row() for item in self.items]
        return self.csv_handler.write_all(rows)

    def next_id(self):
        """Create a new ID: the highest existing number plus one (OW002 -> OW003)."""
        max_number = 0
        for item in self.items:
            suffix = self.get_id(item)[len(self.prefix):]   # remove the prefix, keep the number
            if suffix.isdigit() and int(suffix) > max_number:
                max_number = int(suffix)
        # :03d pads with zeros to 3 digits, e.g. 3 becomes 003
        return f"{self.prefix}{max_number + 1:03d}"

    def find_by_id(self, item_id):
        """Find a record by ID. Returns the object, or None if not found."""
        result = None
        for item in self.items:
            if self.get_id(item) == item_id:
                result = item
                break   # found it, no need to keep looking
        return result

    def add(self, item):
        """Add a record and save. If saving fails, remove the record again."""
        self.items.append(item)
        saved = self.save()
        if not saved:
            # Roll back so the records in memory match the file
            self.items.remove(item)
        return saved

    def update(self, item_id, data):
        """Replace a record with new data. If saving fails, put the old record back."""
        saved = False
        index = self.find_index(item_id)
        if index is not None:
            old_item = self.items[index]   # kept in case we need to roll back
            self.items[index] = self.item_from_data(item_id, data)
            saved = self.save()
            if not saved:
                self.items[index] = old_item
        return saved

    def delete(self, item_id):
        """Delete a record and save. If saving fails, put the record back in place."""
        saved = False
        index = self.find_index(item_id)
        if index is not None:
            old_item = self.items.pop(index)   # removed and kept in case we need to roll back
            saved = self.save()
            if not saved:
                self.items.insert(index, old_item)
        return saved

    def search(self, keyword):
        """Search every column, ignoring upper and lower case."""
        results = []
        keyword = keyword.lower()
        for item in self.items:
            # Join all values into one text, so ID, name, phone etc. are all searched
            text = " ".join(item.to_row().values()).lower()
            if keyword in text:
                results.append(item)
        return results

    def can_delete(self, item_id):
        """Check whether a record may be deleted. Returns (allowed, reason).

        By default every record may be deleted. Child classes with rules override this.
        """
        return True, ""

    # Child classes must write the methods below.
    # If one is missing, NotImplementedError is raised as soon as it is called.
    def prompt_data(self, current=None):
        """Ask the user for the record's values. Returns a dict."""
        raise NotImplementedError

    def validate(self, data, exclude_id=None):
        """Check the data. Returns a list of error messages; an empty list means valid."""
        raise NotImplementedError

    def item_from_data(self, item_id, data):
        """Create an object from an ID and the dict from prompt_data()."""
        raise NotImplementedError


class OwnerManager(BaseManager):
    title = "Owners"
    item_class = Owner
    id_field = "owner_id"
    prefix = "OW"

    def __init__(self, file_path):
        super().__init__(file_path)
        # Set later by main(), because PetManager is created after OwnerManager
        self.pet_manager = None

    def prompt_data(self, current=None):
        # current is None when adding, and the existing Owner when editing
        return {
            "name": ask("Owner name", current.name if current else None),
            "phone": ask("Phone number", current.phone if current else None),
        }

    def validate(self, data, exclude_id=None):
        errors = []
        if not data["name"]:
            errors.append("Please enter a name.")
        # 9-10 digits, 0-9 only (see is_valid_phone)
        if not is_valid_phone(data["phone"]):
            errors.append("Invalid phone number.")
        return errors

    def item_from_data(self, item_id, data):
        return Owner(item_id, data["name"], data["phone"])

    def can_delete(self, item_id):
        # An owner who still has pets cannot be deleted,
        # otherwise those pets would refer to an owner that no longer exists
        for pet in self.pet_manager.items:
            if pet.owner_id == item_id:
                return False, "This owner still has pets."
        return True, ""

class PetManager(BaseManager):
    title = "Pets"
    item_class = Pet
    id_field = "pet_id"
    prefix = "PT"

    def __init__(self, file_path, owner_manager):
        super().__init__(file_path)
        self.owner_manager = owner_manager   # used to check that the owner ID exists
        # Set later by main(), because these Managers are created after PetManager
        self.appointment_manager = None
        self.medical_record_manager = None

    def prompt_data(self, current=None):
        return {
            "name": ask("Pet name", current.name if current else None),
            "species": ask("Species", current.species if current else None),
            "owner_id": ask("Owner ID", current.owner_id if current else None),
            # Optional: press Enter for none. Several allergies are separated by commas.
            "allergies": ask("Drug allergies (comma separated, Enter = none)",
                             (current.allergies or "none") if current else None),
        }

    def validate(self, data, exclude_id=None):
        errors = []
        if not data["name"]:
            errors.append("Please enter the pet's name.")
        if not data["species"]:
            errors.append("Please enter the species.")
        # Every pet must belong to an owner in the system
        if self.owner_manager.find_by_id(data["owner_id"]) is None:
            errors.append("Owner ID not found.")
        return errors

    def item_from_data(self, item_id, data):
        # "none" (any case) means no known allergies, stored as an empty value
        allergies = data.get("allergies", "")
        if allergies.strip().lower() == "none":
            allergies = ""
        return Pet(item_id, data["name"], data["species"], data["owner_id"], allergies)

    def can_delete(self, item_id):
        # A pet that still has appointments cannot be deleted
        for appointment in self.appointment_manager.items:
            if appointment.pet_id == item_id:
                return False, "This pet still has appointments."
        # A pet's medical history must be kept, so it blocks deleting too
        for record in self.medical_record_manager.items:
            if record.pet_id == item_id:
                return False, "This pet still has medical records."
        return True, ""


class AppointmentManager(BaseManager):
    title = "Appointments"
    item_class = Appointment
    id_field = "appointment_id"
    prefix = "AP"

    def __init__(self, file_path, pet_manager, vet_manager, room_manager):
        super().__init__(file_path)
        self.pet_manager = pet_manager     # used to check that the pet ID exists
        self.vet_manager = vet_manager     # used to check that the vet ID exists
        self.room_manager = room_manager   # used to check that the room ID exists

    def prompt_data(self, current=None):
        return {
            "pet_id": ask("Pet ID", current.pet_id if current else None),
            "date": ask("Date (YYYY-MM-DD)", current.date if current else None),
            "time": ask("Start time (HH:MM)", current.time if current else None),
            "duration": ask("Duration in minutes (15-120)", current.duration if current else None),
            "vet_id": ask("Vet ID", current.vet_id if current else None),
            "room_id": ask("Room ID", current.room_id if current else None),
            "reason": ask("Reason", current.reason if current else None),
        }

    def validate(self, data, exclude_id=None):
        """Check an appointment against the pet, the vet, the room, clinic hours and the timetable.

        exclude_id is used when editing, so an appointment does not clash with itself.
        """
        errors = []
        if self.pet_manager.find_by_id(data["pet_id"]) is None:
            errors.append("Pet ID not found.")
        if self.vet_manager.find_by_id(data["vet_id"]) is None:
            errors.append("Vet ID not found.")
        if self.room_manager.find_by_id(data["room_id"]) is None:
            errors.append("Room ID not found.")

        date_confirmed = is_valid_datetime(data["date"], "%Y-%m-%d")
        time_confirmed = is_valid_datetime(data["time"], "%H:%M")
        duration_confirmed = is_valid_duration(data["duration"])
        if not date_confirmed:
            errors.append("Invalid date.")
        if not time_confirmed:
            errors.append("Invalid time.")
        if not duration_confirmed:
            errors.append(f"Duration must be {MIN_DURATION} to {MAX_DURATION} minutes, in steps of {DURATION_STEP}.")

        # The timetable can only be checked when date, time and duration are all valid
        if date_confirmed and time_confirmed and duration_confirmed:
            start = to_minutes(data["time"])
            end = start + int(data["duration"])
            if start < to_minutes(CLINIC_OPEN) or end > to_minutes(CLINIC_CLOSE):
                errors.append(f"The appointment must fit inside clinic hours ({CLINIC_OPEN}-{CLINIC_CLOSE}).")
            errors.extend(self.find_clashes(data, start, end, exclude_id))
        return errors

    def find_clashes(self, data, start, end, exclude_id):
        """Return a message for each resource that is already busy during [start, end).

        Two appointments overlap when each one starts before the other ends.
        One vet, one room and one pet can each be in only one appointment at a time;
        two different vets in two different rooms may work at the same time.
        """
        busy_vet = busy_room = busy_pet = False
        for appointment in self.items:
            if appointment.appointment_id == exclude_id or appointment.date != data["date"]:
                continue
            if not (is_valid_datetime(appointment.time, "%H:%M") and is_valid_duration(appointment.duration)):
                continue   # a broken record is reported by check_items(), not here
            other_start = to_minutes(appointment.time)
            other_end = other_start + int(appointment.duration)
            if start < other_end and other_start < end:   # the two time ranges overlap
                busy_vet = busy_vet or appointment.vet_id == data["vet_id"]
                busy_room = busy_room or appointment.room_id == data["room_id"]
                busy_pet = busy_pet or appointment.pet_id == data["pet_id"]

        clashes = []
        if busy_vet:
            clashes.append(f"Vet {data['vet_id']} already has an appointment at that time.")
        if busy_room:
            clashes.append(f"Room {data['room_id']} is already in use at that time.")
        if busy_pet:
            clashes.append(f"Pet {data['pet_id']} already has an appointment at that time.")
        return clashes

    def item_from_data(self, item_id, data):
        return Appointment(item_id, data["pet_id"], data["date"], data["time"], data["reason"],
                           data["vet_id"], data["room_id"], data["duration"])


class MedicalRecordManager(BaseManager):
    """A pet's medical history: vaccines, medications and treatments."""

    title = "Medical Records"
    item_class = MedicalRecord
    id_field = "record_id"
    prefix = "MR"

    def __init__(self, file_path, pet_manager, vet_manager):
        super().__init__(file_path)
        self.pet_manager = pet_manager   # used to check the pet and its allergies
        self.vet_manager = vet_manager   # used to check that the vet ID exists

    def prompt_data(self, current=None):
        return {
            "pet_id": ask("Pet ID", current.pet_id if current else None),
            "vet_id": ask("Vet ID", current.vet_id if current else None),
            "date": ask("Date (YYYY-MM-DD)", current.date if current else None),
            "record_type": ask("Type (Vaccine / Medication / Treatment)", current.record_type if current else None),
            "details": ask("Details (vaccine, medicine and dose, or treatment)", current.details if current else None),
        }

    def validate(self, data, exclude_id=None):
        errors = []
        pet = self.pet_manager.find_by_id(data["pet_id"])
        if pet is None:
            errors.append("Pet ID not found.")
        if self.vet_manager.find_by_id(data["vet_id"]) is None:
            errors.append("Vet ID not found.")
        if not is_valid_datetime(data["date"], "%Y-%m-%d"):
            errors.append("Invalid date.")

        record_type = data["record_type"].strip().capitalize()   # "vaccine" -> "Vaccine"
        if record_type not in RECORD_TYPES:
            errors.append(f"Type must be one of: {', '.join(RECORD_TYPES)}.")
        if not data["details"]:
            errors.append("Please enter the details.")

        # Safety rule: never record a medication the pet is allergic to
        if pet is not None and record_type == "Medication":
            details = data["details"].lower()
            for allergy in pet.allergy_list():
                if allergy in details:
                    errors.append(f"Pet {pet.pet_id} is allergic to {allergy}. Choose a different medication.")
        return errors

    def item_from_data(self, item_id, data):
        return MedicalRecord(item_id, data["pet_id"], data["vet_id"], data["date"],
                             data["record_type"].strip().capitalize(), data["details"])


class VetManager(BaseManager):
    """Veterinarians. Appointments and medical records refer to them by vet_id."""

    title = "Vets"
    item_class = Vet
    id_field = "vet_id"
    prefix = "VT"

    def __init__(self, file_path):
        super().__init__(file_path)
        # Set later by main(), because these Managers are created after VetManager
        self.appointment_manager = None
        self.medical_record_manager = None

    def prompt_data(self, current=None):
        return {
            "name": ask("Vet name", current.name if current else None),
            "phone": ask("Phone number", current.phone if current else None),
            "specialty": ask("Specialty", current.specialty if current else None),
        }

    def validate(self, data, exclude_id=None):
        errors = []
        if not data["name"]:
            errors.append("Please enter a name.")
        if not is_valid_phone(data["phone"]):
            errors.append("Invalid phone number.")
        if not data["specialty"]:
            errors.append("Please enter the specialty.")
        return errors

    def item_from_data(self, item_id, data):
        return Vet(item_id, data["name"], data["phone"], data["specialty"])

    def can_delete(self, item_id):
        # A vet who still has appointments or appears in medical records cannot be deleted
        for appointment in self.appointment_manager.items:
            if appointment.vet_id == item_id:
                return False, "This vet still has appointments."
        for record in self.medical_record_manager.items:
            if record.vet_id == item_id:
                return False, "This vet is named in medical records."
        return True, ""


class RoomManager(BaseManager):
    """Examination rooms. Appointments refer to them by room_id."""

    title = "Rooms"
    item_class = Room
    id_field = "room_id"
    prefix = "RM"

    def __init__(self, file_path):
        super().__init__(file_path)
        # Set later by main(), because AppointmentManager is created after RoomManager
        self.appointment_manager = None

    def prompt_data(self, current=None):
        return {"name": ask("Room name", current.name if current else None)}

    def validate(self, data, exclude_id=None):
        errors = []
        if not data["name"]:
            errors.append("Please enter the room name.")
        # Two rooms with the same name would confuse staff booking appointments
        for room in self.items:
            if room.room_id != exclude_id and room.name.lower() == data["name"].lower():
                errors.append("A room with this name already exists.")
                break
        return errors

    def item_from_data(self, item_id, data):
        return Room(item_id, data["name"])

    def can_delete(self, item_id):
        # A room that is still booked cannot be deleted
        for appointment in self.appointment_manager.items:
            if appointment.room_id == item_id:
                return False, "This room still has appointments."
        return True, ""
