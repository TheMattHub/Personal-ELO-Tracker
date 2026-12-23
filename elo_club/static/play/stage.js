/* The 3D board: the scene, the camera, the pieces standing on it and what is under a finger.
   How pieces move is in moves.js. Nothing is drawn while nothing changes, to spare the battery.

   Other modules arrive as arguments: their addresses carry a version, which an import
   written here could not have. */

const FILES = "abcdefgh";
const CLOTH = 26;
const EDGE = 4.47; // Half the width of the board with its frame.
const PIECE = 1.14; // Pieces are modelled a little small for their squares.
/* On a phone the board is as wide as a playing card. There, everything serves telling the
   pieces apart: see "On a phone" in assets/pieces/README.md. */
export const SMALL = { width: 560, tilt: 1.42, lean: 0.64, leanCubes: 0.85, tall: 0.86, foot: 0.84, scale: 1.5, reach: 4.07, line: 1.1, lines: { dark: "#1c100a", light: "#fff1d6" } };
const smooth = (t) => t * t * (3 - 2 * t);
export const place = (square) => ({ x: FILES.indexOf(square[0]) - 3.5, z: 4.5 - Number(square[1]) });

function paintedCanvas(size, paint) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  paint(canvas.getContext("2d"), size);
  return canvas;
}

/* A box with its upper edges cut off, as arrays that can be joined with others. */
function tile(out, { x, z, width, depth, top, bottom, edge, paint, grain = [0, 0, 0], turned = false }) {
  const [color, rough = 0.5, pattern = 0, metal = 0, glow = 0] = paint;
  const ring = (inset, y) => [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => [x + a * (width / 2 - inset), y, z + b * (depth / 2 - inset)]);
  const [low, mid, high] = [ring(0, bottom), ring(0, top - edge), ring(edge, top)];
  const face = (corners, normal) => {
    const start = out.position.length / 3;
    for (const corner of corners) {
      out.position.push(...corner);
      out.normal.push(...normal);
      out.color.push(color.r, color.g, color.b);
      out.finish.push(rough * 255, metal * 255, glow * 255, pattern * 255);
      const [a, b] = turned ? [corner[2] - z, corner[0] - x] : [corner[0] - x, corner[2] - z];
      out.grain.push(a * 0.55 + 0.4 + grain[0], b * 0.8 + grain[1], corner[1] + 0.25 + grain[2]);
    }
    /* Front sides are counterclockwise, seen from where the normal points. */
    const [a, b, c] = corners;
    const [u, v] = [[b[0] - a[0], b[1] - a[1], b[2] - a[2]], [c[0] - a[0], c[1] - a[1], c[2] - a[2]]];
    const facing = (u[1] * v[2] - u[2] * v[1]) * normal[0] + (u[2] * v[0] - u[0] * v[2]) * normal[1] + (u[0] * v[1] - u[1] * v[0]) * normal[2];
    if (facing > 0) out.index.push(start, start + 1, start + 2, start, start + 2, start + 3);
    else out.index.push(start, start + 2, start + 1, start, start + 3, start + 2);
  };
  face(high, [0, 1, 0]);
  const sides = [[0, 0, -1], [1, 0, 0], [0, 0, 1], [-1, 0, 0]];
  sides.forEach(([nx, , nz], i) => {
    const j = (i + 1) % 4;
    face([mid[i], mid[j], high[j], high[i]], [nx * 0.7, 0.7, nz * 0.7]);
    face([low[i], low[j], mid[j], mid[i]], [nx, 0, nz]);
  });
}

export class Stage {
  constructor({ THREE, models, looks, moves, bits, addresses, sounds }, canvas, { calm = false } = {}) {
    Object.assign(this, { THREE, models, looks, moves, addresses, sounds, canvas, calm });
    this.buzz = (pattern) => navigator.vibrate?.(pattern);
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    this.renderer.toneMappingExposure = 1;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.renderer.shadowMap.autoUpdate = false;
    this.renderer.localClippingEnabled = true;
    this.scene = new THREE.Scene();
    this.scene.environment = this.surroundings();
    this.camera = new THREE.PerspectiveCamera(24, 1, 2, 70);
    this.view = { turn: 0, tilt: 0, zoom: 1, shake: 0, near: 0, focus: new THREE.Vector3() };
    this.home = 0;
    this.sun = new THREE.DirectionalLight("#fff", 2.5);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(1536, 1536);
    Object.assign(this.sun.shadow.camera, { left: -6.2, right: 6.2, top: 6.2, bottom: -6.2, near: 1, far: 24 });
    this.sun.shadow.normalBias = 0.03;
    this.sun.shadow.radius = 2.5;
    this.scene.add(this.sun, this.sun.target);
    this.bits = new bits.Bits(THREE, this.scene);
    this.raycaster = new THREE.Raycaster();
    this.ground = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    this.suits = { white: "denari", black: "bastoni" };
    this.actors = new Map(); // square -> actor
    this.duck = null; // It belongs to nobody, so it is not among the actors.
    this.zone = null; // { kind, squares } marked for the whole game.
    this.extras = new Set(); // things that only exist during an animation
    this.tasks = new Set();
    this.time = 0;
    this.small = this.isSmall(canvas.parentNode);
    this.pixels = Math.min(window.devicePixelRatio || 1, 2); // While something moves.
    this.pace = 1;
    this.line = { value: new THREE.Vector2(1, 1) };
    this.makeMarks();
    this.watcher = new ResizeObserver(() => this.resize());
    this.watcher.observe(canvas.parentNode);
    canvas.addEventListener("webglcontextlost", (event) => {
      event.preventDefault();
      this.onLost?.();
    });
    this.frame = this.frame.bind(this);
    this.idleTimer = setInterval(() => this.idle(), 5200);
  }

  destroy() {
    this.gone = true;
    clearInterval(this.idleTimer);
    clearTimeout(this.sharpen);
    this.watcher.disconnect();
    this.scene.traverse((node) => {
      node.geometry?.dispose();
      node.material?.map?.dispose();
      node.material?.dispose();
    });
    this.scene.environment.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss();
  }

  /* --- Looks ------------------------------------------------------------------ */

  /* A plain room with three lamps, for the reflections. */
  surroundings() {
    const { THREE } = this;
    const room = new THREE.Scene();
    room.add(new THREE.Mesh(new THREE.SphereGeometry(10, 16, 12), new THREE.MeshBasicMaterial({ color: "#a7acb6", side: THREE.BackSide })));
    for (const [x, y, z, size, light] of [[1, 8, 2, 5, 7], [7, 4, 5, 3, 6], [-7, 3, -2, 3, 4], [-3, 4, 7, 2.5, 4]]) {
      const lamp = new THREE.Mesh(new THREE.PlaneGeometry(size, size), new THREE.MeshBasicMaterial({ color: new THREE.Color(light, light, light), side: THREE.DoubleSide }));
      lamp.position.set(x, y, z);
      lamp.lookAt(0, 0, 0);
      room.add(lamp);
    }
    const maker = new THREE.PMREMGenerator(this.renderer);
    const { texture } = maker.fromScene(room, 0.04);
    maker.dispose();
    return texture;
  }

  async dress(lookName, flavourName, suits = this.suits) {
    const look = this.looks.LOOKS[lookName];
    let flavour = look.flavours[flavourName];
    if (this.small && flavour.phone) flavour = { ...flavour, ...flavour.phone, board: { ...flavour.board, ...flavour.phone.board } };
    const turn = (this.dressing = (this.dressing ?? 0) + 1);
    this.sets ??= {};
    /* With cards, each side brings its own set. Otherwise both share one. */
    const names = look.suits ? [suits.white, suits.black] : [look.set, look.set];
    for (const name of names) {
      this.sets[name] ??= this.models.loadSet(this.addresses.sets[name]).catch((error) => {
        delete this.sets[name];
        throw error;
      });
    }
    if (this.addresses.sets.duck && !this.duckling) {
      this.duckling = this.models.loadSet(this.addresses.sets.duck).then(({ d }) => ({
        shape: this.models.dress(this.THREE, d, this.looks.DUCK), material: this.models.material(this.THREE, { rim: 0.12 }),
      }));
    }
    const [duckWear, ...loaded] = await Promise.all([this.duckling, ...names.map((name) => this.sets[name])]);
    if (turn !== this.dressing || this.gone) return;
    this.duckWear = duckWear;
    const { THREE } = this;
    const isNew = `${lookName} ${flavourName}` !== this.worn;
    this.worn = `${lookName} ${flavourName}`;
    this.dressAgain = () => this.dress(lookName, flavourName, suits);
    this.suits = suits;
    const old = [this.costumes, this.boardGroup];
    this.kind = look.kind;
    this.flavour = flavour;
    this.sounds.kind = look.kind;
    this.costumes = {};
    ["white", "black"].forEach((side, index) => {
      const suit = look.suits ? names[index] : null;
      const wear = suit ? look.suits[suit] : flavour;
      const surface = wear[`${side}Surface`] ?? wear.surface ?? {};
      this.costumes[side[0]] = {
        surface,
        suit,
        material: this.models.material(THREE, surface),
        line: this.models.outline(THREE, SMALL.lines[flavour.phone?.lines ?? (index ? "light" : "dark")], this.line),
        shapes: Object.fromEntries([..."pnbrqk"].map((type) => {
          const geometry = this.models.dress(THREE, loaded[index][type], this.looks.paintFor(wear[side], type));
          geometry.computeBoundingBox();
          if (this.small) this.models.addOutward(THREE, geometry);
          return [type, geometry];
        })),
      };
    });
    this.alive = ["food", "jelly", "cards"].includes(look.kind);
    this.buildBoard();
    this.bits.dress(look.kind, flavour);
    /* One invisible clipped piece keeps that shader ready for the first bishop's cut. */
    const spare = new THREE.Mesh(this.costumes.w.shapes.p, this.models.material(THREE, { ...this.costumes.w.surface, side: THREE.DoubleSide, clippingPlanes: [new THREE.Plane(new THREE.Vector3(0, 1, 0), 0)], clipShadows: true }));
    spare.scale.setScalar(0);
    spare.frustumCulled = false;
    this.boardGroup.add(spare);
    this.sun.color.set(flavour.sun);
    this.scene.environmentIntensity = 0.58;
    for (const actor of this.actors.values()) this.wear(actor);
    this.settle();
    if (old[0]) {
      for (const costume of Object.values(old[0])) {
        costume.material.dispose();
        costume.line.dispose();
        Object.values(costume.shapes).forEach((shape) => shape.dispose());
      }
      this.scene.remove(old[1]);
      old[1].traverse((node) => {
        node.geometry?.dispose();
        node.material?.map?.dispose();
        node.material?.dispose();
      });
      if (isNew) this.party();
    }
    this.wake();
  }

  buildBoard() {
    const { THREE, flavour } = this;
    const { board, table } = flavour;
    const group = new THREE.Group();
    const tint = ([color, ...rest]) => [new THREE.Color(color), ...rest];
    const parts = { position: [], normal: [], color: [], finish: [], grain: [], index: [] };
    const [light, dark, edge] = [tint(board.light), tint(board.dark), tint(board.edge)];
    const gap = board.lines ? 0.035 : 0.008;
    for (let i = 0; i < 64; i += 1) {
      const [x, z] = [i % 8, Math.floor(i / 8)];
      tile(parts, { x: x - 3.5, z: z - 3.5, width: 1 - gap, depth: 1 - gap, top: 0, bottom: -0.12, edge: 0.018, paint: (x + z) % 2 ? dark : light, grain: [((i * 7) % 5) * 0.31, ((i * 13) % 7) * 0.4, ((i * 5) % 9) * 0.21], turned: (x + z) % 2 === 1 });
    }
    const trim = [new THREE.Color(board.trim), 0.3, 0, flavour.table.grid ? 0 : 0.2, flavour.table.grid ? 0.9 : 0];
    if (board.lines) tile(parts, { x: 0, z: 0, width: 8, depth: 8, top: -0.02, bottom: -0.1, edge: 0.001, paint: [new THREE.Color(board.lines), 0.5, 0, 0, 0.7] });
    const strips = [[0, 1], [0, -1], [1, 0], [-1, 0]];
    for (const [x, z] of strips) {
      tile(parts, { x: x * 4.05, z: z * 4.05, width: x ? 0.09 : 8.19, depth: z ? 0.09 : 8.19, top: 0.012, bottom: -0.2, edge: 0.012, paint: trim });
      tile(parts, { x: x * (EDGE + 4.095) / 2, z: z * (EDGE + 4.095) / 2, width: x ? EDGE - 4.095 : EDGE * 2, depth: z ? EDGE - 4.095 : 8.19, top: 0.02, bottom: -0.34, edge: 0.04, paint: edge, turned: Boolean(z), grain: [x, z, 0.4] });
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setIndex(parts.index);
    for (const name of ["position", "normal", "color", "grain"]) geometry.setAttribute(name, new THREE.BufferAttribute(new Float32Array(parts[name]), 3));
    geometry.setAttribute("finish", new THREE.BufferAttribute(new Uint8Array(parts.finish), 4, true));
    geometry.setAttribute("shade", new THREE.BufferAttribute(new Uint8Array(parts.position.length / 3).fill(255), 1, true));
    const mesh = new THREE.Mesh(geometry, this.models.material(THREE, { ...flavour.surface, rim: 0, board: true }));
    mesh.receiveShadow = mesh.castShadow = true;
    group.add(mesh);

    const letters = paintedCanvas(1024, (context, size) => this.letters(context, size));
    this.labels = new THREE.Mesh(new THREE.PlaneGeometry(EDGE * 2, EDGE * 2), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(letters), transparent: true, depthWrite: false }));
    this.labels.material.map.colorSpace = THREE.SRGBColorSpace;
    this.labels.material.map.anisotropy = 4;
    this.labels.rotation.x = -Math.PI / 2;
    this.labels.position.y = 0.024;
    this.labels.canvas = letters;
    group.add(this.labels);

    const cloth = paintedCanvas(1024, (context, size) => {
      const spot = context.createRadialGradient(size / 2, size / 2, size * 0.1, size / 2, size / 2, size * 0.5);
      spot.addColorStop(0, table.checked ? table.color : table.spot);
      spot.addColorStop(1, table.color);
      context.fillStyle = spot;
      context.fillRect(0, 0, size, size);
      const step = size / CLOTH;
      if (table.checked) {
        context.fillStyle = table.spot;
        context.globalAlpha = 0.5;
        for (let i = 0; i < CLOTH; i += 2) {
          context.fillRect(i * step, 0, step, size);
          context.fillRect(0, i * step, size, step);
        }
        context.globalAlpha = 1;
      }
      if (table.grid) {
        context.strokeStyle = table.grid;
        context.lineWidth = 2.5;
        for (let i = 0; i <= CLOTH; i += 1) {
          context.strokeRect(-9, i * step, size + 18, 0);
          context.strokeRect(i * step, -9, 0, size + 18);
        }
      }
    });
    const map = new THREE.CanvasTexture(cloth);
    map.colorSpace = THREE.SRGBColorSpace;
    map.anisotropy = 4;
    const top = new THREE.Mesh(new THREE.PlaneGeometry(CLOTH, CLOTH), new THREE.MeshStandardMaterial({ map, roughness: table.rough }));
    if (table.grid) Object.assign(top.material, { emissiveMap: map, emissiveIntensity: 0.6 }) && top.material.emissive.set("#fff");
    top.rotation.x = -Math.PI / 2;
    top.position.y = -0.34;
    top.receiveShadow = true;
    group.add(top);
    this.scene.background = new THREE.Color(table.color);
    this.boardGroup = group;
    this.scene.add(group);
    this.turnLabels();
  }

  letters(context, size) {
    context.clearRect(0, 0, size, size);
    context.fillStyle = this.flavour.board.trim;
    context.font = `700 ${size * 0.026}px system-ui, sans-serif`;
    context.textAlign = "center";
    context.textBaseline = "middle";
    const black = Math.cos(this.home) < 0;
    const { light, dark } = this.flavour.board;
    /* On a phone there is no room for the frame, so they stand in the corners of the squares. */
    if (this.small) {
      const at = (units) => ((units + EDGE - 4) / (EDGE * 2)) * size;
      for (let i = 0; i < 8; i += 1) {
        context.fillStyle = (i % 2 ? dark : light)[0];
        context.fillText(FILES[black ? 7 - i : i], at(i + 0.87), at(7.86));
        context.fillStyle = (i % 2 ? light : dark)[0];
        context.fillText(String(black ? i + 1 : 8 - i), at(0.12), at(i + 0.15));
      }
      return;
    }
    for (let i = 0; i < 8; i += 1) {
      const along = ((i + 0.5 + EDGE - 4) / (EDGE * 2)) * size;
      const rim = ((EDGE - 4.095) / (EDGE * 4)) * size;
      context.fillText(FILES[black ? 7 - i : i], along, size - rim);
      context.fillText(String(black ? i + 1 : 8 - i), rim, along);
    }
  }

  turnLabels() {
    if (!this.labels) return;
    this.labels.rotation.z = Math.cos(this.home) < 0 ? Math.PI : 0;
    this.letters(this.labels.canvas.getContext("2d"), this.labels.canvas.width);
    this.labels.material.map.needsUpdate = true;
  }

  /* --- Pieces -------------------------------------------------------------------- */

  /* root stands on the square, body leans and squashes, mesh turns around its own axis. */
  actor(type, color, square) {
    const { THREE } = this;
    const actor = { type, color, square, root: new THREE.Group(), body: new THREE.Group(), mesh: new THREE.Mesh() };
    actor.mesh.castShadow = actor.mesh.receiveShadow = true;
    actor.root.add(actor.body.add(actor.mesh));
    actor.line = new THREE.Mesh();
    actor.mesh.add(actor.line);
    this.wear(actor);
    this.scene.add(actor.root);
    this.rest(actor);
    return actor;
  }

  wear(actor, type = actor.type) {
    actor.type = type;
    actor.mesh.geometry = this.costumes[actor.color].shapes[type];
    actor.mesh.material = this.costumes[actor.color].material;
    actor.line.geometry = actor.mesh.geometry;
    actor.line.material = this.costumes[actor.color].line;
    actor.line.visible = this.small;
    const { min, max } = actor.mesh.geometry.boundingBox;
    const scale = this.small ? Math.min(SMALL.scale, SMALL.foot / Math.max(max.x - min.x, max.z - min.z)) : PIECE;
    actor.mesh.scale.set(scale, this.small ? PIECE : scale, scale);
    actor.height = max.y * PIECE;
  }

  /* The way a piece looks when nothing happens. Knights show their good side. */
  facing(actor) {
    let base = actor.color === "w" ? 0 : Math.PI;
    /* On a phone nobody turns their back on the player: a face says more than a neck. */
    if (this.small && this.alive) base = Math.cos(this.home) < 0 ? 0 : Math.PI;
    const side = this.kind === "food" ? 1.05 : 0.6; // Gingerbread is flat, so it turns further.
    if (actor.type === "n") return base + (place(actor.square).x < 0 ? -side : side) * (base ? -1 : 1);
    const wobble = this.alive ? (((actor.square.charCodeAt(0) * 7 + Number(actor.square[1]) * 5) % 9) - 4) * 0.07 : 0;
    return base + wobble;
  }

  rest(actor) {
    if (actor.becomes) this.wear(actor, actor.becomes);
    actor.becomes = null;
    const { x, z } = place(actor.square);
    actor.root.position.set(x, 0, z);
    actor.root.visible = true;
    actor.body.position.set(0, 0, 0);
    actor.body.scale.set(1, 1, 1);
    actor.body.quaternion.identity();
    actor.mesh.rotation.set(0, this.facing(actor), 0);
    actor.mesh.material = this.costumes[actor.color].material;
    if (actor.fallen) this.moves.lie(this, actor);
  }

  /* The duck wanders over the board on its own. */
  placeDuck(square) {
    const { THREE } = this;
    if (!square || !this.duckWear) {
      if (this.duck) this.scene.remove(this.duck.root);
      this.duck = null;
      return null;
    }
    const from = this.duck?.square ?? null;
    if (!this.duck) {
      const root = new THREE.Group();
      const body = new THREE.Group();
      const mesh = new THREE.Mesh(this.duckWear.shape, this.duckWear.material);
      mesh.castShadow = mesh.receiveShadow = true;
      mesh.scale.setScalar(1.08);
      root.add(body.add(mesh));
      this.scene.add(root);
      this.duck = { root, body, mesh, height: 0.9, color: "d", type: "duck" };
    }
    this.duck.square = square;
    if (from !== square) this.duck.askew = (((square.charCodeAt(0) * 5 + Number(square[1]) * 3) % 7) - 3) * 0.25;
    this.restDuck();
    return from === square ? null : { from };
  }

  restDuck() {
    if (!this.duck) return;
    const { x, z } = place(this.duck.square);
    this.duck.root.position.set(x, 0, z);
    this.duck.body.position.set(0, 0, 0);
    this.duck.body.scale.set(1, 1, 1);
    this.duck.body.quaternion.identity();
    this.duck.heading = null;
  }

  remove(actor) {
    this.scene.remove(actor.root);
  }

  extra(object, dispose = true) {
    object.disposable = dispose;
    this.extras.add(object);
    this.scene.add(object);
    return object;
  }

  dropExtra(object) {
    this.extras.delete(object);
    this.scene.remove(object);
    if (!object.disposable) return;
    object.traverse((node) => {
      if (!node.shared) node.geometry?.dispose();
      node.material?.dispose();
    });
  }

  /* Stop all movement and put every piece where it belongs. */
  settle() {
    for (const task of this.tasks) if (task.name !== "camera") this.tasks.delete(task);
    for (const extra of [...this.extras]) this.dropExtra(extra);
    for (const actor of this.actors.values()) this.rest(actor);
    this.restDuck();
    Object.assign(this.view, { shake: 0, near: 0 });
    this.carried = null;
    this.selected = null;
    this.targets = [];
    this.wake();
  }

  /* position: Map of square -> { color, type }. story says what happened since the last one. */
  show(everything, { move = null, lastMove = [], check = null, checks = 0, fallen = null, start = false, ending = null, hurry = 1 } = {}) {
    if (!this.costumes) return;
    const position = new Map([...everything].filter(([, piece]) => piece.type !== "duck"));
    const duckSquare = [...everything].find(([, piece]) => piece.type === "duck")?.[0];
    const first = !this.actors.size;
    this.settle();
    this.pace = hurry;
    this.lastMove = lastMove;
    this.checked = check;
    const before = this.actors;
    const after = new Map();
    const cast = { mover: null, victim: null, rook: null, blast: [], strays: [] };
    if (move?.from && !first && before.get(move.from)?.color === move.color) {
      const mover = before.get(move.from);
      cast.mover = mover;
      if (move.capturedAt && before.has(move.capturedAt)) {
        cast.victim = before.get(move.capturedAt);
        before.delete(move.capturedAt);
      }
      before.delete(move.from);
      if (move.rook) {
        cast.rook = before.get(move.rook.from);
        cast.rookFrom = move.rook.from;
        before.delete(move.rook.from);
        before.set(move.rook.to, cast.rook);
      }
      /* What explodes leaves the board now, but stays in sight until it does. */
      for (const square of move.blast) {
        const actor = square === move.to ? mover : before.get(square);
        before.delete(square);
        if (actor) cast.blast.push(actor);
      }
      if (!move.blast.length) before.set(move.to, mover);
      for (const actor of cast.blast) this.extra(actor.root, false);
    }
    const arriving = [];
    for (const [square, piece] of position) {
      const old = before.get(square);
      if (old && old.color === piece.color && (old.type === piece.type || old === cast.mover)) {
        after.set(square, old);
        before.delete(square);
      } else arriving.push([square, piece]);
    }
    for (const [square, piece] of arriving) {
      const source = [...before].find(([, old]) => old.color === piece.color && old.type === piece.type);
      if (source) {
        before.delete(source[0]);
        after.set(square, source[1]);
        cast.strays.push({ actor: source[1], from: source[1].root.position.clone() });
      } else {
        const actor = this.actor(piece.type, piece.color, square);
        after.set(square, actor);
        if (move?.drop && move.to === square) cast.dropped = actor;
        else if (!first) cast.strays.push({ actor, from: null });
      }
    }
    for (const actor of before.values()) this.remove(actor);
    for (const [square, actor] of after) {
      actor.square = square;
      actor.fallen = square === fallen && !ending;
      if (actor !== cast.mover && actor.type !== position.get(square).type) this.wear(actor, position.get(square).type);
      if (actor === cast.mover && !cast.victim && actor.type !== position.get(square).type && !move.promotion) this.wear(actor, position.get(square).type);
    }
    this.actors = after;
    const duck = this.placeDuck(duckSquare);
    for (const actor of after.values()) if (actor !== cast.mover && actor !== cast.rook) this.rest(actor);
    this.markSquares();
    if (this.calm) {
      if (cast.victim) this.remove(cast.victim);
      for (const actor of cast.blast) this.dropExtra(actor.root);
      if (cast.mover && !cast.blast.length) this.wear(cast.mover, position.get(move.to).type);
      for (const actor of after.values()) {
        actor.fallen = actor.square === fallen;
        const from = actor.root.position.clone();
        this.rest(actor);
        this.moves.glide(this, actor, from);
      }
      return;
    }
    if (first) {
      if (start) this.moves.arrive(this);
    } else if (cast.mover || cast.dropped) this.moves.perform(this, { ...cast, move, check, checks, ending, duck, type: position.get(move.to)?.type });
    else {
      for (const { actor, from } of cast.strays) this.moves.glide(this, actor, from);
      if (duck) this.moves.quack(this, duck.from);
      if (ending) this.moves.finish(this, ending);
    }
  }

  party() {
    if (!this.calm) this.moves.cheer(this, null);
  }

  /* --- Marks on the squares ---------------------------------------------------------- */

  makeMarks() {
    const { THREE } = this;
    const draw = (paint) => new THREE.CanvasTexture(paintedCanvas(128, paint));
    const circle = (context, radius, width) => {
      context.beginPath();
      context.arc(64, 64, radius, 0, 7);
      if (width) {
        context.lineWidth = width;
        context.stroke();
      } else context.fill();
    };
    const pictures = {
      fill: draw((context) => { context.fillStyle = "#fff"; context.beginPath(); context.roundRect(5, 5, 118, 118, 12); context.fill(); }),
      frame: draw((context) => { context.strokeStyle = "#fff"; context.lineWidth = 10; context.beginPath(); context.roundRect(9, 9, 110, 110, 14); context.stroke(); }),
      dot: draw((context) => { context.fillStyle = "rgba(30,18,12,0.55)"; circle(context, 25); context.fillStyle = "#fff"; circle(context, 18); }),
      ring: draw((context) => { context.strokeStyle = "#fff"; circle(context, 54, 11); }),
      glow: draw((context) => {
        const fade = context.createRadialGradient(64, 64, 8, 64, 64, 63);
        fade.addColorStop(0, "#fff");
        fade.addColorStop(0.55, "rgba(255,255,255,0.75)");
        fade.addColorStop(1, "rgba(255,255,255,0)");
        context.fillStyle = fade;
        context.fillRect(0, 0, 128, 128);
      }),
    };
    pictures.flag = draw((context) => {
      context.fillStyle = "#fff";
      for (let i = 0; i < 16; i += 1) if ((i + Math.floor(i / 4)) % 2) context.fillRect((i % 4) * 32, Math.floor(i / 4) * 32, 32, 32);
    });
    pictures.crown = draw((context) => {
      context.strokeStyle = context.fillStyle = "#ffb300";
      context.lineWidth = 9;
      context.beginPath();
      context.roundRect(8, 8, 112, 112, 12);
      context.stroke();
      context.globalAlpha = 0.4;
      context.fill();
      context.globalAlpha = 1;
      context.beginPath();
      for (const [x, y] of [[32, 88], [26, 44], [47, 62], [64, 34], [81, 62], [102, 44], [96, 88]]) context.lineTo(x, y);
      context.closePath();
      context.strokeStyle = "#4a2a0c";
      context.lineJoin = "round";
      context.stroke();
      context.fillStyle = "#ffd451";
      context.fill();
    });
    this.pictures = pictures;
    const flat = new THREE.PlaneGeometry(1, 1);
    const kinds = {
      hill: ["crown", "#ffffff", 0.9], finish: ["flag", "#fff6e0", 0.6],
      last: ["fill", "#ffc531", 0.42], selected: ["fill", "#ffc531", 0.8], over: ["frame", "#ffffff", 0.95],
      target: ["dot", "#ffd451", 0.95], capture: ["ring", "#ff4a3d", 0.95], castle: ["ring", "#ffd451", 0.95], offered: ["frame", "#ffd451", 0.95], check: ["glow", "#ff2a2a", 0.95], focus: ["frame", "#2b1a10", 1],
    };
    this.markMaterials = {};
    for (const [name, [picture, color, opacity]] of Object.entries(kinds)) {
      this.markMaterials[name] = new THREE.MeshBasicMaterial({ map: pictures[picture], color, opacity, transparent: true, depthWrite: false, toneMapped: false });
    }
    this.markOrder = Object.keys(kinds);
    this.markPool = [];
    this.markShape = flat;
  }

  /* Everything that is drawn flat on squares, from what the board knows now. */
  markSquares() {
    const wanted = [];
    for (const square of this.zone?.squares ?? []) wanted.push([this.zone.kind, square]);
    for (const square of this.lastMove ?? []) wanted.push(["last", square]);
    if (!this.selected) for (const square of this.offered ?? []) wanted.push(["offered", square]);
    if (this.checked) wanted.push(["check", this.checked]);
    if (this.selected) wanted.push(["selected", this.selected]);
    const mine = this.actors.get(this.selected)?.color;
    for (const square of this.targets ?? []) {
      const { color } = this.actors.get(square) ?? {};
      wanted.push([!color ? "target" : color === mine ? "castle" : "capture", square]);
    }
    if (this.over) wanted.push(["over", this.over]);
    if (this.cursor) wanted.push(["focus", this.cursor]);
    while (this.markPool.length < wanted.length) {
      const mark = new this.THREE.Mesh(this.markShape);
      mark.rotation.x = -Math.PI / 2;
      this.markPool.push(mark);
      this.scene.add(mark);
    }
    this.markPool.forEach((mark, index) => {
      mark.visible = index < wanted.length;
      if (!mark.visible) return;
      const [kind, square] = wanted[index];
      const { x, z } = place(square);
      const layer = this.markOrder.indexOf(kind);
      mark.material = this.markMaterials[kind];
      mark.position.set(x, 0.004 + layer * 0.002, z);
      mark.rotation.z = this.home ?? 0;
      mark.renderOrder = 1 + layer;
    });
    this.wake();
  }

  select(square, targets = []) {
    const changed = square !== this.selected;
    const before = this.actors.get(this.selected);
    this.selected = square;
    this.targets = targets;
    if (changed) {
      if (before && !this.calm) this.moves.putDown(this, before);
      if (square && this.actors.has(square) && !this.calm) this.moves.pickUp(this, this.actors.get(square), targets);
    }
    this.markSquares();
  }

  offer(squares) {
    if (String(squares) === String(this.offered ?? [])) return;
    this.offered = squares;
    this.markSquares();
  }

  /* The Mente called a piece: those that can answer raise their hand. */
  call(squares, word) {
    this.moves.answer(this, squares.map((square) => this.actors.get(square)).filter(Boolean), word);
  }

  hover(square) {
    if (square === this.over) return;
    this.over = square;
    this.markSquares();
  }

  point(square) {
    this.cursor = square;
    this.markSquares();
  }

  /* --- Dragging ------------------------------------------------------------------------- */

  carry(square, event) {
    const actor = this.actors.get(square);
    const spot = this.onGround(event);
    if (!actor || !spot) return;
    this.carried = actor;
    const limit = (value) => Math.max(-4.6, Math.min(4.6, value));
    const [x, z] = [limit(spot.x), limit(spot.z)];
    const pull = this.calm ? 0 : 0.25;
    this.moves.tilt(this, actor, { x: x - actor.root.position.x, z: z - actor.root.position.z }, Math.min(0.35, Math.hypot(x - actor.root.position.x, z - actor.root.position.z) * pull));
    actor.root.position.set(x, 0.35, z);
    this.hover(Math.abs(spot.x) < 4 && Math.abs(spot.z) < 4 ? this.squareAt(spot) : null);
    this.wake();
  }

  /* Let go. A piece that went nowhere flies back. */
  release(accepted) {
    const actor = this.carried;
    this.carried = null;
    this.hover(null);
    if (!actor) return;
    actor.dropped = accepted ? actor.root.position.clone() : null;
    if (!accepted) this.flyBack(actor, actor.root.position.clone());
  }

  /* After a drop that led to nothing, such as a promotion that was called off. */
  giveBack() {
    for (const actor of this.actors.values()) if (actor.dropped) this.flyBack(actor, actor.dropped);
  }

  flyBack(actor, from) {
    actor.dropped = null;
    this.rest(actor);
    this.moves.glide(this, actor, from);
  }

  /* --- What is under a finger -------------------------------------------------------------- */

  aim(event) {
    const box = this.canvas.getBoundingClientRect();
    return { x: ((event.clientX - box.left) / box.width) * 2 - 1, y: 1 - ((event.clientY - box.top) / box.height) * 2 };
  }

  onGround(event) {
    const { x, y } = this.aim(event);
    this.raycaster.setFromCamera(new this.THREE.Vector2(x, y), this.camera);
    return this.raycaster.ray.intersectPlane(this.ground, new this.THREE.Vector3());
  }

  squareAt({ x, z }) {
    return FILES[Math.max(0, Math.min(7, Math.floor(x + 4)))] + Math.max(1, Math.min(8, Math.floor(4 - z) + 1));
  }

  /* The square a tap means. Pieces are taller than their squares, so a tap on a head counts for
     the piece, and squares the selected piece can go to win over their neighbours. */
  pick(event, targets = [], own = () => false) {
    const spot = this.onGround(event);
    const inside = spot && Math.abs(spot.x) < 4 && Math.abs(spot.z) < 4;
    const under = inside ? this.squareAt(spot) : null;
    if (targets.includes(under) && !this.actors.has(under)) return under;
    const aim = this.aim(event);
    const aspect = this.camera.aspect;
    const project = (x, y, z) => {
      const point = new this.THREE.Vector3(x, y, z).project(this.camera);
      return [point.x * aspect, point.y];
    };
    let best = null;
    for (const [square, actor] of this.actors) {
      const wanted = targets.includes(square);
      if (!wanted && !own(square)) continue;
      const { x, z } = place(square);
      const [low, high, side] = [project(x, 0.05, z), project(x, actor.height * 0.9, z), project(x + 0.5 * Math.cos(this.view.turn), 0.05, z - 0.5 * Math.sin(this.view.turn))];
      const reach = Math.hypot(side[0] - low[0], side[1] - low[1]);
      const [ax, ay] = [aim.x * aspect - low[0], aim.y - low[1]];
      const [bx, by] = [high[0] - low[0], high[1] - low[1]];
      const t = Math.max(0, Math.min(1, (ax * bx + ay * by) / (bx * bx + by * by)));
      const distance = Math.hypot(ax - bx * t, ay - by * t) / reach - (wanted ? 0.3 : 0) - (square === under ? 0.25 : 0);
      if (distance < 0.72 && (!best || distance < best.distance)) best = { square, distance };
    }
    return best?.square ?? under;
  }

  /* --- Camera ---------------------------------------------------------------------------------- */

  flip(black, delay = 0) {
    const home = black ? Math.PI : 0;
    if (home === this.home && this.framed) return;
    const from = this.view.turn;
    this.home = home;
    this.view.zoom = 1;
    this.view.tilt = 0;
    if (!this.framed || this.calm) {
      this.view.turn = home;
      this.framed = true;
      this.turnLabels();
      this.markSquares();
      this.turnFaces();
      return;
    }
    let turned = false;
    this.animate("camera", 0.9, (t) => {
      this.view.turn = from + (home - from) * smooth(t);
      if (t === 1) this.turnFaces();
      if (t < 0.5 || turned) return;
      turned = true;
      this.turnLabels();
      this.markSquares();
    }, delay);
  }

  /* On a phone the pieces look at whoever plays, so they turn round with the board. */
  turnFaces() {
    if (!this.small || !this.alive) return;
    for (const actor of this.actors.values()) if (!actor.fallen) this.moves.yaw(this, actor, this.facing(actor), 0.3);
  }

  orbit(dx, dy) {
    const { view } = this;
    if ([...this.tasks].some((task) => task.name === "camera")) return; // On its way to the other side.
    view.turn = Math.max(this.home - 1.1, Math.min(this.home + 1.1, view.turn - dx * 0.006));
    view.tilt = Math.max(-0.55, Math.min(0.5, view.tilt + dy * 0.005));
    this.wake();
  }

  zoom(factor) {
    this.view.zoom = Math.max(0.55, Math.min(1.15, this.view.zoom * factor));
    this.wake();
  }

  recentre() {
    const { turn, tilt, zoom } = this.view;
    this.animate("camera", 0.5, (t) => {
      const back = 1 - smooth(t);
      Object.assign(this.view, { turn: this.home + (turn - this.home) * back, tilt: tilt * back, zoom: 1 + (zoom - 1) * back });
    });
  }

  /* A phone on its side has a wide board too, but a low one. A low window with a mouse is no phone. */
  isSmall({ clientWidth: width, clientHeight: height }) {
    return width < SMALL.width || (height < 420 && matchMedia("(pointer: coarse)").matches);
  }

  resize() {
    const { clientWidth: width, clientHeight: height } = this.canvas.parentNode;
    if (!width || !height) return;
    this.density = this.pixels;
    this.renderer.setPixelRatio(this.density);
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.fitted = null;
    this.line.value.set((SMALL.line * 2) / width, (SMALL.line * 2) / height);
    const small = this.isSmall(this.canvas.parentNode);
    if (small !== this.small) {
      this.small = small;
      if (this.costumes) this.dressAgain().catch(() => {});
    }
    this.wake();
  }

  /* As close as possible with the whole board in view, seen from the middle position. */
  fit(tilt) {
    const key = `${this.camera.aspect.toFixed(3)} ${tilt.toFixed(3)}`;
    if (this.fitted?.key === key) return this.fitted;
    const { THREE, camera } = this;
    const [sin, cos] = [Math.sin(tilt), Math.cos(tilt)];
    let distance = 22;
    let middle = 0;
    const corners = this.small ? [-SMALL.reach, SMALL.reach].flatMap((x) => [[x, 0, SMALL.reach], [x, 0, -SMALL.reach], [x * 0.93, 1.68, -3.5]]) : [[-EDGE, 0, EDGE], [EDGE, 0, EDGE], [-EDGE, 0, -EDGE], [EDGE, 0, -EDGE], [-3.8, 1.5, -3.5], [3.8, 1.5, -3.5]];
    for (let round = 0; round < 14; round += 1) {
      camera.position.set(0, distance * sin, middle + distance * cos);
      camera.lookAt(0, 0, middle);
      camera.updateMatrixWorld();
      camera.updateProjectionMatrix();
      this.lean(0, 1);
      const points = corners.map(([x, y, z]) => new THREE.Vector3(x, y, z).project(camera));
      const top = Math.max(...points.map((point) => point.y));
      const bottom = Math.min(...points.map((point) => point.y));
      const side = Math.max(...points.map((point) => Math.abs(point.x)));
      middle -= ((top + bottom) / 2) * distance * 0.21 / sin;
      distance *= 1 + (Math.max(side, (top - bottom) / 2) / 0.985 - 1) * 0.8;
    }
    this.fitted = { key, distance, middle };
    return this.fitted;
  }

  /* Looking down makes the squares large and even, but shows only the heads of the pieces. So on a
     phone everything above the board is drawn leaning away from the player: the board as seen from
     above, the pieces as seen from the front. Only the drawing leans. Shadows, animations and
     what is under a finger stay as they are. */
  lean(turn, amount) {
    const { camera } = this;
    camera.updateProjectionMatrix();
    if (!this.small || amount <= 0) return;
    camera.updateMatrixWorld();
    const by = (this.kind === "cubes" ? SMALL.leanCubes : SMALL.lean) * amount;
    const leaning = new this.THREE.Matrix4().set(
      1, -Math.sin(turn) * by, 0, 0,
      0, 1 + (SMALL.tall - 1) * amount, 0, 0,
      0, -Math.cos(turn) * by, 1, 0,
      0, 0, 0, 1,
    );
    /* The inverse of the projection keeps to the ground, for onGround(). */
    camera.projectionMatrix.multiply(camera.matrixWorldInverse).multiply(leaning).multiply(camera.matrixWorld);
  }

  aimCamera() {
    const { view, camera } = this;
    const base = this.small ? SMALL.tilt : this.camera.aspect < 1.1 ? 1.08 : 0.98;
    const { distance, middle } = this.fit(base);
    const tilt = Math.min(1.5, Math.max(0.35, base + view.tilt - view.near * 0.28));
    const { turn } = view;
    if (this.duck) this.duck.mesh.rotation.y = this.duck.heading ?? turn + Math.PI + this.duck.askew;
    const far = distance * view.zoom * (1 - 0.42 * view.near);
    const shake = view.shake;
    const centre = new this.THREE.Vector3(Math.sin(view.turn) * middle, 0, Math.cos(view.turn) * middle).lerp(view.focus, view.near * 0.75);
    if (shake > 0.001) centre.add(new this.THREE.Vector3(Math.sin(this.time * 71) * shake, Math.sin(this.time * 89) * shake, Math.cos(this.time * 63) * shake));
    camera.position.set(centre.x + Math.sin(turn) * Math.cos(tilt) * far, centre.y + Math.sin(tilt) * far, centre.z + Math.cos(turn) * Math.cos(tilt) * far);
    camera.lookAt(centre);
    this.lean(turn, Math.min(1, (tilt - 0.6) / (SMALL.tilt - 0.6)) * (1 - view.near));
    /* The light comes over the player's left shoulder. */
    const light = view.turn + 0.62;
    this.sun.position.set(-Math.cos(light) * 4 + Math.sin(light) * 3.4, 8, Math.sin(light) * 4 + Math.cos(light) * 3.4);
  }

  /* --- Time --------------------------------------------------------------------------------------- */

  /* Runs change(0..1) for some seconds. The promise never settles when a new position arrives
     first: whatever would have come next is no longer wanted. */
  animate(name, seconds, change, delay = 0) {
    const length = Math.max(0.001, name === "camera" ? seconds : seconds * this.pace);
    if (name === "camera") for (const task of this.tasks) if (task.name === "camera") this.tasks.delete(task);
    return new Promise((resolve) => {
      this.tasks.add({ name, length, change, resolve, age: -delay * this.pace });
      this.wake();
    });
  }

  wait(seconds) {
    return this.animate("wait", seconds, () => {});
  }

  wake() {
    if (this.waking || this.gone || this.manual) return;
    this.waking = true;
    requestAnimationFrame(this.frame);
  }

  frame(now) {
    this.waking = false;
    if (this.gone || !this.costumes) return;
    const passed = this.drewAt ? now - this.drewAt : 16;
    if (this.density !== this.pixels) {
      this.density = this.pixels;
      this.renderer.setPixelRatio(this.density);
    }
    this.advance(Math.min(0.05, passed / 1000));
    const busy = this.tasks.size > 0 || this.bits.busy || this.view.shake > 0.001;
    if (busy) {
      if (this.drewAt) this.adapt(passed);
      this.drewAt = now;
      this.wake();
    } else {
      this.drewAt = 0;
      clearTimeout(this.sharpen);
      this.sharpen = setTimeout(() => this.still(), 150);
    }
  }

  /* Once nothing moves, one picture with every pixel the screen has, however slow the phone. */
  still() {
    const all = Math.min(window.devicePixelRatio || 1, this.small ? 3 : 2);
    if (this.gone || this.waking || !this.costumes || this.density >= all) return;
    this.density = all;
    this.renderer.setPixelRatio(all);
    this.advance(0);
  }

  advance(dt) {
    this.time += dt;
    for (const task of [...this.tasks]) {
      if (!this.tasks.has(task)) continue;
      task.age += dt;
      if (task.age < 0) continue;
      const t = Math.min(1, task.age / task.length);
      task.change(t);
      if (t === 1) {
        this.tasks.delete(task);
        task.resolve();
      }
    }
    this.view.shake *= Math.exp(-dt * 7);
    this.aimCamera();
    this.bits.step(dt, this.camera.quaternion);
    this.renderer.shadowMap.needsUpdate = true;
    this.renderer.render(this.scene, this.camera);
  }

  /* A slow phone gets fewer pixels rather than fewer frames. A phone that saves battery draws 30
     frames a second whatever it is given: when fewer pixels do not help, it gets them back. */
  adapt(passed) {
    if (passed > 200 || this.steady) return;
    this.spent = (this.spent ?? 0) + passed;
    this.counted = (this.counted ?? 0) + 1;
    if (this.counted < 24) return;
    const average = this.spent / this.counted;
    this.spent = this.counted = 0;
    if (average < 26) return;
    if (this.before && average > this.before.average * 0.88) {
      this.pixels = this.before.pixels;
      this.steady = true;
    } else {
      const least = this.small ? 1.25 : 0.85;
      if (this.pixels <= least) return;
      this.before = { average, pixels: this.pixels };
      this.pixels = Math.max(least, this.pixels * 0.78);
    }
    this.sun.shadow.radius = this.pixels < 1.2 ? 1 : 2.5;
    this.resize();
  }

  idle() {
    if (this.calm || document.hidden || this.tasks.size || this.selected || this.carried || !this.costumes || this.manual) return;
    this.moves.fidget(this);
  }
}
