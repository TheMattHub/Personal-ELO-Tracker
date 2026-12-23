/* New achievements, shown one at a time. Closing it in any way counts as seen. */
(() => {
  "use strict";
  const dialog = document.querySelector("[data-celebration]");
  const read = document.querySelector("[data-celebration-read]");
  if (!dialog || !read) return;
  const slides = [...dialog.querySelectorAll("[data-slide]")];

  const show = (index) => {
    slides.forEach((slide, position) => { slide.hidden = position !== index; });
    slides[index].querySelector(".medal-big").classList.add("is-spinning");
    dialog.classList.remove("is-throwing");
    void dialog.offsetWidth; /* restart the confetti */
    dialog.classList.add("is-throwing");
    slides[index].querySelector(".button").focus();
  };

  dialog.addEventListener("click", (event) => {
    if (event.target.closest("[data-next]")) show(slides.findIndex((slide) => !slide.hidden) + 1);
    if (event.target.closest("[data-close]") || event.target === dialog) dialog.close();
  });
  dialog.addEventListener("close", () => {
    fetch(read.action, { method: "POST", redirect: "manual", keepalive: true }).catch(() => {});
  });
  /* On the page of a game that was just saved, the new ratings come first. */
  const wait = document.querySelector(".saved-card") ? 1800 : 400;
  setTimeout(() => {
    dialog.showModal();
    show(0);
  }, wait);
})();
