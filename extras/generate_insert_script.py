"""
Generates P5/insert_script.sql for BookstoreDB.

Keeps every row from the P4 insert script and appends Jan-Nov 2026 activity so
the reporting views and the dashboard have enough history to show trends.
Inventory is simulated day by day (sales draw stock down, low stock triggers a
purchase order, received purchase orders and trade-ins add stock), so the
Inventory table, the StockChange history and the PurchaseOrder table all agree.

Standard library only. Deterministic: re-running produces the same file.
    python generate_insert_script.py
"""
from __future__ import annotations

import heapq
import random
import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "P5" / "insert_script.sql"   # repo/extras -> repo/P5
TAX_RATE = Decimal("0.085")              # matches the tax rate in the P4 orders
DATA_START = datetime(2026, 1, 1, 8, 0)
DATA_END = datetime(2026, 11, 30, 23, 59, 59)


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), ROUND_HALF_UP)


def lit(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, Decimal)):
        return str(v)
    if isinstance(v, datetime):
        return "'" + v.strftime("%Y-%m-%dT%H:%M:%S") + "'"
    if isinstance(v, date):
        return "'" + v.isoformat() + "'"
    return "'" + str(v).replace("'", "''") + "'"


# --------------------------------------------------------------------------
# Reference data (unchanged from P4 except the new columns)
# --------------------------------------------------------------------------
PROGRAMS = [  # name, perks, DiscountRate (new in P5)
    ("Basic", "Free standard shipping on all orders", "0.00"),
    ("Silver", "5% discount on new releases", "0.05"),
    ("Gold", "10% discount plus early access to events", "0.10"),
    ("Platinum", "15% discount, free shipping, and VIP event invitations", "0.15"),
    ("Student", "10% discount with valid student ID", "0.10"),
    ("Senior", "10% discount for members aged 65 and over", "0.10"),
    ("Family", "Shared discount across up to four linked accounts", "0.05"),
    ("Educator", "15% discount for verified teachers and professors", "0.15"),
    ("Book Club Elite", "Monthly curated book plus a 20% discount", "0.20"),
    ("Corporate", "Bulk order discounts for business accounts", "0.10"),
]
RATE = {i + 1: Decimal(p[2]) for i, p in enumerate(PROGRAMS)}

SUPPLIERS = [
    ("Penguin Random House Distribution", 1, "Primary", "orders@prhdist.com", "212-555-0101"),
    ("HarperCollins Wholesale", 1, "Primary", "wholesale@harpercollins.com", "212-555-0102"),
    ("Ingram Book Company", 1, "Distributor", "support@ingrambook.com", "615-555-0103"),
    ("Simon and Schuster Supply", 1, "Primary", "supply@simonschuster.com", "212-555-0104"),
    ("Macmillan Distribution", 1, "Primary", "orders@macmillan.com", "646-555-0105"),
    ("Used Books Exchange Co-op", 1, "Secondary", "info@usedbooksco.com", "617-555-0106"),
    ("Hachette Book Group Supply", 1, "Primary", "supply@hachette.com", "212-555-0107"),
    ("Small Press Distribution", 1, "Secondary", "orders@spdbooks.org", "510-555-0108"),
    ("Scholastic Wholesale", 1, "Primary", "wholesale@scholastic.com", "212-555-0109"),
    ("Independent Publishers Alliance", 0, "Secondary", "contact@ipalliance.com", "312-555-0110"),
]
PUBLISHER_SUPPLIER = {
    "Penguin Random House": 1, "HarperCollins": 2, "Simon and Schuster": 4, "Macmillan": 5,
    "Hachette": 7, "Small Press Distribution": 8, "Scholastic": 9,
}
INGRAM = 3

ORIG_CUSTOMERS = [  # P4 rows; CreatedAt added (was defaulted to load time)
    ("Emily", "A", "Carter", "12 Boylston St", "Boston", "MA", "02116", "617-555-0201", "emily.carter@email.com", "2024-12-02T14:10:00"),
    ("Noah", None, "Patel", "88 Huntington Ave", "Boston", "MA", "02115", "617-555-0202", "noah.patel@email.com", "2025-01-18T11:42:00"),
    ("Sofia", "M", "Gomez", "210 Tremont St", "Boston", "MA", "02111", "617-555-0203", "sofia.gomez@email.com", "2025-02-20T16:05:00"),
    ("Liam", "J", "Nguyen", "45 Newbury St", "Boston", "MA", "02116", "617-555-0204", "liam.nguyen@email.com", "2025-03-20T10:30:00"),
    ("Ava", None, "Robinson", "300 Mass Ave", "Cambridge", "MA", "02139", "617-555-0205", "ava.robinson@email.com", "2024-10-28T13:15:00"),
    ("Mason", "K", "Lee", "77 Summer St", "Boston", "MA", "02110", "617-555-0206", "mason.lee@email.com", "2025-04-05T12:00:00"),
    ("Isabella", None, "Martinez", "22 Beacon St", "Boston", "MA", "02108", "617-555-0207", "isabella.martinez@email.com", "2025-04-30T17:20:00"),
    ("Ethan", "R", "Brooks", "150 Harvard St", "Brookline", "MA", "02446", "617-555-0208", "ethan.brooks@email.com", "2025-01-15T09:45:00"),
    ("Mia", None, "Johnson", "5 Commonwealth Ave", "Boston", "MA", "02116", "617-555-0209", "mia.johnson@email.com", "2025-06-15T15:00:00"),
    ("Lucas", "T", "Kim", "60 State St", "Boston", "MA", "02109", "617-555-0210", "lucas.kim@email.com", "2025-06-21T11:10:00"),
    ("Charlotte", None, "Davis", "19 Charles St", "Boston", "MA", "02114", "617-555-0211", "charlotte.davis@email.com", "2025-08-09T14:35:00"),
    ("Benjamin", "P", "Wilson", "400 Albany St", "Boston", "MA", "02118", "617-555-0212", "benjamin.wilson@email.com", "2025-09-14T10:05:00"),
    ("Amelia", None, "Clark", "85 Main St", "Cambridge", "MA", "02142", "617-555-0213", "amelia.clark@email.com", "2025-10-03T18:25:00"),
    ("James", "Q", "Anderson", "10 Park Plaza", "Boston", "MA", "02116", "617-555-0214", "james.anderson@email.com", "2025-11-22T12:50:00"),
    ("Harper", None, "Thompson", "500 Commonwealth Ave", "Boston", "MA", "02215", "617-555-0215", "harper.thompson@email.com", "2026-01-06T16:40:00"),
]

POINTS_OF_SALE = [
    ("POS-001", "Active", "v3.2.1", "Front Register 1"),
    ("POS-002", "Active", "v3.2.1", "Front Register 2"),
    ("POS-003", "Active", "v3.2.0", "Back Counter"),
    ("POS-004", "Inactive", "v3.1.0", "Storage Room (retired)"),
    ("POS-005", "Active", "v3.2.1", "Cafe Counter"),
    ("POS-006", "Active", "v3.2.1", "Front Register 3"),
    ("POS-007", "Maintenance", "v3.2.0", "Front Register 4"),
    ("POS-008", "Active", "v3.2.1", "Mobile Terminal 1"),
    ("POS-009", "Active", "v3.2.1", "Mobile Terminal 2"),
    ("POS-010", "Active", "v3.2.1", "Event Kiosk"),
]
SHIFTS = [
    ("9AM-5PM", "Monday"), ("9AM-5PM", "Tuesday"), ("9AM-5PM", "Wednesday"), ("9AM-5PM", "Thursday"),
    ("9AM-5PM", "Friday"), ("10AM-6PM", "Saturday"), ("11AM-4PM", "Sunday"), ("5PM-9PM", "Monday"),
    ("5PM-9PM", "Wednesday"), ("12PM-8PM", "Saturday"),
]
EMPLOYEES = [
    ("Dana", None, "Whitfield", "Store Manager", "2023-02-01", None, "32.50", "Active"),
    ("Marcus", "L", "Oliveira", "Assistant Manager", "2023-03-15", None, "26.00", "Active"),
    ("Priya", None, "Nair", "Senior Associate", "2024-01-10", None, "19.50", "Active"),
    ("Jordan", "T", "Kim", "Associate", "2024-04-22", None, "17.25", "Active"),
    ("Luis", None, "Fernandez", "Associate", "2024-06-01", None, "17.25", "Active"),
    ("Ava", None, "Thompson", "Associate", "2024-07-19", None, "17.25", "Active"),
    ("Grace", None, "Park", "Cashier", "2024-08-10", None, "16.50", "Active"),
    ("Henry", "M", "Boateng", "Cashier", "2024-09-05", None, "16.50", "Active"),
    ("Olivia", None, "Santos", "Inventory Clerk", "2024-05-12", None, "18.00", "Active"),
    ("Daniel", "R", "Osei", "Inventory Clerk", "2024-10-01", None, "18.00", "Active"),
    ("Zoe", None, "Bennett", "Former Associate", "2023-05-01", "2025-01-15", "17.00", "Terminated"),
    ("Caleb", "J", "Morales", "Supervisor", "2023-09-01", None, "24.00", "Active"),
]
SHIFT_ASSIGNMENTS = [(1, 1), (2, 1), (3, 2), (4, 3), (5, 4), (6, 5), (7, 6), (8, 7), (9, 2), (10, 3), (12, 8), (3, 9)]

# title, author, edition, volume, genre, publisher, ListPrice, MinimumQty, sales popularity weight
BOOKS = [
    ("The Silent Orchard", "Rina Hale", "1st", None, "Fiction", "Penguin Random House", "15.99", 5, 9),
    ("Midnight in Lisbon", "Thomas Oduya", "2nd", None, "Mystery", "HarperCollins", "17.99", 5, 5),
    ("The Algorithm of Us", "Dana Park", "1st", None, "Sci-Fi", "Macmillan", "22.99", 5, 7),
    ("Harbor Lights", "Evelyn Cross", "1st", None, "Romance", "Simon and Schuster", "15.99", 5, 5),
    ("A Thousand Quiet Mornings", "Noor Siddiqui", "3rd", None, "Non-Fiction", "Hachette", "20.99", 5, 4),
    ("The Cartographer's Daughter", "Felix Grant", "1st", None, "Historical Fiction", "Penguin Random House", "18.99", 5, 5),
    ("Signal and Noise", "Anya Volkov", "1st", None, "Thriller", "HarperCollins", "12.99", 5, 8),
    ("The Last Bookshop", "Clara Jennings", "2nd", None, "Fiction", "Macmillan", "16.99", 5, 6),
    ("Echoes of Avalon", "Rowan Blake", "1st", "Vol. 1", "Fantasy", "Scholastic", "17.99", 5, 7),
    ("The Paper Kingdom", "Mei Lin Zhao", "1st", None, "Fantasy", "Scholastic", "15.99", 5, 4),
    ("Salt and Starlight", "Diego Marin", "1st", None, "Poetry", "Small Press Distribution", "12.99", 3, 2),
    ("The Longest Winter", "Greta Johansson", "1st", None, "Historical Fiction", "Hachette", "19.99", 5, 3),
    ("Clockwork Hearts", "Priya Deshmukh", "1st", "Vol. 2", "Sci-Fi", "Macmillan", "16.99", 5, 4),
    ("Wild Orchid Country", "Samuel Okoro", "1st", None, "Biography", "HarperCollins", "23.99", 5, 2),
    ("Beneath the Amber Sky", "Lucia Ferraro", "1st", None, "Fiction", "Penguin Random House", "16.99", 5, 5),
    # P5 additions
    ("The Glass Lighthouse", "Marisol Vega", "1st", None, "Mystery", "Penguin Random House", "17.99", 8, 8),
    ("Orbit of Small Things", "Kenji Arata", "1st", None, "Sci-Fi", "Macmillan", "18.99", 5, 4),
    ("Letters from the Harbor", "Abigail Shaw", "1st", None, "Romance", "Simon and Schuster", "14.99", 5, 5),
    ("The Kitchen Almanac", "Theo Marchetti", "2nd", None, "Cookbook", "HarperCollins", "29.99", 5, 3),
    ("Small Habits, Big Days", "Renee Calloway", "1st", None, "Self-Help", "Hachette", "21.99", 8, 7),
    ("The Fox Who Counted Stars", "Lily Okafor", "1st", None, "Children's", "Scholastic", "9.99", 8, 8),
    ("Echoes of Avalon: Iron and Ember", "Rowan Blake", "1st", "Vol. 2", "Fantasy", "Scholastic", "18.99", 5, 6),
    ("Northbound", "Hannah Lindqvist", "1st", None, "Thriller", "HarperCollins", "16.99", 5, 5),
    ("A Brief History of Lanterns", "Omar Haddad", "1st", None, "Non-Fiction", "Penguin Random House", "24.99", 5, 3),
    ("Garden of Ash", "Celeste Moreau", "1st", None, "Historical Fiction", "Hachette", "17.99", 5, 3),
    ("Boston After Dark", "Patrick Doyle", "1st", None, "Mystery", "Simon and Schuster", "15.99", 8, 7),
    ("Tides of Memory", "Ines Carvalho", "1st", None, "Fiction", "Macmillan", "16.99", 5, 4),
    ("The Mapmaker's Apprentice", "Felix Grant", "1st", None, "Historical Fiction", "Penguin Random House", "18.99", 5, 3),
    ("Small Poems for Long Nights", "Diego Marin", "1st", None, "Poetry", "Small Press Distribution", "12.99", 3, 2),
    ("Running the Numbers", "Grace Whitaker", "1st", None, "Biography", "HarperCollins", "26.99", 5, 2),
]
NB = len(BOOKS)
BOOK_IDS = list(range(1, NB + 1))
PRICE = {i + 1: Decimal(b[6]) for i, b in enumerate(BOOKS)}
MINQ = {i + 1: b[7] for i, b in enumerate(BOOKS)}
POP = {i + 1: b[8] for i, b in enumerate(BOOKS)}
GENRE = {i + 1: b[4] for i, b in enumerate(BOOKS)}
PRIMARY_SUPPLIER = {i + 1: PUBLISHER_SUPPLIER[b[5]] for i, b in enumerate(BOOKS)}

# P4 enrollments; EndDate added to four of them to record a membership change
ORIG_ENROLLMENTS = [
    (1, 1, "2025-01-10", "2026-03-31"), (2, 2, "2025-02-14", None), (3, 3, "2025-03-01", None),
    (4, 1, "2025-03-20", "2026-05-31"), (5, 4, "2024-11-05", None), (6, 2, "2025-04-12", "2026-04-11"),
    (7, 5, "2025-05-01", None), (8, 3, "2025-01-22", None), (9, 6, "2025-06-15", None),
    (10, 1, "2025-07-01", "2026-07-31"),
]
EXTRA_ENROLLMENTS = [  # upgrades for the members above + later sign-ups by P4 customers
    (1, 3, "2026-04-01", None), (4, 2, "2026-06-01", None), (10, 4, "2026-08-01", None),
    (12, 5, "2026-02-01", None), (14, 9, "2026-05-10", None),
]
ORIG_PREFERENCES = [
    (1, "Genre", "Mystery"), (2, "Genre", "Sci-Fi"), (3, "Format", "Hardcover"), (4, "Genre", "Fantasy"),
    (5, "Format", "Paperback"), (6, "Genre", "Romance"), (7, "Author", "Rowan Blake"),
    (8, "Genre", "Non-Fiction"), (9, "Format", "Audiobook"), (10, "Genre", "Historical Fiction"),
]

# P4 purchase orders: supplier, employee, date, status, lines (book, qty, unit cost)
ORIG_POS = [
    (1, 1, "2026-09-01", "Received", [(1, 20, "12.50"), (2, 15, "13.00")]),
    (2, 2, "2026-09-05", "Received", [(3, 25, "14.00")]),
    (3, 3, "2026-09-10", "Received", [(4, 30, "10.50"), (5, 10, "15.00")]),
    (4, 4, "2026-09-15", "Pending", [(6, 20, "11.00")]),
    (5, 5, "2026-09-20", "Received", [(7, 18, "16.00"), (8, 12, "13.50")]),
    (6, 6, "2026-09-25", "Received", [(9, 15, "9.00")]),
    (1, 1, "2026-10-01", "Pending", [(10, 22, "14.50"), (11, 10, "20.00")]),
    (2, 2, "2026-10-05", "Received", [(12, 16, "12.00")]),
    (9, 9, "2026-10-10", "Received", [(13, 14, "15.50"), (14, 12, "13.00")]),
    (3, 3, "2026-10-15", "Pending", [(15, 17, "14.00")]),
]

# P4 orders: customer, POS, datetime, status, discount, pay method, pay status, lines (book, qty, unit price)
ORIG_ORDERS = [
    (1, 1, "2026-10-01T10:12:00", "Completed", "0.00", "Card", "Completed", [(1, 2, "15.99"), (7, 1, "12.99")]),
    (2, None, "2026-10-02T19:41:00", "Completed", "0.00", "PayPal", "Completed", [(3, 1, "22.99")]),
    (3, 3, "2026-10-03T13:05:00", "Completed", "5.00", "Card", "Completed", [(4, 2, "15.99"), (9, 1, "17.99"), (2, 1, "17.53")]),
    (4, 1, "2026-10-04T11:27:00", "Completed", "0.00", "Card", "Completed", [(6, 1, "15.99")]),
    (5, None, "2026-10-05T21:18:00", "Completed", "0.00", "PayPal", "Completed", [(8, 1, "16.99"), (13, 1, "16.99")]),
    (6, 2, "2026-10-06T15:33:00", "Completed", "10.00", "Card", "Completed", [(1, 3, "15.99"), (5, 2, "20.99")]),
    (7, 5, "2026-10-07T09:58:00", "Completed", "0.00", "Cash", "Completed", [(11, 1, "12.99")]),
    (8, None, "2026-10-08T22:04:00", "Processing", "0.00", "PayPal", "Pending", [(10, 2, "15.99"), (14, 1, "23.99")]),
    (9, 6, "2026-10-09T17:46:00", "Completed", "0.00", "Card", "Completed", [(15, 1, "16.99"), (2, 1, "11.99")]),
    (10, 1, "2026-10-10T12:20:00", "Completed", "0.00", "Card", "Completed", [(3, 1, "22.99"), (6, 1, "18.99")]),
    (11, None, "2026-10-11T08:37:00", "Completed", "0.00", "PayPal", "Completed", [(9, 1, "17.99")]),
    (12, 8, "2026-10-12T14:02:00", "Completed", "5.00", "Card", "Completed", [(12, 2, "19.99")]),
]

# P4 trade-ins: customer, employee, status, date, lines (book, value, qty, condition)
ORIG_TRADEINS = [
    (1, 3, "Completed", "2026-09-01T11:00:00", [(3, "7.50", 1, "Good"), (8, "7.50", 1, "Fair")]),
    (2, 4, "Completed", "2026-09-05T14:30:00", [(1, "8.50", 1, "Good")]),
    (3, 3, "Completed", "2026-09-10T10:15:00", [(5, "11.00", 1, "Good"), (9, "11.00", 1, "Fair")]),
    (4, 9, "Completed", "2026-09-12T16:45:00", [(2, "5.00", 1, "Fair")]),
    (5, 5, "Completed", "2026-09-15T12:20:00", [(6, "15.00", 1, "Good"), (10, "15.00", 1, "Good")]),
    (6, 3, "Completed", "2026-09-18T13:10:00", [(12, "12.50", 1, "Good")]),
    (7, 4, "Completed", "2026-09-20T15:55:00", [(4, "18.00", 1, "Good")]),
    (8, 9, "Pending", "2026-09-22T17:30:00", [(14, "9.00", 1, "Fair")]),
    (9, 5, "Completed", "2026-09-25T11:40:00", [(7, "27.50", 1, "Good")]),
    (10, 3, "Completed", "2026-09-28T10:05:00", [(14, "14.00", 1, "Like New")]),  # line was missing in P4
]
TRADEIN_FACTOR = {"Like New": Decimal("0.50"), "Good": Decimal("0.40"), "Fair": Decimal("0.25"), "Poor": Decimal("0.10")}

# --------------------------------------------------------------------------
# Generated data
# --------------------------------------------------------------------------
FIRST = ["Olivia", "Elijah", "Chloe", "Henry", "Zoe", "Samuel", "Layla", "Owen", "Nora", "Caleb", "Aria",
         "Julian", "Hazel", "Leo", "Stella", "Miles", "Ruby", "Adrian", "Ivy", "Theo", "Maya", "Gabriel",
         "Clara", "Isaac", "Aaliyah", "Diego", "Anika", "Kai", "Fatima", "Jonah", "Elena", "Wei", "Hannah",
         "Marcus", "Sana", "Rafael", "Leah", "Tomas"]
LAST = ["Walsh", "Okafor", "Sullivan", "Chen", "Rivera", "Murphy", "Haddad", "Kowalski", "Fitzgerald", "Tran",
        "Silva", "Reyes", "O'Brien", "Novak", "Shah", "Barnes", "Delgado", "Kumar", "Moreau", "Lindgren",
        "Brennan", "Castillo", "Yamamoto", "Petrov", "Abernathy", "Quinn", "Costa", "Mensah", "Hughes", "Larsen"]
STREETS = ["Boylston St", "Tremont St", "Washington St", "Beacon St", "Hanover St", "Cambridge St", "Mass Ave",
           "Columbus Ave", "Dorchester Ave", "Harvard St", "Elm St", "Highland Ave", "Broadway", "Centre St",
           "Hancock St", "Summer St", "Salem St", "Prospect St"]
CITIES = [  # city, zips, weight
    ("Boston", ["02108", "02110", "02111", "02115", "02116", "02118", "02127", "02215"], 40),
    ("Cambridge", ["02138", "02139", "02140", "02141"], 15), ("Brookline", ["02445", "02446"], 8),
    ("Somerville", ["02143", "02144", "02145"], 10), ("Newton", ["02458", "02459", "02460"], 7),
    ("Quincy", ["02169", "02170"], 6), ("Medford", ["02155"], 5), ("Watertown", ["02472"], 4),
    ("Arlington", ["02474"], 3), ("Malden", ["02148"], 2),
]
NEW_CUSTOMERS = 60
PROGRAM_WEIGHTS = [25, 15, 15, 5, 15, 7, 6, 6, 4, 2]
MONTHLY_ORDERS = {1: 36, 2: 34, 3: 42, 4: 44, 5: 48, 6: 52, 7: 50, 8: 62, 9: 56, 10: 48, 11: 75}
ACTIVE_POS, POS_WEIGHTS = [1, 2, 3, 5, 6, 8, 9, 10], [30, 25, 10, 8, 15, 4, 4, 4]
NEW_TRADEINS = 36


def weighted_sample(rng, items, weights, k):
    items, weights, out = list(items), list(weights), []
    for _ in range(min(k, len(items))):
        i = rng.choices(range(len(items)), weights=weights)[0]
        out.append(items.pop(i))
        weights.pop(i)
    return out


def rand_dt(rng, d: date, lo_hour: int, hi_hour: int) -> datetime:
    return datetime.combine(d, time(rng.randint(lo_hour, hi_hour), rng.randint(0, 59)))


def build_customers(rng):
    customers = []
    for c in ORIG_CUSTOMERS:
        customers.append(list(c[:9]) + [datetime.fromisoformat(c[9])])
    used_names = {(c[0], c[2]) for c in ORIG_CUSTOMERS}
    used_emails = {c[8] for c in ORIG_CUSTOMERS}
    # creation dates: a few in late 2025, the rest spread over 2026
    starts = [datetime(2025, 11, 3) + timedelta(days=rng.randint(0, 55)) for _ in range(3)]
    starts += [datetime(2026, 1, 5) + timedelta(days=rng.randint(0, 320)) for _ in range(NEW_CUSTOMERS - 3)]
    starts.sort()
    for i, d in enumerate(starts):
        while True:
            fn, ln = rng.choice(FIRST), rng.choice(LAST)
            if (fn, ln) not in used_names:
                used_names.add((fn, ln))
                break
        email = f"{fn}.{re.sub('[^a-z]', '', ln.lower())}@email.com".lower()
        if email in used_emails:
            email = email.replace("@", f"{i}@")
        used_emails.add(email)
        city, zips, _ = rng.choices(CITIES, weights=[c[2] for c in CITIES])[0]
        mid = rng.choice("ABCDEFGHJKLMNPRSTW") if rng.random() < 0.4 else None
        customers.append([fn, mid, ln, f"{rng.randint(2, 480)} {rng.choice(STREETS)}", city, "MA",
                          rng.choice(zips), f"617-555-{216 + i:04d}", email,
                          d.replace(hour=rng.randint(9, 20), minute=rng.randint(0, 59))])
    return customers


def build_enrollments(rng, customers):
    rows = [(c, p, date.fromisoformat(s), date.fromisoformat(e) if e else None) for c, p, s, e in ORIG_ENROLLMENTS]
    rows += [(c, p, date.fromisoformat(s), None) for c, p, s, e in EXTRA_ENROLLMENTS]
    for cid in range(16, len(customers) + 1):
        if rng.random() < 0.6:
            start = customers[cid - 1][9].date() + timedelta(days=rng.randint(0, 20))
            start = min(start, date(2026, 11, 30))
            prog = rng.choices(range(1, 11), weights=PROGRAM_WEIGHTS)[0]
            rows.append((cid, prog, start, None))
    return rows


def build_preferences(rng, customers):
    rows = list(ORIG_PREFERENCES)
    genres = sorted(set(GENRE.values()))
    authors = sorted({b[1] for b in BOOKS})
    for cid in range(16, len(customers) + 1):
        if rng.random() < 0.65:
            kind = rng.choices(["Genre", "Format", "Author"], weights=[60, 25, 15])[0]
            if kind == "Genre":
                val = rng.choice(genres)
            elif kind == "Format":
                val = rng.choice(["Hardcover", "Paperback", "eBook", "Audiobook"])
            else:
                val = rng.choice(authors)
            rows.append((cid, kind, val))
    return rows


def discount_rate(enrollments, cid, d: date) -> Decimal:
    rates = [RATE[p] for c, p, s, e in enrollments if c == cid and s <= d and (e is None or e >= d)]
    return max(rates, default=Decimal("0"))


def build_orders(rng, customers, preferences):
    """Draw every order up front. Stock limits are applied later by simulate()."""
    created = {i + 1: c[9] for i, c in enumerate(customers)}
    loyalty = {cid: rng.lognormvariate(0, 0.7) for cid in created}
    pref_genre = {c: v for c, t, v in preferences if t == "Genre"}
    orders = []
    for (cust, pos, dts, status, disc, method, pstatus, lines) in ORIG_ORDERS:
        orders.append(dict(orig=True, cust=cust, pos=pos, dt=datetime.fromisoformat(dts), status=status,
                           discount=Decimal(disc), method=method, pstatus=pstatus,
                           lines=[[b, q, Decimal(p)] for b, q, p in lines], cancel_dt=None))
    gen = []
    for month, n in MONTHLY_ORDERS.items():
        days = (date(2026, month + 1, 1) - timedelta(days=1)).day if month < 12 else 31
        for _ in range(n):
            d = date(2026, month, rng.randint(1, days))
            online = rng.random() < 0.35
            dt = rand_dt(rng, d, 7, 22) if online else rand_dt(rng, d, 9, 20)
            eligible = [c for c in created if created[c] <= dt]
            cust = rng.choices(eligible, weights=[loyalty[c] for c in eligible])[0]
            weights = [POP[b] * (3 if pref_genre.get(cust) == GENRE[b] else 1) for b in BOOK_IDS]
            k = rng.choices([1, 2, 3, 4], weights=[50, 30, 15, 5])[0]
            books = weighted_sample(rng, BOOK_IDS, weights, k)
            lines = []
            for b in books:
                qty = rng.choices([1, 2, 3], weights=[80, 15, 5])[0]
                price = PRICE[b] if rng.random() > 0.08 else money(PRICE[b] * Decimal("0.85"))  # occasional promo
                lines.append([b, qty, price])
            if online:
                pos, method = None, rng.choices(["Card", "PayPal"], weights=[60, 40])[0]
            else:
                pos = rng.choices(ACTIVE_POS, weights=POS_WEIGHTS)[0]
                method = rng.choices(["Card", "Cash", "Gift Card"], weights=[65, 25, 10])[0]
            status, pstatus, cancel_dt = "Completed", "Completed", None
            if online and dt >= datetime(2026, 11, 26) and rng.random() < 0.75:
                status, pstatus = "Processing", "Pending"
            elif dt < datetime(2026, 11, 20) and rng.random() < 0.03:
                status, pstatus = "Cancelled", "Refunded"
                cancel_dt = dt + timedelta(days=rng.randint(1, 3), hours=rng.randint(0, 5))
            gen.append(dict(orig=False, cust=cust, pos=pos, dt=dt, status=status, discount=None,
                            method=method, pstatus=pstatus, lines=lines, cancel_dt=cancel_dt))
    gen.sort(key=lambda o: o["dt"])
    return orders + gen


def build_tradeins(rng, customers):
    created = {i + 1: c[9] for i, c in enumerate(customers)}
    out = []
    for cust, emp, status, dts, lines in ORIG_TRADEINS:
        out.append(dict(cust=cust, emp=emp, status=status, dt=datetime.fromisoformat(dts),
                        lines=[(b, Decimal(v), q, cond) for b, v, q, cond in lines]))
    gen = []
    for _ in range(NEW_TRADEINS):
        d = date(2026, 1, 3) + timedelta(days=rng.randint(0, 330))
        dt = rand_dt(rng, d, 10, 18)
        cust = rng.choice([c for c in created if created[c] <= dt])
        books = weighted_sample(rng, BOOK_IDS, [POP[b] for b in BOOK_IDS], rng.choices([1, 2, 3], weights=[60, 30, 10])[0])
        lines = []
        for b in books:
            cond = rng.choices(list(TRADEIN_FACTOR), weights=[15, 45, 30, 10])[0]
            lines.append((b, money(PRICE[b] * TRADEIN_FACTOR[cond]), rng.choices([1, 2], weights=[90, 10])[0], cond))
        status = "Pending" if dt >= datetime(2026, 11, 24) else "Completed"
        gen.append(dict(cust=cust, emp=rng.choice([3, 4, 5, 6, 9]), status=status, dt=dt, lines=lines))
    gen.sort(key=lambda t: t["dt"])
    return out + gen


def simulate(orders, tradeins, opening):
    """Replay the year in time order. Returns stock changes, generated POs and any shortfall
    on the fixed P4 order lines (the caller raises opening stock and re-runs if needed)."""
    rng = random.Random(2026)
    stock = dict(opening)
    changes = [(DATA_START, b, opening[b], "Initial") for b in BOOK_IDS]
    shortfall = defaultdict(int)
    open_po = {b: False for b in BOOK_IDS}
    po_by_key = {}
    gen_pos = []
    heap, seq = [], 0

    def push(dt, kind, ref):
        nonlocal seq
        heapq.heappush(heap, (dt, seq, kind, ref))
        seq += 1

    for i, o in enumerate(orders):
        push(o["dt"], "sale", i)
        if o["cancel_dt"]:
            push(o["cancel_dt"], "return", i)
    for i, t in enumerate(tradeins):
        if t["status"] == "Completed":
            push(t["dt"], "tradein", i)
    for i, po in enumerate(ORIG_POS):
        if po[3] == "Received":
            push(datetime.combine(date.fromisoformat(po[2]) + timedelta(days=5), time(10, 0)), "orig_receipt", i)

    def reorder(b, now):
        if stock[b] > MINQ[b] or open_po[b]:
            return
        sup = INGRAM if rng.random() < 0.25 else PRIMARY_SUPPLIER[b]
        group = [b] + [x for x in BOOK_IDS if x != b and not open_po[x] and stock[x] <= MINQ[x] + 4
                       and (sup == INGRAM or PRIMARY_SUPPLIER[x] == sup)]
        key = (sup, now.date())
        po = po_by_key.get(key)
        if po is None or po["received"]:
            lead = rng.randint(4, 8)
            receipt = datetime.combine(now.date() + timedelta(days=lead), time(10, 0))
            po = dict(supplier=sup, employee=rng.choice([1, 2, 12, 9, 10]), date=now.date(), receipt=receipt,
                      status="Received" if receipt <= DATA_END else "Pending", lines=[], received=False)
            po_by_key[key] = po
            gen_pos.append(po)
            if po["status"] == "Received":
                push(receipt, "receipt", po)
        for x in group:
            qty = rng.randint(20, 30) if POP[x] >= 6 else rng.randint(10, 16)
            cost = money(PRICE[x] * Decimal(str(round(rng.uniform(0.48, 0.60), 3))))
            po["lines"].append((x, qty, cost))
            open_po[x] = True

    while heap:
        now, _, kind, ref = heapq.heappop(heap)
        if kind == "sale":
            o = orders[ref]
            for line in o["lines"]:
                b, qty = line[0], line[1]
                if o["orig"]:
                    if stock[b] < qty:
                        shortfall[b] += qty - stock[b]
                else:
                    qty = min(qty, stock[b])     # sell what is on the shelf
                    line[1] = qty
                if qty > 0:
                    stock[b] -= qty
                    changes.append((now, b, -qty, "Sale"))
                    reorder(b, now)
            o["lines"] = [l for l in o["lines"] if l[1] > 0]
        elif kind == "return":
            for b, qty, _ in orders[ref]["lines"]:
                stock[b] += qty
                changes.append((now, b, qty, "Return"))
        elif kind == "tradein":
            for b, _, qty, _ in tradeins[ref]["lines"]:
                stock[b] += qty
                changes.append((now, b, qty, "TradeIn"))
        elif kind == "orig_receipt":
            for b, qty, _ in ORIG_POS[ref][4]:
                stock[b] += qty
                changes.append((now, b, qty, "Restock"))
        elif kind == "receipt":
            ref["received"] = True
            for b, qty, _ in ref["lines"]:
                stock[b] += qty
                open_po[b] = False
                changes.append((now, b, qty, "Restock"))
    return stock, changes, gen_pos, shortfall


def main():
    rng = random.Random(5)  # Group 5
    customers = build_customers(rng)
    enrollments = build_enrollments(rng, customers)
    preferences = build_preferences(rng, customers)
    tradeins = build_tradeins(random.Random(55), customers)
    opening_rng = random.Random(505)
    opening = {b: (opening_rng.randint(14, 22) if POP[b] >= 6 else opening_rng.randint(6, 12)) for b in BOOK_IDS}

    while True:  # raise opening stock until every P4 order line can be filled
        orders = build_orders(random.Random(555), customers, preferences)
        stock, changes, gen_pos, shortfall = simulate(orders, tradeins, opening)
        if not shortfall:
            break
        for b, short in shortfall.items():
            opening[b] += short + 2

    orders = [o for o in orders if o["lines"]]
    for o in orders:
        sub = sum((money(p * q) for _, q, p in o["lines"]), Decimal("0"))
        if o["discount"] is None:
            o["discount"] = money(sub * discount_rate(enrollments, o["cust"], o["dt"].date()))
        o["subtotal"] = sub
        o["tax"] = money((sub - o["discount"]) * TAX_RATE)
        o["final"] = sub - o["discount"] + o["tax"]

    all_pos = []
    for sup, emp, d, status, lines in ORIG_POS:
        all_pos.append(dict(supplier=sup, employee=emp, date=date.fromisoformat(d), status=status,
                            lines=[(b, q, Decimal(c)) for b, q, c in lines]))
    all_pos += sorted(gen_pos, key=lambda p: (p["date"], p["supplier"]))

    last_change = {}
    for dt, b, _, _ in changes:
        last_change[b] = max(last_change.get(b, dt), dt)
    changes.sort(key=lambda c: c[0])

    # ---------------------------------------------------------------- write SQL
    out = []
    w = out.append

    def insert(table, cols, rows, comment, chunk=250):
        w(f"-- {comment}\n")
        for i in range(0, len(rows), chunk):
            w(f"INSERT INTO {table} ({', '.join(cols)}) VALUES")
            w(",\n".join("(" + ", ".join(lit(v) for v in r) + ")" for r in rows[i:i + chunk]) + ";")
        w("GO\n\n")

    w("""/* =====================================================================
   Group 5 - Bookstore Database (BookstoreDB)
   insert_script.sql  -  seed data (P4 insert script, revised for P5)

   Run after create_tables.sql.

   Revisions since P4:
     - All P4 rows are kept. New rows are appended after them, so the P4 IDs
       are unchanged. The additions cover Jan-Nov 2026 so that the reporting
       views and the dashboard can show monthly trends.
     - Values for the new P5 columns: Book.ListPrice, MembershipProgram.DiscountRate.
     - Order totals in P4 did not always equal the sum of their order lines
       (e.g. order 12 showed 76.97 for 39.98 of books). Every order header is
       now derived from its lines:
           OrderTotalAmount = SUM(LineTotal)
           TaxAmount        = ROUND((OrderTotalAmount - DiscountAmount) * 8.5%, 2)
           FinalAmount      = OrderTotalAmount - DiscountAmount + TaxAmount
       and Payment.AmountPaid = FinalAmount.
     - PurchaseOrder.TotalCost now equals the sum of its purchase order lines.
     - Trade-in 10 had a total but no lines; one line was added.
     - Dates/times were added where P4 relied on SYSDATETIME() defaults.
     - Four P4 enrollments now have an EndDate (members who upgraded or lapsed).
     - Inventory and StockChange are rebuilt from the transactions: an opening
       balance on 2026-01-01, then one row per sale, return, trade-in and
       received purchase order, so InventoryQty = SUM(StockChange.QtyChange).

   Generated by extras/generate_insert_script.py (deterministic).
   ===================================================================== */

USE [BookstoreDB];
GO

""")
    insert("dbo.MembershipProgram", ["ProgramName", "PerksDescription", "DiscountRate"],
           [(n, p, Decimal(r)) for n, p, r in PROGRAMS], "MembershipProgram")
    insert("dbo.Supplier", ["SupplierName", "ActiveFlag", "RelationshipType", "ContactEmail", "ContactPhone"],
           [(n, bool(a), r, e, p) for n, a, r, e, p in SUPPLIERS], "Supplier")
    insert("dbo.Customer", ["FirstName", "MiddleName", "LastName", "Street", "City", "State", "ZipCode",
                            "PhoneNumber", "Email", "CreatedAt"],
           customers, "Customer (1-15 from P4, 16+ added in P5)")
    insert("dbo.PointOfSale", ["TerminalNumber", "TerminalStatus", "SoftwareVersion", "Location"],
           POINTS_OF_SALE, "PointOfSale")
    insert("dbo.Shift", ["Hours", "DaysOfWeek"], SHIFTS, "Shift")
    insert("dbo.Employee", ["FirstName", "MiddleName", "LastName", "Title", "StartDate", "EndDate", "Wage",
                            "EmploymentStatus"],
           [(f, m, l, t, date.fromisoformat(s), date.fromisoformat(e) if e else None, Decimal(wg), st)
            for f, m, l, t, s, e, wg, st in EMPLOYEES], "Employee")
    insert("dbo.Book", ["Title", "Author", "Edition", "Volume", "Genre", "Publisher", "ListPrice"],
           [(b[0], b[1], b[2], b[3], b[4], b[5], Decimal(b[6])) for b in BOOKS],
           "Book (1-15 from P4, 16+ added in P5)")
    insert("dbo.Enrollment", ["CustomerID", "MembershipProgramID", "StartDate", "EndDate"],
           enrollments, "Enrollment (first 10 rows from P4)")
    insert("dbo.CustomerPreference", ["CustomerID", "PreferenceType", "PreferenceValue"],
           preferences, "CustomerPreference (first 10 rows from P4)")
    insert("dbo.PurchaseOrder", ["SupplierID", "EmployeeID", "OrderDate", "TotalCost", "Status"],
           [(p["supplier"], p["employee"], p["date"], sum((money(q * c) for _, q, c in p["lines"]), Decimal("0")),
             p["status"]) for p in all_pos],
           "PurchaseOrder (1-10 from P4; 11+ are replenishment orders raised when stock fell to its minimum)")
    insert("dbo.[Order]", ["CustomerID", "PointOfSaleID", "OrderDate", "OrderStatus", "OrderTotalAmount",
                           "TaxAmount", "DiscountAmount", "FinalAmount", "CreatedAt", "UpdatedAt"],
           [(o["cust"], o["pos"], o["dt"], o["status"], o["subtotal"], o["tax"], o["discount"], o["final"],
             o["dt"], o["cancel_dt"]) for o in orders],
           "[Order] (1-12 from P4 with corrected totals; 13+ added in P5). PointOfSaleID NULL = online order")
    insert("dbo.BookTradeIn", ["CustomerID", "EmployeeID", "TotalTradeInAmount", "Status", "CreatedAt"],
           [(t["cust"], t["emp"], sum((v * q for _, v, q, _ in t["lines"]), Decimal("0")), t["status"], t["dt"])
            for t in tradeins], "BookTradeIn (1-10 from P4)")
    insert("dbo.ShiftAssignment", ["EmployeeID", "ShiftID"], SHIFT_ASSIGNMENTS, "ShiftAssignment")
    insert("dbo.Inventory", ["BookID", "InventoryQty", "MinimumQty", "LastUpdated"],
           [(b, stock[b], MINQ[b], last_change[b]) for b in BOOK_IDS],
           "Inventory (one row per book; InventoryID = BookID)")
    insert("dbo.PurchaseOrderLine", ["PurchaseOrderID", "BookID", "Qty", "UnitCost", "LineTotal"],
           [(i + 1, b, q, c, money(q * c)) for i, p in enumerate(all_pos) for b, q, c in p["lines"]],
           "PurchaseOrderLine")
    insert("dbo.Payment", ["OrderID", "PaymentMethod", "PaymentStatus", "PaymentDate", "AmountPaid"],
           [(i + 1, o["method"], o["pstatus"], o["dt"] + timedelta(minutes=1), o["final"]) for i, o in enumerate(orders)],
           "Payment (one per order)")
    insert("dbo.OrderLine", ["OrderID", "BookID", "Qty", "UnitPrice", "LineTotal"],
           [(i + 1, b, q, p, money(p * q)) for i, o in enumerate(orders) for b, q, p in o["lines"]],
           "OrderLine")
    insert("dbo.BookTradeInLine", ["BookTradeInID", "BookID", "TradeInValue", "Qty", "Condition"],
           [(i + 1, b, v, q, cond) for i, t in enumerate(tradeins) for b, v, q, cond in t["lines"]],
           "BookTradeInLine")
    insert("dbo.StockChange", ["InventoryID", "ChangeDate", "QtyChange", "ChangeType"],
           [(b, dt, q, kind) for dt, b, q, kind in changes],
           "StockChange (full stock history; InventoryID = BookID)")
    w("PRINT 'BookstoreDB seed data inserted successfully.';\nGO\n")

    OUT.write_text("\n".join(out), encoding="utf-8")
    low = [b for b in BOOK_IDS if stock[b] <= MINQ[b]]
    print(f"wrote {OUT}")
    print(f"customers={len(customers)} orders={len(orders)} lines={sum(len(o['lines']) for o in orders)} "
          f"POs={len(all_pos)} (pending={sum(p['status'] == 'Pending' for p in all_pos)}) "
          f"tradeins={len(tradeins)} stockchanges={len(changes)} enrollments={len(enrollments)}")
    print("final stock:", {b: stock[b] for b in BOOK_IDS})
    print("at/below minimum:", low)
    print("opening:", opening)


if __name__ == "__main__":
    main()
