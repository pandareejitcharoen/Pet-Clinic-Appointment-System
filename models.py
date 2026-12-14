"""
class that selected all data about Person, Owner, Pet, Appointment
Person -- name, phone
Owner -- owner_id, to_row(), from_row(row)
Pet -- pet_id, species, name, owner_id, to_row(), from_row(row)
Appointment -- appointment_id, pet_id, date, time, reason

Class to collect data: Person, Owner, Pet, Appointment

Every model uses clean_row() in from_row(), so every CSV file is checked the same way.
"""

def clean_row(row, fieldnames, id_field):
    """Check one row from a CSV file and strip spaces from every value.

    Raises ValueError if the row is broken, so load() can report the row number.
    """
    # csv.DictReader puts extra values under the key None
    if None in row:
        raise ValueError("too many columns")

    values = {}
    for field in fieldnames:
        value = row.get(field)
        # The value is None when the row is shorter than the header
        if value is None:
            raise ValueError(f"missing value in column {field}")
        values[field] = value.strip()

    # A record without an ID cannot be found, edited or deleted
    if not values[id_field]:
        raise ValueError(f"column {id_field} is empty")
    return values


class Person:
    def __init__(self, name : str, phone: str):
        self.name = name
        self.phone = phone


class Owner(Person):
    # Columns of owners.csv, in order. BaseManager passes this to CSVHandler.
    FIELDNAMES = ["owner_id", "name", "phone"]

    def __init__(self, owner_id: str, name: str, phone: str):
        super().__init__(name, phone)    
        self.owner_id = owner_id          

    def to_row(self) -> dict:
        return {
            "owner_id": self.owner_id,
            "name": self.name,
            "phone": self.phone
        }

    @classmethod
    def from_row(cls, row: dict):
        # clean_row checks for missing columns, extra columns and an empty ID
        values = clean_row(row, cls.FIELDNAMES, "owner_id")
        return cls(
            owner_id=values["owner_id"],
            name=values["name"],
            phone=values["phone"]
        ) 

    def __str__ (self):
        return f"ID: {self.owner_id} Name:{self.name} Phone:{self.phone}"

class Pet:
    FIELDNAMES = ["pet_id", "name", "species", "owner_id", "allergies"]
    # Header of pets.csv before allergies was added; such files are upgraded when loaded
    OLD_FIELDNAMES = ["pet_id", "name", "species", "owner_id"]
    def __init__(self, pet_id, name, species, owner_id, allergies=""): # Create a new pet object.
        self.pet_id = pet_id
        self.name = name
        self.species = species
        self.owner_id = owner_id
        self.allergies = allergies   # drug allergies, comma separated, e.g. "Penicillin, Sulfa"; "" = none known

    def to_row(self):# Convert objects into a dictionary to save as a CSV file.
        row_data = {
            "pet_id": self.pet_id,
            "name": self.name,
            "species": self.species,
            "owner_id": self.owner_id,
            "allergies": self.allergies,
        }
        return row_data

    def allergy_list(self):
        """Allergies as a list of lowercase names, e.g. ["penicillin", "sulfa"]."""
        return [a.strip().lower() for a in self.allergies.split(",") if a.strip() and a.strip().lower() != "none"]

    @classmethod
    def from_row(cls, row) : # Extract the data from the first row of dict1, read from the CSV file, and create an object from it.
        # Same checks as Owner and Appointment: missing/extra columns and an empty ID
        cleaned = clean_row(row, cls.FIELDNAMES, "pet_id")
        return cls(
            pet_id=cleaned["pet_id"],
            name=cleaned["name"],
            species=cleaned["species"],
            owner_id=cleaned["owner_id"],
            allergies=cleaned["allergies"],
        )
    def __str__(self): # Define the format of the text that is displayed on the screen.
        return (f"{self.pet_id} | Name: {self.name} | Species: {self.species} | Owner: {self.owner_id} "
                f"| Allergies: {self.allergies or '-'}")


class Appointment:
    FIELDNAMES = ["appointment_id", "pet_id", "date", "time", "reason", "vet_id", "room_id", "duration"]
    # Header of appointments.csv before vets, rooms and duration were added; upgraded when loaded
    OLD_FIELDNAMES = ["appointment_id", "pet_id", "date", "time", "reason"]

    def __init__(self, appointment_id, pet_id, date, time, reason, vet_id="", room_id="", duration=""):
        self.appointment_id = appointment_id
        self.pet_id = pet_id
        self.date = date
        self.time = time            # start time, HH:MM
        self.reason = reason
        self.vet_id = vet_id        # the vet who sees the pet
        self.room_id = room_id      # the examination room used
        self.duration = duration    # length in minutes, kept as text like the other CSV values, e.g. "30"

    def to_row(self):
        return {
            "appointment_id": self.appointment_id,
            "pet_id": self.pet_id,
            "date": self.date,
            "time": self.time,
            "reason": self.reason,
            "vet_id": self.vet_id,
            "room_id": self.room_id,
            "duration": self.duration,
        }

    @classmethod
    def from_row(cls, row):
        values = clean_row(row, cls.FIELDNAMES, "appointment_id")
        return cls(
            values["appointment_id"],
            values["pet_id"],
            values["date"],
            values["time"],
            values["reason"],
            values["vet_id"],
            values["room_id"],
            values["duration"],
        )

    def __str__(self):
        return (
            f"{self.appointment_id} | Pet ID: {self.pet_id} | date: {self.date} "
            f"| time: {self.time} ({self.duration} min) | vet: {self.vet_id} | room: {self.room_id} "
            f"| reason: {self.reason}"
        )


class Vet(Person):
    """A veterinarian. Like Owner, a Vet is a Person, so it reuses name and phone."""

    FIELDNAMES = ["vet_id", "name", "phone", "specialty"]

    def __init__(self, vet_id, name, phone, specialty):
        super().__init__(name, phone)
        self.vet_id = vet_id
        self.specialty = specialty   # e.g. "General", "Surgery", "Exotic animals"

    def to_row(self):
        return {"vet_id": self.vet_id, "name": self.name, "phone": self.phone, "specialty": self.specialty}

    @classmethod
    def from_row(cls, row):
        values = clean_row(row, cls.FIELDNAMES, "vet_id")
        return cls(values["vet_id"], values["name"], values["phone"], values["specialty"])

    def __str__(self):
        return f"{self.vet_id} | Dr. {self.name} | Phone: {self.phone} | Specialty: {self.specialty}"


class Room:
    """An examination room. Two appointments may not use one room at the same time."""

    FIELDNAMES = ["room_id", "name"]

    def __init__(self, room_id, name):
        self.room_id = room_id
        self.name = name   # e.g. "Exam Room 1"

    def to_row(self):
        return {"room_id": self.room_id, "name": self.name}

    @classmethod
    def from_row(cls, row):
        values = clean_row(row, cls.FIELDNAMES, "room_id")
        return cls(values["room_id"], values["name"])

    def __str__(self):
        return f"{self.room_id} | {self.name}"


class MedicalRecord:
    """One entry in a pet's medical history: a vaccine, a medication or a treatment."""

    FIELDNAMES = ["record_id", "pet_id", "vet_id", "date", "record_type", "details"]

    def __init__(self, record_id, pet_id, vet_id, date, record_type, details):
        self.record_id = record_id
        self.pet_id = pet_id
        self.vet_id = vet_id              # the vet who gave the vaccine, medication or treatment
        self.date = date
        self.record_type = record_type    # "Vaccine", "Medication" or "Treatment"
        self.details = details            # e.g. "Rabies vaccine" or "Amoxicillin 50 mg, 7 days"

    def to_row(self):
        return {
            "record_id": self.record_id,
            "pet_id": self.pet_id,
            "vet_id": self.vet_id,
            "date": self.date,
            "record_type": self.record_type,
            "details": self.details,
        }

    @classmethod
    def from_row(cls, row):
        values = clean_row(row, cls.FIELDNAMES, "record_id")
        return cls(values["record_id"], values["pet_id"], values["vet_id"],
                   values["date"], values["record_type"], values["details"])

    def __str__(self):
        return (f"{self.record_id} | {self.date} | Pet ID: {self.pet_id} | {self.record_type}: {self.details} "
                f"| vet: {self.vet_id}")