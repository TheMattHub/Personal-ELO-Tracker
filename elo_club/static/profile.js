/* Player card, trophy shelf and profile editor */
(() => {
  "use strict";
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

  /* ---- Player card: tilt and turn over ---- */
  document.querySelectorAll("[data-player-card]").forEach((card) => {
    const inner = card.querySelector(".player-card-inner");
    const flip = card.querySelector("[data-card-flip]");
    const [front, back] = card.querySelectorAll(".player-card-face");
    const turn = () => {
      const turned = card.classList.toggle("is-turned");
      flip.setAttribute("aria-pressed", String(turned));
      front.inert = turned;
      back.inert = !turned;
    };
    flip.addEventListener("click", turn);
    /* Not on the element itself: an inert face does not take clicks, its parent does. */
    inner.addEventListener("click", turn);
    if (calm) return;
    inner.addEventListener("pointermove", (event) => {
      if (event.pointerType === "touch") return;
      const box = card.getBoundingClientRect();
      const x = clamp((event.clientX - box.left) / box.width, 0, 1);
      const y = clamp((event.clientY - box.top) / inner.offsetHeight, 0, 1);
      card.classList.add("is-tilting");
      card.style.setProperty("--tilt-x", `${(0.5 - y) * 16}deg`);
      card.style.setProperty("--tilt-y", `${(x - 0.5) * 20}deg`);
      card.style.setProperty("--shine", `${100 - x * 100}%`);
    });
    inner.addEventListener("pointerleave", () => {
      card.classList.remove("is-tilting");
      card.style.setProperty("--tilt-x", "0deg");
      card.style.setProperty("--tilt-y", "0deg");
    });
  });

  /* ---- Pop-ups close on their buttons and on the backdrop ---- */
  document.querySelectorAll("dialog.pop:not([data-celebration])").forEach((dialog) => {
    let pressedOutside = false;
    dialog.addEventListener("pointerdown", (event) => { pressedOutside = event.target === dialog; });
    dialog.addEventListener("click", (event) => {
      if (event.target.closest("[data-close]") || (pressedOutside && event.target === dialog)) dialog.close();
    });
  });

  /* ---- Trophy shelf ---- */
  const medalDialog = document.querySelector("[data-medal-dialog]");
  document.querySelectorAll("[data-medal]").forEach((button) => {
    button.addEventListener("click", () => {
      const slot = medalDialog.querySelector("[data-medal-slot]");
      slot.replaceChildren(button.nextElementSibling.content.cloneNode(true));
      medalDialog.showModal();
      slot.querySelector("[data-medal-spin]:not(.is-locked)")?.classList.add("is-spinning");
    });
  });

  document.querySelectorAll("[data-shelf-more]").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelector("[data-shelf]").classList.remove("is-short");
      button.remove();
    });
  });

  /* ---- Editor: the card follows the form ---- */
  const form = document.querySelector("[data-profile-form]");
  if (!form) return;
  const card = document.querySelector("[data-player-card]");
  const part = (name) => card.querySelector(`[data-card="${name}"]`);
  const field = (name) => form.elements[name];
  const colorInput = field("avatar_color");
  const swatches = [...form.querySelectorAll("[data-swatch]")];
  let photoUrl = form.querySelector("[data-photo-face] img")?.src || "";

  const initials = () => field("name").value.split(/\s+/).filter(Boolean).slice(0, 2).map((word) => [...word][0]).join("").toUpperCase() || "?";

  const drawPicture = () => {
    const chosen = form.querySelector("[name='avatar_icon']:checked");
    let content;
    if (!chosen || chosen.value === "initials") {
      content = document.createElement("span");
      content.className = "numeral";
      content.textContent = initials();
    } else {
      content = document.createElement("img");
      content.alt = "";
      content.src = chosen.value === "uploaded" ? photoUrl : chosen.nextElementSibling.querySelector("img").src;
      if (chosen.value === "uploaded") content.className = "is-photo";
    }
    part("picture").replaceChildren(content);
  };
  const drawText = () => {
    part("name").textContent = field("name").value.trim() || "?";
    ["tagline", "bio", "favorite_opening"].forEach((name) => {
      const target = part(name);
      target.textContent = field(name).value.trim() || target.dataset.empty;
    });
    const title = field("selected_title");
    part("title").textContent = title.value ? title.selectedOptions[0].textContent : "";
    part("title").hidden = !title.value;
    form.querySelector("[data-initials]").textContent = initials();
  };
  const drawColor = () => {
    card.style.setProperty("--player", colorInput.value);
    form.style.setProperty("--player", colorInput.value);
    swatches.forEach((swatch) => swatch.setAttribute("aria-pressed", String(swatch.dataset.swatch === colorInput.value.toLowerCase())));
  };
  const markUnsaved = () => {
    form.querySelector("[data-unsaved]").hidden = false;
    form.querySelector("[data-save-bar]").classList.add("is-dirty");
  };

  swatches.forEach((swatch) => swatch.addEventListener("click", () => {
    colorInput.value = swatch.dataset.swatch;
    drawColor();
    markUnsaved();
  }));
  form.addEventListener("input", (event) => {
    if (event.target.type === "file") return;
    if (event.target.name === "avatar_icon") drawPicture();
    else if (event.target === colorInput) drawColor();
    else {
      drawText();
      if (event.target.name === "name" && form.querySelector("[value='initials']").checked) drawPicture();
    }
    markUnsaved();
  });
  const ideasButton = form.querySelector("[data-tagline-ideas]");
  const ideas = JSON.parse(ideasButton.dataset.taglineIdeas);
  ideasButton.addEventListener("click", () => {
    const others = ideas.filter((idea) => idea !== field("tagline").value);
    field("tagline").value = others[Math.floor(Math.random() * others.length)];
    drawText();
    markUnsaved();
  });
  drawColor();
  drawText();
  /* Going back can bring back other choices than the page was sent with. */
  window.addEventListener("pageshow", (event) => { if (event.persisted) { drawColor(); drawText(); drawPicture(); } });

  /* ---- Crop tool. It sends a 512 px JPEG; the server takes at most 300 KB. ---- */
  const OUTPUT_SIZE = 512;
  const OUTPUT_BYTES = 280 * 1024;
  const WORKING_SIZE = 2400;
  const crop = document.querySelector("[data-crop]");
  /* The public demo takes no photos. */
  if (!crop) return;
  const stage = crop.querySelector(".crop-stage canvas");
  const previews = crop.querySelectorAll(".crop-previews canvas");
  const zoomInput = crop.querySelector("input[type='range']");
  const note = form.querySelector("[data-photo-note]");
  const picker = form.querySelector("[data-photo-source]");
  const drop = form.querySelector("[data-photo-drop]");
  const adjust = form.querySelector("[data-photo-adjust]");
  /* x and y are the centre of the crop, in pixels of ``source``. */
  const view = { source: null, x: 0, y: 0, zoom: 1 };

  const cropSide = () => Math.min(view.source.width, view.source.height) / view.zoom;
  const paint = (canvas) => {
    const context = canvas.getContext("2d");
    const side = cropSide();
    context.fillStyle = colorInput.value; /* shows through transparent pictures */
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.imageSmoothingQuality = "high";
    context.drawImage(view.source, view.x - side / 2, view.y - side / 2, side, side, 0, 0, canvas.width, canvas.height);
  };
  const update = () => {
    const half = cropSide() / 2;
    view.x = clamp(view.x, half, view.source.width - half);
    view.y = clamp(view.y, half, view.source.height - half);
    zoomInput.value = view.zoom;
    [stage, ...previews].forEach(paint);
  };
  const zoomTo = (zoom) => { view.zoom = clamp(zoom, Number(zoomInput.min), Number(zoomInput.max)); update(); };
  const moveBy = (dx, dy) => {
    const scale = cropSide() / stage.clientWidth;
    view.x -= dx * scale;
    view.y -= dy * scale;
    update();
  };

  const redraw = (image, width, height, quarterTurns = 0) => {
    const canvas = document.createElement("canvas");
    const sideways = quarterTurns % 2 !== 0;
    canvas.width = sideways ? height : width;
    canvas.height = sideways ? width : height;
    const context = canvas.getContext("2d");
    context.imageSmoothingQuality = "high";
    context.translate(canvas.width / 2, canvas.height / 2);
    context.rotate((quarterTurns * Math.PI) / 2);
    context.drawImage(image, -width / 2, -height / 2, width, height);
    return canvas;
  };

  const open = async (url) => {
    const image = new Image();
    image.src = url;
    try {
      await image.decode();
      if (!image.naturalWidth) throw new Error("empty picture");
    } catch (error) {
      note.textContent = crop.dataset.error;
      note.classList.add("is-error");
      return;
    }
    note.classList.remove("is-error");
    const shrink = Math.min(1, WORKING_SIZE / Math.max(image.naturalWidth, image.naturalHeight));
    view.source = redraw(image, Math.max(1, Math.round(image.naturalWidth * shrink)), Math.max(1, Math.round(image.naturalHeight * shrink)));
    view.zoom = 1;
    view.x = view.source.width / 2;
    /* Faces usually sit above the middle of a portrait picture. */
    view.y = view.source.height * 0.42;
    crop.showModal();
    update();
    stage.focus();
  };
  const openFile = async (file) => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    await open(url);
    URL.revokeObjectURL(url);
  };

  form.querySelector("[data-photo-pick]").addEventListener("click", () => picker.click());
  picker.addEventListener("change", () => {
    openFile(picker.files[0]);
    picker.value = ""; /* so the same file can be chosen again */
  });
  adjust.addEventListener("click", () => open(photoUrl));
  ["dragenter", "dragover"].forEach((name) => drop.addEventListener(name, (event) => { event.preventDefault(); drop.classList.add("is-over"); }));
  ["dragleave", "drop"].forEach((name) => drop.addEventListener(name, (event) => { event.preventDefault(); drop.classList.remove("is-over"); }));
  drop.addEventListener("drop", (event) => openFile(event.dataTransfer.files[0]));

  zoomInput.addEventListener("input", () => zoomTo(Number(zoomInput.value)));
  crop.querySelectorAll("[data-turn]").forEach((button) => button.addEventListener("click", () => {
    const { width, height } = view.source;
    const clockwise = button.dataset.turn === "1";
    view.source = redraw(view.source, width, height, clockwise ? 1 : 3);
    [view.x, view.y] = clockwise ? [height - view.y, view.x] : [view.y, width - view.x];
    update();
  }));

  const pointers = new Map();
  const spread = () => {
    const [a, b] = [...pointers.values()];
    return Math.hypot(a.x - b.x, a.y - b.y) || 1;
  };
  stage.addEventListener("pointerdown", (event) => {
    stage.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
  });
  stage.addEventListener("pointermove", (event) => {
    const last = pointers.get(event.pointerId);
    if (!last || pointers.size > 2) return;
    const before = pointers.size === 2 ? spread() : 0;
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    moveBy((event.clientX - last.x) / pointers.size, (event.clientY - last.y) / pointers.size);
    if (before) zoomTo((view.zoom * spread()) / before);
  });
  ["pointerup", "pointercancel"].forEach((name) => stage.addEventListener(name, (event) => pointers.delete(event.pointerId)));
  stage.addEventListener("wheel", (event) => { event.preventDefault(); zoomTo(view.zoom * Math.exp(-event.deltaY / 500)); }, { passive: false });
  stage.addEventListener("keydown", (event) => {
    const steps = { ArrowLeft: [-12, 0], ArrowRight: [12, 0], ArrowUp: [0, -12], ArrowDown: [0, 12] };
    if (steps[event.key]) { event.preventDefault(); moveBy(...steps[event.key]); }
    if (event.key === "+" || event.key === "=") zoomTo(view.zoom * 1.1);
    if (event.key === "-") zoomTo(view.zoom / 1.1);
  });

  crop.querySelector("[data-crop-done]").addEventListener("click", async () => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = OUTPUT_SIZE;
    paint(canvas);
    let blob;
    for (let quality = 0.9; quality > 0.3; quality -= 0.15) {
      blob = await new Promise((resolve) => { canvas.toBlob(resolve, "image/jpeg", quality); });
      if (blob.size <= OUTPUT_BYTES) break;
    }
    const files = new DataTransfer();
    files.items.add(new File([blob], "avatar.jpg", { type: "image/jpeg" }));
    form.querySelector("[data-photo-upload]").files = files.files;
    photoUrl = canvas.toDataURL("image/jpeg", 0.9);
    const face = document.createElement("img");
    face.alt = "";
    face.className = "is-photo";
    face.src = photoUrl;
    form.querySelector("[data-photo-face]").replaceChildren(face);
    const radio = form.querySelector("[name='avatar_icon'][value='uploaded']");
    radio.disabled = false;
    radio.checked = true;
    if (field("remove_photo")) field("remove_photo").checked = false;
    adjust.hidden = false;
    note.textContent = note.dataset.ready;
    drawPicture();
    markUnsaved();
    crop.close();
  });
})();
