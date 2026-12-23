/* Lunchbreak ELO — shared interactions */
(() => {
  "use strict";

  /* Theme toggle — persisted server-side via cookie, so every fresh page
     (including the very first byte of the next navigation) renders with
     data-theme already correct. No client-side re-apply, no reset. */
  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    button.addEventListener("click", () => {
      const root = document.documentElement;
      const next = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      document.cookie = `theme=${next}; path=/; max-age=31536000; samesite=lax`;
      window.dispatchEvent(new CustomEvent("elo:theme"));
    });
  });

  /* Bring the current page into view in a scrolling row of tabs */
  document.querySelectorAll("[data-scroll-active]").forEach((row) => {
    const current = row.querySelector("[aria-current]");
    if (current) row.scrollLeft = current.offsetLeft - (row.clientWidth - current.offsetWidth) / 2;
  });

  /* Close open <details> menus on outside click */
  document.addEventListener("click", (event) => {
    document.querySelectorAll("details[data-auto-close][open]").forEach((menu) => {
      if (!menu.contains(event.target)) menu.removeAttribute("open");
    });
  });

  /* Flash toasts: auto-dismiss + click to dismiss */
  document.querySelectorAll(".flash").forEach((flash, index) => {
    const hide = () => {
      flash.classList.add("is-hiding");
      flash.addEventListener("animationend", () => flash.remove(), { once: true });
    };
    flash.addEventListener("click", hide);
    setTimeout(hide, 5200 + index * 400);
  });

  /* Segmented panel switcher (ladder tables etc.) */
  document.querySelectorAll("[data-tab-group]").forEach((group) => {
    const name = group.dataset.tabGroup;
    const buttons = group.querySelectorAll("button[data-tab-target]");
    const panels = document.querySelectorAll(`[data-panel][data-panel-group="${name}"]`);
    buttons.forEach((button) => {
      button.addEventListener("click", () => {
        buttons.forEach((other) => other.classList.toggle("is-active", other === button));
        panels.forEach((panel) => {
          panel.hidden = panel.dataset.panel !== button.dataset.tabTarget;
        });
        window.dispatchEvent(new Event("resize"));
      });
    });
  });

  /* A long leaderboard starts short */
  document.querySelectorAll("[data-ladder-more]").forEach((button) => {
    button.addEventListener("click", () => {
      button.previousElementSibling.classList.add("is-open");
      button.remove();
    });
  });

  /* Copy-to-clipboard buttons */
  document.querySelectorAll("[data-copy]").forEach((button) => {
    button.addEventListener("click", async () => {
      const text = button.dataset.copy;
      try {
        await navigator.clipboard.writeText(text);
      } catch (e) {
        const scratch = document.createElement("textarea");
        scratch.value = text;
        document.body.appendChild(scratch);
        scratch.select();
        document.execCommand("copy");
        scratch.remove();
      }
      button.classList.add("is-copied");
      setTimeout(() => button.classList.remove("is-copied"), 1600);
    });
  });

  /* Auto-submit filter selects */
  document.querySelectorAll("form[data-auto-submit] select").forEach((select) => {
    select.addEventListener("change", () => select.form.submit());
  });

  /* Ask before destructive forms */
  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });

  /* Native share sheet, where the browser has one */
  document.querySelectorAll("[data-share-url]").forEach((button) => {
    if (!navigator.share) return;
    button.hidden = false;
    button.addEventListener("click", () => {
      navigator.share({ title: button.dataset.shareTitle, url: button.dataset.shareUrl }).catch(() => {});
    });
  });
})();
