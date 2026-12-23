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

let clockChosen = false;
/* "Anyone" needs two phones, guests without an account need one. */
function matchMode() {
  const { value } = form.elements.mode;
  for (const part of form.querySelectorAll("[data-against]")) {
    part.disabled = part.hidden = (part.dataset.against === "computer") !== (value === "computer");
  }
  /* Practice is without a clock, unless somebody asks for one. */
  if (!clockChosen) form.elements.clock.value = value === "computer" ? "none" : "600|0";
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
form.addEventListener("change", ({ target }) => {
  if (target.name === "clock") clockChosen = true;
  if (target.name === "mode") matchMode();
});
matchMode();

settle().then((settled) => settled.length && refresh());
setInterval(refresh, 10000);
document.addEventListener("visibilitychange", refresh);
