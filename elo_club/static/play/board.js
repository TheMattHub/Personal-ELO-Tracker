/* The chessboard: draws a position, animates changes and reports what the player tries.
   It knows nothing about rules, clocks or the server.

   With a stage (stage.js) attached, the same squares lie invisible over the 3D board. They keep
   the keyboard and screen readers working, and the stage says which one a finger means. */

const FILES = "abcdefgh";
const SVG = "http://www.w3.org/2000/svg";

export function pieceImage(type) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 64 64");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(SVG, "use");
  use.setAttribute("href", `#piece-${type}`);
  svg.append(use);
  return svg;
}

export class Board {
  /* targets(square): where the piece there may go, or null when it cannot be picked up.
     onMove(from, to): the player tried a move. describe(square, piece): text for screen readers.
     zone: { kind, squares } to mark for the whole game, such as the hill. */
  constructor(root, { targets, onMove, describe, zone = null }) {
    Object.assign(this, { root, targets, onMove, describe, zone });
    this.asking = null; // { targets, onPick, onOther } while the player picks a square, see ask().
    this.flipped = false;
    this.pieces = new Map(); // square -> { color, type, node }
    this.squares = new Map();
    this.selected = null;
    this.drag = null;
    this.focus = "e2";
    this.stage = null;
    this.touches = new Map(); // pointer id -> where it is, for turning and pinching the 3D board
    for (const rank of "87654321") {
      for (const file of FILES) {
        const node = document.createElement("button");
        node.type = "button";
        node.dataset.square = file + rank;
        node.className = `sq ${(FILES.indexOf(file) + Number(rank)) % 2 ? "sq-dark" : "sq-light"}`;
        node.tabIndex = -1;
        if (zone?.squares.includes(file + rank)) node.classList.add(`is-${zone.kind}`);
        this.squares.set(file + rank, node);
      }
    }
    this.layer = document.createElement("div");
    this.layer.className = "play-pieces";
    this.arrange();
    root.addEventListener("click", (event) => this.click(event));
    root.addEventListener("keydown", (event) => this.key(event));
    root.addEventListener("pointerdown", (event) => this.grab(event));
    root.addEventListener("pointermove", (event) => this.pull(event));
    root.addEventListener("pointerup", (event) => this.drop(event));
    root.addEventListener("pointercancel", (event) => this.cancel(event));
    root.addEventListener("focusin", (event) => { if (event.target.matches(":focus-visible")) this.stage?.point(event.target.dataset.square); });
    root.addEventListener("focusout", () => this.stage?.point(null));
  }

  /* Hand the drawing over to a 3D stage, or take it back with null. */
  attach(stage) {
    this.release();
    this.select(null);
    this.stage = stage;
    this.told = null;
    if (stage) stage.zone = this.zone;
    stage?.flip(this.flipped);
    this.root.classList.toggle("is-real", Boolean(stage));
  }

  flip(flipped, delay = 0) {
    this.stage?.flip(flipped, delay);
    if (flipped === this.flipped) return;
    this.flipped = flipped;
    this.arrange();
  }

  /* Put squares and pieces in place for the side at the bottom. */
  arrange() {
    const order = [...this.squares.values()];
    if (this.flipped) order.reverse();
    order.forEach((node, index) => {
      node.dataset.rank = index % 8 === 0 ? node.dataset.square[1] : "";
      node.dataset.file = index >= 56 ? node.dataset.square[0] : "";
    });
    const focused = this.root.contains(document.activeElement);
    this.root.replaceChildren(...order, this.layer);
    this.squares.get(this.focus).tabIndex = 0;
    if (focused) this.squares.get(this.focus).focus();
    for (const [square, piece] of this.pieces) this.place(piece.node, square);
  }

  place(node, square) {
    let column = FILES.indexOf(square[0]);
    let row = 8 - Number(square[1]);
    if (this.flipped) [column, row] = [7 - column, 7 - row];
    node.style.left = `${column * 12.5}%`;
    node.style.top = `${row * 12.5}%`;
  }

  /* position: Map of square -> { color: "w" | "b", type }. Pieces that moved slide over.
     The rest says how it came about; `key` names the moment, so that hearing the same news
     twice does not cut an animation short. */
  show(position, { key, ...story } = {}) {
    const { lastMove = [], check = null, fallen = null } = story;
    this.release();
    this.select(null);
    const before = this.pieces;
    const after = new Map();
    const arriving = [];
    for (const [square, piece] of position) {
      const old = before.get(square);
      if (old && old.color === piece.color && old.type === piece.type) {
        after.set(square, old);
        before.delete(square);
      } else arriving.push([square, piece]);
    }
    for (const [square, piece] of arriving) {
      /* The piece that came here: the one that left lastMove[0], or any that is gone elsewhere. */
      const candidates = [...before].filter(([, old]) => old.color === piece.color);
      const source =
        candidates.find(([from]) => square === lastMove[1] && from === lastMove[0]) ||
        candidates.find(([, old]) => old.type === piece.type);
      let node;
      if (source) {
        before.delete(source[0]);
        node = source[1].node;
        if (source[1].type !== piece.type) node.firstChild.replaceChildren(pieceImage(piece.type));
      } else {
        node = document.createElement("div");
        const body = document.createElement("span");
        body.append(pieceImage(piece.type));
        node.append(body);
        this.layer.append(node);
      }
      node.className = `piece piece-${piece.color}`;
      this.place(node, square);
      after.set(square, { ...piece, node });
    }
    for (const { node } of before.values()) node.remove();
    this.pieces = after;
    for (const [square, node] of this.squares) {
      node.classList.toggle("is-last", lastMove.includes(square));
      node.classList.toggle("is-check", square === check);
      node.setAttribute("aria-label", this.describe(square, after.get(square)));
      after.get(square)?.node.classList.toggle("is-fallen", square === fallen);
    }
    if (this.stage && key !== this.told) this.stage.show(position, story);
    this.told = key;
  }

  /* Let the player pick one of these squares: for the duck, or for a piece from the pocket.
     onOther(square) hears about taps elsewhere and returns true if the question stays. */
  ask(targets, onPick, onOther = () => false) {
    this.select(null);
    this.asking = { targets, onPick, onOther };
    this.mark(null, targets);
  }

  /* Point out the pieces that may move, after the Mente called one. */
  offer(squares) {
    for (const [name, node] of this.squares) node.classList.toggle("is-offered", squares.includes(name));
    this.stage?.offer(squares);
  }

  /* `targets` narrows down where the piece may go, to show a hint. */
  select(square, targets = square ? this.targets(square) || [] : []) {
    this.asking = null;
    this.selected = square;
    this.mark(square, targets);
  }

  mark(square, targets) {
    for (const [name, node] of this.squares) {
      node.classList.toggle("is-selected", name === square);
      node.classList.toggle("is-target", targets.includes(name));
      node.classList.toggle("is-capture", targets.includes(name) && this.pieces.has(name));
    }
    this.stage?.select(square, targets);
  }

  /* The square an event is about. Keyboard clicks have no place on the screen, so no detail. */
  squareOf(event) {
    if (!this.stage || (event.type === "click" && event.detail === 0)) return event.target.closest("[data-square]")?.dataset.square;
    const targets = this.asking?.targets ?? (this.selected ? this.targets(this.selected) ?? [] : []);
    return this.stage.pick(event, targets, (square) => Boolean(this.targets(square)));
  }

  try(square) {
    const from = this.selected;
    if (from && from !== square && this.targets(from)?.includes(square)) {
      this.select(null);
      this.onMove(from, square);
      return true;
    }
    return false;
  }

  click(event) {
    if (this.handled) {
      this.handled = false;
      return;
    }
    const square = this.squareOf(event);
    if (this.asking && square) {
      const { targets, onPick, onOther } = this.asking;
      if (targets.includes(square)) {
        this.select(null);
        onPick(square);
        return;
      }
      if (onOther(square)) return;
      this.select(null);
    }
    /* Not every phone reports double taps, so they are timed here. */
    if (!square || !(this.targets(square) || this.selected)) {
      if (event.timeStamp - (this.tapped ?? -1000) < 400) this.stage?.recentre();
      this.tapped = event.timeStamp;
    }
    if (!square) {
      this.select(null);
      return;
    }
    if (!this.try(square)) this.select(square !== this.selected && this.targets(square) ? square : null);
  }

  key(event) {
    const steps = { ArrowUp: -8, ArrowDown: 8, ArrowLeft: -1, ArrowRight: 1 };
    if (event.key === "Escape") this.select(null);
    if (!(event.key in steps)) return;
    event.preventDefault();
    event.stopPropagation();
    const order = [...this.root.querySelectorAll("[data-square]")];
    const index = order.indexOf(document.activeElement);
    const next = order[index + steps[event.key]];
    if (!next || (Math.abs(steps[event.key]) === 1 && Math.floor(index / 8) !== Math.floor(order.indexOf(next) / 8))) return;
    this.squares.get(this.focus).tabIndex = -1;
    this.focus = next.dataset.square;
    next.tabIndex = 0;
    next.focus();
  }

  grab(event) {
    this.handled = false;
    if (this.stage) {
      this.touches.set(event.pointerId, { x: event.clientX, y: event.clientY });
      if (this.touches.size > 1) {
        this.release();
        return;
      }
    }
    if (this.asking) return;
    const square = this.squareOf(event);
    if (!square || event.button > 0 || this.drag || !this.targets(square)) return;
    const wasSelected = this.selected === square;
    /* In Chess960 the king castles onto its own rook. That tap is the move, not a new choice. */
    if (!wasSelected && this.selected && this.targets(this.selected)?.includes(square)) return;
    if (!wasSelected) {
      this.select(square);
      this.handled = true; // The click that follows must not undo the selection.
    }
    this.drag = { square, id: event.pointerId, x: event.clientX, y: event.clientY, node: this.pieces.get(square).node };
  }

  /* Two fingers zoom, one finger on an empty spot turns the 3D board. */
  turn(event) {
    const old = this.touches.get(event.pointerId);
    if (!old) return;
    const now = { ...old, x: event.clientX, y: event.clientY };
    const [dx, dy] = [now.x - old.x, now.y - old.y];
    if (this.touches.size === 2) {
      const other = [...this.touches].find(([id]) => id !== event.pointerId)[1];
      this.stage.zoom(Math.hypot(old.x - other.x, old.y - other.y) / Math.max(20, Math.hypot(now.x - other.x, now.y - other.y)));
    } else if (!old.turning && Math.hypot(dx, dy) < 9) return;
    else this.stage.orbit(dx, dy);
    this.handled = true;
    this.touches.set(event.pointerId, { ...now, turning: true });
  }

  cancel(event) {
    this.touches.delete(event.pointerId);
    this.release();
  }

  pull(event) {
    const { drag } = this;
    if (this.stage && !drag) this.turn(event);
    if (!drag || drag.id !== event.pointerId) return;
    const x = event.clientX - drag.x;
    const y = event.clientY - drag.y;
    if (!drag.moving && Math.hypot(x, y) < 6) return;
    if (!drag.moving) {
      drag.moving = true;
      this.root.setPointerCapture(drag.id);
      drag.node.classList.add("is-dragged");
      if (this.selected !== drag.square) this.select(drag.square);
    }
    if (this.stage) {
      this.stage.carry(drag.square, event);
      return;
    }
    drag.node.style.translate = `${x}px ${y}px`;
    const over = this.at(event);
    if (over !== drag.over) {
      this.squares.get(drag.over)?.classList.remove("is-over");
      this.squares.get(over)?.classList.add("is-over");
      drag.over = over;
    }
  }

  at(event) {
    return document.elementFromPoint(event.clientX, event.clientY)?.closest?.("[data-square]")?.dataset.square;
  }

  drop(event) {
    const { drag } = this;
    this.touches.delete(event.pointerId);
    if (!drag || drag.id !== event.pointerId) return;
    const target = !drag.moving ? null : this.stage ? this.stage.over : this.at(event);
    this.release(Boolean(target) && Boolean(this.targets(drag.square)?.includes(target)));
    if (!drag.moving) return;
    this.handled = true;
    setTimeout(() => { this.handled = false; });
    if (target) this.try(target);
    this.stage?.giveBack();
  }

  release(accepted = false) {
    const { drag } = this;
    if (!drag) return;
    if (drag.moving) this.stage?.release(accepted);
    drag.node.classList.remove("is-dragged");
    drag.node.style.translate = "";
    this.squares.get(drag.over)?.classList.remove("is-over");
    this.drag = null;
  }
}
