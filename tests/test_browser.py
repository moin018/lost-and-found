"""End-to-end test in a real browser. Needs Playwright (free):
    pip install playwright && playwright install chromium
    python tests/test_browser.py
"""
import datetime as dt, os, subprocess, sys, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright, expect

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "screenshots")
URL = "http://localhost:8765"


def main():
    os.makedirs(SHOTS, exist_ok=True)
    tmp = tempfile.mkdtemp()
    env = {**os.environ, "PORT": "8765", "LF_DB": os.path.join(tmp, "e2e.db")}
    server = subprocess.Popen([sys.executable, os.path.join(ROOT, "app.py")], env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(URL, timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        run(tmp)
    finally:
        server.terminate()


def step(name):
    print("PASS", name, flush=True)


def run(tmp):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1100, "height": 800})
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.on("console", lambda m: m.type == "error" and "status of 4" not in m.text and problems.append(m.text))
        page.on("dialog", lambda d: d.accept())
        shot = lambda name, pg=None: (pg or page).screenshot(path=os.path.join(SHOTS, name + ".png"))
        today = dt.date.today().isoformat()

        def register(pg, name, email):
            pg.goto(URL + "/#/register")
            pg.fill("#f-name", name)
            pg.fill("#f-email", email)
            pg.fill("#f-phone", "+92 300 1234567")
            pg.fill("#f-password", "secret123")
            pg.fill("#f-confirm", "secret123")
            pg.get_by_role("button", name="Create account").click()
            expect(pg.locator("#search")).to_be_visible()

        page.goto(URL + "/#/register")
        page.get_by_role("button", name="Create account").click()
        expect(page.locator("#e-email")).to_contain_text("valid email")
        shot("1-register")
        step("registration validation")
        register(page, "Ayesha Khan", "ayesha@example.com")
        step("registration")
        page.click("#logout")
        expect(page.get_by_role("heading", name="Welcome back")).to_be_visible()
        shot("2-login")
        step("logout")
        pupil = lambda: page.locator(".p-pupil").first.get_attribute("transform")
        page.mouse.move(5, 5)
        left = pupil()
        page.mouse.move(1090, 790)
        assert left and pupil() != left, "eyes do not follow the pointer"
        page.focus("#f-password")
        expect(page.locator(".penguin.hiding")).to_have_count(1)
        page.wait_for_timeout(600)
        shot("7-penguin-hiding")
        page.get_by_role("button", name="Show or hide password").click()
        expect(page.locator(".penguin.peeking")).to_have_count(1)
        page.get_by_role("button", name="Show or hide password").click()
        page.focus("#f-email")
        expect(page.locator(".penguin.hiding")).to_have_count(0)
        page.wait_for_timeout(600)
        step("penguin follows the pointer and hides for passwords")
        page.fill("#f-email", "ayesha@example.com")
        page.fill("#f-password", "wrong999")
        page.get_by_role("button", name="Log in").click()
        expect(page.get_by_role("alert")).to_contain_text("Incorrect")
        page.fill("#f-password", "secret123")
        page.get_by_role("button", name="Log in").click()
        expect(page.locator("#search")).to_be_visible()
        step("login with wrong then right password")

        photo = os.path.join(tmp, "item.png")
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (1800, 1200), "#d9cbb0")
        ImageDraw.Draw(im).rounded_rectangle([450, 300, 1350, 900], 60, fill="#2b2b2b")
        im.save(photo)

        def report(kind, name, category, place, description, with_photo=False):
            page.get_by_role("link", name="Report " + kind).click()
            expect(page.get_by_role("heading", name=f"Report a {kind} item")).to_be_visible()
            page.fill("#f-name", name)
            page.fill("#f-description", description)
            page.select_option("#f-category", category)
            page.fill("#f-date", today)
            page.fill("#f-location", place)
            if kind == "found":
                page.fill("#f-held_at", "Security office")
            if with_photo:
                page.set_input_files("#f-photo", photo)
                expect(page.locator(".preview")).to_be_visible()
            page.get_by_role("button", name=f"Submit {kind} report").click()
            expect(page.get_by_role("heading", name=name)).to_be_visible()

        report("lost", "Black wallet", "Bags & Wallets", "Main library", "Leather wallet with a student card inside.", True)
        step("lost report with photo")
        expect(page.locator("img.photo")).to_be_visible()
        assert page.eval_on_selector("img.photo", "i => i.decode().then(() => i.naturalWidth)") == 1200
        for text in ("Black wallet", "Bags & Wallets", "Main library", "Leather wallet", "Lost"):
            expect(page.locator(".detail")).to_contain_text(text)
        step("item details and photo")
        report("found", "Bunch of keys", "Keys", "Cafeteria", "Three keys on a red keyring.")
        step("found report")

        page.goto(URL + "/#/home")
        cards = page.locator("a.item")
        expect(cards).to_have_count(2)
        page.wait_for_timeout(800)
        shot("3-listing")
        step("listing with lost and found badges")
        page.fill("#search", "wallet")
        expect(cards).to_have_count(1)
        page.fill("#search", "zzzz")
        expect(page.locator(".empty")).to_be_visible()
        page.fill("#search", "")
        expect(cards).to_have_count(2)
        step("keyword search")
        page.get_by_role("button", name="Found", exact=True).click()
        expect(cards).to_have_count(1)
        expect(cards).to_contain_text("Bunch of keys")
        page.get_by_role("button", name="All", exact=True).click()
        page.select_option("#category", "Bags & Wallets")
        expect(cards).to_have_count(1)
        expect(cards).to_contain_text("Black wallet")
        page.select_option("#category", "")
        step("type and category filters")

        other = browser.new_context(viewport={"width": 390, "height": 844}).new_page()
        other.on("pageerror", lambda e: problems.append(str(e)))
        register(other, "Bilal Ahmed", "bilal@example.com")
        shot("4-mobile-listing", other)
        other.locator("a.item", has_text="Black wallet").click()
        expect(other.locator(".contact")).to_contain_text("ayesha@example.com")
        assert other.get_by_role("link", name="Send email").get_attribute("href").startswith("mailto:ayesha@example.com")
        assert other.get_by_role("link", name="Call").get_attribute("href") == "tel:+923001234567"
        assert other.get_by_role("link", name="WhatsApp").get_attribute("href").startswith("https://wa.me/923001234567")
        expect(other.locator("#resolve")).to_have_count(0)
        assert other.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "sideways scroll on phone"
        shot("5-mobile-contact", other)
        step("contact options (phone-size screen); non-owner cannot resolve")

        page.locator("a.item", has_text="Black wallet").click()
        page.click("#resolve")
        expect(page.locator(".badge.resolved")).to_be_visible()
        expect(page.locator("#resolve")).to_have_count(0)
        shot("6-resolved")
        page.reload()
        expect(page.locator(".badge.resolved")).to_be_visible()
        page.goto(URL + "/#/home")
        expect(cards).to_have_count(1)
        page.select_option("#status", "resolved")
        expect(cards).to_have_count(1)
        expect(cards).to_contain_text("Resolved")
        step("mark as resolved, persisted and shown in listing")

        # user text must never run as code
        report("lost", "<img src=x onerror=alert(1)>", "Other", "<b>Gate</b>", "<script>alert(1)</script> test text")
        expect(page.locator(".detail img[src=x]")).to_have_count(0)
        step("HTML in user input is shown as plain text")
        assert not problems, problems
        step("no browser errors")
        browser.close()


if __name__ == "__main__":
    main()
