"""
Read and write CSV files.
One CSVHandler looks after one file, so each Manager has its own CSVHandler.

Two staff may run the program at the same time on the same data folder.
Each copy keeps the records in memory and saves by rewriting the whole file,
so without protection the person who saves last would silently wipe out the
other person's work. CSVHandler prevents that in three ways:
  1. Version check: when a file is read, its fingerprint (SHA-256 of its bytes)
     is remembered. Before writing, the file on disk must still have that
     fingerprint; if someone else saved in between, nothing is written and
     last_error is set to "conflict".
  2. Lock file: while one program writes, it holds <file>.lock, so two programs
     never write the same file at the same moment.
  3. Safe write: rows go to a temporary file first, which then replaces the
     real file in one step, so a crash never leaves a half-written CSV.
"""

import csv
import hashlib
import io
import os
import time
from pathlib import Path

# utf-8-sig adds a BOM (3 hidden bytes) at the start of the file, so Excel
# knows it is UTF-8. The program accepts English text only, but the BOM is
# kept because:
#   - existing CSV files may already start with a BOM, and reading with
#     utf-8-sig removes it (plain utf-8 would leave it stuck to the first
#     column name, so the header check would fail)
#   - reading with utf-8-sig works for files with or without a BOM
# Reading and writing share this value, so change it here only.
ENCODING = "utf-8-sig"

LOCK_WAIT_SECONDS = 3     # how long to wait while another program is saving
LOCK_STALE_SECONDS = 30   # a lock older than this was left behind by a program that crashed


class CSVHandler:
    def __init__(self, file_path, fieldnames, old_fieldnames=None):
        self.file_path = Path(file_path)   # file location, e.g. data/owners.csv
        self.fieldnames = fieldnames       # header the file must have, e.g. Owner.FIELDNAMES
        # Header of the same file in an older version of the program (or None).
        # Only this exact header is upgraded; any other wrong header is rejected.
        self.old_fieldnames = old_fieldnames
        self.lock_path = self.file_path.with_name(self.file_path.name + ".lock")
        self.loaded_version = None         # fingerprint of the file as we last read or wrote it
        self.last_error = ""               # why the last write_all() failed: "conflict", "busy" or "locked"

    # ------------------------------------------------------------------
    # Version check
    # ------------------------------------------------------------------
    def file_version(self):
        """Fingerprint of the file on disk, or None if the file does not exist.

        Raises OSError if the file exists but cannot be read (e.g. locked by Excel).
        """
        try:
            return hashlib.sha256(self.file_path.read_bytes()).hexdigest()
        except FileNotFoundError:
            return None

    def changed_on_disk(self):
        """True if another program saved the file after we last read or wrote it."""
        try:
            return self.file_version() != self.loaded_version
        except OSError:
            return False   # cannot read it right now; the next save will report the problem

    # ------------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------------
    def read_all(self):
        """Read every row in the file.

        Returns:
            list of dicts -- the file was read; an empty list means it has no records yet
            None          -- the file could not be read or created; the reason is printed

        Keeping these two cases apart matters: if a read error returned [],
        the program would think the file is empty, and the next save would
        overwrite the real records.
        """
        # First run: there is no file yet (or it is completely empty, 0 bytes),
        # so create one with only the header
        if not self.file_path.exists() or (self.file_path.is_file() and self.file_path.stat().st_size == 0):
            self.loaded_version = self.file_version() if self.file_path.exists() else None
            if self.write_all([]):
                return []
            print(f"Cannot create {self.file_path.name}. Please check the data folder.")
            return None

        try:
            # Read the bytes once, so the fingerprint matches exactly what was read
            raw = self.file_path.read_bytes()
            text = raw.decode(ENCODING)
        except PermissionError:
            # Windows locks the file while it is open in Excel
            print(f"Cannot open {self.file_path.name}. Please close it in Excel.")
            return None
        except UnicodeDecodeError:
            # The file was saved from Excel as plain CSV instead of CSV UTF-8
            print(f"Cannot read {self.file_path.name}. Please save it from Excel as CSV UTF-8.")
            return None
        except OSError as error:
            # Any other problem opening the file
            print(f"Cannot read {self.file_path.name}: {error}")
            return None

        # newline='' lets the csv module handle line endings itself
        reader = csv.DictReader(io.StringIO(text, newline=""))   # uses the first row as dict keys
        header = reader.fieldnames or []
        rows = list(reader)

        # The header must match in both names and order,
        # otherwise values would be read into the wrong columns
        if header != self.fieldnames:
            # A file from the older version of the program lacks the newest
            # columns. Keep its rows, give the new columns empty values, and
            # save the new header with the next change.
            if self.old_fieldnames and header == self.old_fieldnames:
                new_columns = [column for column in self.fieldnames if column not in header]
                for row in rows:
                    for column in new_columns:
                        row[column] = ""
                print(f"{self.file_path.name}: added new column(s) {', '.join(new_columns)}.")
            else:
                print(f"The header of {self.file_path.name} is incorrect.")
                print("Expected:", ", ".join(self.fieldnames))
                return None

        self.loaded_version = hashlib.sha256(raw).hexdigest()
        return rows

    # ------------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------------
    def write_all(self, rows):
        """Write the header and every row, replacing the old file.

        rows : list of dicts from to_row()
        Returns True on success. On failure returns False and sets last_error:
            "conflict" -- someone else saved the file after we read it
            "busy"     -- someone else is saving the file right now
            "locked"   -- the file cannot be written (for example, it is open in Excel)
        """
        self.last_error = ""
        try:
            # Create the data folder if needed (exist_ok=True: no error if it exists)
            self.file_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            self.last_error = "locked"
            return False

        if not self.acquire_lock():
            self.last_error = "busy"
            return False

        temp_path = self.file_path.with_name(self.file_path.name + ".tmp")
        try:
            # Version check: refuse to overwrite changes we have not seen
            if self.file_version() != self.loaded_version:
                self.last_error = "conflict"
                return False

            # Safe write: write a temporary file, then swap it in with one step
            with open(temp_path, mode='w', encoding=ENCODING, newline='') as file:
                writer = csv.DictWriter(file, fieldnames=self.fieldnames)
                writer.writeheader()     # first row: the header
                writer.writerows(rows)   # following rows: all records
            os.replace(temp_path, self.file_path)

            self.loaded_version = self.file_version()   # what is on disk is now ours
            return True
        except OSError:
            # PermissionError (file open in Excel) is a kind of OSError
            self.last_error = "locked"
            try:
                temp_path.unlink()
            except OSError:
                pass
            return False
        finally:
            self.release_lock()

    # ------------------------------------------------------------------
    # Lock file
    # ------------------------------------------------------------------
    def acquire_lock(self):
        """Create <file>.lock so no other program writes at the same time.

        Waits up to LOCK_WAIT_SECONDS for another program to finish. A lock older
        than LOCK_STALE_SECONDS was left by a program that crashed, so it is removed.
        Returns True when this program holds the lock.
        """
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        while True:
            try:
                # O_EXCL: creating the file fails if it already exists, in one step,
                # so two programs can never both believe they hold the lock
                lock_file = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(lock_file, str(os.getpid()).encode())
                os.close(lock_file)
                return True
            except FileExistsError:
                try:
                    lock_age = time.time() - self.lock_path.stat().st_mtime
                except FileNotFoundError:
                    continue   # released while we looked; try again at once
                if lock_age > LOCK_STALE_SECONDS:
                    try:
                        self.lock_path.unlink()
                    except FileNotFoundError:
                        pass
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.1)
            except OSError:
                return False

    def release_lock(self):
        """Remove the lock file so other programs may write."""
        try:
            self.lock_path.unlink()
        except FileNotFoundError:
            pass
