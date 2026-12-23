/* Everything small that flies: chips and crumbs that bounce, sparks that glow, puffs of dust.
   Each kind is one instanced mesh, so a hundred pieces cost one draw call. */

const SHAPES = {
  wood: (THREE) => new THREE.BoxGeometry(0.05, 0.022, 0.12),
  food: (THREE) => new THREE.SphereGeometry(0.05, 7, 5),
  jelly: (THREE) => new THREE.SphereGeometry(0.07, 10, 8),
  cubes: (THREE) => new THREE.BoxGeometry(0.09, 0.09, 0.09),
  cards: (THREE) => new THREE.BoxGeometry(0.15, 0.006, 0.23),
};
/* Cards sail, everything else drops. */
const GRAVITY = { cards: 4.2 };
const DRAG = { cards: 1.7 };
const BOUNCE = { wood: 0.35, food: 0.25, jelly: 0.62, cubes: 0.45, cards: 0.1 };

class Swarm {
  constructor(THREE, geometry, material, limit) {
    this.mesh = new THREE.InstancedMesh(geometry, material, limit);
    this.mesh.frustumCulled = false;
    this.limit = limit;
    this.matrix = new THREE.Matrix4();
    this.color = new THREE.Color();
    this.spot = new THREE.Vector3();
    this.size = new THREE.Vector3();
    this.turn = new THREE.Quaternion();
    this.axis = new THREE.Vector3();
    this.live = [];
    /* One invisible instance keeps the shader ready, so the first burst does not stutter. */
    this.mesh.setColorAt(0, this.color);
    this.mesh.setMatrixAt(0, this.matrix.makeScale(0, 0, 0));
    this.mesh.count = 1;
  }

  add(bit) {
    if (this.live.length >= this.limit) this.live.shift();
    this.live.push({ age: 0, life: 1, vx: 0, vy: 0, vz: 0, size: 1, spin: 0, angle: 0, ax: Math.random() - 0.5, ay: Math.random() - 0.5, az: Math.random() - 0.5, ...bit });
  }

  clear() {
    this.live = [];
    this.mesh.count = 1;
    this.mesh.setMatrixAt(0, this.matrix.makeScale(0, 0, 0));
    this.mesh.instanceMatrix.needsUpdate = true;
  }

  draw(shape, facing) {
    if (!this.live.length) return this.clear();
    this.live.forEach((bit, index) => {
      const [across, along] = shape(bit);
      if (facing) this.turn.copy(facing);
      else this.turn.setFromAxisAngle(this.axis.set(bit.ax, bit.ay, bit.az).normalize(), bit.angle);
      this.matrix.compose(this.spot.set(bit.x, bit.y, bit.z), this.turn, this.size.set(across, along, across));
      this.mesh.setMatrixAt(index, this.matrix);
      this.mesh.setColorAt(index, this.color.set(bit.color));
    });
    this.mesh.count = this.live.length;
    this.mesh.instanceMatrix.needsUpdate = true;
    this.mesh.instanceColor.needsUpdate = true;
  }
}

function softDisc(THREE) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 64;
  const context = canvas.getContext("2d");
  const fade = context.createRadialGradient(32, 32, 2, 32, 32, 31);
  fade.addColorStop(0, "rgba(255,255,255,1)");
  fade.addColorStop(0.4, "rgba(255,255,255,0.45)");
  fade.addColorStop(1, "rgba(255,255,255,0)");
  context.fillStyle = fade;
  context.fillRect(0, 0, 64, 64);
  return new THREE.CanvasTexture(canvas);
}

function star(THREE) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 64;
  const context = canvas.getContext("2d");
  context.fillStyle = "#fff";
  context.beginPath();
  context.moveTo(32, 1);
  for (const [x, y] of [[63, 32], [32, 63], [1, 32], [32, 1]]) context.quadraticCurveTo(32, 32, x, y);
  context.fill();
  context.beginPath();
  context.arc(32, 32, 9, 0, 7);
  context.fill();
  return new THREE.CanvasTexture(canvas);
}

/* A card seen from a distance: cream, a frame and something colourful in the middle. */
function card(THREE) {
  const canvas = document.createElement("canvas");
  canvas.width = 64;
  canvas.height = 96;
  const context = canvas.getContext("2d");
  context.fillStyle = "#fff8e6";
  context.fillRect(0, 0, 64, 96);
  context.strokeStyle = "#2f7fd0";
  context.lineWidth = 3;
  context.strokeRect(6, 6, 52, 84);
  for (const [y, color] of [[28, "#d8322b"], [68, "#d8322b"], [48, "#f5b93a"]]) {
    context.fillStyle = color;
    context.beginPath();
    context.arc(32, y, 13, 0, 7);
    context.fill();
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

export class Bits {
  constructor(THREE, scene) {
    this.THREE = THREE;
    this.scene = scene;
    this.disc = softDisc(THREE);
    const flat = new THREE.PlaneGeometry(1, 1);
    this.sparks = new Swarm(THREE, flat, new THREE.MeshBasicMaterial({ map: star(THREE), transparent: true, depthWrite: false, toneMapped: false }), 220);
    this.puffs = new Swarm(THREE, flat, new THREE.MeshBasicMaterial({ map: this.disc, transparent: true, depthWrite: false, opacity: 0.4 }), 90);
    scene.add(this.sparks.mesh, this.puffs.mesh);
  }

  /* Another look: other chips and other colours. */
  dress(kind, flavour) {
    if (this.chips) {
      this.scene.remove(this.chips.mesh);
      this.chips.mesh.geometry.dispose();
      this.chips.mesh.material.map?.dispose();
      this.chips.mesh.material.dispose();
      this.chips.mesh.dispose();
    }
    const { THREE } = this;
    const rough = { wood: 0.6, food: 0.6, jelly: 0.12, cubes: 0.4, cards: 0.7 }[kind];
    this.kind = kind;
    this.colors = flavour.bits;
    this.spark = flavour.spark;
    this.chips = new Swarm(THREE, SHAPES[kind](THREE), new THREE.MeshStandardMaterial({ roughness: rough, map: kind === "cards" ? card(THREE) : null }), 260);
    this.chips.mesh.castShadow = true;
    this.scene.add(this.chips.mesh);
  }

  get busy() {
    return this.chips.live.length + this.sparks.live.length + this.puffs.live.length > 0;
  }

  clear() {
    for (const swarm of [this.chips, this.sparks, this.puffs]) swarm.clear();
  }

  pick(list = this.colors) {
    return list[Math.floor(Math.random() * list.length)];
  }

  chip(at, push, color = this.pick(), size = 1, life = 1.2) {
    this.chips.add({ x: at.x, y: at.y, z: at.z, vx: push.x, vy: push.y, vz: push.z, color, size: size * (0.6 + Math.random() * 0.8), life: life * (0.7 + Math.random() * 0.6), spin: (Math.random() - 0.5) * 26 });
  }

  burst(at, count, force = 1, { colors, size = 1, up = 1, push = null, life } = {}) {
    for (let i = 0; i < count; i += 1) {
      const turn = Math.random() * Math.PI * 2;
      const speed = (0.6 + Math.random() * 1.8) * force;
      this.chip(at, { x: Math.cos(turn) * speed + (push?.x ?? 0), y: (1.4 + Math.random() * 2.6) * force * up, z: Math.sin(turn) * speed + (push?.z ?? 0) }, this.pick(colors), size, life);
    }
  }

  twinkle(at, count, { spread = 0.25, rise = 0.8, size = 1, color = this.spark, life = 0.8, speed = 0.5 } = {}) {
    for (let i = 0; i < count; i += 1) {
      const turn = Math.random() * Math.PI * 2;
      const away = Math.sqrt(Math.random()) * spread;
      this.sparks.add({
        x: at.x + Math.cos(turn) * away, y: at.y + Math.random() * 0.2, z: at.z + Math.sin(turn) * away,
        vx: Math.cos(turn) * speed * Math.random(), vy: rise * (0.3 + Math.random()), vz: Math.sin(turn) * speed * Math.random(),
        color, size: size * (0.1 + Math.random() * 0.17), life: life * (0.6 + Math.random() * 0.7),
      });
    }
  }

  puff(at, count, { spread = 0.3, speed = 0.9, size = 1, color = "#ffffff" } = {}) {
    for (let i = 0; i < count; i += 1) {
      const turn = (i / count) * Math.PI * 2 + Math.random() * 0.6;
      this.puffs.add({
        x: at.x + Math.cos(turn) * spread, y: at.y + 0.06, z: at.z + Math.sin(turn) * spread,
        vx: Math.cos(turn) * speed, vy: 0.25 + Math.random() * 0.2, vz: Math.sin(turn) * speed,
        color, size: size * (0.28 + Math.random() * 0.2), life: 0.45 + Math.random() * 0.3,
      });
    }
  }

  step(dt, facing) {
    const bounce = BOUNCE[this.kind];
    for (const swarm of [this.chips, this.sparks, this.puffs]) {
      swarm.live = swarm.live.filter((bit) => (bit.age += dt) < bit.life);
      const chips = swarm === this.chips;
      const drag = Math.exp(-dt * (chips ? DRAG[this.kind] ?? 0.6 : 3));
      for (const bit of swarm.live) {
        if (chips) bit.vy -= (GRAVITY[this.kind] ?? 11) * dt;
        else if (swarm === this.sparks) bit.vy -= 0.4 * dt;
        bit.x += bit.vx * dt;
        bit.y += bit.vy * dt;
        bit.z += bit.vz * dt;
        bit.vx *= drag;
        bit.vz *= drag;
        bit.angle += bit.spin * dt;
        const floor = Math.abs(bit.x) < 4.5 && Math.abs(bit.z) < 4.5 ? 0.03 : -0.3;
        if (chips && bit.y < floor && bit.vy < 0) {
          bit.y = floor;
          bit.vy *= -bounce;
          bit.vx *= 0.6;
          bit.vz *= 0.6;
          bit.spin *= 0.5;
        }
      }
    }
    this.chips.draw((bit) => {
      const size = bit.size * Math.min(1, (1 - bit.age / bit.life) * 4);
      return [size, size];
    });
    this.sparks.draw((bit) => {
      const size = bit.size * Math.sin(Math.PI * Math.min(1, 0.15 + bit.age / bit.life)) * 1.6;
      return [size, size];
    }, facing);
    this.puffs.draw((bit) => {
      const t = bit.age / bit.life;
      const size = bit.size * (0.5 + t * 1.2) * (1 - t ** 3);
      return [size, size];
    }, facing);
  }
}
