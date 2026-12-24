"""Safe, repeatable upgrade of an existing Encore database (TiDB / MySQL).

    python database/migrate.py                 # dry run: only reports
    python database/migrate.py --apply         # applies the changes
    python database/migrate.py --apply --upcoming-to OnSale
    python database/migrate.py --apply --drop-queue   # also removes the unused queue table

Never deletes CONCERT, BILL, BILL_ITEM, PAYMENT, TICKET, SEAT or account data.
Uses the DB_* variables from backend/.env or the environment.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from db import get_db_connection  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
parser.add_argument("--upcoming-to", choices=("Draft", "OnSale"), default="Draft")
parser.add_argument("--drop-queue", action="store_true")
args = parser.parse_args()

conn = get_db_connection()
cur = conn.cursor()


def query(sql, params=()):
    cur.execute(sql, params)
    return cur.fetchall()


def run(sql, params=(), optional=False):
    print(("APPLY  " if args.apply else "WOULD  ") + " ".join(sql.split()), params or "")
    if not args.apply:
        return
    try:
        cur.execute(sql, params)
        conn.commit()
    except Exception as error:
        if not optional:
            raise
        print("       skipped:", error)


def has_column(table, column):
    return bool(query("SELECT 1 FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                      "AND UPPER(TABLE_NAME) = %s AND UPPER(COLUMN_NAME) = %s",
                      (table.upper(), column.upper())))


def count(table):
    return query(f"SELECT COUNT(*) FROM {table}")[0][0]


protected = ("CONCERT", "BILL", "BILL_ITEM", "PAYMENT", "TICKET")
before = {t: count(t) for t in protected}
print("Database:", query("SELECT DATABASE()")[0][0], "| server:", query("SELECT VERSION()")[0][0])
print("Rows before:", before)

if not has_column("CONCERT", "Poster"):
    run("ALTER TABLE CONCERT ADD COLUMN Poster LONGTEXT NULL")

if not has_column("CONCERT", "VenueType"):
    run("ALTER TABLE CONCERT ADD COLUMN VenueType VARCHAR(20) NOT NULL DEFAULT 'Theater'")
    run("UPDATE CONCERT SET VenueType = 'Stadium' WHERE ConcertID = 'CON01'")
    run("UPDATE CONCERT SET VenueType = 'Arena' WHERE ConcertID = 'CON02'")

if not has_column("CONCERT", "ServiceFee"):
    run("ALTER TABLE CONCERT ADD COLUMN ServiceFee DECIMAL(15,2) NOT NULL DEFAULT 0")
    # concerts that already exist keep the fee they were charging until now
    run("UPDATE CONCERT SET ServiceFee = 25000")

upcoming = query("SELECT ConcertID, ConcertName FROM CONCERT WHERE Status = 'Upcoming'")
if upcoming:
    print(f"Concerts with status Upcoming -> {args.upcoming_to}:", upcoming)
    run("UPDATE CONCERT SET Status = %s WHERE Status = 'Upcoming'", (args.upcoming_to,))
run("ALTER TABLE CONCERT DROP CONSTRAINT CK_CONCERT_Status", optional=True)
run("ALTER TABLE CONCERT ADD CONSTRAINT CK_CONCERT_Status "
    "CHECK (Status IN ('Draft','OnSale','SoldOut','Cancelled','Finished'))", optional=True)

# 10-minute holds. Longer holds that are still Active are expired (their seats are freed on next read).
run("UPDATE SEAT_HOLD SET HoldStatus = 'Expired' WHERE HoldStatus = 'Active' "
    "AND (ExpiresAt > HeldAt + INTERVAL 10 MINUTE OR ExpiresAt <= UTC_TIMESTAMP())")
run("UPDATE SETTINGS SET SettingValue = '10' WHERE SettingKey = 'SeatHoldMinutes'", optional=True)
long_holds = query("SELECT COUNT(*) FROM SEAT_HOLD WHERE ExpiresAt > HeldAt + INTERVAL 10 MINUTE")[0][0]
if long_holds:
    print(f"NOTE: {long_holds} old hold records lasted over 10 minutes. They are kept, so the "
          "database CHECK stays unchanged; the backend enforces 10 minutes.")
else:
    run("ALTER TABLE SEAT_HOLD DROP CONSTRAINT CK_HOLD_Time", optional=True)
    run("ALTER TABLE SEAT_HOLD ADD CONSTRAINT CK_HOLD_Time "
        "CHECK (ExpiresAt > HeldAt AND ExpiresAt <= HeldAt + INTERVAL 10 MINUTE)", optional=True)

run("""CREATE TABLE IF NOT EXISTS AUTH_OTP (
    Email VARCHAR(100) NOT NULL, Purpose VARCHAR(20) NOT NULL, OTPHash CHAR(64) NOT NULL,
    FullName VARCHAR(50) NULL, PasswordHash VARCHAR(255) NULL, ExpiresAt DATETIME NOT NULL,
    Attempts INT NOT NULL DEFAULT 0, SendCount INT NOT NULL DEFAULT 1,
    WindowStartedAt DATETIME NOT NULL, LastSentAt DATETIME NOT NULL,
    PRIMARY KEY (Email, Purpose), INDEX IX_AUTH_OTP_ExpiresAt (ExpiresAt))""")

if args.drop_queue:
    run("DROP TABLE IF EXISTS TICKET_QUEUE")

after = {t: count(t) for t in protected}
print("Rows after: ", after)
assert before == after, "Row counts changed - investigate before going on!"
print("Done." if args.apply else "Dry run only. Re-run with --apply.")
conn.close()
