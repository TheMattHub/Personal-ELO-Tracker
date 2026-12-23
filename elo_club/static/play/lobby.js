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

/* The clock is a number of minutes and seconds. The sliders and the picks below only fill them in.
   A slider stops at every number up to 15, at every fifth up to an hour, then at every half hour. */
function stops({ min, max }) {
  const all = [];
  for (let n = Number(min); n <= Number(max); n += n < 15 ? 1 : n < 60 ? 5 : 30) all.push(n);
  return all;
}
const { minutes, increment } = form.elements;
const STEPS = { minutes: stops(minutes), increment: stops(increment) };
const clockSetup = form.querySelector("[data-clock-setup]");
const sliders = [...clockSetup.querySelectorAll("[data-slider]")];
const noClock = form.querySelector('[name="clock"][value="none"]');
let clockChosen = false;

function matchClock() {
  for (const slider of sliders) {
    const steps = STEPS[slider.dataset.slider];
    const value = Number(form.elements[slider.dataset.slider].value);
    const beyond = steps.findIndex((step) => step >= value);
    slider.value = beyond < 0 ? steps.length - 1 : beyond;
    slider.setAttribute("aria-valuetext", value);
  }
  clockSetup.classList.toggle("is-off", noClock.checked);
  if (noClock.checked) return;
  for (const pick of form.querySelectorAll('[name="clock"]')) {
    pick.checked = pick.value === `${Number(minutes.value)}+${Number(increment.value)}`;
  }
}
clockSetup.addEventListener("input", ({ target }) => {
  const name = target.dataset.slider;
  if (name) form.elements[name].value = STEPS[name][target.value];
  /* Whoever sets a clock wants one. */
  noClock.checked = false;
  clockChosen = true;
  matchClock();
});
clockSetup.addEventListener("change", ({ target }) => {
  if (target.type !== "number") return;
  target.value = Math.min(target.max, Math.max(target.min, Math.round(target.value)));
  matchClock();
});
for (const slider of sliders) slider.max = STEPS[slider.dataset.slider].length - 1;

/* The last clock used on this device is offered again. */
try {
  const last = JSON.parse(localStorage.getItem("own-clock")) || {};
  for (const field of [minutes, increment]) if (last[field.name]) field.value = last[field.name];
} catch { /* Private browsing. The usual numbers will do. */ }
form.addEventListener("submit", () => {
  if (noClock.checked) return;
  try {
    localStorage.setItem("own-clock", JSON.stringify({ minutes: minutes.value, increment: increment.value }));
  } catch { /* Nothing to remember it with. */ }
});

/* "Anyone" needs two phones, guests without an account need one. */
function matchMode() {
  const { value } = form.elements.mode;
  const against = value === "online" || value === "shared" ? "people" : value;
  for (const part of form.querySelectorAll("[data-against]")) {
    part.disabled = part.hidden = !part.dataset.against.split(" ").includes(against);
  }
  matchPhones();
  /* Practice is without a clock, unless somebody asks for one. */
  if (!clockChosen) noClock.checked = value === "computer";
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
/* Next to the start button: what is about to start, in the words of the choices above. */
const summary = form.querySelector("[data-play-summary]");
function chosenWord(name) {
  const words = form.querySelector(`[name="${name}"]:checked:enabled`)?.nextElementSibling;
  return words && (words.querySelector("strong") || words.lastChild).textContent.trim();
}
function summarise() {
  const team = form.elements.mode.value === "team" && chosenWord("mode");
  const clock = noClock.checked ? chosenWord("clock") : `${Number(minutes.value)}+${Number(increment.value)}`;
  summary.textContent = [team || chosenWord("bot") || chosenWord("opponent"), chosenWord("variant"), clock].filter(Boolean).join(" · ");
}
form.addEventListener("input", summarise);
form.addEventListener("change", ({ target }) => {
  if (target.name === "clock") {
    clockChosen = true;
    if (!noClock.checked) [minutes.value, increment.value] = target.value.split("+");
    matchClock();
  }
  if (target.name === "mode") matchMode();
  if (target.name === "phones") matchPhones();
  if (target.name.startsWith("team_")) matchCrew();
  if (target.name === "variant") matchVariant();
  if (target.name === "rated") decided = true;
  summarise();
});
matchVariant();
matchMode();
summarise();

settle().then((settled) => settled.length && refresh());
setInterval(refresh, 10000);
document.addEventListener("visibilitychange", refresh);
