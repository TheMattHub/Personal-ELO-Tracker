/* Tells people on other pages that someone is waiting for them at the board. */
const slot = document.querySelector("[data-play-nudge]");

async function look() {
  if (document.hidden) return;
  try {
    const response = await fetch(slot.dataset.playNudge);
    if (response.ok) slot.innerHTML = (await response.text()).trim();
  } catch { /* Offline. The next round tries again. */ }
}
setInterval(look, 30000);
document.addEventListener("visibilitychange", look);
