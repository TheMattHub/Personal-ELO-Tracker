/* The choreography. Every kind of piece has its own way to walk (TRAVEL) and to take
   (STRIKES); every set has its own way to break, to feel and to sound.

   All movement goes through stage.animate(). Its promises never settle once a newer position
   arrives, so none of this needs to check whether it is still wanted. */

const { PI, sin, cos, min, max, abs, round, hypot, atan2, random, floor } = Math;
const smooth = (t) => t * t * (3 - 2 * t);
const rush = (t) => t * t * t;
const settle = (t) => 1 - (1 - t) ** 3;
const spring = (t) => 1 + 2.7 * (t - 1) ** 3 + 1.7 * (t - 1) ** 2;
const hill = (t) => 4 * t * (1 - t);
const mix = (a, b, t) => a + (b - a) * t;

/* How much a set gives way: jelly a lot, wood hardly. */
const GIVE = { wood: 0.05, food: 0.13, jelly: 0.34, cubes: 0.1, cards: 0.08 };
const FILES = "abcdefgh";
const spotOf = (square) => ({ x: FILES.indexOf(square[0]) - 3.5, y: 0, z: 4.5 - Number(square[1]) });
const copy = ({ x, y, z }) => ({ x, y, z });

function way(from, to) {
  const x = to.x - from.x;
  const z = to.z - from.z;
  const length = hypot(x, z) || 1;
  return { x: x / length, z: z / length, length };
}

/* --- Poses --------------------------------------------------------------------- */

export function tilt(stage, actor, along, angle, pivot = 0) {
  const { THREE } = stage;
  const length = hypot(along.x, along.z);
  if (length < 1e-4) return actor.body.quaternion.identity();
  actor.body.quaternion.setFromAxisAngle(new THREE.Vector3(along.z / length, 0, -along.x / length), angle);
  const turned = new THREE.Vector3(0, pivot, 0).applyQuaternion(actor.body.quaternion);
  actor.body.position.set(-turned.x, pivot - turned.y, -turned.z);
  return actor.body.quaternion;
}

function squash(actor, amount) {
  actor.body.scale.set(1 + amount * 0.55, 1 - amount, 1 + amount * 0.55);
}

function put(actor, from, to, t, height = 0) {
  actor.root.position.set(mix(from.x, to.x, t), mix(from.y ?? 0, to.y ?? 0, t) + height, mix(from.z, to.z, t));
}

/* The shorter way round. */
export function yaw(stage, actor, target, seconds) {
  const from = actor.mesh.rotation.y;
  const turn = atan2(sin(target - from), cos(target - from));
  return stage.animate("yaw", seconds, (t) => { actor.mesh.rotation.y = from + turn * smooth(t); });
}
/* Models look towards -z. */
const heading = (along) => atan2(-along.x, -along.z);
const toViewer = (stage) => stage.view.turn + PI;

function face(stage, actor, along) {
  if (stage.alive || actor.type === "n") yaw(stage, actor, heading(along), 0.14);
}

/* The base of a fallen piece touches the board with its rim. */
export function lie(stage, actor, t = 1, bounce = 0) {
  const side = { x: actor.root.position.x > 0 ? -1 : 1, z: 0.25 };
  if (stage.kind === "jelly") {
    actor.body.scale.set(1 + 0.5 * t, 1 - 0.62 * t, 1 + 0.5 * t);
    tilt(stage, actor, side, 0.2 * t);
    return;
  }
  const angle = (PI / 2 - 0.09) * t - bounce;
  tilt(stage, actor, side, angle);
  actor.body.position.y = 0.37 * sin(angle);
  actor.mesh.rotation.y = stage.facing(actor);
}

/* --- Small reactions --------------------------------------------------------------- */

function land(stage, actor, force = 1) {
  const give = GIVE[stage.kind] * force;
  const waves = stage.kind === "jelly" ? 2.5 : 1.5;
  return stage.animate("land", 0.16 + give * 1.1, (t) => {
    squash(actor, give * sin(t * PI * waves) * (1 - t) * 1.5);
    if (t === 1) squash(actor, 0);
  });
}

function shiver(stage, actor, seconds = 0.45, strength = 1) {
  const { x, z } = actor.root.position;
  const seed = random() * 6;
  return stage.animate("shiver", seconds, (t) => {
    const amount = 0.035 * strength * (1 - t) * min(1, t * 8);
    actor.root.position.x = x + sin(seed + t * seconds * 75) * amount;
    actor.root.position.z = z + cos(seed + t * seconds * 61) * amount * 0.6;
    if (t === 1) Object.assign(actor.root.position, { x, z });
  });
}

function jump(stage, actor, height, seconds, delay = 0) {
  return stage.animate("jump", seconds, (t) => {
    actor.root.position.y = height * hill(t);
    squash(actor, -GIVE[stage.kind] * 0.5 * hill(t));
    if (t === 1) land(stage, actor, 0.7);
  }, delay);
}

/* A heavy landing makes the neighbours hop. */
function quake(stage, at, except, force = 1) {
  stage.view.shake = max(stage.view.shake, 0.045 * force);
  stage.bits.puff(at, 12, { speed: 1.6 * force, color: dust(stage) });
  for (const actor of stage.actors.values()) {
    const away = hypot(actor.root.position.x - at.x, actor.root.position.z - at.z);
    if (except.includes(actor) || away > 2.3 || actor.fallen) continue;
    jump(stage, actor, 0.2 * force * (1 - away / 2.6), 0.24, away * 0.05);
  }
}

const dust = (stage) => ({ wood: "#f3e2c4", food: "#ffffff", jelly: "#ffffff", cubes: stage.flavour.spark, cards: "#f6e6c4" }[stage.kind]);

/* --- Walking ----------------------------------------------------------------------------- */

const TRAVEL = {
  /* Pawns hop, one hop for each square. */
  async p(stage, actor, from, to) {
    const along = way(from, to);
    face(stage, actor, along);
    const hops = max(1, round(along.length));
    for (let hop = 0; hop < hops; hop += 1) {
      const [a, b] = [hop / hops, (hop + 1) / hops];
      await stage.animate("hop", 0.25, (t) => {
        put(actor, from, to, mix(a, b, t), 0.36 * hill(t));
        squash(actor, -GIVE[stage.kind] * 0.7 * hill(t));
        tilt(stage, actor, along, 0.22 * sin(t * PI * 2) * -1);
      });
      stage.sounds.play("step", { pitch: 1.25 + hop * 0.15 });
      stage.bits.puff({ x: mix(from.x, to.x, b), y: 0, z: mix(from.z, to.z, b) }, 5, { speed: 0.5, size: 0.7, spread: 0.2, color: dust(stage) });
      land(stage, actor);
    }
  },

  /* Knights rear up and leap over everybody. Soft and blocky ones throw in a somersault. */
  async n(stage, actor, from, to, { height = 1.5 } = {}) {
    const along = way(from, to);
    const flips = stage.kind === "jelly" || stage.kind === "cubes";
    face(stage, actor, along);
    stage.sounds.play("rear");
    await stage.animate("rear", 0.17, (t) => {
      tilt(stage, actor, along, -0.42 * settle(t));
      squash(actor, GIVE[stage.kind] * 0.8 * t);
    });
    await stage.animate("leap", 0.44, (t) => {
      put(actor, from, to, t, height * hill(t) * (1 - 0.15 * t));
      squash(actor, -GIVE[stage.kind] * 0.8 * hill(t));
      if (flips) tilt(stage, actor, along, mix(-0.42, PI * 2, smooth(t)), 0.45);
      else tilt(stage, actor, along, mix(-0.42, 0.42, smooth(t)) * (1 - rush(t)), 0.2);
    });
    tilt(stage, actor, along, 0);
    stage.sounds.play("thud");
    quake(stage, to, [actor]);
    land(stage, actor, 1.5);
  },

  /* Bishops lean into a long curve. */
  async b(stage, actor, from, to) {
    const along = way(from, to);
    const sway = min(0.32, along.length * 0.07) * (random() < 0.5 ? 1 : -1);
    face(stage, actor, along);
    stage.sounds.play("glide", { seconds: 0.3 + along.length * 0.035 });
    let shed = 0;
    await stage.animate("glide", 0.32 + along.length * 0.04, (t) => {
      const part = smooth(t);
      put(actor, from, to, part, 0.05 * hill(t));
      actor.root.position.x += -along.z * sway * sin(part * PI);
      actor.root.position.z += along.x * sway * sin(part * PI);
      tilt(stage, actor, { x: along.x - along.z * sway * 3 * cos(part * PI), z: along.z + along.x * sway * 3 * cos(part * PI) }, 0.36 * sin(t * PI));
      if (t - shed > 0.09) {
        shed = t;
        stage.bits.twinkle(actor.root.position, 2, { spread: 0.15, rise: 0.35, life: 0.5, size: 0.8 });
      }
    });
    stage.sounds.play("step");
    land(stage, actor);
  },

  /* Rooks are furniture: hard to start, harder to stop. */
  async r(stage, actor, from, to, { stop = true } = {}) {
    const along = way(from, to);
    face(stage, actor, along);
    await stage.animate("brace", 0.13, (t) => tilt(stage, actor, along, -0.17 * settle(t)));
    stage.sounds.play("slide", { seconds: 0.22 + along.length * 0.035 });
    let shed = 0;
    await stage.animate("slide", 0.22 + along.length * 0.035, (t) => {
      put(actor, from, to, t * t * (1.9 - 0.9 * t));
      tilt(stage, actor, along, mix(-0.17, -0.08, t) + 0.02 * sin(t * 40));
      if (t - shed > 0.1) {
        shed = t;
        stage.bits.puff({ x: actor.root.position.x - along.x * 0.3, y: 0, z: actor.root.position.z - along.z * 0.3 }, 3, { spread: 0.12, speed: 0.5, color: dust(stage) });
      }
    });
    if (!stop) return;
    stage.sounds.play("thud", { pitch: 0.8 });
    stage.view.shake = max(stage.view.shake, 0.025);
    stage.animate("brake", 0.34, (t) => tilt(stage, actor, along, 0.2 * sin(t * PI * 2) * (1 - t)));
    land(stage, actor);
  },

  /* Queens do not walk. They waltz. */
  async q(stage, actor, from, to) {
    const along = way(from, to);
    const start = actor.mesh.rotation.y;
    const target = stage.facing(actor);
    const turns = PI * 2 * max(1, round(along.length / 3)) + atan2(sin(target - start), cos(target - start));
    stage.sounds.play("waltz", { seconds: 0.4 + along.length * 0.04 });
    let shed = 0;
    await stage.animate("waltz", 0.4 + along.length * 0.045, (t) => {
      const part = smooth(t);
      put(actor, from, to, part, 0.2 * sin(t * PI) ** 0.6);
      actor.mesh.rotation.y = start + turns * part;
      tilt(stage, actor, along, 0.13 * sin(t * PI));
      if (t - shed > 0.05) {
        shed = t;
        stage.bits.twinkle(actor.root.position, 3, { spread: 0.32, rise: 0.6, life: 0.8 });
      }
    });
    stage.sounds.play("step", { pitch: 1.1 });
    land(stage, actor);
  },

  /* Kings waddle, and take their time. */
  async k(stage, actor, from, to) {
    const along = way(from, to);
    const side = { x: -along.z, z: along.x };
    const steps = max(2, round(along.length * 2));
    face(stage, actor, along);
    let heard = 0;
    await stage.animate("waddle", 0.23 * steps, (t) => {
      const foot = t * steps;
      put(actor, from, to, t, 0.05 * abs(sin(foot * PI)));
      tilt(stage, actor, side, 0.17 * sin(foot * PI));
      if (floor(foot) > heard) {
        heard = floor(foot);
        stage.sounds.play("step", { pitch: 0.7 + 0.1 * (heard % 2) });
      }
    });
    land(stage, actor);
  },
};

/* --- Falling apart -------------------------------------------------------------------------- */

/* Pieces break into what they are made of: bits start where the piece was, in its colours. */
function shatter(stage, victim, push = { x: 0, z: 0 }, force = 1) {
  const { THREE, bits, kind } = stage;
  const count = { wood: 26, food: 34, jelly: 26, cubes: 90, cards: 30 }[kind];
  const size = { wood: 1, food: 1, jelly: 1.15, cubes: 0.85, cards: 1.1 }[kind];
  const { position, color } = victim.mesh.geometry.attributes;
  victim.mesh.updateWorldMatrix(true, false);
  const point = new THREE.Vector3();
  const tone = new THREE.Color();
  for (let i = 0; i < count; i += 1) {
    const vertex = floor(random() ** 2 * position.count); // The body comes first, the eyes last.
    point.fromBufferAttribute(position, vertex).applyMatrix4(victim.mesh.matrixWorld);
    tone.setRGB(color.getX(vertex), color.getY(vertex), color.getZ(vertex));
    const away = way(victim.root.position, point);
    const out = (0.5 + random() * 1.3) * force;
    bits.chip(point, { x: away.x * out + push.x * 2.2 * random(), y: (0.8 + random() * 2.6) * force, z: away.z * out + push.z * 2.2 * random() }, kind === "cards" ? "#ffffff" : tone.getHex(), size, { cubes: 1.5, cards: 2 }[kind] ?? 1.2);
  }
  const at = copy(victim.root.position);
  if (kind === "wood") bits.puff(at, 9, { color: "#f0dcb6" });
  if (kind === "food") splat(stage, victim, at);
  if (kind === "jelly") soul(stage, victim, at);
  if (kind === "cubes") ripple(stage, at, stage.flavour.spark);
  if (kind === "cards") trump(stage, at);
  victim.root.visible = false;
  stage.sounds.play("break");
  stage.buzz(35);
}

/* The suit that took the trick shows itself. */
const TRUMPS = { coppe: "#d8322b", spade: "#e8f4ff", denari: "#ffc93c", bastoni: "#7fd04a" };
function trump(stage, at) {
  const { taker } = stage;
  const suit = taker && stage.costumes[taker.color].suit;
  if (!suit) return;
  stage.sounds.play(suit, { delay: 0.05 });
  stage.bits.twinkle({ ...at, y: 0.3 }, 22, { spread: 0.2, speed: 2.6, rise: 1.8, life: 0.8, size: 1.3, color: TRUMPS[suit] });
}

/* A flat shape on the board that fades. */
function decal(stage, at, texture, color, additive = false) {
  const { THREE } = stage;
  const material = new THREE.MeshBasicMaterial({ map: texture, color, transparent: true, depthWrite: false, ...(additive ? { blending: THREE.AdditiveBlending } : {}) });
  const mesh = new THREE.Mesh(stage.markShape, material);
  mesh.shared = true;
  mesh.rotation.set(-PI / 2, 0, random() * 6);
  mesh.position.set(at.x, 0.022, at.z);
  mesh.renderOrder = 12;
  return stage.extra(mesh);
}

function splat(stage, victim, at) {
  stage.splatPicture ??= (() => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 128;
    const context = canvas.getContext("2d");
    context.fillStyle = "#fff";
    const drop = (x, y, r) => { context.beginPath(); context.arc(x, y, r, 0, 7); context.fill(); };
    drop(64, 64, 30);
    for (let i = 0; i < 11; i += 1) {
      const turn = (i / 11) * PI * 2 + (i % 3) * 0.2;
      const far = 30 + ((i * 7) % 5) * 6;
      drop(64 + cos(turn) * far * 0.75, 64 + sin(turn) * far * 0.75, 9 - (i % 3) * 1.5);
      drop(64 + cos(turn) * far, 64 + sin(turn) * far, 5.5 - (i % 4));
    }
    return new stage.THREE.CanvasTexture(canvas);
  })();
  const { color } = victim.mesh.geometry.attributes;
  const middle = floor(color.count * 0.5);
  const tone = new stage.THREE.Color(color.getX(middle), color.getY(middle), color.getZ(middle));
  const mesh = decal(stage, at, stage.splatPicture, tone);
  stage.animate("splat", 0.16, (t) => mesh.scale.setScalar(0.3 + 1.1 * settle(t)));
  stage.animate("fade", 0.9, (t) => {
    mesh.material.opacity = 0.85 * (1 - t);
    if (t === 1) stage.dropExtra(mesh);
  }, 0.7);
}

/* What is left of a jelly floats away. */
function soul(stage, victim, at) {
  const { THREE } = stage;
  const group = new THREE.Group();
  const ghost = new THREE.Mesh(victim.mesh.geometry, new THREE.MeshBasicMaterial({ color: "#ffffff", transparent: true, opacity: 0.55, depthWrite: false }));
  ghost.shared = true;
  const halo = new THREE.Mesh(stage.markShape, new THREE.MeshBasicMaterial({ map: stage.pictures.ring, color: "#ffe27a", transparent: true, depthWrite: false }));
  halo.shared = true;
  halo.rotation.x = -PI / 2;
  halo.scale.setScalar(0.42);
  halo.position.y = victim.height + 0.14;
  ghost.scale.copy(victim.mesh.scale);
  group.add(ghost, halo);
  stage.extra(group);
  stage.animate("soul", 1.35, (t) => {
    group.position.set(at.x + 0.12 * sin(t * 9), 0.2 + 2 * settle(t), at.z);
    group.rotation.y = toViewer(stage) + 0.4 * sin(t * 7);
    group.scale.setScalar(0.72 * (t < 0.15 ? settle(t / 0.15) : 1));
    ghost.material.opacity = 0.55 * (1 - t);
    halo.material.opacity = 1 - t;
    if (t === 1) stage.dropExtra(group);
  });
}

function ripple(stage, at, color, size = 2.6) {
  const mesh = decal(stage, at, stage.pictures[stage.kind === "cubes" ? "frame" : "ring"], color, true);
  if (stage.kind === "cubes") mesh.rotation.z = 0;
  stage.animate("ripple", 0.5, (t) => {
    mesh.scale.setScalar(0.4 + size * settle(t));
    mesh.material.opacity = 1 - t;
    if (t === 1) stage.dropExtra(mesh);
  });
}

/* --- Taking ------------------------------------------------------------------------------------- */

/* Thrown through the air, turning over. */
async function thrown(stage, victim, along, { far = 1.3, height = 0.9, seconds = 0.42, turns = 1 } = {}) {
  const from = copy(victim.root.position);
  const to = { x: from.x + along.x * far, y: 0, z: from.z + along.z * far };
  await stage.animate("thrown", seconds, (t) => {
    put(victim, from, to, t, height * hill(t) + 0.25 * t);
    tilt(stage, victim, along, turns * PI * 1.6 * t, 0.4);
  });
  shatter(stage, victim, { x: along.x * 0.5, z: along.z * 0.5 }, 1);
}

const STRIKES = {
  /* Headbutt. */
  async p(stage, actor, victim, from, to) {
    const at = copy(victim.root.position);
    const along = way(from, at);
    const near = { x: at.x - along.x * 0.52, y: 0, z: at.z - along.z * 0.52 };
    face(stage, actor, along);
    shiver(stage, victim, 0.25, 0.8);
    await stage.animate("crouch", 0.18, (t) => {
      tilt(stage, actor, along, -0.4 * settle(t));
      squash(actor, GIVE[stage.kind] * t);
    });
    await stage.animate("butt", 0.11, (t) => {
      put(actor, from, near, rush(t), 0.16 * hill(t));
      tilt(stage, actor, along, mix(-0.4, 0.75, t));
      squash(actor, 0);
    });
    hit(stage, victim, along);
    thrown(stage, victim, along);
    stage.animate("up", 0.2, (t) => tilt(stage, actor, along, 0.75 * (1 - settle(t))));
    await stage.wait(0.16);
    await TRAVEL.p(stage, actor, near, to);
  },

  /* Lands on it. */
  async n(stage, actor, victim, from, to) {
    const at = copy(victim.root.position);
    stage.wait(0.42).then(() => shiver(stage, victim, 0.2, 1.4));
    stage.wait(0.52).then(() => stage.animate("flat", 0.09, (t) => {
      victim.body.scale.set(1 + 0.8 * t, 1 - 0.93 * t, 1 + 0.8 * t);
    }));
    await TRAVEL.n(stage, actor, from, to, { height: 2.1 });
    hit(stage, victim, { x: 0, z: 0 }, 1.3);
    shatter(stage, victim, { x: 0, z: 0 }, 1.25);
    ripple(stage, at, stage.flavour.spark, 2.2);
  },

  /* One clean cut in passing. */
  async b(stage, actor, victim, from, to) {
    const along = way(from, victim.root.position);
    const travel = TRAVEL.b(stage, actor, from, to);
    await stage.wait((0.32 + along.length * 0.04) * 0.62);
    slash(stage, victim, along);
    slice(stage, victim, along);
    stage.sounds.play("slash");
    stage.buzz(20);
    await travel;
  },

  /* Straight through, and off the board with it. */
  async r(stage, actor, victim, from, to) {
    const at = copy(victim.root.position);
    const along = way(from, at);
    const near = { x: at.x - along.x * 0.55, y: 0, z: at.z - along.z * 0.55 };
    stage.wait(0.16).then(() => shiver(stage, victim, 0.25, 1));
    await TRAVEL.r(stage, actor, from, near, { stop: false });
    hit(stage, victim, along, 1.5);
    stage.view.shake = 0.07;
    const edge = max(1.6, min(4.6, 5.4 - max(at.x * along.x, at.z * along.z)));
    thrown(stage, victim, along, { far: edge, height: 1.7, seconds: 0.62, turns: 1.6 });
    await stage.animate("through", 0.1, (t) => put(actor, near, to, settle(t)));
    stage.sounds.play("thud", { pitch: 0.7 });
    stage.bits.puff(to, 10, { speed: 1.2, color: dust(stage) });
    stage.animate("brake", 0.36, (t) => tilt(stage, actor, along, 0.26 * sin(t * PI * 2) * (1 - t)));
  },

  /* One dance, and nobody sees the partner again. */
  async q(stage, actor, victim, from, to) {
    const at = copy(victim.root.position);
    const along = way(from, at);
    const near = { x: at.x - along.x * 0.72, y: 0, z: at.z - along.z * 0.72 };
    if (along.length > 1.05) await TRAVEL.q(stage, actor, from, near);
    const start = actor.mesh.rotation.y;
    const partner = victim.mesh.rotation.y;
    stage.sounds.play("whirl");
    let shed = 0;
    stage.animate("whirl", 0.52, (t) => { actor.mesh.rotation.y = start + PI * 4 * smooth(t); });
    await stage.animate("lifted", 0.52, (t) => {
      const round_ = t * PI * 5;
      victim.root.position.set(at.x + 0.22 * sin(round_) * t, 1.35 * smooth(t), at.z + 0.22 * cos(round_) * t);
      victim.mesh.rotation.y = partner + PI * 9 * t * t;
      victim.body.scale.setScalar(1 - 0.72 * rush(t));
      if (t - shed > 0.06) {
        shed = t;
        stage.bits.twinkle({ x: at.x + 0.4 * sin(round_), y: 1.3 * t, z: at.z + 0.4 * cos(round_) }, 2, { spread: 0.08, rise: 0.5, speed: 0.2 });
      }
    });
    stage.bits.twinkle(victim.root.position, 16, { spread: 0.1, rise: 0.4, speed: 2.6, life: 0.7, size: 1.3 });
    hit(stage, victim, { x: 0, z: 0 }, 0.7);
    shatter(stage, victim, { x: 0, z: 0 }, 0.8);
    await TRAVEL.q(stage, actor, near, to);
  },

  /* Uses his head, like a hammer. */
  async k(stage, actor, victim, from, to) {
    const at = copy(victim.root.position);
    const along = way(from, at);
    const near = { x: at.x - along.x * 0.62, y: 0, z: at.z - along.z * 0.62 };
    face(stage, actor, along);
    await stage.animate("shuffle", 0.16, (t) => put(actor, from, near, smooth(t), 0.08 * hill(t)));
    for (const low of [0.5, 0.94]) {
      await stage.animate("raise", 0.15, (t) => {
        tilt(stage, actor, along, -0.38 * settle(t));
        actor.root.position.y = 0.18 * settle(t);
      });
      const before = victim.body.scale.y;
      await stage.animate("bonk", 0.08, (t) => {
        tilt(stage, actor, along, mix(-0.38, 0.72, t));
        actor.root.position.y = 0.18 * (1 - t);
      });
      stage.sounds.play("bonk", { pitch: low > 0.6 ? 0.8 : 1 });
      stage.view.shake = 0.05;
      stage.bits.twinkle({ x: at.x, y: victim.height * before, z: at.z }, 7, { spread: 0.12, rise: 0.8, speed: 1.6, life: 0.4 });
      stage.animate("driven", 0.07, (t) => {
        const flat = mix(1 - before, low, t);
        victim.body.scale.set(1 + flat * 0.45, 1 - flat, 1 + flat * 0.45);
      });
    }
    shatter(stage, victim, { x: 0, z: 0 }, 0.9);
    await stage.animate("up", 0.14, (t) => tilt(stage, actor, along, 0.72 * (1 - settle(t))));
    await TRAVEL.k(stage, actor, near, to);
  },
};

function hit(stage, victim, along, force = 1) {
  const at = victim.root.position;
  stage.view.shake = max(stage.view.shake, 0.035 * force);
  stage.sounds.play("hit", { pitch: 1.2 - force * 0.2 });
  stage.bits.twinkle({ x: at.x - along.x * 0.25, y: 0.35, z: at.z - along.z * 0.25 }, 9, { spread: 0.06, rise: 0.9, speed: 2.4, life: 0.35, size: 1.2 });
}

/* A bright crescent, and two halves that slide apart. */
function slash(stage, victim, along) {
  const { THREE } = stage;
  const points = [];
  for (let i = 0; i <= 14; i += 1) {
    const turn = mix(-1.2, 1.2, i / 14);
    const width = 0.11 * sin((i / 14) * PI);
    for (const radius of [0.85 - width, 0.85]) points.push(sin(turn) * radius, cos(turn) * radius - 0.6, 0);
  }
  const index = [];
  for (let i = 0; i < 14; i += 1) index.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 1, i * 2 + 3, i * 2 + 2);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(new Float32Array(points), 3));
  geometry.setIndex(index);
  const arc = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ color: "#ffffff", transparent: true, side: THREE.DoubleSide, depthTest: false, toneMapped: false }));
  arc.position.copy(victim.root.position);
  arc.position.y = victim.height * 0.5;
  arc.quaternion.copy(stage.camera.quaternion);
  arc.renderOrder = 20;
  stage.extra(arc);
  const side = along.x * cos(stage.view.turn) - along.z * sin(stage.view.turn) < 0 ? -1 : 1;
  const start = arc.quaternion.clone();
  const spin = new THREE.Quaternion();
  const axis = new THREE.Vector3(0, 0, 1);
  stage.animate("slash", 0.24, (t) => {
    arc.quaternion.copy(start).multiply(spin.setFromAxisAngle(axis, side * mix(1.1, -1.3, settle(t))));
    arc.material.opacity = 1 - rush(t);
    if (t === 1) stage.dropExtra(arc);
  });
}

function slice(stage, victim, along) {
  const { THREE } = stage;
  const { surface } = stage.costumes[victim.color];
  const across = { x: -along.z, z: along.x };
  const middle = victim.height * 0.48;
  victim.root.updateWorldMatrix(true, true);
  victim.root.visible = false;
  const halves = [1, -1].map((side) => {
    const flat = new THREE.Plane(new THREE.Vector3(across.x * 0.55, 1, across.z * 0.55).normalize().multiplyScalar(side), 0);
    flat.constant = -side * middle * flat.normal.y * side;
    const plane = new THREE.Plane();
    const mesh = new THREE.Mesh(victim.mesh.geometry, stage.models.material(THREE, { ...surface, side: THREE.DoubleSide, clippingPlanes: [plane], clipShadows: true }));
    mesh.shared = true;
    mesh.castShadow = true;
    mesh.rotation.y = victim.mesh.rotation.y;
    mesh.scale.copy(victim.mesh.scale);
    const holder = new THREE.Group();
    holder.add(mesh);
    holder.position.copy(victim.root.position);
    stage.extra(holder);
    return { side, flat, plane, holder };
  });
  const from = copy(victim.root.position);
  const update = () => {
    for (const { flat, plane, holder } of halves) {
      holder.updateWorldMatrix(false, false);
      plane.copy(flat).applyMatrix4(holder.matrixWorld);
    }
  };
  update();
  const axis = new THREE.Vector3(along.x, 0, along.z);
  stage.animate("slice", 0.52, (t) => {
    for (const { side, holder } of halves) {
      const slip = settle(t);
      const out = (side > 0 ? 0.72 : -0.62) * slip;
      const fall = side > 0 ? 0.12 * hill(min(1, t * 1.4)) - 0.5 * max(0, t - 0.35) : 0;
      holder.position.set(from.x - across.x * out, max(-middle, fall), from.z - across.z * out);
      holder.quaternion.setFromAxisAngle(axis, side > 0 ? 1.1 * t * t : -0.5 * slip);
    }
    update();
    if (t < 1) return;
    halves.forEach(({ holder }) => stage.dropExtra(holder));
    shatter(stage, victim, across, 0.8);
  });
}

/* --- Whole moves ------------------------------------------------------------------------------------ */

export async function perform(stage, { mover, victim, rook, rookFrom, blast, dropped, duck, move, check, checks, ending, type }) {
  if (duck) holdDuck(stage, duck.from);
  if (dropped) await parachute(stage, dropped);
  else if (blast.length) await detonate(stage, { mover, victim, blast, move });
  else await walkTo(stage, { mover, victim, rook, rookFrom, move, ending, type });
  if (duck) await quack(stage, duck.from);
  if (check && !ending) alarm(stage, stage.actors.get(check), checks);
  if (ending) {
    await stage.wait(0.25);
    finish(stage, ending);
  }
}

/* The duck stays where it was until the piece has moved. */
function holdDuck(stage, from) {
  stage.duck.root.visible = Boolean(from);
  if (from) Object.assign(stage.duck.root.position, spotOf(from));
}

/* It takes off, flaps, and sits down where it annoys most. */
export async function quack(stage, from) {
  const { duck } = stage;
  const to = spotOf(duck.square);
  duck.root.visible = true;
  if (!from) {
    duck.root.position.y = 6;
    await stage.animate("dive", 0.45, (t) => { duck.root.position.y = 6 * (1 - t * t); });
  } else {
    const start = spotOf(from);
    const along = way(start, to);
    const turn = heading(along);
    let flaps = 0;
    stage.sounds.play("quack");
    await stage.animate("flap", 0.42 + along.length * 0.05, (t) => {
      put(duck, start, to, smooth(t), 0.75 * hill(t));
      duck.heading = t < 0.85 ? turn : null;
      tilt(stage, duck, along, 0.3 * sin(t * PI * 2));
      duck.body.scale.set(1 + 0.12 * sin(t * 40), 1 - 0.08 * sin(t * 40), 1);
      if (t - flaps < 0.2) return;
      flaps = t;
      stage.bits.puff(duck.root.position, 2, { color: "#fff3a8", size: 0.6, speed: 0.4 });
    });
  }
  duck.body.quaternion.identity();
  duck.body.position.set(0, 0, 0);
  stage.sounds.play("quack", { pitch: 1.25 });
  stage.bits.puff(to, 8, { color: "#fff3a8", speed: 0.9 });
  await stage.animate("squeak", 0.42, (t) => {
    const flat = 0.42 * sin(t * PI * 3) * (1 - t);
    duck.body.scale.set(1 + flat * 0.5, 1 - flat, 1 + flat * 0.5);
  });
}

/* Reinforcements from the pocket. */
async function parachute(stage, actor) {
  const { THREE } = stage;
  const canvas = document.createElement("canvas");
  canvas.width = 128;
  canvas.height = 16;
  const context = canvas.getContext("2d");
  for (let i = 0; i < 8; i += 1) {
    context.fillStyle = i % 2 ? "#fff6e0" : actor.color === "w" ? "#e5484d" : "#3565c9";
    context.fillRect(i * 16, 0, 16, 16);
  }
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace;
  const canopy = new THREE.Mesh(new THREE.SphereGeometry(0.62, 24, 8, 0, PI * 2, 0, PI * 0.42), new THREE.MeshStandardMaterial({ map, side: THREE.DoubleSide, roughness: 0.8 }));
  canopy.castShadow = true;
  const cords = new THREE.Mesh(new THREE.CylinderGeometry(0.6, 0.02, 0.6, 8, 1, true), new THREE.MeshBasicMaterial({ color: "#fff6e0", wireframe: true }));
  cords.position.y = -0.15;
  const chute = new THREE.Group();
  chute.add(canopy, cords);
  stage.extra(chute);
  const { x, z } = spotOf(actor.square);
  stage.sounds.play("chute");
  await stage.animate("chute", 0.85, (t) => {
    const sway = sin(t * PI * 3) * 0.22 * (1 - t);
    actor.root.position.set(x + sway, 3.4 * (1 - t) ** 1.2, z);
    tilt(stage, actor, { x: 1, z: 0 }, -sway * 0.9);
    chute.position.set(x + sway * 1.6, actor.root.position.y + actor.height + 0.5, z);
    chute.scale.setScalar(spring(min(1, t * 4)));
  });
  actor.root.position.set(x, 0, z);
  tilt(stage, actor, { x: 1, z: 0 }, 0);
  stage.sounds.play("thud");
  quake(stage, actor.root.position, [actor], 0.7);
  land(stage, actor, 1.4);
  stage.animate("collapse", 0.45, (t) => {
    chute.position.y = mix(actor.height + 0.5, 0.12, rush(t));
    chute.scale.set(1 + t * 0.5, max(0.02, 1 - t), 1 + t * 0.5);
    if (t < 1) return;
    map.dispose();
    stage.dropExtra(chute);
  });
}

/* Atomic: the piece gets there, and then nobody is there any more. */
async function detonate(stage, { mover, victim, blast, move }) {
  const to = spotOf(move.to);
  const from = copy(mover.dropped ?? mover.root.position);
  if (victim) stage.extra(victim.root, false);
  if (mover.dropped) {
    mover.dropped = null;
    put(mover, from, to, 1);
  } else {
    lean(stage, to);
    face(stage, mover, way(from, to));
    stage.sounds.play("fuse");
    for (const actor of blast) if (actor !== mover) shiver(stage, actor, 0.6, 1.5);
    if (victim) shiver(stage, victim, 0.6, 1.8);
    await stage.animate("charge", 0.5, (t) => {
      put(mover, from, to, rush(t), 0.7 * hill(t));
      squash(mover, -0.12 * hill(t));
    });
  }
  stage.taker = null;
  boom(stage, to);
  const everyone = [...new Set([...(victim ? [victim] : []), ...blast])];
  for (const actor of everyone) {
    const away = way(to, actor.root.position);
    const near = away.length < 0.2;
    if (near) shatter(stage, actor, { x: 0, z: 0 }, 1.6);
    else thrown(stage, actor, away, { far: 1.6, height: 2, seconds: 0.5, turns: 1.5 });
  }
  await stage.wait(0.7);
}

function boom(stage, at) {
  const { THREE, bits } = stage;
  stage.sounds.play("boom");
  stage.buzz([80, 30, 120]);
  stage.view.shake = 0.16;
  const ball = new THREE.Mesh(new THREE.SphereGeometry(0.6, 24, 16), new THREE.MeshBasicMaterial({ color: "#fff2b0", transparent: true, depthWrite: false, toneMapped: false }));
  ball.position.set(at.x, 0.35, at.z);
  stage.extra(ball);
  const [hot, cold] = [new THREE.Color("#fff2b0"), new THREE.Color("#ff4a12")];
  stage.animate("fireball", 0.42, (t) => {
    ball.scale.setScalar(0.4 + 2.3 * settle(t));
    ball.material.color.lerpColors(hot, cold, t);
    ball.material.opacity = (1 - t) ** 1.4;
    if (t === 1) stage.dropExtra(ball);
  });
  ripple(stage, at, "#ff9a3c", 4.4);
  bits.twinkle({ ...at, y: 0.4 }, 46, { spread: 0.3, speed: 6, rise: 3.4, life: 0.8, size: 1.7, color: "#ffb03c" });
  bits.puff({ ...at, y: 0.2 }, 16, { spread: 0.5, speed: 2.6, size: 2.2, color: "#5a4a44" });
  stage.wait(0.12).then(() => bits.puff({ ...at, y: 0.9 }, 12, { spread: 0.3, speed: 0.9, size: 2.4, color: "#8a7a70" }));
  const scorch = decal(stage, at, bits.disc, "#1c1210");
  scorch.scale.setScalar(2.9);
  stage.animate("scorch", 2.4, (t) => {
    scorch.material.opacity = 0.75 * (1 - t * t);
    if (t === 1) stage.dropExtra(scorch);
  });
  for (const actor of stage.actors.values()) {
    const away = hypot(actor.root.position.x - at.x, actor.root.position.z - at.z);
    if (away < 3.4) jump(stage, actor, 0.42 * (1 - away / 3.8), 0.3, away * 0.05);
  }
}

async function walkTo(stage, { mover, victim, rook, rookFrom, move, ending, type }) {
  const to = spotOf(move.to);
  const from = copy(mover.dropped ?? mover.root.position);
  if (victim) stage.extra(victim.root, false);
  stage.taker = mover;
  if (move.promotion) mover.becomes = type;
  if (mover.dropped) {
    /* Put there by hand: nothing left to do but let go. */
    mover.dropped = null;
    if (victim) {
      const along = way(spotOf(move.from), victim.root.position);
      thrown(stage, victim, along);
      hit(stage, victim, along);
    }
    await stage.animate("drop", 0.11, (t) => put(mover, from, to, rush(t)));
    stage.sounds.play(mover.type === "r" || mover.type === "n" ? "thud" : "step");
    stage.bits.puff(to, 7, { color: dust(stage), speed: 0.8 });
    land(stage, mover, 1.2);
  } else if (victim) {
    lean(stage, victim.root.position);
    await STRIKES[mover.type](stage, mover, victim, from, to);
  }
  else {
    const walk = TRAVEL[mover.type](stage, mover, from, to);
    if (rook) {
      const [start, end] = [spotOf(rookFrom), spotOf(rook.square)];
      put(rook, start, start, 0);
      await stage.wait(0.2);
      await castle(stage, rook, start, end);
    }
    await walk;
  }
  if (rook && !rook.root.position.equals(spotOf(rook.square))) await castle(stage, rook, spotOf(rookFrom), spotOf(rook.square));
  if (move.promotion) await promote(stage, mover, type);
  /* The queen is the ace, and people like to announce that. */
  if (stage.kind === "cards" && !ending && ((victim && mover.type === "q") || move.promotion === "q")) shout(stage, mover, "Asso!");
  home(stage, mover);
}

/* The camera leans in a little to see it happen. */
function lean(stage, at) {
  if (stage.pace < 1) return;
  stage.view.focus.set(at.x, 0, at.z);
  stage.animate("lean", 1.5, (t) => { stage.view.near = 0.2 * sin(PI * t ** 0.7) ** 2; });
}

/* The rook jumps over its king. */
async function castle(stage, rook, from, to) {
  await stage.animate("castle", 0.4, (t) => {
    put(rook, from, to, smooth(t), 1.35 * hill(t));
    tilt(stage, rook, way(from, to), 0.3 * sin(t * PI));
  });
  stage.sounds.play("thud", { pitch: 0.9 });
  quake(stage, to, [rook], 0.5);
  land(stage, rook, 1.3);
}

/* Turn back to the usual pose. */
function home(stage, actor) {
  actor.body.quaternion.identity();
  actor.body.position.set(0, 0, 0);
  yaw(stage, actor, stage.facing(actor), 0.25);
}

export function glide(stage, actor, from) {
  const to = spotOf(actor.square);
  if (!from) {
    return stage.animate("appear", 0.22, (t) => actor.body.scale.setScalar(max(0.01, spring(t))));
  }
  if (hypot(from.x - to.x, from.z - to.z) < 0.01 && !from.y) return null;
  put(actor, from, to, 0);
  return stage.animate("glide", 0.2, (t) => {
    put(actor, from, to, smooth(t));
    if (t === 1 && !actor.fallen) stage.rest(actor);
  });
}

async function promote(stage, actor, type) {
  const { THREE, bits, flavour } = stage;
  const at = spotOf(actor.square);
  const beam = new THREE.Mesh(
    new THREE.CylinderGeometry(0.42, 0.5, 5, 28, 1, true),
    new THREE.MeshBasicMaterial({ map: beamPicture(stage), color: flavour.spark, transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending }),
  );
  beam.position.set(at.x, 2.5, at.z);
  stage.extra(beam);
  stage.sounds.play("promote");
  const start = actor.mesh.rotation.y;
  let shed = 0;
  const shower = (t) => {
    if (abs(t - shed) < 0.05) return;
    shed = t;
    bits.twinkle(at, 4, { spread: 0.45, rise: 2.4, life: 0.9 });
  };
  await stage.animate("rise", 0.62, (t) => {
    beam.scale.set(settle(t), 1, settle(t));
    beam.material.opacity = 0.85 * settle(t);
    actor.root.position.y = 0.75 * smooth(t);
    actor.mesh.rotation.y = start + PI * 6 * t * t;
    const thin = stage.kind === "jelly" ? 1 + 0.35 * sin(t * 26) * t : 1 - 0.55 * rush(t);
    actor.body.scale.set(thin, stage.kind === "jelly" ? 2 - thin : 1 + 0.2 * t, thin);
    if (stage.kind === "wood" && random() < 0.4) bits.burst(actor.root.position, 1, 0.7);
    shower(t);
  });
  /* The old piece bursts, the new one was inside all along. */
  actor.becomes = null;
  bits.burst({ x: at.x, y: 1, z: at.z }, { wood: 30, food: 36, jelly: 24, cubes: 60, cards: 40 }[stage.kind], 1.1);
  bits.twinkle({ x: at.x, y: 1, z: at.z }, 34, { spread: 0.1, speed: 3.2, rise: 0.6, life: 0.8, size: 1.4 });
  stage.wear(actor, type);
  ripple(stage, at, flavour.spark, 3.4);
  stage.buzz([30, 40, 60]);
  const target = stage.facing(actor);
  await stage.animate("reveal", 0.55, (t) => {
    /* Cubes build up in steps, everything else swells. */
    const size = stage.kind === "cubes" ? floor(t * 6 + 0.99) / 6 : spring(t);
    actor.body.scale.set(max(0.05, size), max(0.05, size), max(0.05, size));
    actor.mesh.rotation.y = target - PI * 4 * (1 - settle(t));
    actor.root.position.y = 0.75;
    shower(t);
  });
  await stage.animate("lower", 0.24, (t) => {
    actor.root.position.y = 0.75 * (1 - rush(t));
    beam.material.opacity = 0.85 * (1 - t);
  });
  stage.dropExtra(beam);
  stage.sounds.play("thud");
  quake(stage, at, [actor], 1.1);
  land(stage, actor, 1.4);
}

function beamPicture(stage) {
  if (stage.beam) return stage.beam;
  const canvas = document.createElement("canvas");
  canvas.width = 64;
  canvas.height = 128;
  const context = canvas.getContext("2d");
  const fade = context.createLinearGradient(0, 0, 0, 128);
  fade.addColorStop(0, "rgba(255,255,255,0)");
  fade.addColorStop(1, "rgba(255,255,255,0.75)");
  context.fillStyle = fade;
  context.fillRect(0, 0, 64, 128);
  stage.beam = new stage.THREE.CanvasTexture(canvas);
  return stage.beam;
}

/* --- Events ---------------------------------------------------------------------------------------------- */

/* Check: the king jumps, and everybody can see why. checks counts them, where that matters. */
function alarm(stage, king, checks = 0) {
  if (!king) return;
  if (checks) {
    stage.sounds.play("check");
    stage.buzz([25, 50, 25]);
    jump(stage, king, 0.32, 0.26).then(() => shiver(stage, king, 0.8, 1.2));
    shout(stage, king, `${checks} / 3`);
    return;
  }
  const { THREE } = stage;
  stage.exclaim ??= (() => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 128;
    const context = canvas.getContext("2d");
    context.fillStyle = "#fff";
    context.beginPath();
    context.arc(64, 56, 46, 0, 7);
    context.moveTo(44, 90);
    context.lineTo(64, 124);
    context.lineTo(84, 90);
    context.fill();
    context.fillStyle = "#d62828";
    context.font = "900 78px system-ui, sans-serif";
    context.textAlign = "center";
    context.textBaseline = "middle";
    context.fillText("!", 64, 60);
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    return texture;
  })();
  const bubble = new THREE.Mesh(stage.markShape, new THREE.MeshBasicMaterial({ map: stage.exclaim, transparent: true, depthTest: false, toneMapped: false }));
  bubble.shared = true;
  bubble.renderOrder = 21;
  stage.extra(bubble);
  stage.sounds.play("check");
  stage.buzz([25, 50, 25]);
  jump(stage, king, 0.32, 0.26).then(() => shiver(stage, king, 0.8, 1.2));
  stage.animate("bubble", 1.5, (t) => {
    const size = 0.62 * (t < 0.14 ? spring(t / 0.14) : t > 0.88 ? 1 - (t - 0.88) / 0.12 : 1 + 0.05 * sin(t * 40));
    bubble.position.set(king.root.position.x, king.height + 0.36, king.root.position.z);
    bubble.quaternion.copy(stage.camera.quaternion);
    bubble.scale.setScalar(max(0.01, size));
    if (t === 1) stage.dropExtra(bubble);
  });
}

/* A speech bubble with a word everybody at an Italian card table knows. */
function shout(stage, actor, word) {
  const { THREE } = stage;
  const canvas = document.createElement("canvas");
  canvas.width = 384;
  canvas.height = 176;
  const context = canvas.getContext("2d");
  context.fillStyle = "#fff8e6";
  context.strokeStyle = "#b3262b";
  context.lineWidth = 9;
  context.beginPath();
  context.roundRect(8, 8, 368, 118, 56);
  context.stroke();
  context.fill();
  context.beginPath();
  context.moveTo(164, 120);
  context.lineTo(192, 168);
  context.lineTo(222, 120);
  context.fill();
  context.fillStyle = "#b3262b";
  context.font = "76px Caprasimo, Georgia, serif";
  context.textAlign = "center";
  context.textBaseline = "middle";
  context.fillText(word, 192, 70, 330);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const bubble = new THREE.Mesh(stage.markShape, new THREE.MeshBasicMaterial({ map: texture, transparent: true, depthTest: false, toneMapped: false }));
  bubble.shared = true;
  bubble.renderOrder = 22;
  bubble.scale.setScalar(0.01);
  stage.extra(bubble);
  stage.animate("shout", 1.7, (t) => {
    const size = max(0.01, t < 0.12 ? spring(t / 0.12) : t > 0.9 ? 1 - (t - 0.9) / 0.1 : 1);
    /* Words near the edge of the board move inwards, or they would be cut off. */
    const at = actor.root.position;
    bubble.position.set(max(-2.9, min(2.9, at.x)), at.y + actor.height + 0.45, max(-3.35, at.z));
    bubble.quaternion.copy(stage.camera.quaternion);
    bubble.scale.set(2.1 * size, 0.96 * size, 1);
    if (t < 1) return;
    texture.dispose();
    stage.dropExtra(bubble);
  });
}

export async function answer(stage, actors, word) {
  stage.sounds.play("call");
  if (!actors.length) return;
  /* The one closest to the middle speaks for all. */
  const middle = [...actors].sort((a, b) => Math.hypot(a.root.position.x, a.root.position.z) - Math.hypot(b.root.position.x, b.root.position.z))[0];
  shout(stage, middle, word);
  if (stage.calm) return;
  for (const actor of actors) {
    jump(stage, actor, 0.3, 0.34);
    await stage.wait(0.06);
  }
}

const PEACEFUL = ["hill", "race", "all_gone", "stuck_wins"];

/* ending: { winner: "w" | "b" | null, reason }. The camera goes to see the king off. */
export async function finish(stage, { winner, reason }) {
  const kings = [...stage.actors.values()].filter((actor) => actor.type === "k");
  const loser = kings.find((actor) => actor.color !== winner);
  if (winner && (!loser || PEACEFUL.includes(reason))) return celebrate(stage, winner, reason);
  if (!winner) {
    stage.sounds.play("draw");
    if (kings.length !== 2) return;
    const [one, two] = kings;
    kings.forEach((king) => yaw(stage, king, heading(way(king.root.position, (king === one ? two : one).root.position)), 0.35));
    await stage.wait(0.4);
    /* They bow. */
    await Promise.all(kings.map((king) => {
      const along = way(king.root.position, (king === one ? two : one).root.position);
      return stage.animate("bow", 0.9, (t) => tilt(stage, king, along, 0.5 * sin(t * PI)));
    }));
    kings.forEach((king) => home(stage, king));
    return;
  }
  const king = loser;
  const at = king.root.position.clone();
  stage.view.focus.copy(at).setY(0.4);
  king.fallen = true;
  stage.animate("lean", 0.75, (t) => { stage.view.near = smooth(t); });
  stage.sounds.play("doom");
  await stage.wait(0.55);
  await shiver(stage, king, 0.7, 1.6);
  await FALLS[stage.kind](stage, king);
  stage.buzz([60, 60, 120]);
  stage.sounds.play("win");
  await stage.wait(0.45);
  stage.animate("lean", 1.1, (t) => { stage.view.near = 1 - smooth(t); });
  const champion = kings.find((actor) => actor.color === winner);
  if (stage.kind === "cards" && champion) shout(stage, champion, "Scopa!");
  cheer(stage, winner);
  await rain(stage);
}

/* Won without killing anyone, or with nobody left to fall: the king on the hill, the first across the line. */
async function celebrate(stage, winner, reason) {
  const hero = (reason === "hill" || reason === "race") && [...stage.actors.values()].find((actor) => actor.type === "k" && actor.color === winner);
  await stage.wait(reason === "explosion" ? 0.8 : 0.2);
  if (hero) {
    stage.view.focus.copy(hero.root.position).setY(0.4);
    stage.animate("lean", 0.6, (t) => { stage.view.near = smooth(t); });
    await stage.wait(0.5);
    ripple(stage, spotOf(hero.square), stage.flavour.spark, 3.4);
    stage.bits.twinkle({ ...copy(hero.root.position), y: 0.5 }, 40, { spread: 0.3, speed: 2.6, rise: 2.6, life: 1, size: 1.5 });
    if (stage.kind === "cards") shout(stage, hero, "Scopa!");
    const start = hero.mesh.rotation.y;
    stage.animate("victory", 0.8, (t) => { hero.mesh.rotation.y = start + PI * 4 * smooth(t); });
    await jump(stage, hero, 1, 0.45);
    await jump(stage, hero, 0.7, 0.38);
  }
  stage.buzz([60, 60, 120]);
  stage.sounds.play("win");
  if (hero) stage.animate("lean", 1.1, (t) => { stage.view.near = 1 - smooth(t); });
  cheer(stage, reason === "all_gone" || reason === "stuck_wins" ? null : winner);
  await rain(stage);
}

/* Confetti, made of whatever the set is made of. */
async function rain(stage) {
  for (let round_ = 0; round_ < 5; round_ += 1) {
    for (let i = 0; i < 14; i += 1) {
      stage.bits.chip({ x: random() * 9 - 4.5, y: 4 + random() * 1.5, z: random() * 9 - 4.5 }, { x: random() - 0.5, y: 0, z: random() - 0.5 }, stage.bits.pick(), 1.1, 1.9);
    }
    await stage.wait(0.35);
  }
}

const FALLS = {
  /* A house of cards. */
  async cards(stage, king) {
    await stage.animate("sway", 0.7, (t) => tilt(stage, king, { x: 1, z: 0 }, 0.16 * sin(t * PI * 5) * t));
    await topple(stage, king);
    stage.sounds.play("break");
    stage.bits.burst({ ...copy(king.root.position), y: 0.5 }, 44, 1.1, { colors: ["#ffffff"], size: 1.2, up: 1.5, life: 2.4 });
  },
  async wood(stage, king) {
    await stage.animate("sway", 0.7, (t) => tilt(stage, king, { x: 1, z: 0 }, 0.13 * sin(t * PI * 4) * t));
    await topple(stage, king);
    stage.sounds.play("knock", { delay: 0.12 });
  },
  /* The pepper mill goes over, and so does the pepper. */
  async food(stage, king) {
    await topple(stage, king);
    const side = king.root.position.x > 0 ? -1 : 1;
    for (let i = 0; i < 46; i += 1) {
      stage.bits.chip({ x: king.root.position.x + side * 1.1, y: 0.25, z: king.root.position.z + 0.25 }, { x: side * random() * 2.6, y: random() * 1.6, z: (random() - 0.5) * 2 }, random() < 0.7 ? "#2b211c" : "#8a6a4a", 0.45, 2.2);
    }
  },
  /* Melts, with a last bubble. */
  async jelly(stage, king) {
    stage.sounds.play("melt");
    await stage.animate("melt", 0.9, (t) => {
      lie(stage, king, spring(t));
      king.mesh.rotation.y = stage.facing(king) + 0.25 * sin(t * 12) * (1 - t);
    });
    stage.bits.burst({ ...copy(king.root.position), y: 0.4 }, 16, 0.7);
  },
  /* Game over: blinks, then drops. */
  async cubes(stage, king) {
    await stage.animate("blink", 0.6, (t) => { king.root.visible = floor(t * 8) % 2 === 1 || t === 1; });
    await topple(stage, king);
    shed(stage, king);
  },
};

function shed(stage, king) {
  const { x, z } = king.root.position;
  const side = x > 0 ? -1 : 1;
  for (let i = 0; i < 40; i += 1) stage.bits.chip({ x: x + side * random() * 1.3, y: 0.3, z }, { x: (random() - 0.5) * 2, y: 1 + random() * 2.4, z: (random() - 0.5) * 2 }, stage.bits.pick(), 0.8, 1.6);
}

async function topple(stage, king) {
  await stage.animate("topple", 0.42, (t) => lie(stage, king, rush(t)));
  stage.sounds.play("thud", { pitch: 0.55, loudness: 1.6 });
  quake(stage, king.root.position, [king], 1.5);
  await stage.animate("bounce", 0.4, (t) => lie(stage, king, 1, 0.16 * abs(sin(t * PI * 2)) * (1 - t)));
}

/* A wave of small jumps through one side, or through everybody. */
export function cheer(stage, color) {
  for (const actor of stage.actors.values()) {
    if ((color && actor.color !== color) || actor.fallen) continue;
    const { x, z } = actor.root.position;
    const delay = hypot(x + 4, z * 0.5) * 0.06;
    jump(stage, actor, 0.34, 0.3, delay);
    if (!color) continue;
    jump(stage, actor, 0.45, 0.32, delay + 0.7);
    jump(stage, actor, 0.3, 0.3, delay + 1.4);
    if (stage.alive) yaw(stage, actor, toViewer(stage), 0.3);
  }
}

/* A new game: everybody drops in, file by file. */
export function arrive(stage) {
  for (const actor of stage.actors.values()) {
    const { x, z } = actor.root.position;
    const delay = 0.15 + (x + 3.5) * 0.07 + (abs(z) > 3 ? 0 : 0.16) + random() * 0.05;
    actor.root.position.y = 7;
    const spin = (random() - 0.5) * 3;
    const end = actor.mesh.rotation.y;
    stage.animate("arrive", 0.42, (t) => {
      actor.root.position.y = 7 * (1 - t * t);
      actor.mesh.rotation.y = end + spin * (1 - t);
      if (t < 1) return;
      stage.sounds.play("step", { pitch: 0.8 + random() * 0.6, loudness: 0.5 });
      stage.bits.puff(actor.root.position, 3, { size: 0.6, speed: 0.6, color: dust(stage) });
      jump(stage, actor, 0.13, 0.17);
    }, delay);
  }
}

/* --- Between moves ------------------------------------------------------------------------------------------ */

/* The chosen piece perks up. Those it could take have noticed. */
export function pickUp(stage, actor, targets) {
  stage.sounds.play("pick");
  const kind = actor.type;
  if (stage.alive) yaw(stage, actor, toViewer(stage) + (kind === "n" ? 0.5 : 0), 0.22);
  const side = { x: cos(stage.view.turn), z: -sin(stage.view.turn) };
  stage.animate("pick", 0.32, (t) => {
    actor.root.position.y = 0.17 * spring(t);
    squash(actor, -GIVE[stage.kind] * 0.6 * sin(t * PI * 2) * (1 - t));
    tilt(stage, actor, side, 0.13 * sin(t * PI * 3) * (1 - t));
  });
  targets.forEach((square) => {
    const other = stage.actors.get(square);
    if (other) stage.animate("notice", 0.1, () => {}).then(() => shiver(stage, other, 0.55, 1.1));
  });
}

export function putDown(stage, actor) {
  if (actor === stage.carried) return;
  const height = actor.root.position.y;
  yaw(stage, actor, stage.facing(actor), 0.2);
  stage.animate("down", 0.12, (t) => {
    actor.root.position.y = height * (1 - t);
    if (t === 1) land(stage, actor, 0.6);
  });
}

/* Now and then somebody gets bored. */
export async function fidget(stage) {
  const everybody = [...stage.actors.values()].filter((actor) => !actor.fallen);
  const actor = everybody[floor(random() * everybody.length)];
  if (!actor) return;
  const side = { x: cos(stage.view.turn), z: -sin(stage.view.turn) };
  if (stage.alive && random() < 0.6) {
    /* Is anyone thinking up there? */
    await yaw(stage, actor, toViewer(stage), 0.3);
    await stage.animate("tilt", 0.8, (t) => tilt(stage, actor, side, 0.16 * sin(t * PI * 2) * sin(t * PI)));
    await yaw(stage, actor, stage.facing(actor), 0.3);
  } else if (stage.alive) jump(stage, actor, 0.2, 0.26);
  else stage.bits.twinkle({ ...copy(actor.root.position), y: actor.height * 0.8 }, 3, { spread: 0.15, rise: 0.15, speed: 0.1, size: 1.3 });
}
