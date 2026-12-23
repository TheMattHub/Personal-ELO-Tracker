/* The chessboard: draws a position, animates changes and reports what the player tries.
   It knows nothing about rules, clocks or the server. */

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
     onMove(from, to): the player tried a move. describe(square, piece): text for screen readers. */
  constructor(root, { targets, onMove, describe }) {
    Object.assign(this, { root, targets, onMove, describe });
    this.flipped = false;
    this.pieces = new Map(); // square -> { color, type, node }
    this.squares = new Map();
    this.selected = null;
    this.drag = null;
    this.focus = "e2";
    for (const rank of "87654321") {
      for (const file of FILES) {
        const node = document.createElement("button");
        node.type = "button";
        node.dataset.square = file + rank;
        node.className = `sq ${(FILES.indexOf(file) + Number(rank)) % 2 ? "sq-dark" : "sq-light"}`;
        node.tabIndex = -1;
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
    root.addEventListener("pointercancel", () => this.release());
  }

  flip(flipped) {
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

  /* position: Map of square -> { color: "w" | "b", type }. Pieces that moved slide over. */
  show(position, { lastMove = [], check = null, fallen = null } = {}) {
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
  }

  select(square) {
    this.selected = square;
    const targets = square ? this.targets(square) || [] : [];
    for (const [name, node] of this.squares) {
      node.classList.toggle("is-selected", name === square);
      node.classList.toggle("is-target", targets.includes(name));
      node.classList.toggle("is-capture", targets.includes(name) && this.pieces.has(name));
    }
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
    const square = event.target.closest("[data-square]")?.dataset.square;
    if (!square) return;
    if (this.handled) {
      this.handled = false;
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
    const square = event.target.closest("[data-square]")?.dataset.square;
    if (!square || event.button > 0 || this.drag || !this.targets(square)) return;
    const wasSelected = this.selected === square;
    if (!wasSelected) {
      this.select(square);
      this.handled = true; // The click that follows must not undo the selection.
    }
    this.drag = { square, id: event.pointerId, x: event.clientX, y: event.clientY, node: this.pieces.get(square).node };
  }

  pull(event) {
    const { drag } = this;
    if (!drag || drag.id !== event.pointerId) return;
    const x = event.clientX - drag.x;
    let y = event.clientY - drag.y;
    if (!drag.moving && Math.hypot(x, y) < 6) return;
    if (!drag.moving) {
      drag.moving = true;
      this.root.setPointerCapture(drag.id);
      drag.node.classList.add("is-dragged");
      if (this.selected !== drag.square) this.select(drag.square);
    }
    if (this.root.classList.contains("is-deep")) y *= 1.4; // The tilt makes the board look shorter.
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
    if (!drag || drag.id !== event.pointerId) return;
    const target = drag.moving ? this.at(event) : null;
    this.release();
    if (!drag.moving) return;
    this.handled = true;
    setTimeout(() => { this.handled = false; });
    if (target) this.try(target);
  }

  release() {
    const { drag } = this;
    if (!drag) return;
    drag.node.classList.remove("is-dragged");
    drag.node.style.translate = "";
    this.squares.get(drag.over)?.classList.remove("is-over");
    this.drag = null;
  }
}
