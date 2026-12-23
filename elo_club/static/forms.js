/* Lunchbreak ELO — tap-to-pick forms for games, coffee, challenges and tournaments.

   The game and coffee forms put two sides on a "stage". The real form fields
   stay in the page as the only state; this file fills them and draws the stage.
   Fields of one side carry data-side-field="left" or "right". Swapping colours
   renames white_* fields to black_* and back, so players keep their place. */
(() => {
  "use strict";

  const localToday = () => {
    const now = new Date();
    return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  };

  /* The server may live in another time zone, so "today" is the visitor's. */
  document.querySelectorAll("[data-today]").forEach((field) => { field.value = localToday(); });

  function setUpStage(form) {
    const msg = (name) => form.dataset[`msg${name}`] || "";
    const me = form.dataset.me;
    const usesColours = form.dataset.swaps === "colours";
    const picks = new Map([...form.querySelectorAll("[data-pick]")].map((node) => [node.dataset.pick, node]));
    const guestPick = form.querySelector("[data-pick-guest]");
    const prompt = form.querySelector("[data-prompt]");
    const errorBox = form.querySelector("[data-form-error]");
    const results = [...form.querySelectorAll("[name='result']")];
    const date = form.querySelector("[name='played_at']");
    const season = form.querySelector("[name='season_id']");
    const clock = form.querySelector("[data-clock]");
    let leftColour = "white";
    let active = null;

    const sides = {};
    for (const side of ["left", "right"]) {
      const fields = [...form.querySelectorAll(`[data-side-field="${side}"]`)];
      const ending = (pattern) => fields.find((field) => pattern.test(field.name));
      sides[side] = {
        fields,
        lead: ending(/^[a-z]+_user_id$/),
        partner: ending(/_partner_user_id$/),
        useGuest: ending(/_use_guest$/),
        guestName: ending(/_guest_name$/),
        guestEmail: ending(/_guest_email$/),
        guestRow: form.querySelector(`[data-guest="${side}"]`),
      };
      fields.forEach((field) => { field.required = false; });
    }
    results.forEach((field) => { field.required = false; });

    const isTeam = () => form.querySelector("[name='game_type']:checked")?.value === "one_arm_one_brain";
    const slotKeys = () => (isTeam() ? ["left-lead", "left-partner", "right-lead", "right-partner"] : ["left-lead", "right-lead"]);
    const parse = (key) => { const [side, role] = key.split("-"); return { side: sides[side], role }; };
    const read = (key) => {
      const { side, role } = parse(key);
      if (role === "lead" && side.useGuest?.checked) return "guest";
      return side[role].value;
    };
    const write = (key, value) => {
      const { side, role } = parse(key);
      if (role === "lead" && side.useGuest) side.useGuest.checked = value === "guest";
      side[role].value = value === "guest" ? "" : value;
    };
    const nameOf = (value) => {
      if (value === "guest") return msg("Guest");
      return value === me ? msg("You") : picks.get(value)?.dataset.name || "";
    };

    function flipColours() {
      leftColour = leftColour === "white" ? "black" : "white";
      const other = { white: "black", black: "white" };
      for (const side of Object.values(sides)) {
        side.fields.forEach((field) => { field.name = field.name.replace(/^(white|black)/, (colour) => other[colour]); });
      }
      results.forEach((field) => { field.value = other[field.value] || field.value; });
    }

    function exchangePeople() {
      const { left, right } = sides;
      for (const role of ["lead", "partner", "guestName", "guestEmail"]) {
        if (left[role]) [left[role].value, right[role].value] = [right[role].value, left[role].value];
      }
      if (left.useGuest) [left.useGuest.checked, right.useGuest.checked] = [right.useGuest.checked, left.useGuest.checked];
    }

    /* A first guess at the colours: whoever had White last time gets Black. */
    function guessColours() {
      if (!usesColours || isTeam()) return;
      const keys = ["left-lead", "right-lead"];
      const mine = keys.find((key) => read(key) === me);
      const next = mine && picks.get(read(keys.find((key) => key !== mine)))?.dataset.nextColour;
      if (!next) return;
      const now = mine === "left-lead" ? leftColour : leftColour === "white" ? "black" : "white";
      if (now !== next) flipColours();
    }

    function place(value) {
      const keys = slotKeys().filter((key) => value !== "guest" || key.endsWith("lead"));
      const current = value === "guest" ? undefined : keys.find((key) => read(key) === value);
      let target = active && keys.includes(active) ? active : null;
      if (current && !target) {
        write(current, "");
      } else {
        target = target || keys.find((key) => !read(key)) || keys.filter((key) => read(key) !== me).pop() || keys[keys.length - 1];
        if (current && current !== target) write(current, read(target) === "guest" ? "" : read(target));
        write(target, value);
      }
      active = null;
      guessColours();
      render();
      if (value === "guest") parse(target).side.guestName.focus();
    }

    const rating = (value) => {
      const node = picks.get(value);
      return Number(node ? (isTeam() ? node.dataset.teamRating : node.dataset.rating) : form.dataset.startingRating);
    };

    /* Same formula as elo_club/elo.py. Only honest for a game that is the latest one. */
    function ratingChanges() {
      const picked = results.find((field) => field.checked);
      const keys = slotKeys();
      if (!form.hasAttribute("data-preview") || !picked || keys.some((key) => !read(key))) return null;
      if (date.value !== localToday() || season.value !== season.dataset.activeSeason) return null;
      const average = (side) => {
        const own = keys.filter((key) => key.startsWith(side)).map((key) => rating(read(key)));
        return own.reduce((sum, value) => sum + value, 0) / own.length;
      };
      const expected = 1 / (1 + 10 ** ((average("right") - average("left")) / 400));
      const score = { left: 1, right: 0 }[picked.dataset.resultSide] ?? 0.5;
      const change = Number(form.dataset.k) * (score - expected);
      return { left: change, right: -change };
    }

    function drawSlot(key, changes) {
      const node = form.querySelector(`[data-slot="${key}"]`);
      const value = read(key);
      const face = node.querySelector("[data-slot-face]");
      const meta = node.querySelector("[data-slot-meta]");
      const avatar = value === "guest" ? guestPick?.querySelector(".avatar") : picks.get(value)?.querySelector(".avatar");
      const before = face.dataset.value;
      face.replaceChildren(avatar ? avatar.cloneNode(true) : "?");
      face.dataset.value = value;
      face.classList.toggle("is-empty", !value);
      node.classList.toggle("is-popping", Boolean(value) && before !== undefined && before !== value);
      node.querySelector("[data-slot-name]").textContent = nameOf(value) || msg("Empty");
      const waiting = active || slotKeys().find((slot) => !read(slot));
      node.classList.toggle("is-active", key === waiting);
      if (!usesColours) return;
      const base = value && value !== "guest" ? rating(value) : null;
      meta.textContent = base === null ? "" : Math.round(base);
      if (base !== null && changes) {
        const change = changes[key.split("-")[0]];
        const chip = document.createElement("b");
        chip.className = change >= 0.5 ? "is-up" : change <= -0.5 ? "is-down" : "";
        chip.textContent = `${change >= 0 ? "+" : "−"}${Math.round(Math.abs(change))}`;
        meta.append(" ", chip);
      }
    }

    function drawResults() {
      const sideName = (side) => {
        const value = read(`${side}-lead`);
        const keys = slotKeys().filter((key) => key.startsWith(side));
        if (isTeam() && keys.some((key) => read(key) === me)) return msg("WeWon");
        if (!isTeam() && value === me) return msg("YouWon");
        const names = keys.map((key) => nameOf(read(key)).split(" ")[0]).filter(Boolean);
        return names.length ? msg("Won").replace("{name}", names.join(" + ")) : "";
      };
      results.forEach((field) => {
        const side = field.dataset.resultSide;
        if (!side) return;
        const label = field.parentElement.querySelector("[data-result-label]");
        label.textContent = sideName(side) || msg("TheyWon");
      });
    }

    function drawDetails() {
      const summary = form.querySelector("[data-details-summary]");
      if (!summary) return;
      const day = date.value === localToday() ? msg("Today") : date.value;
      const clockText = clock.value ? clock.selectedOptions[0].textContent.trim() : msg("NoClock");
      const opening = form.querySelector("[name='opening_name']").value.trim();
      summary.textContent = [day, clockText, opening].filter(Boolean).join(" · ");
      const custom = form.querySelector("[data-clock-custom]");
      custom.hidden = clock.value !== "custom";
      custom.querySelectorAll("input").forEach((field) => { field.disabled = custom.hidden; });
    }

    function render() {
      const team = isTeam();
      const keys = slotKeys();
      form.querySelectorAll("[data-team-only]").forEach((node) => {
        node.hidden = !team;
        node.querySelectorAll("select").forEach((field) => { field.disabled = !team; });
      });
      const changes = usesColours ? ratingChanges() : null;
      keys.forEach((key) => drawSlot(key, changes));
      const chosen = keys.map(read);
      picks.forEach((node, id) => node.setAttribute("aria-pressed", chosen.includes(id) ? "true" : "false"));
      for (const [name, side] of Object.entries(sides)) {
        const colour = name === "left" ? leftColour : leftColour === "white" ? "black" : "white";
        const box = form.querySelector(`[data-side="${name}"]`);
        if (usesColours) {
          box.dataset.colour = colour;
          box.querySelector("[data-side-colour]").textContent = msg(colour === "white" ? "White" : "Black");
        }
        if (side.guestRow) side.guestRow.hidden = !side.useGuest.checked;
      }
      if (results.length) drawResults();
      if (usesColours) drawDetails();
      const missing = chosen.filter((value) => !value).length;
      prompt.textContent = missing === 0 ? msg("Ready") : !team && chosen.includes(me) ? msg("Opponent") : msg("Pick");
      const note = form.querySelector("[data-challenge-note]");
      if (note) note.hidden = team || !chosen.includes(me) || !chosen.some((id) => picks.get(id)?.hasAttribute("data-challenge"));
      form.dispatchEvent(new CustomEvent("stage:change", { detail: { left: read("left-lead"), right: read("right-lead"), missing } }));
    }

    picks.forEach((node, id) => node.addEventListener("click", () => { hideError(); place(id); }));
    guestPick?.addEventListener("click", () => { hideError(); place("guest"); });
    form.querySelectorAll("[data-slot]").forEach((node) => {
      node.addEventListener("click", () => {
        const key = node.dataset.slot;
        if (active === key) { write(key, ""); active = null; } else { active = key; }
        render();
      });
    });
    form.querySelector("[data-swap]").addEventListener("click", () => {
      if (usesColours) flipColours(); else exchangePeople();
      render();
    });
    form.querySelectorAll("[name='game_type']").forEach((field) => field.addEventListener("change", () => {
      active = null;
      if (isTeam()) {
        /* One person can't sit in two chairs. */
        const seen = new Set();
        slotKeys().forEach((key) => {
          const value = read(key);
          if (value !== "guest" && seen.has(value)) write(key, "");
          seen.add(value);
        });
      }
      render();
    }));
    form.addEventListener("change", (event) => {
      if (event.target.closest(".optional-panel, .result-control")) { hideError(); render(); }
    });
    form.querySelector("[data-pick-search]")?.addEventListener("input", (event) => {
      const wanted = event.target.value.trim().toLocaleLowerCase();
      picks.forEach((node) => { node.hidden = !node.dataset.name.toLocaleLowerCase().includes(wanted); });
    });
    const openingName = form.querySelector("[name='opening_name']");
    openingName?.addEventListener("change", () => {
      const code = form.querySelector("[name='opening_code']");
      const known = [...form.querySelectorAll("#known-openings option")].find((option) => option.value === openingName.value);
      if (known?.dataset.code && !code.value) code.value = known.dataset.code;
    });

    function hideError() { errorBox.hidden = true; }
    function firstProblem() {
      if (slotKeys().some((key) => !read(key))) return msg("NeedPlayer");
      if (results.length && !results.some((field) => field.checked)) return msg("NeedResult");
      const guest = Object.values(sides).find((side) => side.useGuest?.checked && !side.guestEmail.value.trim());
      if (guest) { guest.guestEmail.focus(); return msg("NeedEmail"); }
      return "";
    }
    form.addEventListener("submit", (event) => {
      const problem = firstProblem();
      if (!problem) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      errorBox.textContent = problem;
      errorBox.hidden = false;
      errorBox.scrollIntoView({ block: "nearest" });
    });

    /* You always sit on the left. */
    if (usesColours && [read("right-lead"), sides.right.partner.value].includes(me)) {
      const winner = results.find((field) => field.checked)?.value;
      exchangePeople();
      flipColours();
      results.forEach((field) => { field.checked = field.value === winner; });
    }
    render();
  }

  document.querySelectorAll("form[data-stage-form]").forEach(setUpStage);

  /* Coffee: say in words what will be written down. */
  document.querySelectorAll("form[data-coffee-form]").forEach((form) => {
    const count = form.querySelector("[name='unit_count']");
    form.querySelectorAll("[data-step]").forEach((button) => {
      button.addEventListener("click", () => {
        count.value = Math.min(20, Math.max(1, (Number(count.value) || 1) + Number(button.dataset.step)));
      });
    });
  });

  /* Ready-made messages */
  document.querySelectorAll("[data-fill]").forEach((button) => {
    button.addEventListener("click", () => {
      const field = button.form.querySelector(button.dataset.fill);
      field.value = button.textContent.trim();
      field.focus();
    });
  });

  /* Tournament: how much chess is this going to be? */
  document.querySelectorAll("form[data-tournament-form]").forEach((form) => {
    const output = form.querySelector("[data-tournament-size]");
    const everyone = form.querySelector("[data-pick-everyone]");
    const boxes = [...form.querySelectorAll("[name='participant_ids']")];
    const update = () => {
      const players = boxes.filter((box) => box.checked).length;
      const format = form.querySelector("[name='format']:checked").value;
      const plan = {
        round_robin: [(players * (players - 1)) / 2, players % 2 ? players : players - 1],
        knockout: [players - 1, Math.ceil(Math.log2(players))],
        swiss: [Math.floor(players / 2), 1],
      }[format];
      output.textContent = players < 2
        ? output.dataset.few
        : (format === "swiss" ? output.dataset.swiss : output.dataset.plan)
          .replace("{players}", players).replace("{games}", plan[0]).replace("{rounds}", plan[1]);
      everyone.setAttribute("aria-pressed", players === boxes.length ? "true" : "false");
    };
    everyone.addEventListener("click", () => {
      const all = boxes.every((box) => box.checked);
      boxes.forEach((box) => { box.checked = !all; });
      update();
    });
    form.addEventListener("change", update);
    update();
  });

  /* A second tap on a slow connection must not log the game twice. Listening on
     the document runs this after a form's own checks and questions. */
  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (event.defaultPrevented || form.method !== "post") return;
    if (form.dataset.sending) { event.preventDefault(); return; }
    form.dataset.sending = "1";
    event.submitter?.classList.add("is-sending");
  });
  window.addEventListener("pageshow", () => {
    document.querySelectorAll("form[data-sending]").forEach((form) => {
      delete form.dataset.sending;
      form.querySelectorAll(".is-sending").forEach((button) => button.classList.remove("is-sending"));
    });
  });
})();
