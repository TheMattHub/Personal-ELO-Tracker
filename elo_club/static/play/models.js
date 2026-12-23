/* Reads the piece sets that assets/pieces/build.py writes, and paints them.

   A set is a zipped file: a JSON header, then for each piece the columns of its vertices as
   differences to the vertex before. Every vertex has a slot, and a look says what colour
   and finish each slot has, so one file serves all the flavours of a set. */

export async function loadSet(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`No pieces at ${url}`);
  const unzipped = response.body.pipeThrough(new DecompressionStream("gzip"));
  const data = await new Response(unzipped).arrayBuffer();
  const start = 4 + new DataView(data).getUint32(0, true);
  const header = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 4, start - 4)));
  const pieces = {};
  for (const [type, { offset, vertices, indices }] of Object.entries(header)) {
    let at = start + offset;
    const column = (Kind, count) => {
      const values = new Kind(data.slice(at, at + count * Kind.BYTES_PER_ELEMENT));
      at += count * Kind.BYTES_PER_ELEMENT;
      for (let i = 1; i < count; i += 1) values[i] += values[i - 1];
      return values;
    };
    const weave = (Kind, scale) => {
      const columns = [column(Kind, vertices), column(Kind, vertices), column(Kind, vertices)];
      const values = new Float32Array(vertices * 3);
      columns.forEach((one, axis) => one.forEach((value, i) => { values[i * 3 + axis] = value / scale; }));
      return values;
    };
    const position = weave(Int16Array, 8192);
    const normal = weave(Int8Array, 127);
    const slot = column(Uint8Array, vertices);
    const shade = column(Uint8Array, vertices);
    at += vertices % 2; // Padding: the columns so far take 11 bytes for each vertex.
    pieces[type] = { position, normal, slot, shade, index: column(Uint16Array, indices) };
  }
  return pieces;
}

/* paint: a list of [colour, roughness, metalness, glow, pattern], one for each slot. */
export function dress(THREE, piece, paint) {
  const count = piece.slot.length;
  const colors = new Float32Array(count * 3);
  const finish = new Uint8Array(count * 4);
  const mixed = paint.map(([color]) => new THREE.Color(color));
  for (let i = 0; i < count; i += 1) {
    const slot = piece.slot[i];
    mixed[slot].toArray(colors, i * 3);
    const [, rough = 0.5, metal = 0, glow = 0, pattern = 0] = paint[slot];
    finish.set([rough * 255, metal * 255, glow * 255, pattern * 255], i * 4);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setIndex(new THREE.BufferAttribute(piece.index, 1));
  geometry.setAttribute("position", new THREE.BufferAttribute(piece.position, 3));
  geometry.setAttribute("normal", new THREE.BufferAttribute(piece.normal, 3));
  geometry.setAttribute("shade", new THREE.BufferAttribute(piece.shade, 1, true));
  geometry.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  geometry.setAttribute("finish", new THREE.BufferAttribute(finish, 4, true));
  return geometry;
}

const NOISE = /* glsl */ `
float grainHash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float grainNoise(vec3 x) {
  vec3 i = floor(x), f = fract(x);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(grainHash(i), grainHash(i + vec3(1, 0, 0)), f.x), mix(grainHash(i + vec3(0, 1, 0)), grainHash(i + vec3(1, 1, 0)), f.x), f.y),
    mix(mix(grainHash(i + vec3(0, 0, 1)), grainHash(i + vec3(1, 0, 1)), f.x), mix(grainHash(i + vec3(0, 1, 1)), grainHash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}`;
const PATTERNS = {
  /* Rings of a tree that grew a little crooked, and fine pores along the trunk. */
  wood: /* glsl */ `
    vec3 g = vGrain + vec3(0.35, 0.0, 0.22);
    float ring = length(g.xz + 0.05 * vec2(grainNoise(g * vec3(3.0, 1.2, 3.0)), grainNoise(g.zyx * vec3(3.0, 1.2, 3.0)))) * 15.0;
    float line = smoothstep(0.25, 0.95, fract(ring)) * smoothstep(1.0, 0.95, fract(ring));
    float pore = grainNoise(g * vec3(70.0, 5.0, 70.0));
    float amount = 0.34 * line + 0.16 * pore;
    diffuseColor.rgb *= mix(vec3(1.06), vec3(0.56, 0.44, 0.36), amount * vFinish.a);`,
  marble: /* glsl */ `
    vec3 g = vGrain * 2.3;
    float bend = grainNoise(g * 1.4) * 2.2 + grainNoise(g * 3.1) * 0.9 + grainNoise(g * 7.0) * 0.35;
    float vein = pow(1.0 - abs(sin(g.x * 1.1 + g.y * 0.8 - g.z * 0.6 + bend * 1.9)), 11.0);
    diffuseColor.rgb = mix(diffuseColor.rgb, veinColor, clamp(vein * 0.8 + 0.06 * grainNoise(g * 2.0), 0.0, 1.0) * vFinish.a);`,
};

/* The back of a playing card: a lattice with a dot in every other diamond. */
PATTERNS.cards = /* glsl */ `
    vec2 g = vGrain.xy * vec2(1.0 / 0.55, 1.0 / 0.8) * 9.0;
    vec2 d = abs(fract(vec2(g.x + g.y, g.x - g.y) * 0.5) - 0.5);
    float line = smoothstep(0.40, 0.46, max(d.x, d.y));
    float spot = 1.0 - smoothstep(0.10, 0.17, length(d));
    diffuseColor.rgb = mix(diffuseColor.rgb, veinColor, max(line * 0.55, spot * 0.5) * vFinish.a);`;

/* One material for a side: standard lighting, plus the finish and baked shade of each vertex,
   a pattern worked out in the shader, and a rim of light for jelly and neon. */
export function material(THREE, { pattern = null, vein = "#888", rim = 0, board = false, ...settings } = {}) {
  const result = new THREE.MeshStandardMaterial({ vertexColors: true, ...settings });
  result.customProgramCacheKey = () => `piece-${pattern}-${board}`;
  result.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, { veinColor: { value: new THREE.Color(vein) }, rimLight: { value: rim } });
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", `#include <common>\nattribute vec4 finish; attribute float shade; varying vec4 vFinish; varying float vShade; varying vec3 vGrain;${board ? " attribute vec3 grain;" : ""}`)
      .replace("#include <begin_vertex>", `#include <begin_vertex>\nvFinish = finish; vShade = shade; vGrain = ${board ? "grain" : "position"};`);
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", `#include <common>\nuniform vec3 veinColor; uniform float rimLight; varying vec4 vFinish; varying float vShade; varying vec3 vGrain;${pattern ? NOISE : ""}`)
      .replace("#include <color_fragment>", `#include <color_fragment>\n${pattern ? `if (vFinish.a > 0.0) {${PATTERNS[pattern]}}` : ""}\ndiffuseColor.rgb *= mix(0.62, 1.0, vShade);`)
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = vFinish.x;")
      .replace("#include <metalnessmap_fragment>", "float metalnessFactor = vFinish.y;")
      .replace("#include <emissivemap_fragment>", `float rimShape = pow(1.0 - saturate(dot(normalize(vNormal), normalize(vViewPosition))), 2.2);
        totalEmissiveRadiance += vColor.rgb * (vFinish.z * 1.6 + rimShape * rimLight);`)
      .replace("#include <aomap_fragment>", "reflectedLight.indirectDiffuse *= vShade; reflectedLight.indirectSpecular *= mix(0.25, 1.0, vShade);");
  };
  return result;
}
