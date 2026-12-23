/* Keeps the lists of games fresh, and settles games whose clock ran out while nobody looked. */

const lists = document.querySelector("[data-play-lists]");
const form = document.querySelector("[data-play-start]");

function settle() {
  const expired = [...lists.querySelectorAll("[data-flag]")];
  return Promise.all(
    expired.map((node) => fetch(node.dataset.flag, { method: "POST", headers: { Accept: "application/json" } })),
  );
}

let shown = "";
async function refresh() {
  if (document.hidden) return;
  try {
    const response = await fetch(lists.dataset.playLists);
    if (!response.ok || response.redirected) return;
    const html = await response.text();
    if (html === shown) return;
    /* Do not pull a button away from someone who is about to press it. */
    if (shown && lists.contains(document.activeElement)) return;
    shown = html;
    lists.innerHTML = html;
    await settle();
  } catch { /* Offline. The next round tries again. */ }
}

/* Braccio Mente on one phone: who sits where is decided here. With a phone each, people pick a chair. */
function matchPhones() {
  const phones = form.querySelector('[name="phones"]:checked').value;
  for (const part of form.querySelectorAll("[data-phones]")) {
    part.hidden = part.dataset.phones !== phones;
    part.querySelectorAll("select").forEach((select) => { select.disabled = part.hidden; });
  }
}
/* Nobody sits on two chairs. */
function matchCrew() {
  const selects = [...form.querySelectorAll("[data-phones] select")];
  for (const select of selects) {
    const taken = selects.filter((one) => one !== select).map((one) => one.value);
    for (const option of select.options) option.disabled = Boolean(option.value) && taken.includes(option.value);
  }
}

/* A clock of your own: the last one typed on this device is offered again. */
const ownClock = form.querySelector("[data-own-clock]");
const ownFields = [...ownClock.querySelectorAll("input")];
function matchClock() {
  ownClock.hidden = form.elements.clock.value !== "own";
  for (const field of ownFields) field.disabled = ownClock.hidden;
}
try {
  const last = JSON.parse(localStorage.getItem("own-clock")) || {};
  for (const field of ownFields) if (last[field.name]) field.value = last[field.name];
} catch { /* Private browsing. The usual numbers will do. */ }
form.addEventListener("submit", () => {
  if (ownClock.hidden) return;
  try {
    localStorage.setItem("own-clock", JSON.stringify(Object.fromEntries(ownFields.map((one) => [one.name, one.value]))));
  } catch { /* Nothing to remember it with. */ }
});

let clockChosen = false;
/* "Anyone" needs two phones, guests without an account need one. */
function matchMode() {
  const { value } = form.elements.mode;
  const against = value === "online" || value === "shared" ? "people" : value;
  for (const part of form.querySelectorAll("[data-against]")) {
    part.disabled = part.hidden = !part.dataset.against.split(" ").includes(against);
  }
  matchPhones();
  /* Practice is without a clock, unless somebody asks for one. */
  if (!clockChosen) form.elements.clock.value = value === "computer" ? "none" : "600|0";
  matchClock();
  for (const pick of form.querySelectorAll("[data-only-mode]")) {
    const available = pick.dataset.onlyMode === value;
    pick.hidden = !available;
    const input = pick.querySelector("input");
    input.disabled = !available;
    if (!available) input.checked = false;
  }
  if (!form.querySelector('[name="opponent"]:checked')) {
    const first = form.querySelector('[name="opponent"]:enabled');
    if (first) first.checked = true;
  }
}
/* Classic chess counts and the other modes are for fun, until the player says otherwise. */
let decided = false;
function matchVariant() {
  const chosen = form.querySelector('[name="variant"]:checked');
  form.querySelector("[data-pitch-text]").textContent = chosen.dataset.pitch;
  if (!decided) form.elements.rated.value = chosen.value === "standard" ? "1" : "0";
}
form.addEventListener("change", ({ target }) => {
  if (target.name === "clock") {
    clockChosen = true;
    matchClock();
  }
  if (target.name === "mode") matchMode();
  if (target.name === "phones") matchPhones();
  if (target.name.startsWith("team_")) matchCrew();
  if (target.name === "variant") matchVariant();
  if (target.name === "rated") decided = true;
});
matchVariant();
matchMode();

settle().then((settled) => settled.length && refresh());
setInterval(refresh, 10000);
document.addEventListener("visibilitychange", refresh);
