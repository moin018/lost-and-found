"""Server tests. Run from the project folder:  python -m unittest discover -s tests -v"""
import base64, datetime as dt, io, json, os, sys, tempfile, unittest

os.environ["LF_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app  # noqa: E402

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 20).decode()


class Client:
    def __init__(self):
        self.cookie = ""

    def call(self, method, url, body=None, content_type="application/json"):
        path, _, query = url.partition("?")
        raw = json.dumps(body).encode() if body is not None else b""
        env = {"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": query,
               "CONTENT_TYPE": content_type, "CONTENT_LENGTH": str(len(raw)),
               "wsgi.input": io.BytesIO(raw), "wsgi.url_scheme": "http", "HTTP_COOKIE": self.cookie}
        out = {}
        data = b"".join(app.application(env, lambda s, h: out.update(status=int(s[:3]), headers=dict(h))))
        if "Set-Cookie" in out["headers"]:
            self.cookie = out["headers"]["Set-Cookie"].split(";")[0]
        if out["headers"]["Content-Type"] == "application/json":
            data = json.loads(data)
        return out["status"], data


def account(email, **extra):
    return {"name": "Test User", "email": email, "phone": "+92 300 1234567",
            "password": "secret123", "confirm": "secret123", **extra}


def report(**extra):
    return {"type": "lost", "name": "Black wallet", "description": "Leather wallet with two cards",
            "category": "Bags & Wallets", "date": dt.date.today().isoformat(), "location": "Library",
            "contact_name": "Test User", "contact_email": "a@example.com",
            "contact_phone": "+92 300 1234567", "photo": "", **extra}


class Base(unittest.TestCase):
    def setUp(self):
        if os.path.exists(app.DB_PATH):
            os.remove(app.DB_PATH)
        app.init_db()
        app.FAILED_LOGINS.clear()
        self.user = Client()
        self.assertEqual(self.user.call("POST", "/api/register", account("a@example.com"))[0], 201)

    def create(self, **extra):
        status, item = self.user.call("POST", "/api/items", report(**extra))
        self.assertEqual(status, 201, item)
        return item


class Authentication(Base):
    def test_registration_saves_user_with_hashed_password(self):
        row = app.connect().execute("SELECT * FROM users").fetchone()
        self.assertEqual(row["email"], "a@example.com")
        self.assertNotIn("secret123", row["password_hash"])

    def test_registration_validation(self):
        status, body = Client().call("POST", "/api/register", {"name": "", "email": "bad", "phone": "x",
                                                               "password": "short", "confirm": "no"})
        self.assertEqual(status, 400)
        self.assertEqual(set(body["fields"]), {"name", "email", "phone", "password", "confirm"})

    def test_duplicate_email_rejected_ignoring_case(self):
        self.assertEqual(Client().call("POST", "/api/register", account("A@Example.com"))[0], 409)

    def test_login_and_logout(self):
        client = Client()
        self.assertEqual(client.call("POST", "/api/login", {"email": "a@example.com", "password": "wrong999"})[0], 401)
        self.assertEqual(client.call("POST", "/api/login", {"email": "nobody@example.com", "password": "secret123"})[0], 401)
        self.assertEqual(client.call("POST", "/api/login", {"email": "", "password": ""})[0], 400)
        self.assertEqual(client.call("POST", "/api/login", {"email": "a@example.com", "password": "secret123"})[0], 200)
        old = client.cookie
        self.assertEqual(client.call("GET", "/api/me")[0], 200)
        client.call("POST", "/api/logout", {})
        client.cookie = old  # a copied cookie must be dead after logout
        self.assertEqual(client.call("GET", "/api/me")[0], 401)

    def test_repeated_failures_are_blocked(self):
        for _ in range(5):
            Client().call("POST", "/api/login", {"email": "a@example.com", "password": "wrong999"})
        self.assertEqual(Client().call("POST", "/api/login", {"email": "a@example.com", "password": "secret123"})[0], 429)

    def test_private_data_needs_login(self):
        self.create()
        for url in ("/api/items", "/api/items/1", "/api/items/1/photo"):
            self.assertEqual(Client().call("GET", url)[0], 401, url)


class Reports(Base):
    def test_lost_and_found_reports_are_saved_with_all_details(self):
        lost = self.create()
        found = self.create(type="found", name="Keys", category="Keys", held_at="Security office")
        for item in (lost, found):
            saved = self.user.call("GET", f"/api/items/{item['id']}")[1]
            for key in ("type", "name", "description", "category", "date", "location", "contact_email"):
                self.assertTrue(saved[key], key)
        self.assertEqual((lost["type"], found["type"], found["held_at"]), ("lost", "found", "Security office"))

    def test_report_validation(self):
        tomorrow_plus = (dt.date.today() + dt.timedelta(days=5)).isoformat()
        status, body = self.user.call("POST", "/api/items", report(
            type="x", name="", description="short", category="Nope", date=tomorrow_plus,
            location="", contact_email="bad", contact_phone="abc"))
        self.assertEqual(status, 400)
        self.assertEqual(set(body["fields"]), {"type", "name", "description", "category", "date",
                                               "location", "contact_email", "contact_phone"})

    def test_photo_upload_and_display(self):
        item = self.create(photo=PNG)
        self.assertTrue(item["has_photo"])
        status, data = self.user.call("GET", f"/api/items/{item['id']}/photo")
        self.assertEqual((status, data[:4]), (200, b"\x89PNG"))

    def test_bad_photos_rejected(self):
        fake = "data:image/png;base64," + base64.b64encode(b"<script>").decode()
        for bad in (fake, "data:image/svg+xml;base64,AAAA", "data:image/png;base64,@@@", 5):
            self.assertEqual(self.user.call("POST", "/api/items", report(photo=bad))[0], 400, bad)

    def test_form_post_rejected(self):
        self.assertEqual(self.user.call("POST", "/api/items", report(), content_type="text/plain")[0], 415)


class ListingAndSearch(Base):
    def setUp(self):
        super().setUp()
        self.create()
        self.create(type="found", name="Blue umbrella", description="Umbrella with wooden handle",
                    category="Other", location="Cafeteria")

    def names(self, query=""):
        return [i["name"] for i in self.user.call("GET", "/api/items" + query)[1]]

    def test_listing_newest_first(self):
        self.assertEqual(self.names(), ["Blue umbrella", "Black wallet"])

    def test_search_and_filters(self):
        self.assertEqual(self.names("?q=WALLET"), ["Black wallet"])
        self.assertEqual(self.names("?q=cafeteria"), ["Blue umbrella"])
        self.assertEqual(self.names("?q=wooden+umbrella"), ["Blue umbrella"])
        self.assertEqual(self.names("?type=lost"), ["Black wallet"])
        self.assertEqual(self.names("?type=found"), ["Blue umbrella"])
        self.assertEqual(self.names("?category=Other"), ["Blue umbrella"])
        self.assertEqual(self.names("?type=lost&category=Other"), [])
        self.assertEqual(self.names("?q=%25"), [])  # % is searched literally

    def test_stats(self):
        self.assertEqual(self.user.call("GET", "/api/stats")[1], {"lost": 1, "found": 1, "resolved": 0})
        self.assertEqual(Client().call("GET", "/api/stats")[0], 401)

    def test_list_does_not_expose_contacts(self):
        self.assertNotIn("contact_email", self.user.call("GET", "/api/items")[1][0])


class ContactAndResolution(Base):
    def test_contact_shown_on_details_to_other_members(self):
        item = self.create()
        other = Client()
        other.call("POST", "/api/register", account("b@example.com"))
        seen = other.call("GET", f"/api/items/{item['id']}")[1]
        self.assertEqual((seen["contact_email"], seen["mine"]), ("a@example.com", False))

    def test_only_creator_can_resolve(self):
        item = self.create()
        other = Client()
        other.call("POST", "/api/register", account("b@example.com"))
        self.assertEqual(other.call("POST", f"/api/items/{item['id']}/resolve", {})[0], 403)
        self.assertEqual(self.user.call("GET", f"/api/items/{item['id']}")[1]["status"], "open")

    def test_resolve_updates_database_and_listing(self):
        item = self.create()
        status, done = self.user.call("POST", f"/api/items/{item['id']}/resolve", {})
        self.assertEqual((status, done["status"]), (200, "resolved"))
        self.assertEqual(app.connect().execute("SELECT status FROM items").fetchone()[0], "resolved")
        self.assertEqual(self.user.call("GET", "/api/items?status=open")[1], [])
        self.assertEqual(len(self.user.call("GET", "/api/items?status=resolved")[1]), 1)
        self.assertEqual(self.user.call("POST", "/api/items/999/resolve", {})[0], 404)


if __name__ == "__main__":
    unittest.main()
