"""Add made-up sample reports from around Pakistan, for demos.

    python seed.py            add the samples
    python seed.py --remove   delete only the samples
"""
import datetime as dt
import secrets
import sys

import app

EMAIL = "samples@example.com"  # example.com is reserved for examples, so no real person gets mail

# type, name, category, location, description, days ago, resolved
SAMPLES = [
    ("lost", "CNIC card holder", "Documents & Cards", "Saddar, Rawalpindi", "Brown card holder with an identity card and two bank cards.", 20, True),
    ("found", "Set of car keys", "Keys", "Clifton Beach, Karachi", "Two keys on a blue keyring, found near the parking area.", 18, False),
    ("lost", "Black laptop bag", "Bags & Wallets", "Daewoo Terminal, Multan", "Black bag with a charger and a few notebooks inside.", 16, False),
    ("found", "Silver wrist watch", "Jewellery & Watches", "Qissa Khwani Bazaar, Peshawar", "Silver watch with a metal strap, found beside a shop.", 14, True),
    ("lost", "Persian cat", "Pets", "Gulberg III, Lahore", "White fluffy cat with a red collar. Answers to Mano.", 11, False),
    ("found", "Student ID card", "Documents & Cards", "Quaid-i-Azam University, Islamabad", "University ID card found near the library steps.", 10, False),
    ("lost", "Android phone", "Electronics", "Jinnah Road, Quetta", "Dark blue phone in a clear cover with a small crack.", 8, False),
    ("found", "School bag", "Bags & Wallets", "Latifabad, Hyderabad", "Red school bag with books and a water bottle.", 7, False),
    ("lost", "Green woollen shawl", "Clothing", "Mall Road, Murree", "Dark green shawl with an embroidered border.", 6, False),
    ("found", "Wireless earbuds", "Electronics", "D Ground, Faisalabad", "White earbuds in a charging case, found on a bench.", 4, False),
    ("lost", "Medical textbooks", "Books & Stationery", "University Road, Sukkur", "Two textbooks and a blue file of handwritten notes.", 3, False),
    ("found", "Gold-coloured bangle", "Jewellery & Watches", "Cantt Area, Sialkot", "Single bangle found outside a wedding hall.", 2, False),
    ("lost", "Motorcycle keys", "Keys", "Supply Bazaar, Abbottabad", "One key with a leather tag.", 1, False),
    ("found", "Leather wallet", "Bags & Wallets", "Airport Road, Gilgit", "Brown wallet. Tell me what is inside to claim it.", 0, False),
]


def sample_user(db):
    row = db.execute("SELECT * FROM users WHERE email=?", (EMAIL,)).fetchone()
    if row:
        return row
    # random password that is never shown, so nobody can log in as this account
    db.execute("INSERT INTO users(name,email,phone,password_hash,created_at) VALUES(?,?,?,?,?)",
               ("Sample Data", EMAIL, "", app.hash_password(secrets.token_urlsafe(24)), app.now()))
    return db.execute("SELECT * FROM users WHERE email=?", (EMAIL,)).fetchone()


def main(remove=False):
    db = app.connect()
    with db:
        user = sample_user(db)
        existing = db.execute("SELECT COUNT(*) FROM items WHERE user_id=?", (user["id"],)).fetchone()[0]
        if remove:
            db.execute("DELETE FROM items WHERE user_id=?", (user["id"],))
            db.execute("DELETE FROM users WHERE id=?", (user["id"],))
            print(f"Removed {existing} sample reports.")
        elif existing:
            print("Sample reports are already there.")
        else:
            for kind, name, category, place, description, days, resolved in SAMPLES:
                item_id = app.create_item(db, user, {
                    "type": kind, "name": name, "category": category, "location": place,
                    "description": description + " (Sample report)",
                    "date": (dt.date.today() - dt.timedelta(days=days)).isoformat(),
                    "contact_name": "Sample Contact", "contact_email": EMAIL})
                if resolved:
                    app.resolve_item(db, user, item_id)
            print(f"Added {len(SAMPLES)} sample reports. Refresh the app to see them.")
    db.close()


if __name__ == "__main__":
    main("--remove" in sys.argv)
