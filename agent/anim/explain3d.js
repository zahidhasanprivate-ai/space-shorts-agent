// The explanations of explain.js, built as real 3D scenes: solid things under studio light, standing on a dark
// shining floor, with a camera that never stands still. The words are written on the things themselves (sharp,
// because they are drawn after the 3D picture, bent to where the thing is). Without WebGL explain.js draws them flat.
const EX3 = (() => {
  const K = S3.KIT, { cue, on, say } = EX, { add, sub, mul, norm, cross, mix3, at2d } = K, U0 = 150, TAU_ = Math.PI * 2;
  const HOT = [1, .33, .22], COLD = [.22, .68, 1], WHITE3 = [.93, .96, 1], DARK = [.075, .10, .16], GREY = [.30, .36, .46];
  const css = c => { X.save(); X.fillStyle = c; const h = X.fillStyle; X.restore(); return [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255); };
  const gold = () => css(YELLOW), hex = c => "#" + c.map(v => Math.round(clamp(v) * 255).toString(16).padStart(2, "0")).join(""), dim = (c, k) => c.map(v => v * k);
  const FLOW = { heat: [[1, .45, .15], [1, .8, .4]], light: [[1, .88, .5], [1, 1, .9]], gas: [[.5, .8, 1], [.85, .95, 1]], water: [[.15, .55, 1], [.6, .85, 1]], lava: [[1, .3, .08], [1, .72, .25]], electricity: [[.65, .45, 1], [1, 1, 1]], matter: [[1, .65, .3], [1, .9, .75]] };

  // the picture's middle is the point [0, 0, 0]; the free space above the subtitles is about 6.4 wide and 6.8 high
  function cam(s, p, d, o = {}) {
    // five ways to come up to it: round from the side, down from above, close and back, up from the floor, straight in
    const m = (s.move || 0) % 5, side = (s.idx || 0) % 2 ? 1 : -1, k = 0.45 * easeOut(p / 1.6) + 0.55 * clamp(p / Math.max(d, 0.1)), D = lerp((o.D0 || 15.5) * [1, 1.06, 0.8, 0.98, 1.4][m], o.D || 12.6, k), at = o.at || [0, 0, 0];
    if (m) o = Object.assign({}, o, [0, { az0: 0.15, el0: 0.95 }, { az0: -0.45, el0: 0.12 }, { az0: 0.4, el0: 0.0 }, { az0: 0.05, el0: 0.18 }][m]);
    K.look(add(at, K.polar(D, side * lerp(o.az0 ?? 0.62, o.az ?? -0.2, k) + 0.02 * Math.sin(p * 0.9), lerp(o.el0 ?? 0.3, o.el ?? 0.13, k))), add(at, [0, -0.6 * D / 12.6, 0]), 55, side * 0.05 * (1 - k));
  }
  // writes on a thing: o is where, A and B its directions right and up; fn draws at 150 pixels a unit
  function on3(o, A, B, fn) {
    const q = at2d(o), a = at2d(add(o, mul(A, 0.2))), b = at2d(sub(o, mul(B, 0.2))); if (!q || !a || !b) return;
    X.save(); X.transform((a.x - q.x) / 0.2 / U0, (a.y - q.y) / 0.2 / U0, (b.x - q.x) / 0.2 / U0, (b.y - q.y) / 0.2 / U0, q.x, q.y); fn(); X.restore();
  }
  const RX = [1, 0, 0], UP = [0, 1, 0], turn = a => ({ X: [Math.cos(a), 0, -Math.sin(a)], Y: UP, Z: [Math.sin(a), 0, Math.cos(a)] });
  const words = (str, o, opt, ax = {}) => str && (opt.alpha == null || opt.alpha > 0) && on3(o, ax.X || RX, ax.Y || UP, () => say(str, 0, 0, opt));

  function sheet(str, color, emoji) {  // a canvas with a little picture or with big letters, to be cut out
    const c = document.createElement("canvas"), g = c.getContext("2d"), f = emoji ? "200px 'Noto Color Emoji', 'Apple Color Emoji', sans-serif" : font(190, 800); g.font = f;
    c.width = emoji ? 256 : Math.ceil(g.measureText(str).width) + 40; c.height = 256; g.font = f; g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = "#fff"; g.lineJoin = "round";
    if (!emoji) { const q = g.createLinearGradient(0, 30, 0, 226); q.addColorStop(0, "#ffffff"); q.addColorStop(0.45, color); q.addColorStop(1, color); g.fillStyle = q; g.strokeStyle = color; g.lineWidth = 8; g.strokeText(str, c.width / 2, 134); }
    g.fillText(str, c.width / 2, emoji ? 142 : 134); return c;
  }
  const widths = {};
  function letters(name, str, o, h, maxW, color, a = 0, thick = 0.3) {  // big solid letters: h units high
    str = bnDigits(String(str || "")); if (!str || h <= 0.02) return; const key = str + color, w = (widths[key] || (widths[key] = sheetW(str))) / 256 * h * 1.5, z = Math.min(1, maxW / w), ax = turn(a);
    K.cutout(["w_" + name, key], () => sheet(str, color), o, mul(ax.X, w * z / 2), mul(UP, h * 1.5 * z / 2), thick * z);
  }
  const sheetW = str => { X.save(); X.font = font(190, 800); const w = Math.ceil(X.measureText(str).width) + 40; X.restore(); return w; };
  // the thing itself: a world, a star, a galaxy, or a little picture cut out of thick material
  function thing(q, o, r, t, i = 0, k = 1, col = gold()) {
    if (!q || k <= 0.01) return; r *= k; const b = q.body;
    if (b === "galaxy" || b === "universe") return K.galaxy(o, r * 1.7, t, { spin: 0.3, A: norm([1, 0.12, 0]), B: norm([0, 0.55, 0.84]) });
    if (b === "nebula") { const R = K.rnd(9); for (let j = 0; j < 16; j++) K.sprite(add(o, [(R() - 0.5) * 2 * r, (R() - 0.5) * 1.6 * r, (R() - 0.5) * 1.6 * r]), r * (0.6 + 0.6 * R()), [[0.5, 0.25, 0.7], [0.2, 0.45, 0.8], [0.9, 0.35, 0.45]][j % 3], 0.3, 1.8); K.sprite(o, r * 0.8, [1, 0.85, 0.7], 0.7, 2.4); return; }
    if (b === "black_hole") { K.sprite(o, r * 2, [1, 0.5, 0.2], 0.8, 2, 0.42); K.solid("ball", { at: o, s: r * 0.7, col: [0, 0, 0], gloss: 0 }); K.disk(o, r * 1.8, norm([1, 0.12, 0]), norm([0, 0.3, 0.95]), { kind: 1, time: t * 1.5, alpha: 1.5, inner: 0.45, c1: [1, 0.8, 0.5], c2: [1, 0.35, 0.1], c3: [1, 0.8, 0.5] }, "add"); return; }
    if (b) return K.body(b, o, r, t, add(o, [-14, 9, 16]), { amb: 0.13, spin: 0.35, glow: 0.6 });
    const a = 0.5 * Math.sin(t * 0.95 + i * 1.3), ax = turn(a), y = add(o, [0, 0.05 * Math.sin(t * 1.7 + i), 0]); K.sprite(sub(y, [0, 0, r * 0.6]), r * 2, col, 0.28, 2.2);
    if (q.icon) K.cutout("i_" + q.icon, () => sheet(q.icon, "", true), y, mul(ax.X, r * 1.08), mul(UP, r * 1.08), r * 0.34);
    else if (q.no) letters("no" + q.no, q.no, y, r * 1.3, r * 2.4, YELLOW, a, r * 0.4);
  }
  const plate = (w, h, d, o, ax, col, x = {}) => K.solid(K.rbox(w, h, d, Math.min(0.16, 0.2 * Math.min(w, h, d))), Object.assign({ at: o, col, gloss: 0.7 }, ax, x));
  const shown = (fn, t) => { const c = K.stage(fn, t); X.drawImage(c, VX, VY, VW, VH); };
  const earth = () => D.topic === "earth", back = t => { K.studio(t, earth(), EX3.room || 0); if (EX3.ROOMS && EX3.room) EX3.ROOMS[(EX3.room - 1) % EX3.ROOMS.length](t); };
  const cuesOf = (s, n, d) => Array.from({ length: n }, (_, i) => cue(s, i, n, d));
  const pillAt = (str, q, lx, ly, k) => {  // a name in a dark pill with a line to its place
    if (k <= 0 || !str || !q) return; str = bnDigits(str); X.save(); X.font = font(50); const w = Math.min(560, X.measureText(str).width); lx = clamp(lx, w / 2 + 72, W - w / 2 - 72); ly = clamp(ly, 330, 1340);
    X.globalAlpha *= k; X.strokeStyle = "#fff"; X.lineWidth = 4; X.beginPath(); X.moveTo(q.x, q.y); X.lineTo(lerp(q.x, lx, k), lerp(q.y, ly, k)); X.stroke(); X.fillStyle = "#fff"; X.beginPath(); X.arc(q.x, q.y, 11, 0, 7); X.fill(); X.fillStyle = "rgba(6,10,22,0.84)"; roundRect(lx - w / 2 - 28, ly - 42, w + 56, 84, 42); X.fill(); X.restore(); say(str, lx, ly, { size: 50, maxW: 560, lines: 1, color: YELLOW, alpha: k });
  };

  // ---------- rock, water and ice cut open ----------
  const PX = (x, y, z) => [(x - 540) / 150, (840 - y) / 150, z];  // from the flat drawing's pixels
  const h3 = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16) / 255);
  const ROCK = ["#7d9a55", "#9a7447", "#7c5a3d", "#63483a", "#51403c"].map(h3);
  function wall(v, f, g, a, b, z, c0, c1, e = 0, n = 48) {  // an upright face between two curves
    const N = [0, 0, 1]; for (let i = 0; i < n; i++) { const x = lerp(a, b, i / n), y = lerp(a, b, (i + 1) / n), A = PX(x, f(x), z), B = PX(x, g(x), z), C = PX(y, f(y), z), E = PX(y, g(y), z); for (const [P, c] of [[A, c0], [B, c1], [C, c0], [C, c0], [B, c1], [E, c1]]) v.push(...P, ...N, ...c, e); }
  }
  function side(v, y0, y1, x, z0, z1, c, m, e = 0) { const A = PX(x, y0, z0), B = PX(x, y1, z0), C = PX(x, y0, z1), E = PX(x, y1, z1); for (const P of [A, B, C, C, B, E]) v.push(...P, m, 0, 0, ...c, e); }
  function top(v, f, a, b, z0, z1, col, e = 0, nx = 48, nz = 16) {  // the ground seen from above: f(x, z)
    const P = (i, j) => { const x = lerp(a, b, i / nx), z = lerp(z1, z0, j / nz); return PX(x, f(x, z), z); }, G = []; for (let j = 0; j <= nz; j++) for (let i = 0; i <= nx; i++) G.push(P(i, j));
    const at = (i, j) => G[clamp(j, 0, nz) * (nx + 1) + clamp(i, 0, nx)], N = (i, j) => norm(cross(sub(at(i + 1, j), at(i - 1, j)), sub(at(i, j + 1), at(i, j - 1))));
    for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) for (const [q, w] of [[0, 0], [0, 1], [1, 0], [1, 0], [0, 1], [1, 1]]) { const Q = at(i + q, j + w), M = N(i + q, j + w); v.push(...Q, ...(M[1] < 0 ? mul(M, -1) : M), ...(typeof col === "function" ? col(Q, M) : col), e); }
  }
  const QS = [0, 0.07, 0.32, 0.58, 0.8, 1];
  function crust(v, h, g, a, b, o = {}) {  // h(x, z): the ground; g(x): where it ends below
    const z0 = o.z0 ?? -3.4, z1 = o.z1 ?? 0, f = x => h(x, z1), line = i => x => lerp(f(x), g(x), QS[i]) + (i && i < 5 ? 5 * Math.sin(x * 0.03 + i * 2) : 0), c0 = o.bare ? [0.5, 0.51, 0.54] : ROCK[0];
    ROCK.forEach((c, i) => { const col = i ? c : c0; wall(v, line(i), line(i + 1), a, b, z1, col, dim(col, 0.86)); side(v, line(i)(a), line(i + 1)(a), a, z0, z1, dim(col, 0.8), -1); side(v, line(i)(b), line(i + 1)(b), b, z0, z1, dim(col, 0.8), 1); });
    top(v, h, a, b, z0, z1, o.col || ((Q, M) => o.snow && Q[1] > o.snow ? [0.95, 0.97, 1] : Math.abs(M[1]) < 0.72 ? mix3(ROCK[1], c0, 0.25) : c0));
  }
  function mantle(v, y = 900) { wall(v, () => y, () => 1310, 60, 1020, -0.03, [0.42, 0.10, 0.05], [1, 0.5, 0.15], 0.9, 12); for (const [x, m] of [[60, -1], [1020, 1]]) side(v, y, 1310, x, -3.4, -0.03, [0.62, 0.2, 0.08], m, 0.8); }
  const water = (v, y, f, a, b, t, o = {}) => { const w = (x, z) => y + 4 * Math.sin(x * 0.03 + t * 2 + z * 2) + 3 * Math.sin(z * 5 - t * 2.4), c = o.col || [0.16, 0.55, 0.85]; wall(v, x => w(x, o.z1 ?? 0.02), f, a, b, o.z1 ?? 0.02, c, dim(c, 0.35)); top(v, w, a, b, -3.4, o.z1 ?? 0.02, dim(c, 1.1), 0, 40, 14); };
  const magma = (x, y, r, k = 1, z = 0.12) => { if (k <= 0) return; const o = PX(x, y, z); K.solid("ball", { at: o, s: r / 150 * 0.62 * Math.sqrt(k), col: [1, 0.5, 0.14], emis: 0.95, gloss: 0.1 }); K.sprite(add(o, [0, 0, r / 150]), r / 150 * 1.7, [1, 0.35, 0.08], 0.42 * k, 2); };
  const smoke = (x, y, k, z, t) => k > 0 && K.specks(260, 161, (i, r) => { const q = (r() + t * 0.13) % 1, a = r() * TAU_, w = 0.12 + q * 1.1, o = PX(x, y, z); return [o[0] + Math.cos(a) * w * r() + q * 0.7, o[1] + q * 2.7, o[2] + Math.sin(a) * w * r(), 0.42, 0.38, 0.38, 0.07 * k * (1 - q), 0.35 + 0.9 * q]; });
  const fountain = (x, y, k, z, t) => k > 0 && K.specks(420, 162, (i, r) => { const q = (r() + t * (0.5 + 0.2 * r())) % 1, T = q * 1.5, a = r() * TAU_, w = 0.25 + 0.7 * r(), o = PX(x, y, z); return [o[0] + Math.cos(a) * w * T, o[1] + (2.6 + 1.6 * r()) * T - 2.6 * T * T, o[2] + Math.sin(a) * w * T, 1, 0.45 + 0.3 * r(), 0.12, 0.6 * k * (1 - q), 0.06 + 0.06 * r()]; });
  const rise = (P, k, t) => {  // molten rock climbing a crooked pipe: P from below to the mouth, k how far it has come
    if (k <= 0.02) return; const at = q => { const f = clamp(q) * (P.length - 1), i = Math.min(P.length - 2, Math.floor(f)); return PX(lerp(P[i][0], P[i + 1][0], f - i), lerp(P[i][1], P[i + 1][1], f - i), 0.02); };
    K.solid(K.tube(Array.from({ length: 24 }, (_, i) => at(k * i / 23)), q => 0.15 * (1 + 0.18 * Math.sin(q * 17 - t * 5)) * (1.25 - 0.4 * q)), { col: [1, 0.45, 0.12], emis: 1 }); for (let i = 0; i < 8; i++) { const q = (i / 8 + t * 0.16) % 1; if (q < k) K.solid("ball", { at: add(at(q), [0.05 * Math.sin(i * 2), 0, 0.14]), s: 0.06, col: [1, 0.92, 0.65], emis: 1 }); } K.sprite(add(at(k), [0, 0, 0.3]), 0.7, [1, 0.4, 0.1], 0.5, 2);
  };
  const push = (a, b, k, r = 0.13) => K.arrow3(a, b, k, r, { col: WHITE3, emis: 0.55 });

  const LAND = {  // each: (s, p, d, t, u) draws the block and returns where its parts are: [x, y, z, which way the name goes]
    collide(p, t, u) {
      const v = [], ridge = (x, z) => 300 * u * bump(x, 540, 150) * (1 + 0.3 * rough(x + z * 90)) * (0.78 + 0.22 * Math.cos(z * 2.6)), h = (x, z) => 790 - ridge(x, z) - 8 * rough(x + z * 60); mantle(v); crust(v, h, x => 960 + 190 * u * bump(x, 540, 190), 60, 1020, { snow: 1.45 }); K.geo(v);
      for (const m of [1, -1]) push([m * (3.9 + 0.12 * Math.sin(t * 3)), -0.35, 0.7], [m * 1.75, -0.35, 0.7], clamp(p / 0.6)); return [[200, 850], [880, 850], [540, 790 - 300 * u, 0, -90]];
    },
    subduct(p, t, u) {
      const v = [], land = (x, z) => 770 - 190 * bump(x, 735, 95) * (0.35 + 0.65 * u) * (z > -0.2 ? 1 : 0.6 + 0.4 * Math.cos(z * 3)) - 9 * rough(x + z * 60), sl = x => x < 430 ? 860 : 860 + (x - 430) * 0.78; mantle(v, 880);
      const c = [0.38, 0.44, 0.5]; wall(v, sl, x => sl(x) + 110, 60, 960, 0.02, c, dim(c, 0.6)); top(v, x => sl(x), 60, 960, -3.4, 0.02, dim(c, 0.8), 0, 40, 4); crust(v, land, x => Math.min(1000, 880 + Math.max(0, x - 470) * 0.5), 470, 1020, { snow: 1.5 }); K.geo(v);
      for (let i = 0; i < 9; i++) { const x = 60 + ((i * 100 + p * 42) % 880), a = x > 430 ? -0.66 : 0; plate(0.3, 0.07, 0.07, PX(x, sl(x) + 55, 0.06), { X: [Math.cos(a), Math.sin(a), 0], Y: [-Math.sin(a), Math.cos(a), 0] }, WHITE3, { emis: 0.6 }); }
      rise([[800, 1130], [778, 960], [755, 800], [738, 600]], clamp(u * 2), t); push([-3.7, -0.72, 0.6], [-1.5, -0.72, 0.6], clamp(p / 0.6)); const w = []; water(w, 740, () => 870, 60, 540, t); K.geo(w, { alpha: 0.62, t, rock: 0 }); smoke(735, 590, clamp(u * 2 - 0.9), 0, t); fountain(735, 590, clamp(u * 3 - 1.8), 0, t); return [[230, 890], [930, 830], [770, 1090, 0, 110], [735, 580, 0, -130]];
    },
    rift(p, t, u) {
      const v = [], g = 40 + 250 * u, floor = 790 + 120 * u, wob = z => 16 * Math.sin(z * 2.2); mantle(v, 940); wall(v, () => floor, () => floor + 120, 540 - g, 540 + g, -0.02, [0.32, 0.24, 0.22], [0.5, 0.14, 0.06]); top(v, (x, z) => floor + 8 * rough(x + z * 80), 540 - g, 540 + g, -3.4, -0.02, [0.3, 0.23, 0.21], 0, 20, 10);
      crust(v, (x, z) => 740 + 60 * u * bump(x, 540 - g, 90) + 7 * rough(x + z * 70), () => 960, 60, 540 - g + 10); crust(v, (x, z) => 740 + 60 * u * bump(x, 540 + g, 90) + 7 * rough(x + z * 70), () => 960, 540 + g - 10, 1020); K.geo(v); for (let i = 0; i < 8; i++) magma(540 + 60 * Math.sin(i * 2 + t), lerp(1240, floor + 60, (i / 8 + t * 0.12) % 1), 70, 0.8);
      if (u > 0.7) { const w = []; water(w, floor - 55 * clamp(u * 3.3 - 2.3), () => floor, 540 - g, 540 + g, t); K.geo(w, { alpha: 0.65, t, rock: 0 }); } for (const m of [1, -1]) push([m * (g + 50) / 150, -0.25, 0.6], [m * Math.min(3.9, (g + 260) / 150), -0.25, 0.6], clamp(p / 0.6)); return [[170, 760], [540, 1090], [540, floor]];
    },
    erupt(p, t, u) {
      const v = [], R = (x, z) => Math.hypot(x - 540, z * 150), h = (x, z) => { const r = R(x, z); return 860 - 330 * Math.max(0, 1 - r / 330) - 7 * rough(x + z * 60) + 40 * Math.exp(-Math.pow(r / 34, 2)); }, up = clamp(u * 1.9), y = lerp(1100, 565, up), k = clamp(up * 5 - 4); mantle(v, 1000);
      crust(v, h, () => 1180, 60, 1020, { col: Q => Q[1] > 0.55 ? [0.33, 0.27, 0.26] : Q[1] > 0.15 ? [0.45, 0.36, 0.28] : ROCK[0] }); K.geo(v);
      K.solid("ball", { at: PX(540, 1140, 0), s: [1.7, 0.62, 0.42], col: [1, 0.42, 0.1], emis: 0.95 }); K.sprite(PX(540, 1140, 0.6), 2.3, [1, 0.35, 0.08], 0.5, 2); K.rod(PX(540, 1130, 0), PX(540, y, 0), 0.14, { col: [1, 0.5, 0.14], emis: 1 });
      for (let i = 0; i < 9; i++) K.solid("ball", { at: PX(540 + 9 * Math.sin(i * 3 + t * 4), lerp(1110, y, (i / 9 + t * 0.5) % 1), 0.14), s: 0.05, col: [1, 0.92, 0.65], emis: 1 });
      if (k > 0) { const q = clamp(u * 2.2 - 1.2); for (const a of [0.12, 1.1, 2.1, 3.02]) if (q > 0) K.solid(K.tube(Array.from({ length: 14 }, (_, i) => { const r = 16 + 260 * q * i / 13, x = 540 + Math.cos(a) * r, z = -Math.sin(a) * r / 150; return add(PX(x, h(x, z), z), [0, 0.03, 0.03]); }), 0.075), { col: [1, 0.38, 0.08], emis: 1 }); smoke(540, 550, k, 0, t); fountain(540, 566, k, 0, t); K.sprite(PX(540, 560, 0.1), 1.1, [1, 0.45, 0.1], 0.6 * k, 2); } return [[540, 1140, 0.4, 100], [540, 860, 0.1], [540, 480]];
    },
    quake(p, t, u, d) {
      const at = 0.38, k = easeOut((u - at) / 0.12), sh = u > at && u < 0.75 ? 7 * Math.sin(t * 47) * (0.75 - u) * 3 : 0, slip = 74 * k, fx = y => 540 + (y - 760) * 0.28;
      for (const m of [0, 1]) { const dy = (m ? slip * 0.6 : -slip * 0.4), v = [], f = x => 760 + 7 * rough(x) + dy, line = i => i === 5 ? () => 1300 : x => lerp(f(x), 1420 + dy, QS[i]) + (i ? 5 * Math.sin(x * 0.03 + i * 2) : 0), n = 26;
        ROCK.forEach((c, i) => { const A = [], ends = j => { const y0 = line(j)(540); return m ? [fx(y0) + sh, 1020 + sh] : [60 + sh, fx(y0) + sh]; }, [a0, b0] = ends(i), [a1, b1] = ends(i + 1); for (let q = 0; q <= n; q++) A.push([lerp(a0, b0, q / n), lerp(a1, b1, q / n)]); for (let q = 0; q < n; q++) { const [x0, x1] = A[q], [y0, y1] = A[q + 1], P = [PX(x0, line(i)(x0), 0), PX(x1, line(i + 1)(x1), 0), PX(y0, line(i)(y0), 0), PX(y1, line(i + 1)(y1), 0)]; for (const j of [0, 1, 2, 2, 1, 3]) v.push(...P[j], 0, 0, 1, ...(j % 2 ? dim(c, 0.86) : c), 0); } const e = m ? 1 : 0, E = m ? [b0, b1] : [a0, a1], F = [PX(E[0], line(i)(540), -3.4), PX(E[1], line(i + 1)(540), -3.4), PX(E[0], line(i)(540), 0), PX(E[1], line(i + 1)(540), 0)]; for (const j of [0, 1, 2, 2, 1, 3]) v.push(...F[j], e ? 1 : -1, 0, 0, ...dim(c, 0.8), 0); });
        const [a, b] = m ? [fx(760 + dy) + sh, 1020 + sh] : [60 + sh, fx(760 + dy) + sh]; top(v, (x, z) => f(x) + 6 * rough(x + z * 70) * (z < -0.05 ? 1 : 0), a, b, -3.4, 0, ROCK[0]); if (!m) { const y0 = f(540), y1 = y0 + slip + 4, P = [PX(fx(y0) + sh, y0, -3.4), PX(fx(y1) + sh, y1, -3.4), PX(fx(y0) + sh, y0, 0), PX(fx(y1) + sh, y1, 0)]; for (const j of [0, 1, 2, 2, 1, 3]) v.push(...P[j], 1, 0, 0, ...ROCK[2], 0); } K.geo(v);
        for (let i = 0; i < 8; i++) { const hh = 0.45 + (hash("h" + i + m) % 70) / 100, x = (m ? 700 : 130) + (i % 4) * 85 + sh, z = -0.55 - (i >> 2) * 1.25, w = 0.03 * sh * Math.sin(i * 2 + t * 40) / 7, o = PX(x, f(x), z), ax = { X: [1, 0, 0], Y: norm([w * 3, 1, 0]) }; plate(0.36, hh, 0.36, add(o, [0, hh / 2, 0]), ax, [0.5, 0.56, 0.68]); for (let j = 0; j < 4; j++) plate(0.09, 0.09, 0.03, add(o, [(j % 2 ? 0.085 : -0.085), hh - 0.14 - (j >> 1) * 0.17, 0.18]), ax, [1, 0.85, 0.5], { emis: 1 }); } }
      if (k > 0) { magma(fx(1060), 1060, 80, 0.9); for (let i = 0; i < 5; i++) { const q = ((u - at) * d * 0.55 + i / 5) % 1; K.line(K.circle(PX(fx(1060), 1060, 0.12), 0.27 + 3.2 * q, RX, UP), 11, [1, 0.8, 0.35, 0.95 * (1 - q)]); } K.lines(); } return [[fx(880), 880], [fx(1060), 1060, 0.3], [300, 700, -0.5, -170]];
    },
    island(p, t, u) {
      const v = [], h = (x, z) => 1040 - 480 * u * Math.max(0, 1 - Math.pow(Math.hypot(x - 540, z * 150) / (190 + 170 * u), 0.8)) - 8 * rough(x + z * 60), y = h(540, 0); mantle(v, 1120); crust(v, h, () => 1150, 60, 1020, { bare: true, col: Q => Q[1] > 1.36 ? [0.42, 0.62, 0.3] : Q[1] > 1.28 ? [0.85, 0.76, 0.55] : [0.4, 0.4, 0.44] }); K.geo(v);
      rise([[540, 1300], [546, 1150], [534, lerp(1150, y, 0.5)], [540, y + 4]], 1, t); if (y > 640) K.specks(140, 163, (i, r) => { const q = (r() + t * 0.3) % 1, o = PX(540 + (r() - 0.5) * 80, lerp(y, 645, q), -r()); return [...o, 0.8, 0.95, 1, 0.5, 0.05]; });
      const w = []; water(w, 640, x => Math.max(645, h(x, 0)), 60, 1020, t); K.geo(w, { alpha: 0.5, t, rock: 0 }); if (y < 640) smoke(540, y, 0.8, 0, t); return [[540, 1240], [230, 1050], [540, Math.max(520, y)]];
    },
    valley(p, t, u, d, s) {
      const v = [], mid = z => 540 + 46 * Math.sin(z * 1.5), h = (x, z) => 620 + 470 * u * Math.pow(bump(x, z > -0.01 ? 540 : mid(z), 120 + 90 * u), 1.4) + 7 * rough(x + z * 60) - (s.ice ? 60 : 0) * bump(x, 540, 900) * (z < -2 ? 1 : 0), y = h(540, 0), wd = s.ice ? 95 + 45 * u : 74; crust(v, h, () => 1250, 60, 1020, { snow: s.ice ? 1.3 : 0 }); K.geo(v);
      const w = [], N = 16, c = s.ice ? [0.8, 0.93, 1] : [0.3, 0.72, 1], P = (q, j) => { const z = 0.03 - 3.4 * j / N, x = (z > -0.01 ? 540 : mid(z)) + q * wd; return PX(x, h(z > -0.01 ? 540 : mid(z), z) - (s.ice ? 34 : 24) - (s.ice ? 10 : 3) * Math.sin(j + t * (s.ice ? 0.3 : 5)), z); }; for (let j = 0; j < N; j++) for (const [q, i] of [[-1, 0], [-1, 1], [1, 0], [1, 0], [-1, 1], [1, 1]]) w.push(...P(q, j + i), 0, 1, 0, ...c, 0.35); wall(w, () => y - (s.ice ? 34 : 24), () => y + 12, 540 - wd, 540 + wd, 0.03, c, dim(c, 0.7), 0.3, 8); K.geo(w, { alpha: 0.96, t, rock: 0 }); return [[540, y - 12, 0.05], [790, 900], [540, 640, -1.2]];
    },
  };
  const bump = (x, c, q) => Math.exp(-Math.pow((x - c) / q, 2)), rough = x => Math.sin(x * 0.045) * 0.5 + Math.sin(x * 0.11 + 1) * 0.3 + Math.sin(x * 0.23) * 0.2;

  // cards standing one under another: causes, steps, a list
  function cards(s, p, d, t, it, arrows) {
    const n = it.length, step = n > 3 ? 1.68 : 2.12, h = n > 3 ? 1.3 : 1.45, y0 = (n - 1) * step / 2 - 0.05, cs = cuesOf(s, n, d); let now = 0; cs.forEach((c, i) => { if (p >= c) now = i; });
    const pos = it.map((q, i) => { const k = easeOut((p - cs[i]) / 0.7), hot = i === now ? easeOut((p - cs[i]) / 0.4) : 0, off = i === now ? 0 : 1; return { k, hot, a: (1 - k) * -1.7 + 0.07 * Math.sin(t * 0.8 + i), o: [0, y0 - i * step, -5 * (1 - k) + 0.55 * hot], off }; });
    shown(() => {
      cam(s, p, d, { el0: 0.2, el: 0.08 }); back(t); K.floor(-3.75, t, m => it.forEach((q, i) => { const { k, hot, a, o } = pos[i]; if (k <= 0.02) return; const ax = turn(a), z = b => add(o, mul(ax.Z, b));
        if (hot > 0) plate(6.04, h + 0.14, 0.3, z(-0.08), ax, gold(), { emis: 0.85 * hot }); plate(5.9, h, 0.36, o, ax, mix3(DARK, [0.13, 0.19, 0.32], hot)); if (!m || i === n - 1) thing(q, add(z(0.55), mul(ax.X, -2.1)), h * (q.body ? 0.36 : 0.42), t, i, backOut((p - cs[i] - 0.15) / 0.5));
        if (arrows && i) K.arrow3([-2.15, o[1] + step - h / 2 - 0.02, 0.35], [-2.15, o[1] + h / 2 + 0.02, 0.35], easeInOut((p - cs[i] + 0.2) / 0.4), 0.09, { col: gold(), emis: 0.6 }); }));
    }, t);
    it.forEach((q, i) => { const { k, a, o, off } = pos[i], ax = turn(a); if (k > 0.35) words(q.text || q.display, add(add(o, mul(ax.Z, 0.2)), mul(ax.X, -1.3)), { size: 62, maxW: 610, lines: 2, align: "left", color: off ? "#ffffff" : YELLOW, alpha: clamp((k - 0.35) / 0.4) * (off ? 0.86 : 1) }, ax); });
  }

  const SHOW = {
    meter(s, p, d, t) {
      const v = Number(s.value) || 0, has = s.ref_value != null, ref = Number(s.ref_value) || 0, c0 = has ? cue(s, 0, 2, d) : 0, c1 = cue(s, 1, 2, d), k = easeInOut((p - c1) / 1.5), hi = Math.max(v, ref, 0) * 1.12 || 1, lo = Math.min(v, ref, 0) * 1.12, at = q => clamp((q - lo) / (hi - lo)), now = lerp(has ? ref : lo < 0 ? 0 : lo, v, k), b0 = on(p, c0), b1 = on(p, c1);
      if (s.what === "temperature") {
        const cold = v < 0 || (has && v < ref), col = cold ? COLD : HOT, x = -1.75, y = q => lerp(-1.55, 2.75, at(q)), yn = y(now), near = has && Math.abs(y(ref) - y(v)) < 1.5, yr = near ? y(ref) + (y(ref) >= y(v) ? 0.8 : -0.8) : y(ref), yy = clamp(yn, -1.9, 2.4);
        shown(() => { cam(s, p, d, { az0: 0.7, az: -0.28 }); back(t); K.floor(-3.3, t, () => {
          K.solid("cyl", { at: [x, -3.18, 0], s: [1.15, 0.12, 1.15], col: DARK }); K.solid("ball", { at: [x, -2.3, 0], s: 0.6, col, emis: 0.7 }); K.rod([x, -2.3, 0], [x, yn, 0], 0.21, { col, emis: 0.75 }); K.solid("ball", { at: [x, yn, 0], s: 0.21, col, emis: 0.9 }); K.sprite([x, yn, 0.4], 0.95, col, 0.55, 2); K.sprite([x, -2.3, 0.7], 1.5, col, 0.35, 2);
          for (let i = 0; i <= 10; i++) plate(i % 5 ? 0.2 : 0.38, 0.05, 0.05, [x + 0.62 + (i % 5 ? 0 : 0.09), lerp(-1.55, 2.75, i / 10), 0], {}, WHITE3, { emis: 0.35 });
          for (let i = 0; i < 9; i++) K.solid("ball", { at: [x + 0.1 * Math.sin(i * 2.1 + t), lerp(-2.2, yn, (i / 9 + t * 0.3) % 1), 0.2], s: 0.035, col: WHITE3, emis: 1 });
          if (has && b0 > 0.01) K.solid(K.tube(K.circle([x, y(ref), 0], 0.52 * b0), 0.055, "dyn_ring"), { col: WHITE3, emis: 0.7 });
          K.solid("ball", { at: [x, -2.3, 0], s: 0.78, col, glass: true }); K.solid("cyl", { at: [x, 0.45, 0], s: [0.37, 2.55, 0.37], col: [0.8, 0.9, 1], glass: true }); K.solid("ball", { at: [x, 3, 0], s: 0.37, col: [0.8, 0.9, 1], glass: true }); });
          if (b1 > 0) letters("m" + s.idx, counting(s.display, k), [1.25, yy + 0.3, 0.2], 0.95 * b1, 3.6, hex(mix3(col, [1, 1, 1], 0.12)), 0.12 * Math.sin(t)); }, t);
        words(s.label, [1.25, yy - 0.45, 0.2], { size: 56, maxW: 540, lines: 2, alpha: b1 }); if (has) { words(s.ref_display, [1.25, yr + 0.2, 0], { size: 62, maxW: 520, lines: 1, alpha: b0 }); words(s.ref_label, [1.25, yr - 0.26, 0], { size: 46, maxW: 520, lines: 1, alpha: b0 * 0.85 }); } return;
      }
      const R = 2.6, cy = -0.75, A = q => Math.PI * (1 - at(q)), N = 40, dir = a => [Math.cos(a), Math.sin(a), 0], C = i => i / N < 0.55 ? mix3(COLD, gold(), i / N / 0.55) : mix3(gold(), HOT, (i / N - 0.55) / 0.45), a = A(now) + 0.012 * Math.sin(t * 17) * k, tip = add([0, cy, 0.35], mul(dir(a), 1.95));
      shown(() => { cam(s, p, d, { az0: 0.6, az: -0.3, el0: 0.34 }); back(t); K.floor(-3.6, t, () => {
        for (let i = 0; i <= N; i++) { const w = Math.PI * (1 - i / N), lit = i / N <= at(now) + 0.001, z = on(p, i * 0.012, 0.4); if (z > 0.02) K.solid(K.rbox(0.62, 0.15, 0.5, 0.05), { at: add([0, cy, lit ? 0.08 : 0], mul(dir(w), R)), s: z, X: dir(w), Y: [-Math.sin(w), Math.cos(w), 0], col: lit ? C(i) : [0.12, 0.15, 0.21], emis: lit ? 0.75 : 0 }); }
        K.sprite(add([0, cy, 0.5], mul(dir(a), R)), 1.1, C(at(now) * N), 0.6, 2); K.arrow3([0, cy, 0.35], tip, 1, 0.075, { col: WHITE3, emis: 0.35 }); K.solid("cyl", Object.assign({ at: [0, cy, 0.25], s: [0.32, 0.22, 0.32], col: GREY }, { X: RX, Y: [0, 0, 1], Z: [0, -1, 0] }));
        if (has && b0 > 0) { const w = A(ref), e = dir(w); K.arrow3(add([0, cy, 0.3], mul(e, R + 0.36 + 0.55 * Math.max(0.55, e[1]))), add([0, cy, 0.3], mul(e, R + 0.34)), b0, 0.09, { col: WHITE3, emis: 0.7 }); } });
        if (b1 > 0) letters("m" + s.idx, counting(s.display, k), [0, -1.85, 0.5], 1.05 * b1, 5.8, hex(HOT), 0.12 * Math.sin(t)); }, t);
      words(s.label, [0, -2.8, 0.5], { size: 60, maxW: 880, lines: 1, alpha: b1 }); if (has) { words(s.ref_display, [0, 3.62, 0], { size: 56, maxW: 720, lines: 1, alpha: b0 }); words(s.ref_label, [0, 3.2, 0], { size: 46, maxW: 800, lines: 1, alpha: b0 * 0.85 }); }
    },

    particles(s, p, d, t) {
      const from = s.from || "gas", to = s.to || from, c1 = cue(s, 1, 2, d), u = easeInOut((p - c1) / 1.7), sq = s.squeeze ? u : 0, wet = s.kind === "water", B = lerp(4.3, 3.2, sq), heat = { gas: 1, liquid: 0.5, solid: 0 }, h = s.hot ? 1 : lerp(heat[from], heat[to], u), WG = { gas: 1, liquid: 0.6, solid: 0.1 }, wig = lerp(WG[from], WG[to], u), n = wet ? 27 : 64, col = mix3([0.2, 0.6, 1], [1, 0.36, 0.22], h), cy = 0.35;
      const tri = q => 1 - Math.abs((((q % 2) + 2) % 2) - 1) * 2, R = K.rnd(17), rs = Array.from({ length: n }, () => [R(), R(), R(), R()]), rr = wet ? 0.31 : 0.25, m = B / 2 - rr - 0.12, L = wet ? 3 : 4, spot = (st, i) => { const [a, b, c, e] = rs[i], x = i % L, z = Math.floor(i / L) % L, y = Math.floor(i / L / L);
        if (st === "gas") return [tri(a * 2 + t * (0.3 + 0.4 * c)) * m, tri(b * 2 + t * (0.25 + 0.45 * a)) * m, tri(c * 2 + t * (0.28 + 0.4 * e)) * m]; const g = 2 * m / (L - 1); if (st === "solid") return [-m + x * g, -m + y * g, -m + z * g];
        return [clamp(-m + x * g + 0.32 * Math.sin(t * (0.9 + c) + i), -m, m), -m + y * 0.6 + 0.12 * Math.sin(t * 1.7 + i * 1.3) + 0.1 * a, clamp(-m + z * g + 0.32 * Math.cos(t * (0.8 + a) + i * 2), -m, m)]; }, H2 = B / 2, E = [-H2, H2];
      shown(() => { cam(s, p, d, { az0: 0.95, az: 0.25, el0: 0.36, el: 0.2, D: 13.2 }); back(t); K.floor(-2.75, t, mir => {
        for (let i = 0; i < n; i++) { if (mir && i > 15) break; const o = add([0, cy, 0], add(mix3(spot(from, i), spot(to, i), u), mul([Math.sin(t * 23 + i * 2), Math.cos(t * 27 + i), Math.sin(t * 25 + i * 3)], 0.035 * wig))); K.solid("ball", { at: o, s: rr, col: wet ? [0.9, 0.16, 0.12] : col, emis: 0.15 + 0.2 * h, gloss: 0.8 });
          if (wet) { const w = lerp(t * (0.6 + i % 3) * wig + i, (i % 2) * Math.PI, to === "solid" ? u : 0); for (const q of [-0.91, 0.91]) K.solid("ball", { at: add(o, [Math.sin(q + w) * 0.31, Math.cos(q + w) * 0.31, 0.06]), s: 0.18, col: WHITE3 }); } }
        for (const a of E) for (const b of E) { const o = { col: s.squeeze ? gold() : [0.7, 0.85, 1], emis: 0.6 }; K.rod([a, cy + b, -H2], [a, cy + b, H2], 0.035, o); K.rod([-H2, cy + a, b], [H2, cy + a, b], 0.035, o); K.rod([a, cy - H2, b], [a, cy + H2, b], 0.035, o); }
        if (s.squeeze) for (const e of [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, 0, 1]]) { const q = 0.1 * Math.sin(t * 7), o = [0, cy, 0]; K.arrow3(add(o, mul(e, H2 + 1 + q)), add(o, mul(e, H2 + 0.08 + q)), on(p, c1 - 0.4), 0.14, { col: gold(), emis: 0.55 }); }
        K.solid(K.rbox(B, B, B, 0.1, "dyn_glass"), { at: [0, cy, 0], col: [0.75, 0.88, 1], glass: true, alpha: 0.35 }); }); }, t);
      const a = clamp(p / 0.4), u2 = on(p, c1 + 0.3), o = [0, -3.35, 0.6]; if (s.from_label && s.to_label) { words(s.from_label, o, { size: 64, maxW: 900, lines: 1, alpha: a * (1 - u2) }); words(s.to_label, o, { size: 70, maxW: 900, lines: 1, color: YELLOW, glow: YELLOW, alpha: u2 }); } else words(s.to_label || s.from_label || s.label, o, { size: 66, maxW: 900, lines: 1, alpha: a, color: YELLOW });
    },

    forces(s, p, d, t) {
      const cin = s.in_label ? cue(s, 0, 2, d) : 99, cout = s.out_label ? cue(s, 1, 2, d) : 99, late = easeInOut((p - Math.max(cin < 99 ? cin : 0, cout < 99 ? cout : 0) - 0.8) / Math.max(1.2, d * 0.4)), R = 1.3 * (1 + (s.wins === "in" ? -0.38 : s.wins === "out" ? 0.3 : 0.02 * Math.sin(t * 3)) * (s.wins ? late : 1)), o = [0, 0.2, 0];
      const dirs = Array.from({ length: 14 }, (_, i) => { const y = 1 - (i + 0.5) / 14 * 2, a = i * 2.39996 + 0.4, q = Math.sqrt(1 - y * y); return [Math.cos(a) * q, y, Math.sin(a) * q]; });
      shown(() => { cam(s, p, d, { az0: 0.9, az: -0.5, el0: 0.35, D: 12.2 }); back(t); thing(s.body ? { body: s.body } : { icon: s.icon || "⚖️" }, o, R, t, 0, backOut(p / 0.6));
        dirs.forEach((e, i) => { const m = 0.09 * Math.sin(t * 6), a = i % 2 === 0; if (s.in_label && (a || !s.out_label)) K.arrow3(add(o, mul(e, 2.75)), add(o, mul(e, R + 0.2 + m)), on(p, cin, 0.7), s.wins === "in" ? 0.13 : 0.09, { col: COLD, emis: 0.45 }); if (s.out_label && (!a || !s.in_label)) K.arrow3(add(o, mul(e, R + 0.16)), add(o, mul(e, 2.6 + m)), on(p, cout, 0.7), s.wins === "out" ? 0.13 : 0.09, { col: HOT, emis: 0.45 }); }); }, t);
      say(s.out_label, W / 2, 330, { size: 66, maxW: 760, lines: 1, color: "#ff6a55", glow: "#ff6a55", alpha: on(p, cout) }); say(s.in_label, W / 2, 1310, { size: 66, maxW: 900, lines: 1, color: "#5cc8ff", glow: "#5cc8ff", alpha: on(p, cin) });
    },

    flow(s, p, d, t) {
      const c0 = cue(s, 0, 3, d), c1 = cue(s, 1, 3, d), c2 = cue(s, 2, 3, d), k = on(p, c1, 1.2), F = FLOW[s.kind] || FLOW.matter, A = [-1.75, 2.05, 0], B = [1.75, -1.75, 0], path = q => add(mix3(A, B, q), [0.9 * Math.sin(Math.PI * q), 0.7 * Math.sin(Math.PI * q), 1.5 * Math.sin(Math.PI * q)]), a = s.from || {}, b = s.to || {}, heavy = ["water", "lava", "matter"].includes(s.kind || "matter");
      shown(() => { cam(s, p, d, { az0: 0.75, az: -0.35 }); back(t); K.floor(-3.6, t, m => {
        thing(a, A, 1.1, t, 0, backOut((p - c0 + 0.3) / 0.5), F[0]); thing(b, B, 1.1, t, 2, backOut((p - Math.min(c1, 0.8)) / 0.5), WHITE3); if (k <= 0.02) return;
        const pts = Array.from({ length: 30 }, (_, i) => path(0.2 + 0.6 * k * i / 29)); K.solid(K.tube(pts, q => (heavy ? 0.2 : 0.09) * Math.sin(Math.PI * clamp(q * 0.9 + 0.08)) * (1 + 0.15 * Math.sin(q * 22 - t * 9))), { col: F[0], emis: 0.8, alpha: heavy ? 0.85 : 0.5 });
        if (heavy) for (let i = 0; i < 18; i++) { const q = (i / 18 + t * 0.28) % 1; if (q < k) K.solid("ball", { at: add(path(0.2 + 0.6 * q), [0.28 * Math.sin(i * 2.4), 0.28 * Math.cos(i * 3.1), 0.2 * Math.sin(i)]), s: 0.08 + 0.05 * (i % 3), col: F[1], emis: s.kind === "lava" ? 0.9 : 0.3 }); }
        K.specks(m ? 120 : 520, 171, (i, r) => { const q = (r() + t * (0.28 + 0.2 * r())) % 1, w = 0.42 * Math.sin(Math.PI * q) + 0.06, o = path(0.18 + 0.64 * q), g = r() * TAU_; return [o[0] + Math.cos(g) * w * r(), o[1] + Math.sin(g) * w * r(), o[2] + (r() - 0.5) * w, ...F[i % 2], q < k ? 0.9 * Math.sin(Math.PI * q) : 0, 0.05 + 0.07 * r()]; }); }); }, t);
      words(a.text, [1.15, 2.6, 0], { size: 58, maxW: 520, lines: 2, alpha: on(p, c0) }); words(b.text, [-1.2, -2.2, 0], { size: 58, maxW: 520, lines: 2, alpha: on(p, c1) }); words(s.label, [-1.05, -0.15, 0.6], { size: 62, maxW: 400, lines: 2, color: hex(F[0]), glow: hex(F[0]), alpha: on(p, c2) });
    },

    chain(s, p, d, t) { cards(s, p, d, t, s.items, true); },

    cycle(s, p, d, t) {
      const it = s.items, n = it.length, R = 2.2, cs = cuesOf(s, n, d), all = cs[n - 1] + 0.7, ang = i => Math.PI / 2 - i / n * TAU_, tilt = 0.5, P = a => [Math.cos(a) * R, 0.25 + Math.sin(a) * R * Math.cos(tilt) * 1.08, -Math.sin(a) * R * Math.sin(tilt)], arcTo = Array.from({ length: n }, (_, i) => easeInOut((p - (i < n - 1 ? cs[i + 1] : all) + 0.45) / 0.6)).reduce((a, b) => a + b, 0) / n;
      const pts = (k, m) => Array.from({ length: m + 1 }, (_, i) => P(ang(0) - TAU_ * k * i / m));
      shown(() => { cam(s, p, d, { az0: 0.7, az: -0.35, el0: 0.4, el: 0.16 }); back(t); K.floor(-3.5, t, () => { K.solid(K.tube(pts(1, 60), 0.08, "dyn_t0"), { col: GREY }); if (arcTo > 0.01) K.solid(K.tube(pts(arcTo, 60), 0.13, "dyn_t1"), { col: gold(), emis: 0.8 });
        if (p > all - 0.6) for (let j = 0; j < 4; j++) { const o = P(ang(0) - (t * 1.3 + j * TAU_ / 4)); K.solid("ball", { at: o, s: 0.2, col: WHITE3, emis: 0.9 }); K.sprite(o, 0.6, gold(), 0.7, 2); } it.forEach((q, i) => thing(q, add(P(ang(i)), [0, 0, 0.25]), 0.82, t, i, backOut((p - cs[i]) / 0.5))); }); }, t);
      it.forEach((q, i) => { const o = P(ang(i)), level = Math.abs(Math.sin(ang(i))) < 0.3, sideways = Math.abs(Math.cos(ang(i))) > 0.3; words(q.text, level ? [o[0] * 0.36, o[1], 0.3] : add(o, [sideways ? -o[0] * 0.08 : 0, i ? -1.2 : 1.15, 0.3]), { size: 58, maxW: level ? 215 : sideways ? 420 : 760, lines: 2, alpha: on(p, cs[i]) }); });
    },

    versus(s, p, d, t) {
      const it = s.items.slice(0, 2), cs = cuesOf(s, 2, d), C = [COLD, HOT], pos = it.map((q, i) => { const k = easeOut((p - cs[i]) / 0.7), m = i ? 1 : -1; return { k, ax: turn(m * (1 - k) * 1.9 + 0.09 * Math.sin(t * 0.8 + i * 2)), o: [m * (1 - k) * 5, i ? -1.75 : 1.65, 0] }; }), kv = backOut((p - cs[1]) / 0.5);
      shown(() => { cam(s, p, d, { az0: 0.5, az: -0.24, el0: 0.22, el: 0.08 }); back(t); K.floor(-3.6, t, () => it.forEach((q, i) => { const { k, ax, o } = pos[i]; if (k <= 0.02) return; const z = b => add(o, mul(ax.Z, b)); plate(6.24, 2.84, 0.3, z(-0.1), ax, C[i], { emis: 0.7 }); plate(6.08, 2.68, 0.42, o, ax, mix3(DARK, C[i], 0.1)); thing(q, add(z(0.8), mul(ax.X, -1.85)), 0.98, t, i * 2, backOut((p - cs[i] - 0.1) / 0.6), C[i]); }));
        if (kv > 0) { K.solid("cyl", { at: [0, -0.05, 0.62], s: [0.46 * kv, 0.13, 0.46 * kv], X: RX, Y: [0, 0, 1], Z: [0, -1, 0], col: gold(), emis: 0.35 }); letters("vs", "VS", [0, -0.05, 0.86], 0.42 * kv, 0.8, "#1a2030", 0, 0.12); } }, t);
      it.forEach((q, i) => { const { k, ax, o } = pos[i], a = clamp((k - 0.5) / 0.4), at = y => add(add(o, mul(ax.Z, 0.24)), add(mul(ax.X, 1.1), [0, y, 0])), c = hex(mix3(C[i], [1, 1, 1], 0.2)); if (a <= 0) return; if (q.display) { words(counting(q.display, easeOut((p - cs[i]) / 1.1)), at(0.42), { size: 92, maxW: 540, lines: 1, color: c, glow: c, alpha: a }, ax); words(q.text, at(-0.45), { size: 54, maxW: 540, lines: 2, alpha: a }, ax); } else words(q.text, at(0), { size: 68, maxW: 540, lines: 3, color: c, alpha: a }, ax); });
    },

    section(s, p, d, t) {
      const it = s.items, n = it.length, cs = cuesOf(s, n, d), h = 930 / n, solid = s.kind === "ground" || s.kind === "ice", PAL = ({ ground: ["#6f8f4a", "#8a6440", "#6b4a36", "#4a3430", "#b5432a"], ocean: ["#39b6e6", "#1c7fc0", "#0f4f8c", "#0a357a", "#07215a"], ice: ["#a9dcf2", "#62aed6", "#3d8cbd", "#28699a", "#1a4a75"], air: ["#101a4c", "#1d3672", "#3468b0", "#6ca6dc", "#a9d3f0"] }[s.kind] || ["#d9c6a0", "#b78f62", "#8f6a4c", "#6a4d3c", "#c24a2a"]).map(h3); let now = 0; cs.forEach((c, i) => { if (p >= c) now = i; });
      const out = i => (i === now ? 0.45 * on(p, cs[i], 0.6) : 0.45 * (p >= cs[i] ? 1 - on(p, cs[now], 0.6) : 0)), y = i => 380 + i * h, edge = i => (x, z = 0) => y(i) + (i && i < n ? 11 * Math.sin(x * 0.018 + i * 2 + z * 1.4 + (solid ? 0 : t)) : i ? 0 : (solid ? 10 * rough(x + z * 70) : 7 * Math.sin(x * 0.03 + t * 2 + z * 2)));
      let my = y(0) + 10, last = my; it.forEach((_, i) => { const to = y(i) + h / 2; if (p >= cs[i]) my = lerp(last, to, easeInOut((p - cs[i]) / 0.9)); last = to; });
      shown(() => { cam(s, p, d, { az0: 0.75, az: 0.22, el0: 0.4, el: 0.18, D: 13.6, D0: 16.5, at: [0, 0, -0.6] }); back(t); K.floor(-3.2, t, () => { const v = []; for (let i = 0; i < n; i++) { const c = dim(PAL[Math.round(i * (PAL.length - 1) / Math.max(1, n - 1))], 0.45 + 0.65 * on(p, cs[i])), z = out(i), f = edge(i), g = edge(i + 1), a = 90, b = 990; wall(v, x => f(x, z), x => g(x, z), a, b, z, c, dim(c, 0.8), i === now ? 0.25 : 0); side(v, f(a, z), g(a, z), a, -3, z, dim(c, 0.75), -1); side(v, f(b, z), g(b, z), b, -3, z, dim(c, 0.75), 1); top(v, f, a, b, -3, z, c, 0, 40, 10); wall(v, g, x => g(x, z) + 0.5, a, b, z, dim(c, 0.4), dim(c, 0.4), 0, 4); } K.geo(v, { rock: solid || !s.kind ? 1 : 0, t }); });
        const o = PX(205, my, 0.75), T = PX(205, 340, 0.75); K.rod(T, o, 0.055, { col: gold(), emis: 1 }); K.solid("ball", { at: o, s: 0.17 + 0.02 * Math.sin(t * 5), col: WHITE3, emis: 0.9 }); K.sprite(o, 0.75, gold(), 0.8, 2); }, t);
      it.forEach((q, i) => { const k = on(p, cs[i]), o = PX(330 + (1 - k) * 60, y(i) + h / 2 - (q.display ? 28 : 0), out(i) + 0.03); words(q.text, o, { size: 62, maxW: 620, lines: 1, align: "left", alpha: k }); if (q.display) words(q.display, sub(o, [0, 0.47, 0]), { size: 48, maxW: 620, lines: 1, align: "left", color: YELLOW, alpha: k }); });
    },

    share(s, p, d, t) {
      const v = clamp(Number(s.value) || 0, 0, 100), c = cue(s, 1, 2, d), k = easeInOut((p - c) / 1.4), g = 0.55, lit = Math.round(v * k), b = on(p, c);
      shown(() => { cam(s, p, d, { az0: 0.85, az: -0.35, el0: 0.36, el: 0.15 }); back(t); K.floor(-3.05, t, m => { for (let i = 0; i < 100; i++) { const row = Math.floor(i / 10), a = backOut((p - (i % 10 + row) * 0.03) / 0.4); if (a <= 0 || (m && row < 7)) continue; const L = i < lit, o = [(i % 10 - 4.5) * g, 1.75 - row * 0.48, L ? 0.4 + 0.07 * Math.sin(t * 3 + i) : 0]; K.solid("ball", { at: o, s: (L ? 0.235 : 0.19) * a, col: L ? gold() : [0.22, 0.28, 0.38], emis: L ? 0.45 : 0 }); if (L && !m) K.sprite(o, 0.42, gold(), 0.25, 2); } }); if (b > 0) letters("m" + s.idx, counting(s.display, k), [0, 2.85, 0.2], 1.15 * b, 5.8, YELLOW, 0.14 * Math.sin(t)); }, t);
      words(s.label, [0, -3.42, 0.5], { size: 58, maxW: 900, lines: 1, alpha: on(p, 0.3) });
    },

    // years along a road; the camera drives from one to the next
    history(s, p, d, t) {
      const it = s.items, n = it.length, cs = cuesOf(s, n, d), G = 10.5; let f = 0; cs.forEach((c, i) => { if (i) f += easeInOut((p - c + 0.75) / 1.0); }); const x = i => (i % 2 ? 1 : -1) * 0.9, xf = lerp(x(Math.floor(f)), x(Math.floor(f) + 1), f - Math.floor(f)) * (f >= n - 1 && Math.floor(f) >= n - 1 ? 0 : 1), xc = f >= n - 1 ? x(n - 1) : xf, side = (s.idx || 0) % 2 ? 1 : -1, z = -f * G, at = [xc, 0, z];
      shown(() => { K.look([xc + side * (1.9 * Math.cos(p * 0.35)) - 0.4 * xc, 1.1 + 0.2 * Math.sin(p * 0.7), z + 11.2 - 0.12 * p], [xc, -0.55, z], 55, 0); back(t); K.floor(-3.0, t, m => { K.solid(K.tube(Array.from({ length: 50 }, (_, i) => { const q = -0.6 + (n + 0.4) * i / 49, j = clamp(q, 0, n - 1), a = Math.floor(j); return [lerp(x(a), x(Math.min(n - 1, a + 1)), easeInOut(j - a)), -2.93, -q * G]; }), 0.07), { col: gold(), emis: 0.9 });
        it.forEach((q, i) => { if (i < f - 0.72) return; const o = [x(i), 0, -i * G], k = on(p, cs[i] - 0.5, 0.5); K.solid("cyl", { at: add(o, [0, -2.65, 0]), s: [1.25, 0.32, 1.25], col: mix3(DARK, GREY, 0.3) }); K.solid("cyl", { at: add(o, [0, -2.32, 0]), s: [1.27, 0.03, 1.27], col: gold(), emis: 0.9 * (0.25 + 0.75 * k) }); thing(q, add(o, [0, -0.95, 0]), 1.15, t, i, 0.35 + 0.65 * backOut((p - cs[i] + 0.4) / 0.5)); if (!m && k > 0) letters("h" + s.idx + "_" + i, q.display, add(o, [0, 1.35, 0]), 1.15 * k, 5.6, YELLOW, 0.12 * Math.sin(t + i)); }); }); }, t);
      it.forEach((q, i) => { const a = on(p, cs[i]) * clamp(1.5 - Math.abs(f - i) * 3); words(q.text, [x(i), 2.5, -i * G], { size: 60, maxW: 800, lines: 2, alpha: a }); });
    },

    terrain(s, p, d, t) {
      const it = s.items || [], n = Math.max(1, it.length), u = easeInOut((p - 0.5) / Math.max(1.5, d - 1.8)), fn = LAND[s.kind] || LAND.valley; let A = [];
      shown(() => { cam(s, p, d, { az0: 0.72, az: 0.2, el0: 0.5, el: 0.27, D0: 16, D: 12.7, at: [0, 0, -0.9] }); back(t); K.floor(-3.2, t, () => { A = fn(p, t, u, d, s); }); }, t);
      it.slice(0, A.length).forEach((q, i) => { const [x, y, z = 0.05, off] = A[i], o = at2d(PX(x, y, z)); if (o) pillAt(q.text, o, o.x, o.y + (off ?? (i % 2 ? 100 : -105)), on(p, cue(s, i, n, d))); });
    },

    depth(s, p, d, t) {
      const it = s.items, n = it.length, cs = cuesOf(s, n, d), m = it.map((q, i) => Number(q.depth) || (i ? 1000 * i : 0)), G = 9; let f = 0; cs.forEach((c, i) => { if (i) f += easeInOut((p - c + 0.7) / 1.0); });
      const i0 = Math.min(n - 1, Math.floor(f)), now = lerp(m[i0], m[Math.min(n - 1, i0 + 1)], f - i0), dark = clamp(Math.log(1 + now / 12) / Math.log(1 + 1000 / 12)), y = -f * G, L = Math.pow(1 - dark, 1.4), lamp = dark > 0.6 ? [0.3, 0.9, 1] : [0.8, 0.95, 1];
      shown(() => { K.look([1.6 * Math.sin(p * 0.35), y + 0.5 + 0.2 * Math.sin(p * 0.6), 12.6 - 0.15 * p], [0, y - 0.6, 0], 55, 0.04 * Math.sin(p * 0.5)); K.air(t, { water: 1, Ld: norm([0.15, 1, -0.3]), top: mix3([0.01, 0.03, 0.08], [0.25, 0.72, 0.88], L), hor: mix3([0.003, 0.01, 0.03], [0.05, 0.36, 0.58], L), sunc: mix3([0.01, 0.03, 0.05], [0.6, 0.95, 1], L), cloud: 0 });
        K.specks(520, 181, (i, r) => [(r() - 0.5) * 13 + 0.3 * Math.sin(t * 0.4 + i), y + ((r() * 16 + t * 0.15 + f * 3) % 16) - 8, 7 - r() * 14, 0.7, 0.95, 1, 0.2 + 0.3 * r(), 0.03 + 0.05 * r()]); if (dark > 0.5) K.specks(50, 182, (i, r) => [(r() - 0.5) * 10 + Math.sin(t * 0.4 + i), y + (r() - 0.5) * 10, 3 - r() * 9, 0.3, 1, 0.9, (dark - 0.5) * (0.7 + 0.7 * Math.sin(t * 2 + i * 3)), 0.12]);
        K.rod([-2.95, y + 9, 0], [-2.95, y - 9, 0], 0.04, { col: WHITE3, emis: 0.4 }); for (let i = Math.ceil((-y - 6) / 0.45); i < (-y + 6) / 0.45; i++) if (i >= 0) plate(i % 5 ? 0.24 : 0.46, 0.06, 0.06, [-2.95 + (i % 5 ? 0.12 : 0.23), -i * 0.45, 0], {}, WHITE3, { emis: 0.4 });
        it.forEach((q, i) => { const k = on(p, cs[i]); if (k <= 0 || Math.abs(i - f) > 0.95) return; const o = [0.25 + 0.2 * Math.sin(t * 0.9 + i), -i * G + 1.0, 0]; K.sprite(sub(o, [0, 0, 1.5]), 3, lamp, 0.35, 2); thing(q, o, 1.5, t, i, k, lamp); letters("d" + s.idx + "_" + i, q.display, [0.2, -i * G - 1.35, 0.3], 1.05 * k, 5.2, YELLOW, 0.12 * Math.sin(t)); }); }, t);
      it.forEach((q, i) => words(q.text, [0.2, -i * G - 2.35, 0.3], { size: 60, maxW: 800, lines: 2, alpha: on(p, cs[i]) * clamp(1.6 - Math.abs(i - f) * 3) }));
    },

    evolve(s, p, d, t) {
      const it = s.items, n = it.length, cs = cuesOf(s, n, d), SIZE = { nebula: 1.75, red_star: 1.8, blue_star: 1.45, sun: 1.25, white_dwarf: 0.55, neutron_star: 0.45, black_hole: 1.05, galaxy: 1.6 }; let i = 0; cs.forEach((c, j) => { if (p >= c) i = j; }); const k = easeOut((p - cs[i]) / 0.9), o = [0, 0.45, 0], X_ = j => lerp(-2.3, 2.3, n > 1 ? j / (n - 1) : 0.5), size = q => q.body ? SIZE[q.body] || 1.45 : 1.55;
      shown(() => { cam(s, p, d, { az0: 0.6, az: -0.5, el0: 0.3 }); back(t); K.floor(-3.55, t, m => { if (i && k < 1) thing(it[i - 1], o, size(it[i - 1]) * (1 + 0.25 * k), t, i - 1, 1 - k); thing(it[i], o, size(it[i]), t, i, i ? k : backOut(p / 0.6)); if (i && k < 1 && !m) K.sprite(o, 4.2 * k + 0.4, [1, 0.92, 0.8], 0.9 * (1 - k), 1.6);
        K.rod([-2.3, -3.1, 0.6], [2.3, -3.1, 0.6], 0.04, { col: GREY }); if (i) K.rod([-2.3, -3.1, 0.6], [lerp(X_(i - 1), X_(i), k), -3.1, 0.6], 0.06, { col: gold(), emis: 0.9 }); it.forEach((_, j) => K.solid("ball", { at: [X_(j), -3.1, 0.6], s: j === i ? 0.19 + 0.02 * Math.sin(t * 4) : 0.13, col: j <= i ? gold() : GREY, emis: j <= i ? 0.7 : 0 })); });
        if (it[i].display) letters("e" + s.idx, it[i].display, [0, 2.95, 0.2], 0.85 * k, 5.8, YELLOW, 0.12 * Math.sin(t)); }, t);
      words(it[i].text, [0, -2.2, 0.8], { size: 72, maxW: 900, lines: 2, alpha: k });
    },

    bars(s, p, d, t) {
      const it = (s.items || []).slice(0, 4), n = it.length, max = Math.max(...it.map(q => Number(q.value) || 0), 1e-9), w = Math.min(1.35, 5.4 / n - 0.25), g = Math.min(2, 5.9 / n), xs = it.map((_, i) => (i - (n - 1) / 2) * g), ks = it.map((_, i) => backOut((p - (s.cues ? cue(s, i, n, d) : 0.4 + i * 0.6)) / 1)), hs = it.map((q, i) => Math.max(0.12, 4.7 * (Number(q.value) || 0) / max * Math.max(0, ks[i])));
      shown(() => { cam(s, p, d, { az0: 0.8, az: -0.38, el0: 0.4, el: 0.17, D: 13.2 }); back(t); K.floor(-2.8, t, () => it.forEach((q, i) => { if (ks[i] <= 0) return; const last = i === n - 1; K.solid(K.rbox(w, hs[i], w, 0.1, "dyn_bar"), { at: [xs[i], -2.8 + hs[i] / 2, 0], col: last ? gold() : mix3([0.35, 0.55, 0.8], [0.6, 0.7, 0.85], i / n), emis: last ? 0.3 : 0.05, gloss: 0.8 }); K.solid(K.rbox(w + 0.03, 0.07, w + 0.03, 0.03), { at: [xs[i], -2.8 + hs[i], 0], col: WHITE3, emis: 0.7 }); })); }, t);
      it.forEach((q, i) => { const a = clamp(ks[i] * 2), last = i === n - 1; words(q.display || fmtNum(Number(q.value) || 0, 0), [xs[i], -2.8 + hs[i] + 0.62, 0], { size: 58, color: last ? YELLOW : "#ffffff", maxW: g * 146, lines: 1, alpha: a }); words(q.label, [xs[i], -3.2, w / 2 + 0.3], { size: 44, maxW: g * 143, lines: 2, alpha: a }); });
    },

    number(s, p, d, t) {
      const v = Number(s.value) || 0, dec = Number.isInteger(v) ? 0 : Math.min(2, (String(v).split(".")[1] || "").length), k = easeOut(p / 1.3), str = fmtNum(dec ? v * k : Math.round(v * k), dec), hit = p > 1.3 ? 0.14 * Math.exp(-(p - 1.3) * 6) : 0;
      shown(() => { cam(s, p, d, { az0: 0.7, az: -0.35, el0: 0.32 }); back(t); K.floor(-1.9, t, () => { K.sprite([0, 0.5, -1.2], 3.4, gold(), 0.22, 2); if (p > 1.3) K.specks(160, 191, (i, r) => { const q = clamp((p - 1.3) / 1.4), a = r() * TAU_, w = q * (1.5 + 3 * r()); return [Math.cos(a) * w, 0.5 + Math.sin(a) * w * 0.8 - q * q, (r() - 0.5) * 3, ...gold(), 1 - q, 0.09]; }); letters("n" + s.idx, str, [0, 0.55, 0], 2 * backOut(p / 0.6) * (1 + hit), 6.1, YELLOW, (1 - easeOut(p / 1.1)) * 2.2 + 0.16 * Math.sin(t * 0.9), 0.6); }); }, t);
      words(s.unit, [0, -2.45, 0.6], { size: 80, maxW: 900, lines: 2, alpha: on(p, 0.35) });
    },
  };
  const LIST = q => typeof q === "string" ? { text: q } : q;
  return { SHOW, LOOKS: {}, kit: { cam, words, letters, thing, plate, cuesOf, shown, back, turn, gold, hex, dim, HOT, COLD, WHITE3, DARK, GREY, FLOW }, can: () => S3.ready(), draw(s, p, d, t) {
    if (s.cues && s.cues[0] > 0.25) s = Object.assign({}, s, { cues: [0.25, ...s.cues.slice(1)] });  // never an empty stage while its first part is awaited
    EX3.room = s.room || 0; X.save(); const kind = s.type === "explain" ? s.show : s.type; let q = s;
    if (kind === "list" || kind === "steps") q = Object.assign({}, s, { items: (s.steps || s.items || []).slice(0, 3).map(LIST) }); if (kind === "timeline") q = Object.assign({}, s, { items: (s.items || []).slice(0, 4).map(x => ({ display: x.when, text: x.text, icon: x.icon, body: x.body })) });
    (q.items || []).forEach((x, i) => { if (x && typeof x === "object") x.no = i + 1; });
    if (kind === "list" || kind === "steps") cards(q, p, d, t, q.items, kind === "steps"); else { const name = kind === "timeline" ? "history" : kind, other = s.look ? (EX3.LOOKS[name] || [])[s.look - 1] : null; (other || SHOW[name] || SHOW.chain)(q, p, d, t); }
    X.restore();
  } };
})();
// a 3D scene for everything that explains; greeting cards keep their own look
for (const kind of ["explain", "bars", "number", "list", "steps", "timeline"]) { const flat = SCENES[kind]; SCENES[kind] = (s, p, d, t) => D.cinema && EX3.can() && (kind === "number" || kind === "explain" || (s.items || s.steps || []).length) ? EX3.draw(s, p, d, t) : flat(s, p, d, t); }
