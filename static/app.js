"use strict";
const $ = (id) => document.getElementById(id);
const ICONS = { "Electronics": "📱", "Documents & Cards": "🪪", "Keys": "🔑", "Bags & Wallets": "👜",
  "Clothing": "🧥", "Jewellery & Watches": "⌚", "Books & Stationery": "📚", "Pets": "🐾", "Other": "📦" };
const icon = (category) => h("span", { "aria-hidden": "true" }, ICONS[category] || "📦");
const state = { user: null, categories: [], filters: { q: "", type: "", category: "", status: "open", mine: "" } };

// Build DOM nodes. Text is always inserted as text, never as HTML (prevents XSS).
function h(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === false || value == null) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== false && c !== undefined));
  return node;
}

async function api(path, body) {
  let response;
  try {
    response = await fetch("/api/" + path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw { message: "Cannot reach the server. Check your connection.", fields: {} };
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && path !== "login") { state.user = null; go("login"); }
    throw { message: data.error || "Something went wrong.", fields: data.fields || {} };
  }
  return data;
}

function toast(message) {
  const box = $("toast");
  box.textContent = message;
  box.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => box.classList.remove("show"), 3000);
}

function go(route) {
  if (location.hash === "#/" + route) render();
  else location.hash = "#/" + route;
}

const localToday = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const niceDate = (iso) => new Date(iso + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
const badge = (item) => [
  h("span", { class: "badge " + item.type }, item.type === "lost" ? "Lost" : "Found"),
  item.status === "resolved" ? h("span", { class: "badge resolved" }, "Resolved") : null,
];

// ---------- forms ----------
function field(name, label, attrs = {}, control) {
  const input = control || h(attrs.rows ? "textarea" : "input", attrs);
  input.id = "f-" + name;
  input.setAttribute("name", name);
  return h("div", { class: "field" },
    h("label", { for: "f-" + name }, label),
    input,
    h("small", { class: "error", id: "e-" + name, "aria-live": "polite" }));
}

function showErrors(form, errors) {
  form.querySelectorAll(".error").forEach((e) => (e.textContent = ""));
  form.querySelectorAll("[aria-invalid]").forEach((e) => e.removeAttribute("aria-invalid"));
  let first;
  for (const [name, message] of Object.entries(errors)) {
    const slot = form.querySelector("#e-" + name);
    const input = form.querySelector("#f-" + name);
    if (slot) slot.textContent = message;
    if (input) { input.setAttribute("aria-invalid", "true"); first = first || input; }
  }
  if (first) first.focus();
}

function makeForm(fields, submitLabel, onSubmit) {
  const alertBox = h("p", { class: "alert", role: "alert", hidden: true });
  const button = h("button", { type: "submit", class: "primary" }, submitLabel);
  const form = h("form", { novalidate: true }, alertBox, fields, button);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    alertBox.hidden = true;
    showErrors(form, {});
    button.disabled = true;
    try {
      await onSubmit(Object.fromEntries(new FormData(form)), form);
    } catch (error) {
      alertBox.textContent = error.message;
      alertBox.hidden = false;
      showErrors(form, error.fields || {});
    } finally {
      button.disabled = false;
    }
  });
  return form;
}

const emailOk = (value) => /^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/.test(value);

function stopIf(errors) {
  if (Object.keys(errors).length) throw { message: "Please fix the highlighted fields.", fields: errors };
}

// ---------- Epic 1: register, login, logout ----------
function authScreen(title, intro, form, switchText, switchRoute) {
  form.querySelectorAll('input[type="password"]').forEach(addPasswordToggle);
  return h("div", { class: "auth-wrap" },
    h("section", { class: "promo" },
      h("h2", {}, "Lost it? ", h("br"), "Let’s bring it ", h("em", {}, "home.")),
      h("p", {}, "Post what you lost or found, and reach your community in minutes."),
      h("div", { class: "floaties", "aria-hidden": "true" }, ["🔑", "📱", "👜", "🐾", "⌚"].map((e) => h("span", {}, e)))),
    h("section", { class: "card auth" },
      makePenguin(form),
      h("h1", {}, title), h("p", { class: "muted" }, intro), form,
      h("p", { class: "muted switch" }, h("a", { href: "#/" + switchRoute }, switchText))));
}

function registerScreen() {
  const form = makeForm([
    field("name", "Full name", { autocomplete: "name", maxlength: 60 }),
    field("email", "Email", { type: "email", autocomplete: "email" }),
    field("phone", "Phone (optional)", { type: "tel", autocomplete: "tel", placeholder: "+92 300 1234567" }),
    field("password", "Password (8+ characters, with a number)", { type: "password", autocomplete: "new-password" }),
    field("confirm", "Confirm password", { type: "password", autocomplete: "new-password" }),
  ], "Create account", async (data) => {
    const errors = {};
    if (data.name.trim().length < 2) errors.name = "Enter your name.";
    if (!emailOk(data.email.trim())) errors.email = "Enter a valid email address.";
    if (data.password.length < 8 || !/[A-Za-z]/.test(data.password) || !/\d/.test(data.password))
      errors.password = "Use at least 8 characters with a letter and a number.";
    if (data.confirm !== data.password) errors.confirm = "Passwords do not match.";
    stopIf(errors);
    state.user = await api("register", data);
    toast("Account created. Welcome!");
    go("home");
  });
  return authScreen("Create your account", "Join your community to report and recover items.",
    form, "Already registered? Log in", "login");
}

function loginScreen() {
  const form = makeForm([
    field("email", "Email", { type: "email", autocomplete: "email" }),
    field("password", "Password", { type: "password", autocomplete: "current-password" }),
  ], "Log in", async (data) => {
    const errors = {};
    if (!emailOk(data.email.trim())) errors.email = "Enter a valid email address.";
    if (!data.password) errors.password = "Enter your password.";
    stopIf(errors);
    state.user = await api("login", data);
    go("home");
  });
  return authScreen("Welcome back", "Log in to Lost & Found Community.", form, "New here? Create an account", "register");
}

async function logout() {
  try { await api("logout", {}); } catch (error) { return toast(error.message); }
  state.user = null;
  Object.assign(state.filters, { q: "", type: "", category: "", status: "open", mine: "" });
  toast("You have been logged out.");
  go("login");
}

// ---------- Epic 3: listing, search, filtering ----------
function itemCard(item) {
  return h("a", { class: "card item " + item.type, href: "#/item/" + item.id },
    h("div", { class: "thumb" },
      item.has_photo
        ? h("img", { src: `/api/items/${item.id}/photo`, alt: "Photo of " + item.name, loading: "lazy" })
        : h("div", { class: "nophoto" }, icon(item.category)),
      h("div", { class: "badges" }, badge(item))),
    h("div", { class: "body" },
      h("h2", {}, item.name),
      h("p", { class: "chip" }, icon(item.category), " " + item.category),
      h("p", { class: "muted" }, "📍 " + item.location),
      h("p", { class: "muted" }, "🗓️ " + niceDate(item.date))));
}

function hero() {
  const stat = (label) => {
    const number = h("strong", {}, "–");
    return [h("div", { class: "stat" }, number, h("span", {}, label)), number];
  };
  const [lost, lostN] = stat("still missing");
  const [found, foundN] = stat("waiting for owners");
  const [done, doneN] = stat("cases resolved");
  api("stats").then((s) => { lostN.textContent = s.lost; foundN.textContent = s.found; doneN.textContent = s.resolved; }).catch(() => {});
  return h("div", { class: "hero" },
    h("p", { class: "hello" }, `Hi ${state.user.name.split(" ")[0]} 👋`),
    h("h1", {}, "Let’s get things back where they belong."),
    h("div", { class: "actions" },
      h("a", { class: "button cta lost", href: "#/report/lost" }, "🔍 I lost something"),
      h("a", { class: "button cta found", href: "#/report/found" }, "🎁 I found something")),
    h("div", { class: "stats" }, lost, found, done));
}

function homeScreen() {
  const filters = state.filters;
  const results = h("div", { class: "grid", id: "results" });
  const count = h("p", { class: "muted", id: "count", "aria-live": "polite" });
  let latest = 0, timer;

  async function load() {
    const ticket = ++latest;
    try {
      const items = await api("items?" + new URLSearchParams(filters));
      if (ticket !== latest) return; // a newer search has started
      count.textContent = `${items.length} report${items.length === 1 ? "" : "s"}`;
      results.replaceChildren(...(items.length ? items.map(itemCard)
        : [h("div", { class: "empty" }, h("div", { class: "big" }, "🐧"), h("p", {}, "No matching reports. Try a different search or filter."))]));
    } catch (error) {
      count.textContent = error.message;
    }
  }
  const set = (key, value) => { filters[key] = value; load(); };

  const tabs = h("div", { class: "tabs", role: "group", "aria-label": "Report type" },
    [["", "All"], ["lost", "Lost"], ["found", "Found"]].map(([value, label]) =>
      h("button", { type: "button", "aria-pressed": String(filters.type === value), onclick: (event) => {
        tabs.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", "false"));
        event.currentTarget.setAttribute("aria-pressed", "true");
        set("type", value);
      } }, label)));

  const select = (id, label, options, key) => {
    const node = h("select", { id, "aria-label": label, onchange: (e) => set(key, e.target.value) },
      options.map(([value, text]) => h("option", { value }, text)));
    node.value = filters[key];
    return node;
  };

  load();
  return h("section", {},
    hero(),
    h("div", { class: "toolbar" },
      h("input", { id: "search", type: "search", placeholder: "Search by name or keyword…", "aria-label": "Search",
        value: filters.q, oninput: (e) => {
          filters.q = e.target.value;
          clearTimeout(timer);
          timer = setTimeout(load, 250);
        } }),
      tabs,
      select("category", "Category", [["", "All categories"], ...state.categories.map((c) => [c, `${ICONS[c] || "📦"} ${c}`])], "category"),
      select("status", "Status", [["open", "Open"], ["resolved", "Resolved"], ["", "Any status"]], "status"),
      select("mine", "Owner", [["", "Everyone's reports"], ["1", "My reports"]], "mine")),
    count, results);
}

// ---------- Epic 2: create lost / found reports ----------
// Shrink large phone photos in the browser before upload (keeps storage free and small).
function shrinkPhoto(file) {
  return new Promise((resolve, reject) => {
    const fail = () => reject({ message: "Please fix the highlighted fields.", fields: { photo: "That file is not a readable image." } });
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) return fail();
    const reader = new FileReader();
    reader.onerror = fail;
    reader.onload = () => {
      const image = new Image();
      image.onerror = fail;
      image.onload = () => {
        const scale = Math.min(1, 1200 / Math.max(image.width, image.height));
        const canvas = h("canvas");
        canvas.width = Math.max(1, Math.round(image.width * scale));
        canvas.height = Math.max(1, Math.round(image.height * scale));
        const context = canvas.getContext("2d");
        context.fillStyle = "#fff";
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.drawImage(image, 0, 0, canvas.width, canvas.height);
        resolve(canvas.toDataURL("image/jpeg", 0.82));
      };
      image.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

function reportScreen(type) {
  const lost = type === "lost";
  let photo = "", pending = Promise.resolve();
  const preview = h("img", { class: "preview", alt: "Selected photo preview", hidden: true });
  const category = h("select", {}, h("option", { value: "" }, "Choose a category"),
    state.categories.map((c) => h("option", { value: c }, c)));
  const picker = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", onchange: (event) => {
    const file = event.target.files[0];
    photo = ""; preview.hidden = true; $("e-photo").textContent = "";
    pending = !file ? Promise.resolve() : shrinkPhoto(file).then(
      (data) => { photo = data; preview.src = data; preview.hidden = false; },
      (error) => { event.target.value = ""; $("e-photo").textContent = error.fields.photo; });
  } });

  const form = makeForm([
    field("name", "Item name", { maxlength: 80, placeholder: "e.g. Black leather wallet" }),
    field("description", "Description", { rows: 4, maxlength: 1000,
      placeholder: lost ? "Colour, brand, marks, what was inside…" : "Describe it, but keep one detail secret to confirm the real owner." }),
    field("category", "Category", {}, category),
    field("date", lost ? "Date lost" : "Date found", { type: "date", max: localToday(), min: "2000-01-01" }),
    field("location", lost ? "Where did you lose it?" : "Where did you find it?", { maxlength: 120 }),
    lost ? null : field("held_at", "Where is the item now? (optional)", { maxlength: 120, placeholder: "e.g. With me / Security office" }),
    field("photo", "Photo (optional)", {}, picker),
    preview,
    h("h2", {}, "How can people contact you?"),
    h("p", { class: "muted" }, "Shown to logged-in members on this report."),
    field("contact_name", "Contact name", { value: state.user.name, maxlength: 60 }),
    field("contact_email", "Contact email", { type: "email", value: state.user.email }),
    field("contact_phone", "Contact phone (optional; start with + for WhatsApp)", { type: "tel", value: state.user.phone }),
  ], lost ? "Submit lost report" : "Submit found report", async (data) => {
    await pending;
    delete data.photo;
    const errors = {};
    if (data.name.trim().length < 2) errors.name = "Enter the item name.";
    if (data.description.trim().length < 10) errors.description = "Describe the item in at least 10 characters.";
    if (!data.category) errors.category = "Choose a category.";
    if (!data.date) errors.date = "Choose the date.";
    else if (data.date > localToday()) errors.date = "Date cannot be in the future.";
    if (data.location.trim().length < 2) errors.location = "Enter the location.";
    if (!emailOk(data.contact_email.trim())) errors.contact_email = "Enter a valid email address.";
    stopIf(errors);
    const item = await api("items", { ...data, type, photo });
    toast("Report saved.");
    go("item/" + item.id);
  });

  return h("section", { class: "card narrow report " + type },
    h("h1", {}, lost ? "Report a lost item" : "Report a found item"), form);
}

// ---------- Epic 2.3 details, Epic 4 contact and resolution ----------
function copyButton(value) {
  return h("button", { type: "button", class: "link", onclick: async () => {
    try { await navigator.clipboard.writeText(value); toast("Copied."); }
    catch { toast("Copy not available. Select the text instead."); }
  } }, "Copy");
}

function contactBox(item) {
  const subject = encodeURIComponent(`Lost & Found: ${item.name}`);
  const phone = item.contact_phone.replace(/[ -]/g, "");
  return h("div", { class: "contact" },
    h("h2", {}, item.mine ? "Your contact details on this report" : "Contact the report creator"),
    h("p", {}, item.contact_name),
    h("p", {}, item.contact_email, " ", copyButton(item.contact_email)),
    phone ? h("p", {}, item.contact_phone, " ", copyButton(item.contact_phone)) : null,
    item.mine || item.status === "resolved" ? null : h("div", { class: "actions" },
      h("a", { class: "button primary", href: `mailto:${item.contact_email}?subject=${subject}` }, "Send email"),
      phone ? h("a", { class: "button", href: "tel:" + phone }, "Call") : null,
      phone.startsWith("+") ? h("a", { class: "button", target: "_blank", rel: "noopener",
        href: `https://wa.me/${phone.slice(1)}?text=${subject}` }, "WhatsApp") : null));
}

async function detailScreen(id) {
  const item = await api("items/" + id);
  const resolve = async (event) => {
    if (!confirm("Mark this report as resolved? This cannot be undone.")) return;
    event.target.disabled = true;
    try { await api(`items/${item.id}/resolve`, {}); toast("Marked as resolved."); render(); }
    catch (error) { event.target.disabled = false; toast(error.message); }
  };
  const row = (label, value) => [h("dt", {}, label), h("dd", {}, value)];
  return h("section", { class: "card narrow detail" },
    h("a", { href: "#/home" }, "← Back to all reports"),
    item.has_photo ? h("img", { class: "photo", src: `/api/items/${item.id}/photo`, alt: "Photo of " + item.name })
      : h("div", { class: "nophoto large" }, icon(item.category)),
    h("div", {}, badge(item)),
    h("h1", {}, item.name),
    h("dl", {},
      row("Report type", item.type === "lost" ? "Lost" : "Found"),
      row("Status", item.status === "resolved" ? `Resolved on ${new Date(item.resolved_at).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}` : "Open"),
      row("Category", item.category),
      row(item.type === "lost" ? "Date lost" : "Date found", niceDate(item.date)),
      row("Location", item.location),
      item.held_at ? row("Item is now", item.held_at) : null,
      row("Description", item.description)),
    contactBox(item),
    item.mine && item.status === "open"
      ? h("button", { type: "button", class: "primary", id: "resolve", onclick: resolve }, "Mark as resolved") : null);
}

// ---------- router ----------
function drawHeader() {
  $("header").replaceChildren(h("div", { class: "bar" },
    h("a", { class: "brand", href: "#/home" }, h("img", { src: "/icon-192.png", alt: "" }), "Lost & Found"),
    state.user ? h("nav", {},
      h("a", { class: "button", href: "#/report/lost" }, "Report lost"),
      h("a", { class: "button", href: "#/report/found" }, "Report found"),
      h("span", { class: "who" }, state.user.name),
      h("button", { type: "button", id: "logout", onclick: logout }, "Log out")) : null));
}

let renderCount = 0;
async function render() {
  const ticket = ++renderCount;
  const [page, arg] = location.hash.replace(/^#\//, "").split("/");
  if (!state.user && page !== "login" && page !== "register") return go("login");
  if (state.user && (!page || page === "login" || page === "register")) return go("home");
  drawHeader();
  document.body.classList.toggle("signed-out", !state.user);
  try {
    let screen;
    if (page === "register") screen = registerScreen();
    else if (page === "login") screen = loginScreen();
    else if (page === "report" && (arg === "lost" || arg === "found")) screen = reportScreen(arg);
    else if (page === "item" && /^\d+$/.test(arg)) screen = await detailScreen(arg);
    else screen = homeScreen();
    if (ticket !== renderCount) return;
    $("main").replaceChildren(screen);
    window.scrollTo(0, 0);
  } catch (error) {
    if (ticket === renderCount && state.user)
      $("main").replaceChildren(h("p", { class: "empty" }, error.message, " ", h("a", { href: "#/home" }, "Go home")));
  }
}

window.addEventListener("hashchange", render);
(async function start() {
  try {
    state.categories = await (await fetch("/api/categories")).json();
    const me = await fetch("/api/me");
    if (me.ok) state.user = await me.json();
  } catch {
    $("main").replaceChildren(h("p", { class: "empty" }, "Cannot reach the server. Reload to try again."));
    return;
  }
  render();
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
})();
