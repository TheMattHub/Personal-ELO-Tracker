/* Lunchbreak ELO — small 3D scenes, drawn with plain WebGL 2.

   <div class="scene3d">
     <canvas data-scene3d="podium" data-pieces='[{"piece":"king","color":"#c23"}, ...]'></canvas>
   </div>

   Scenes: "podium" (up to three pieces, winner first), "table" (the landing page) and
   "piece" (one piece, data-pieces with one entry). Pieces: pawn, rook, knight, bishop, queen,
   king. A piece may also have a "trim" colour. Frames are only drawn while something moves.
   Tapping a piece makes it hop and shows a line from data-quips, a JSON list. A child of
   .scene3d with data-anchor="0" sticks to the front of the first podium step.
   Without WebGL 2 the wrapper gets the class "no-3d" and the page must work without it. */
(() => {
  "use strict";

  const canvases = document.querySelectorAll("canvas[data-scene3d]");
  if (!canvases.length) return;
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");

  /* ---------------------------------------------------------------- maths */
  const TAU = Math.PI * 2;
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const norm = (a) => { const l = Math.hypot(...a) || 1; return a.map((v) => v / l); };
  const mul = (a, b) => {
    const o = new Float32Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
      for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k];
    }
    return o;
  };
  const lookAt = (eye, at) => {
    const z = norm(sub(eye, at));
    const x = norm(cross([0, 1, 0], z));
    const y = cross(z, x);
    return new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, eye), -dot(y, eye), -dot(z, eye), 1]);
  };
  const perspective = (tanX, aspect, near, far) => new Float32Array([
    1 / tanX, 0, 0, 0, 0, aspect / tanX, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, (2 * far * near) / (near - far), 0]);
  const ortho = (s, near, far) => new Float32Array([1 / s, 0, 0, 0, 0, 1 / s, 0, 0, 0, 0, -2 / (far - near), 0, 0, 0, -(far + near) / (far - near), 1]);
  /* Position, turn around y, lean around z, and a squash that keeps the volume */
  const place = ([x, y, z], turn = 0, sy = 1, lean = 0, size = 1) => {
    const c = Math.cos(turn), s = Math.sin(turn), cl = Math.cos(lean), sl = Math.sin(lean);
    const sx = size / Math.sqrt(sy), h = size * sy;
    return new Float32Array([
      c * cl * sx, sl * sx, -s * cl * sx, 0,
      -c * sl * h, cl * h, s * sl * h, 0,
      s * sx, 0, c * sx, 0,
      x, y, z, 1]);
  };

  /* ------------------------------------------------------------- geometry */
  const smooth = (pts, steps, closed = false) => {
    if (pts.length < 3) return pts;
    const n = pts.length;
    const at = (i) => (closed ? pts[(i + n) % n] : pts[clamp(i, 0, n - 1)]);
    const out = [];
    for (let i = 0; i < (closed ? n : n - 1); i++) {
      const [a, b, c, d] = [at(i - 1), at(i), at(i + 1), at(i + 2)];
      for (let k = 0; k < steps; k++) {
        const t = k / steps, t2 = t * t, t3 = t2 * t;
        out.push([0, 1].map((j) => 0.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t2 + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t3)));
      }
    }
    if (!closed) out.push(pts[n - 1]);
    return out;
  };

  const mesh = () => ({ v: [], i: [] });
  const vertex = (m, p, n) => { m.v.push(...p, ...n); return m.v.length / 6 - 1; };

  /* Turn a profile of [radius, height] around the y axis. Each run is smooth; a new run is a crease. */
  const lathe = (runs, { segments = 48, m = mesh(), at = [0, 0, 0] } = {}) => {
    for (const run of runs) {
      const pts = smooth(run, 6);
      const rows = pts.map((p, k) => {
        const a = pts[Math.max(0, k - 1)], b = pts[Math.min(pts.length - 1, k + 1)];
        const l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
        const nr = (b[1] - a[1]) / l, ny = -(b[0] - a[0]) / l;
        const first = m.v.length / 6;
        for (let s = 0; s <= segments; s++) {
          const c = Math.cos((s / segments) * TAU), d = Math.sin((s / segments) * TAU);
          vertex(m, [at[0] + p[0] * c, at[1] + p[1], at[2] + p[0] * d], [nr * c, ny, nr * d]);
        }
        return first;
      });
      for (let r = 0; r < rows.length - 1; r++) for (let s = 0; s < segments; s++) {
        const a = rows[r] + s, b = rows[r + 1] + s;
        m.i.push(a, b, a + 1, a + 1, b, b + 1);
      }
    }
    return m;
  };
  const ball = (r, y, opt = {}) => lathe([Array.from({ length: 13 }, (_, k) => [Math.sin((k / 12) * Math.PI) * r, y - Math.cos((k / 12) * Math.PI) * r])], { segments: 24, ...opt });

  const torus = (R, r, { m = mesh(), at = [0, 0, 0], upright = false, from = 0, to = TAU, flat = 1 } = {}) => {
    const A = 48, B = 20, first = m.v.length / 6;
    for (let a = 0; a <= A; a++) for (let b = 0; b <= B; b++) {
      const u = from + ((to - from) * a) / A, w = (b / B) * TAU;
      const ring = [Math.cos(u), Math.sin(u)], q = R + r * Math.cos(w), h = r * Math.sin(w) * flat;
      const p = upright ? [ring[0] * q, ring[1] * q, h] : [ring[0] * q, h, ring[1] * q];
      const n = upright ? [ring[0] * Math.cos(w), ring[1] * Math.cos(w), Math.sin(w)] : [ring[0] * Math.cos(w), Math.sin(w), ring[1] * Math.cos(w)];
      vertex(m, p.map((v, k) => v + at[k]), n);
    }
    for (let a = 0; a < A; a++) for (let b = 0; b < B; b++) {
      const k = first + a * (B + 1) + b;
      m.i.push(k, k + 1, k + B + 1, k + 1, k + B + 2, k + B + 1);
    }
    return m;
  };

  const box = ([w, h, d], at, turn = 0, m = mesh()) => {
    const c = Math.cos(turn), s = Math.sin(turn);
    const spin = ([x, y, z]) => [x * c + z * s, y, -x * s + z * c];
    for (const [n, u] of [[[1, 0, 0], [0, 1, 0]], [[-1, 0, 0], [0, 1, 0]], [[0, 1, 0], [0, 0, 1]], [[0, -1, 0], [0, 0, 1]], [[0, 0, 1], [1, 0, 0]], [[0, 0, -1], [1, 0, 0]]]) {
      const t = cross(n, u);
      const corner = (a, b) => {
        const p = spin([0, 1, 2].map((k) => (n[k] + u[k] * a + t[k] * b) * [w, h, d][k] * 0.5));
        return vertex(m, p.map((v, k) => v + at[k]), spin(n));
      };
      const [a, b, e, f] = [corner(-1, -1), corner(1, -1), corner(1, 1), corner(-1, 1)];
      m.i.push(a, b, e, a, e, f);
    }
    return m;
  };

  /* Cut a simple polygon into triangles by clipping ears */
  const triangulate = (pts) => {
    const area = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    const left = pts.map((_, k) => k), out = [];
    while (left.length > 3) {
      const before = left.length;
      for (let k = 0; k < left.length; k++) {
        const [i, j, l] = [left[(k + left.length - 1) % left.length], left[k], left[(k + 1) % left.length]];
        const [a, b, c] = [pts[i], pts[j], pts[l]];
        if (area(a, b, c) <= 1e-9) continue;
        if (left.some((q) => q !== i && q !== j && q !== l && area(a, b, pts[q]) >= 0 && area(b, c, pts[q]) >= 0 && area(c, a, pts[q]) >= 0)) continue;
        out.push(i, j, l);
        left.splice(k, 1);
        break;
      }
      if (left.length === before) left.splice(0, 1); /* no clean ear: skip a point, keep going */
    }
    return out.concat(left);
  };

  /* A flat outline, blown up into a soft cushion: the knight's head */
  const cushion = (outline, half, bevel) => {
    const pts = smooth(outline, 5, true), n = pts.length, m = mesh();
    const normals = pts.map((_, k) => {
      const a = pts[(k + n - 1) % n], b = pts[(k + 1) % n], l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      return [(b[1] - a[1]) / l, -(b[0] - a[0]) / l];
    });
    /* Never push a thin part, such as the ear, inside out */
    const inset = pts.map((p, k) => {
      const d = [-normals[k][0], -normals[k][1]];
      let near = Infinity;
      for (let q = 0; q < n; q++) {
        if (Math.min((q - k + n) % n, (k - q + n) % n) < 3) continue;
        const a = pts[q], b = pts[(q + 1) % n], e = [b[0] - a[0], b[1] - a[1]];
        const det = d[0] * -e[1] + e[0] * d[1];
        if (Math.abs(det) < 1e-9) continue;
        const f = [a[0] - p[0], a[1] - p[1]];
        const t = (f[0] * -e[1] + e[0] * f[1]) / det, u = (d[0] * f[1] - d[1] * f[0]) / det;
        if (t > 0 && u >= 0 && u <= 1) near = Math.min(near, t);
      }
      return Math.min(bevel, near * 0.38);
    });
    const even = inset.map((_, k) => [-2, -1, 0, 1, 2].reduce((s, o) => s + inset[(k + o + n) % n], 0) / 5);
    const S = 6, rows = [];
    for (const side of [1, -1]) {
      for (let s = 0; s <= S; s++) {
        const a = (s / S) * (Math.PI / 2), row = m.v.length / 6;
        pts.forEach((p, k) => {
          const o = even[k] * (1 - Math.cos(a));
          vertex(m, [p[0] - normals[k][0] * o, p[1] - normals[k][1] * o, side * (half - bevel + bevel * Math.sin(a))],
            [normals[k][0] * Math.cos(a), normals[k][1] * Math.cos(a), side * Math.sin(a)]);
        });
        rows.push(row);
      }
      const top = rows[rows.length - 1];
      const flat = pts.map((p, k) => [p[0] - normals[k][0] * even[k], p[1] - normals[k][1] * even[k]]);
      triangulate(flat).forEach((k) => m.i.push(top + k));
    }
    const band = (a, b) => { for (let k = 0; k < n; k++) { const l = (k + 1) % n; m.i.push(a + k, a + l, b + k, a + l, b + l, b + k); } };
    for (let s = 0; s < S; s++) { band(rows[s], rows[s + 1]); band(rows[S + 1 + s], rows[S + 2 + s]); }
    band(rows[0], rows[S + 1]);
    return m;
  };

  /* --------------------------------------------------------------- pieces */
  const FOOT = [[[0.46, 0], [0.54, 0.05], [0.54, 0.14], [0.46, 0.2]], [[0.46, 0.2], [0.41, 0.22]], [[0.41, 0.22], [0.42, 0.28], [0.36, 0.34]]];
  const stem = (top, wide = 0.17) => [[0.36, 0.34], [0.24 + (wide - 0.17), 0.5], [wide + 0.01, top * 0.75], [wide, top]];
  const collar = (y, r = 0.31) => lathe([[[0.12, y - 0.01], [r, y], [r + 0.03, y + 0.045], [r, y + 0.09], [0.1, y + 0.1]]]);
  const HEAD = [[-0.31, 0.3], [-0.38, 0.52], [-0.38, 0.8], [-0.31, 1.08], [-0.19, 1.3], [-0.1, 1.4], [-0.07, 1.58], [0.05, 1.43], [0.16, 1.36], [0.27, 1.22],
    [0.4, 1.06], [0.5, 0.95], [0.5, 0.84], [0.41, 0.77], [0.3, 0.82], [0.18, 0.88], [0.09, 0.84], [0.11, 0.72], [0.22, 0.54], [0.3, 0.3]].reverse();

  const PIECES = {
    pawn: () => ({ main: ball(0.27, 1.02, { m: lathe([...FOOT, stem(0.74)]) }), trim: collar(0.72), top: 1.3 }),
    rook: () => {
      const main = lathe([...FOOT, stem(0.86, 0.25), [[0.25, 0.92], [0.33, 1], [0.35, 1.08]], [[0.35, 1.08], [0.35, 1.24]], [[0.35, 1.24], [0.24, 1.24]], [[0.24, 1.24], [0.23, 1.12]], [[0.23, 1.12], [0, 1.12]]]);
      for (let k = 0; k < 6; k++) box([0.12, 0.17, 0.2], [Math.cos((k / 6) * TAU) * 0.292, 1.3, Math.sin((k / 6) * TAU) * 0.292], -(k / 6) * TAU, main);
      return { main, trim: collar(0.84, 0.34), top: 1.4 };
    },
    knight: () => {
      const eyes = ball(0.045, 1.13, { at: [0.15, 0, 0.19] });
      ball(0.045, 1.13, { at: [0.15, 0, -0.19], m: eyes });
      return { main: lathe([...FOOT, [[0.36, 0.34], [0, 0.36]]], { m: cushion(HEAD, 0.2, 0.12) }), trim: collar(0.3, 0.37), dark: eyes, top: 1.6 };
    },
    bishop: () => ({ main: lathe([...FOOT, stem(1), [[0.13, 1.08], [0.25, 1.2], [0.25, 1.34], [0.15, 1.52], [0.04, 1.62]]]), trim: ball(0.075, 1.67, { m: collar(0.98) }), top: 1.75 }),
    queen: () => {
      const main = lathe([...FOOT, stem(1.18), [[0.14, 1.26], [0.19, 1.42], [0.34, 1.68]], [[0.34, 1.68], [0.27, 1.68]], [[0.27, 1.68], [0.2, 1.75], [0, 1.8]]]);
      const trim = ball(0.09, 1.86, { m: collar(1.16) });
      for (let k = 0; k < 8; k++) ball(0.062, 1.71, { at: [Math.cos((k / 8) * TAU) * 0.31, 0, Math.sin((k / 8) * TAU) * 0.31], segments: 12, m: trim });
      return { main, trim, top: 1.95 };
    },
    king: () => ({
      main: lathe([...FOOT, stem(1.28, 0.18), [[0.15, 1.36], [0.2, 1.52], [0.33, 1.78]], [[0.33, 1.78], [0.3, 1.84], [0.14, 1.92], [0, 1.94]]]),
      trim: box([0.3, 0.1, 0.1], [0, 2.12, 0], 0, box([0.1, 0.36, 0.1], [0, 2.09, 0], 0, collar(1.26, 0.33))),
      top: 2.28,
    }),
    cup: () => ({
      main: torus(0.17, 0.05, { at: [0.5, 0.42, 0], upright: true, from: -1.75, to: 1.75, m: lathe([
        [[0, 0.02], [0.45, 0.02], [0.72, 0.1], [0.74, 0.13]], [[0.74, 0.13], [0.45, 0.07], [0.26, 0.07]],
        [[0.24, 0.07], [0.27, 0.12], [0.4, 0.26], [0.47, 0.46], [0.49, 0.66]], [[0.49, 0.66], [0.47, 0.68], [0.45, 0.66]], [[0.45, 0.66], [0.43, 0.55]]]) }),
      trim: lathe([[[0.735, 0.1], [0.76, 0.12], [0.74, 0.145]]]),
      dark: lathe([[[0.44, 0.585], [0.25, 0.59], [0, 0.59]]]),
      top: 0.8,
    }),
    doughnut: () => {
      const dots = mesh();
      for (let k = 0; k < 26; k++) {
        const a = k * 2.4, r = 0.4 + 0.13 * Math.sin(k * 5.1);
        box([0.1, 0.03, 0.03], [Math.cos(a) * r, 0.445 - Math.abs(r - 0.4) * 0.28, Math.sin(a) * r], k * 1.7, dots);
      }
      return { main: torus(0.4, 0.235, { at: [0, 0.21, 0], flat: 0.88 }), trim: torus(0.4, 0.225, { at: [0, 0.25, 0], flat: 0.82 }), dots, top: 0.5 };
    },
    drum: () => ({ main: lathe([[[0.97, 0], [0.97, 0.9]], [[0.97, 0.9], [0.965, 0.96], [0.93, 1]], [[0.93, 1], [0, 1]]], { segments: 72 }) }),
  };

  /* -------------------------------------------------------------- shaders */
  const VERTEX = `#version 300 es
    layout(location=0) in vec3 p; layout(location=1) in vec3 n;
    uniform mat4 model, view, light; out vec3 vp, vn; out vec4 vl;
    void main(){ vec4 w = model*vec4(p,1.); vp=w.xyz; vn=mat3(model)*n; vl=light*w; gl_Position=view*w; }`;
  const FRAGMENT = `#version 300 es
    precision highp float; precision highp sampler2DShadow;
    in vec3 vp, vn; in vec4 vl; out vec4 o;
    uniform vec3 color, color2, eye, sun, sky, bounce; uniform float gloss; uniform vec2 fade; uniform int kind;
    uniform vec4 spots[12]; uniform sampler2DShadow shade;
    float lit(vec3 n){
      vec3 q = vl.xyz*.5+.5; float b = .0016 + .003*(1.-max(dot(n,sun),0.)), s=0.;
      for(int x=-2;x<=2;x++) for(int y=-2;y<=2;y++) s+=texture(shade, vec3(q.xy+vec2(x,y)*.0013, q.z-b));
      return s/25.;
    }
    void main(){
      vec3 n = normalize(vn), v = normalize(eye-vp); if(dot(n,v)<0.) n=-n;
      vec3 c = color; float a = 1., s = lit(n), ao = 1.;
      if(kind==1){
        vec2 g = vp.xz*1.55; vec2 w = fwidth(g)*1.2;
        vec2 t = abs(fract(g)-.5)-.25; t = smoothstep(-w,w,t);
        c = mix(color,color2,(t.x+t.y)*.5);
        for(int k=0;k<12;k++) if(spots[k].w>0.){ float d=length(vp.xz-spots[k].xz)/spots[k].w; ao*=mix(1.,smoothstep(.55,1.5,d),.5*max(0.,1.-spots[k].y)); }
        a = 1.-smoothstep(fade.y*.6,fade.y,length(vp.xz*vec2(fade.y/fade.x,1.)));
      }
      float d = max(dot(n,sun),0.)*s, up = n.y*.5+.5;
      vec3 r = c*(mix(bounce,sky,up)*ao + vec3(1.,.93,.82)*d*1.55);
      vec3 h = normalize(sun+v);
      float f = pow(1.-max(dot(n,v),0.),4.);
      r += gloss*(pow(max(dot(n,h),0.),70.)*s*1.1 + f*.35*up + smoothstep(.72,.8,dot(reflect(-v,n),normalize(vec3(-.62,.55,.5))))*.16);
      r = r/(1.+max(0.,max(r.r,max(r.g,r.b))-.8)*.55);
      o = vec4(pow(r,vec3(1./2.2)),1.)*a;
    }`;
  const SHADOW = `#version 300 es
    layout(location=0) in vec3 p; uniform mat4 model, light; void main(){ gl_Position=light*model*vec4(p,1.); }`;
  const NOTHING = "#version 300 es\nprecision lowp float; void main(){}";

  const program = (gl, vs, fs) => {
    const p = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, source);
      gl.compileShader(s);
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p) || "shader");
    const at = {};
    for (let k = 0; k < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); k++) {
      const name = gl.getActiveUniform(p, k).name;
      at[name.replace("[0]", "")] = gl.getUniformLocation(p, name);
    }
    return { p, at };
  };

  /* --------------------------------------------------------------- colours */
  const probe = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgb = (css) => {
    probe.canvas.width = probe.canvas.height = 1;
    probe.fillStyle = "#c23c24";
    probe.fillStyle = css;
    probe.fillRect(0, 0, 1, 1);
    return [...probe.getImageData(0, 0, 1, 1).data].slice(0, 3).map((v) => (v / 255) ** 2.2);
  };
  const token = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const MEDALS = { gold: "#f2b11c", silver: "#c3ccd4", bronze: "#c87a42" };

  /* ---------------------------------------------------------------- scenes */
  const readList = (canvas, name) => { try { return JSON.parse(canvas.dataset[name] || "[]"); } catch (e) { return []; } };
  const STEP = 2.06;
  const SCENES = {
    podium(canvas) {
      const steps = [{ x: 0, h: 1.2, medal: "gold" }, { x: -STEP, h: 0.82, medal: "silver" }, { x: STEP, h: 0.48, medal: "bronze" }];
      const actors = [];
      readList(canvas, "pieces").slice(0, 3).forEach((item, k) => {
        const { x, h, medal } = steps[k], wait = (2 - k) * 0.32;
        actors.push({ part: "drum", at: [x, 0, 0], h, colors: () => ({ main: token("--podium") || "#fff3dc" }), enter: { kind: "grow", wait }, gloss: 0.25, anchor: k });
        actors.push({ part: item.piece || ["king", "queen", "rook"][k], at: [x, h, 0], size: 0.95, turn: k ? (k === 1 ? 0.35 : -0.35) : 0, color: item.color, trim: item.trim || MEDALS[medal], enter: { kind: "drop", wait: wait + 0.35 }, tap: k });
      });
      /* The canvas is 1.3 times as wide as its wrapper, and taller, so a hop has room. One step takes a third of the wrapper,
         so names can sit below in three columns. */
      return { actors, half: STEP * 1.5 * 1.3, target: [0, 1.5, 0], eye: [0, 3.5, 11], sway: 0.16, fade: [3.9, 2.7] };
    },
    table(canvas) {
      const tomato = "#d23c24", cream = "#fff1d6", basil = "#1f6b4a", mustard = "#f0b323";
      const set = [
        ["king", -0.55, -0.5, tomato, mustard, 0.3], ["queen", 1.15, -1.25, cream, tomato, 0], ["knight", 1.3, 0.75, basil, mustard, -2.6],
        ["rook", -2.05, -1.35, cream, basil, 0.4], ["bishop", -2.15, 0.35, basil, cream, 0.1], ["pawn", 0.35, 1.45, cream, mustard, 0], ["pawn", 2.55, -0.35, tomato, cream, 0],
        ["cup", -0.95, 1.65, "#fff8ec", tomato, 0.7], ["doughnut", 2.35, 1.75, "#d9964f", "#ef7f8f", 0.4],
      ];
      const actors = set.map(([part, x, z, color, trim, turn], k) => ({ part, at: [x, 0, z], turn, color, trim, enter: { kind: "drop", wait: 0.09 * k }, tap: k }));
      return { actors, half: 3.5, target: [0.1, 0.62, 0.1], eye: [0, 5.2, 9.2], sway: 0.35, spin: true, fade: [3.7, 3.4] };
    },
    piece(canvas) {
      const [item = {}] = readList(canvas, "pieces");
      const wide = canvas.clientWidth / Math.max(1, canvas.clientHeight);
      return {
        actors: [{ part: item.piece || "pawn", at: [0, 0, 0], turn: item.piece === "knight" ? -0.5 : 0.3, color: item.color, trim: item.trim || MEDALS.gold, enter: { kind: "drop", wait: 0 }, tap: 0 }],
        half: 1.15 * Math.max(1, 1.25 * wide), target: [0, 1, 0], eye: [0, 2.3, 7], sway: 0.5, spin: true, fade: [1.1, 1.1],
      };
    },
  };

  /* ---------------------------------------------------------------- engine */
  const bounce = (t) => {
    if (t < 0.55) return (t / 0.55) ** 2;
    if (t < 0.82) return 1 - 0.13 * (1 - ((t - 0.685) / 0.135) ** 2);
    return t < 1 ? 1 - 0.025 * (1 - ((t - 0.91) / 0.09) ** 2) : 1;
  };
  const overshoot = (t) => 1 + 2.4 * (t - 1) ** 3 + 1.4 * (t - 1) ** 2;
  const ease = (t) => t * t * (3 - 2 * t);
  const SUN = norm([-0.55, 1.05, 0.62]);
  const SHADOW_SIZE = 1024;

  const start = (canvas) => {
    const wrapper = canvas.parentElement;
    const gl = canvas.getContext("webgl2", { alpha: true, antialias: true, premultipliedAlpha: true, powerPreference: "low-power" });
    if (!gl) throw new Error("no webgl2");
    const scene = SCENES[canvas.dataset.scene3d](canvas);
    const quips = readList(canvas, "quips");
    const main = program(gl, VERTEX, FRAGMENT), dark = program(gl, SHADOW, NOTHING);

    const store = {};
    const upload = (m) => {
      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(m.v), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 24, 0);
      gl.enableVertexAttribArray(1);
      gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 24, 12);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(m.i), gl.STATIC_DRAW);
      return { vao, count: m.i.length };
    };
    const parts = (name) => {
      if (!store[name]) {
        const { top, ...meshes } = PIECES[name]();
        store[name] = { top, meshes: Object.fromEntries(Object.entries(meshes).map(([k, m]) => [k, upload(m)])) };
      }
      return store[name];
    };
    scene.actors = scene.actors.filter((actor) => PIECES[actor.part]);
    scene.actors.forEach((actor) => { actor.mesh = parts(actor.part); });
    const ground = upload({ v: [-9, 0, -9, 0, 1, 0, 9, 0, -9, 0, 1, 0, 9, 0, 9, 0, 1, 0, -9, 0, 9, 0, 1, 0], i: [0, 2, 1, 0, 3, 2] });

    const depth = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, depth);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, SHADOW_SIZE, SHADOW_SIZE);
    for (const [k, v] of [[gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    const target = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, target);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depth, 0);
    const reach = scene.half * 1.6;
    const light = mul(ortho(reach, 0.1, 24), lookAt(SUN.map((v) => v * 11), [0, 0.5, 0]));

    let palette;
    const paint = () => {
      const night = document.documentElement.dataset.theme === "dark";
      palette = {
        cloth: rgb(night ? "#1c4a3b" : "#fff6e4"), check: rgb(night ? "#0f2f26" : "#dd5a40"),
        sky: night ? [0.5, 0.6, 0.62] : [0.72, 0.74, 0.8], bounce: night ? [0.16, 0.2, 0.18] : [0.42, 0.33, 0.27],
      };
      scene.actors.forEach((actor) => {
        const own = actor.colors ? actor.colors() : {};
        actor.paint = {
          main: rgb(own.main || actor.color || token("--tomato")), trim: rgb(actor.trim || MEDALS.gold),
          dark: rgb(actor.part === "cup" ? "#3a1c0e" : "#1d120c"), dots: rgb("#fff3dc"),
        };
      });
    };
    paint();

    /* What moves right now */
    const state = { yaw: 0, pitch: 0, wantYaw: 0, wantPitch: 0, dragging: null, visible: false, frame: 0, last: 0 };
    let clock = 0;
    scene.actors.forEach((actor) => { actor.pose = { y: 0, turn: 0, squash: 1, lean: 0, grow: 1 }; });
    const poses = () => {
      let busy = false;
      for (const actor of scene.actors) {
        const pose = actor.pose, enter = actor.enter;
        Object.assign(pose, { y: 0, turn: 0, squash: 1, lean: 0, grow: 1 });
        if (enter && !enter.done) {
          const t = clamp((clock - enter.wait) / (enter.kind === "grow" ? 0.5 : 0.8));
          if (t >= 1) enter.done = true; else busy = true;
          if (enter.kind === "grow") pose.grow = Math.max(0.001, overshoot(t));
          else {
            pose.y = 2.4 * (1 - bounce(t));
            pose.grow = Math.max(0.001, ease(clamp(t / 0.3)));
            pose.squash = 1 - 0.16 * Math.max(0, 1 - Math.abs(t - 0.58) / 0.08);
            pose.hidden = t <= 0;
          }
          if (enter.done) pose.hidden = false;
        } else pose.hidden = false;
        if (actor.hop !== undefined) {
          const t = (clock - actor.hop) / 0.75;
          if (t >= 1) delete actor.hop;
          else {
            busy = true;
            const air = clamp((t - 0.14) / 0.62);
            pose.y += 3.2 * air * (1 - air);
            pose.turn = TAU * ease(air);
            pose.squash *= t < 0.14 ? 1 - 0.22 * Math.sin((t / 0.14) * Math.PI) : t > 0.76 ? 1 - 0.18 * Math.sin(((t - 0.76) / 0.24) * Math.PI) : 1 + 0.08 * Math.sin(air * Math.PI);
          }
        }
        if (actor.wobble !== undefined) {
          const t = (clock - actor.wobble) / 1.1;
          if (t >= 1) delete actor.wobble; else { busy = true; pose.lean = 0.11 * Math.sin(t * 19) * (1 - t) ** 1.5; }
        }
      }
      return busy;
    };

    let view, projection, size = [0, 0];
    const resize = () => {
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      const w = Math.round(canvas.clientWidth * ratio), h = Math.round(canvas.clientHeight * ratio);
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      size = [canvas.clientWidth, canvas.clientHeight];
    };
    const project = (p) => {
      const q = [0, 1, 3].map((r) => projection[r] * p[0] + projection[4 + r] * p[1] + projection[8 + r] * p[2] + projection[12 + r]);
      return [((q[0] / q[2]) * 0.5 + 0.5) * size[0], (0.5 - (q[1] / q[2]) * 0.5) * size[1]]; /* from the canvas corner */
    };
    const anchors = [...wrapper.querySelectorAll("[data-anchor]")];
    const bubble = document.createElement("span");
    bubble.className = "scene3d-quip";
    bubble.setAttribute("aria-hidden", "true");
    wrapper.appendChild(bubble);
    let speaker = null;

    const models = () => scene.actors.map((actor) => {
      const { pose, at, h, turn = 0, size: scale = 1 } = actor;
      if (actor.part === "drum") return new Float32Array([1, 0, 0, 0, 0, h * pose.grow, 0, 0, 0, 0, 1, 0, at[0], at[1], at[2], 1]);
      return place([at[0], at[1] + pose.y, at[2]], turn + pose.turn, pose.squash, pose.lean, scale * pose.grow);
    });

    const draw = () => {
      resize();
      if (!size[0] || !size[1]) return;
      const eye = sub(scene.eye, scene.target);
      const c = Math.cos(state.yaw), s = Math.sin(state.yaw);
      const from = [scene.target[0] + eye[0] * c + eye[2] * s, scene.target[1] + eye[1] * (1 + state.pitch), scene.target[2] - eye[0] * s + eye[2] * c];
      const far = Math.hypot(...sub(from, scene.target));
      view = lookAt(from, scene.target);
      projection = mul(perspective(scene.half / far, size[0] / size[1], 0.5, 60), view);
      const place3d = models();
      const each = (at, full) => scene.actors.forEach((actor, k) => {
        if (actor.pose.hidden) return;
        gl.uniformMatrix4fv(at.model, false, place3d[k]);
        for (const [name, m] of Object.entries(actor.mesh.meshes)) {
          if (full) {
            gl.uniform3fv(at.color, actor.paint[name]);
            gl.uniform1f(at.gloss, actor.gloss ?? 1);
          }
          gl.bindVertexArray(m.vao);
          gl.drawElements(gl.TRIANGLES, m.count, gl.UNSIGNED_SHORT, 0);
        }
      });

      gl.enable(gl.DEPTH_TEST);
      gl.bindFramebuffer(gl.FRAMEBUFFER, target);
      gl.viewport(0, 0, SHADOW_SIZE, SHADOW_SIZE);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.useProgram(dark.p);
      gl.uniformMatrix4fv(dark.at.light, false, light);
      each(dark.at, false);

      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.useProgram(main.p);
      const u = main.at;
      gl.uniformMatrix4fv(u.view, false, projection);
      gl.uniformMatrix4fv(u.light, false, light);
      gl.uniform3fv(u.eye, from);
      gl.uniform3fv(u.sun, SUN);
      gl.uniform3fv(u.sky, palette.sky);
      gl.uniform3fv(u.bounce, palette.bounce);
      const spots = new Float32Array(48);
      scene.actors.forEach((actor, k) => {
        if (k < 12 && actor.at[1] === 0 && !actor.pose.hidden) spots.set([actor.at[0], actor.pose.y, actor.at[2], actor.part === "drum" ? 1.15 * actor.pose.grow : actor.part === "cup" || actor.part === "doughnut" ? 0.8 : 0.66], k * 4);
      });
      gl.uniform4fv(u.spots, spots);
      gl.uniform1i(u.kind, 1);
      gl.uniform1f(u.gloss, 0);
      gl.uniform2fv(u.fade, scene.fade);
      gl.uniform3fv(u.color, palette.cloth);
      gl.uniform3fv(u.color2, palette.check);
      gl.uniformMatrix4fv(u.model, false, place([0, 0, 0]));
      gl.bindVertexArray(ground.vao);
      gl.drawElements(gl.TRIANGLES, ground.count, gl.UNSIGNED_SHORT, 0);
      gl.uniform1i(u.kind, 0);
      each(u, true);

      anchors.forEach((node) => {
        const drum = scene.actors.find((actor) => actor.anchor === Number(node.dataset.anchor));
        if (!drum) return;
        const [x, y] = project([drum.at[0] + 0.97 * s, drum.h * 0.5 * Math.min(1, drum.pose.grow), 0.97 * c]);
        node.style.transform = `translate(${x + canvas.offsetLeft}px, ${y + canvas.offsetTop}px) translate(-50%, -50%) scale(${Math.min(1, drum.pose.grow)})`;
        node.style.visibility = "visible";
      });
      if (speaker) {
        const [x, y] = project([speaker.at[0], speaker.at[1] + speaker.mesh.top * (speaker.size || 1) + 0.15, speaker.at[2]]);
        const half = bubble.offsetWidth / 2 + 4;
        bubble.style.transform = `translate(${clamp(x + canvas.offsetLeft, half, Math.max(half, wrapper.clientWidth - half))}px, ${Math.max(y + canvas.offsetTop, bubble.offsetHeight / 2)}px) translate(-50%, -100%)`;
      }
    };

    const step = (now) => {
      state.frame = 0;
      const dt = Math.min(0.05, (now - (state.last || now)) / 1000);
      state.last = now;
      clock += dt;
      const busy = poses();
      const k = 1 - Math.exp(-dt * 7);
      state.yaw += (state.wantYaw - state.yaw) * k;
      state.pitch += (state.wantPitch - state.pitch) * k;
      const moving = Math.abs(state.wantYaw - state.yaw) + Math.abs(state.wantPitch - state.pitch) > 0.0008;
      draw();
      if (state.visible && (busy || moving || state.dragging)) wake(); else state.last = 0;
    };
    const wake = () => { if (!state.frame && state.visible) state.frame = requestAnimationFrame(step); };

    /* The full show plays once per visit, and again whenever the standings change */
    const key = `scene3d:${canvas.dataset.scene3d}:${canvas.dataset.pieces || ""}`;
    let seen = false;
    try { seen = sessionStorage.getItem(key) === "1"; sessionStorage.setItem(key, "1"); } catch (e) { /* private mode */ }
    if (calm.matches || seen) scene.actors.forEach((actor) => { actor.enter.done = true; });
    if (seen && !calm.matches) { const first = scene.actors.find((actor) => actor.tap === 0); if (first) first.wobble = 0; }

    new IntersectionObserver(([entry]) => {
      state.visible = entry.isIntersecting;
      wake();
    }).observe(canvas);
    new ResizeObserver(wake).observe(canvas);
    window.addEventListener("elo:theme", () => { paint(); wake(); });
    canvas.addEventListener("webglcontextlost", () => wrapper.classList.add("no-3d"));

    /* Look around by moving the pointer, turn the table by dragging */
    const pick = (event) => {
      const box2 = canvas.getBoundingClientRect(), at = [event.clientX - box2.left, event.clientY - box2.top];
      let best = null, reachPx = (size[0] / scene.half) * 0.42;
      scene.actors.forEach((actor) => {
        if (actor.tap === undefined) return;
        const tall = actor.mesh.top * (actor.size || 1);
        for (const f of [0.2, 0.5, 0.85]) {
          const [x, y] = project([actor.at[0], actor.at[1] + tall * f, actor.at[2]]);
          const d = Math.hypot(x - at[0], y - at[1]);
          if (d < reachPx) { reachPx = d; best = actor; }
        }
      });
      return best;
    };
    let timer = 0, said = Math.floor(Math.random() * 97);
    const poke = (actor) => {
      if (!calm.matches && actor.hop === undefined) actor.hop = clock;
      if (quips.length) {
        speaker = actor;
        bubble.textContent = quips[said++ % quips.length];
        bubble.classList.add("is-visible");
        clearTimeout(timer);
        timer = setTimeout(() => bubble.classList.remove("is-visible"), 2600);
      }
      wake();
    };
    canvas.addEventListener("pointerdown", (event) => { state.dragging = { x: event.clientX, yaw: state.wantYaw, moved: 0 }; });
    window.addEventListener("pointermove", (event) => {
      if (calm.matches || !state.visible) return;
      if (state.dragging) {
        const dx = event.clientX - state.dragging.x;
        state.dragging.moved = Math.max(state.dragging.moved, Math.abs(dx));
        const turn = (-dx / size[0]) * 2.4;
        state.wantYaw = scene.spin ? state.dragging.yaw + turn : clamp(turn, -0.45, 0.45);
      } else if (event.pointerType === "mouse") {
        const area = canvas.getBoundingClientRect();
        if (event.clientY > area.bottom + 200) return;
        const home = scene.spin ? Math.round(state.wantYaw / TAU) * TAU : 0;
        state.wantYaw = home + clamp((event.clientX - area.left - area.width / 2) / window.innerWidth, -1, 1) * -scene.sway;
        state.wantPitch = clamp((event.clientY - area.top - area.height / 2) / window.innerHeight, -1, 1) * 0.12;
        canvas.style.cursor = event.target === canvas && projection && pick(event) ? "pointer" : "";
      }
      wake();
    }, { passive: true });
    const release = (event) => {
      if (!state.dragging) return;
      const tapped = state.dragging.moved < 6 && event.type === "pointerup";
      state.dragging = null;
      if (!scene.spin) state.wantYaw = 0;
      const actor = tapped && projection && pick(event);
      if (actor) poke(actor);
      wake();
    };
    window.addEventListener("pointerup", release);
    window.addEventListener("pointercancel", release);
    wrapper.classList.add("is-3d");
  };

  canvases.forEach((canvas) => {
    try {
      start(canvas);
    } catch (error) {
      canvas.parentElement.classList.add("no-3d");
    }
  });
})();
