"use strict";
// Original SVG penguin: eyes follow the pointer or the text you type, flippers cover them for passwords.
const PENGUIN_SVG = `
<svg viewBox="0 0 200 200" aria-hidden="true" focusable="false">
  <ellipse cx="100" cy="190" rx="58" ry="7" fill="#1d1747" opacity=".12"/>
  <ellipse cx="76" cy="184" rx="20" ry="9" fill="#ff9f1c"/>
  <ellipse cx="124" cy="184" rx="20" ry="9" fill="#ff9f1c"/>
  <path d="M100 18C53 18 30 62 30 114c0 46 27 72 70 72s70-26 70-72c0-52-23-96-70-96z" fill="#262a56"/>
  <path d="M96 20c-2-8 2-14 10-15-3 5-2 9 2 13z" fill="#262a56"/>
  <g class="p-face">
    <path d="M100 62c-12-22-54-18-54 22 0 12 4 20 4 36 0 34 20 56 50 56s50-22 50-56c0-16 4-24 4-36 0-40-42-44-54-22z" fill="#fffaf3"/>
    <g class="p-eyes">
      <circle cx="76" cy="88" r="14" fill="#fff" stroke="#d9d4ee" stroke-width="1.5"/>
      <circle cx="124" cy="88" r="14" fill="#fff" stroke="#d9d4ee" stroke-width="1.5"/>
      <g class="p-pupil"><circle cx="76" cy="89" r="9" fill="#17132f"/><circle cx="79" cy="85" r="3.2" fill="#fff"/><circle cx="73" cy="93" r="1.5" fill="#fff"/></g>
      <g class="p-pupil"><circle cx="124" cy="89" r="9" fill="#17132f"/><circle cx="127" cy="85" r="3.2" fill="#fff"/><circle cx="121" cy="93" r="1.5" fill="#fff"/></g>
    </g>
    <ellipse cx="60" cy="110" rx="10" ry="6" fill="#ff8fab" opacity=".7"/>
    <ellipse cx="140" cy="110" rx="10" ry="6" fill="#ff8fab" opacity=".7"/>
    <path d="M85 106q15-12 30 0-7 17-15 17t-15-17z" fill="#ff9f1c"/>
    <path d="M87 108q13 7 26 0" fill="none" stroke="#d97706" stroke-width="2" stroke-linecap="round"/>
  </g>
  <path d="M50 135q50 22 100 0l3 14q-53 25-106 0z" fill="#ff5d73"/>
  <path d="M128 148l16 30-18 3-9-29z" fill="#e8435b"/>
  <g class="p-flipper left"><ellipse rx="17" ry="40" fill="#343a73" stroke="#1c1f45" stroke-width="2"/></g>
  <g class="p-flipper right"><ellipse rx="17" ry="40" fill="#343a73" stroke="#1c1f45" stroke-width="2"/></g>
</svg>`;

function lookAt(penguin, x, y) { // x and y are between -1 and 1
  penguin.querySelectorAll(".p-pupil").forEach((p) => p.setAttribute("transform", `translate(${x * 5.5} ${y * 5})`));
  penguin.querySelector(".p-face").setAttribute("transform", `translate(${x * 3} ${y * 2})`);
}

function makePenguin(form) {
  const penguin = document.createElement("div");
  penguin.className = "penguin";
  penguin.innerHTML = PENGUIN_SVG; // fixed markup above, never user input
  const isPassword = (el) => el && (el.name === "password" || el.name === "confirm" || el.dataset.toggle);
  const update = (el) => {
    const hiding = Boolean(isPassword(el));
    const field = hiding ? el.closest(".field").querySelector("input") : null;
    penguin.classList.toggle("hiding", hiding);
    penguin.classList.toggle("peeking", hiding && field.type === "text");
    if (el && el.tagName === "INPUT" && !hiding) // watch the text being typed
      lookAt(penguin, Math.max(-1, Math.min(1, el.value.length / 14 - 1)), 1);
  };
  form.addEventListener("focusin", (e) => update(e.target));
  form.addEventListener("input", (e) => update(e.target));
  form.addEventListener("click", (e) => update(e.target.closest("input, [data-toggle]")));
  form.addEventListener("focusout", (e) => { if (!form.contains(e.relatedTarget)) update(null); });
  return penguin;
}

function addPasswordToggle(input) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "reveal";
  button.dataset.toggle = "1";
  button.textContent = "Show";
  button.setAttribute("aria-label", "Show or hide " + input.name);
  button.addEventListener("click", () => {
    input.type = input.type === "password" ? "text" : "password";
    button.textContent = input.type === "password" ? "Show" : "Hide";
  });
  const box = document.createElement("div");
  box.className = "password-box";
  input.replaceWith(box);
  box.append(input, button);
}

window.addEventListener("pointermove", follow);
window.addEventListener("pointerdown", follow);
function follow(event) {
  const penguin = document.querySelector(".penguin");
  if (!penguin || penguin.classList.contains("hiding")) return;
  const box = penguin.getBoundingClientRect();
  const dx = event.clientX - (box.left + box.width / 2);
  const dy = event.clientY - (box.top + box.height * 0.45);
  const reach = Math.max(Math.hypot(dx, dy), 160);
  lookAt(penguin, dx / reach, dy / reach);
}
