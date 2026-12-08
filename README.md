# Lost and Found Community

A web app for reporting, searching and recovering lost items.
Python standard library + SQLite + plain HTML/CSS/JavaScript. No packages to install, no API keys, no paid services.

## Run it on your computer
1. Install Python 3 (free, python.org). Tested with Python 3.13.
2. Open a terminal in this folder and run:  `python app.py`   (on some computers `python3 app.py`)
3. Open http://localhost:8000

The database file `lostfound.db` is created automatically. Delete it to start fresh; copy it to back up.

## Try it from a phone on the same Wi-Fi
Windows (PowerShell):  `$env:HOST="0.0.0.0"; python app.py`
Mac/Linux:             `HOST=0.0.0.0 python3 app.py`
Then open `http://<your computer's IP>:8000` on the phone. Use only on a network you trust (no HTTPS).

## Put it online for free (PythonAnywhere)
1. Create a free account at pythonanywhere.com.
2. Upload the zip in the Files tab, then in a Bash console run `unzip lost-and-found.zip`.
3. Web tab > Add a new web app > Manual configuration > choose a Python 3 version.
4. Open the WSGI configuration file, replace its contents with (use your username):

       import sys
       sys.path.insert(0, "/home/YOURUSERNAME/lost-and-found")
       from app import application

5. Press Reload. Turn on "Force HTTPS" in the Web tab.
The free web app expires after one month unless you renew it from the Web tab.
Over HTTPS you can use "Add to Home screen" on a phone.

## Tests
    python -m unittest discover -s tests -v     # 18 server tests, nothing to install
    python tests/test_browser.py                # browser test; needs: pip install playwright pillow && playwright install chromium

## Epic checklist
| Task | Where it is |
|---|---|
| 1.1 Registration | Register screen; `register()` in app.py |
| 1.2 Login / logout | Login screen, Log out button; `login()` |
| 2.1 Lost report | "Report lost"; `create_item()` |
| 2.2 Found report | "Report found" (also asks where the item is now) |
| 2.3 Item details | Item screen |
| 3.1 Listings | Home screen cards with Lost/Found badges; `list_items()` |
| 3.2 Search and filter | Search box, All/Lost/Found, category, status |
| 4.1 Contact | Item screen: email, call, WhatsApp, copy |
| 4.2 Resolve | "Mark as resolved" (report creator only) |
| 5.1 Testing | tests/ folder |
| 5.2 Documentation | Project report and presentation (separate documents) |
