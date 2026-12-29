// More ways to draw the same explanation, so that no two videos look alike: animate.looks() gives every scene s.look,
// 0 is the drawing of explain3d.js, 1.. those of LOOKS here. NEW are kinds of explanation of their own.
(() => {
  const { cam, words, letters, thing, plate, cuesOf, shown, back, turn, gold, hex, dim, HOT, COLD, WHITE3, DARK, GREY, FLOW } = EX3.kit, K = S3.KIT, { cue, on, say } = EX, { add, sub, mul, norm, mix3 } = K, TAU = Math.PI * 2;
  const lie = { X: [1, 0, 0], Y: [0, 0, 1], Z: [0, -1, 0] }, lastOf = (cs, p) => { let i = 0; cs.forEach((c, j) => { if (p >= c) i = j; }); return i; };
  const num = v => { const m = String(v || "").replace(/[০-৯]/g, c => "০১২৩৪৫৬৭৮৯".indexOf(c)).replace(/,/g, "").match(/-?\d+(\.\d+)?/); return m ? Number(m[0]) : null; }, unit = v => String(v || "").replace(/[-০-৯\d.,\s]/g, "");
  const podium = (o, r, h, k, col = gold()) => { K.solid("cyl", { at: add(o, [0, -h / 2, 0]), s: [r, h / 2, r], col: mix3(DARK, GREY, 0.35), gloss: 0.8 }); K.solid("cyl", { at: add(o, [0, 0.015, 0]), s: [r * 1.02, 0.03, r * 1.02], col, emis: 0.25 + 0.75 * k }); };
  const beam = (o, k, col) => { if (k > 0) for (let i = 0; i < 9; i++) K.sprite(add(o, [0, 0.4 * i, -0.3]), 0.75 + 0.1 * i, col, 0.13 * k * (1 - i / 10), 2.2); };
  const LOOKS = {}, NEW = {};

  // causes: great slabs, each falls over and the next one stands behind it
  function dominoes(s, p, d, t) {
    const it = s.items, n = it.length, cs = cuesOf(s, n, d), G = 5.2, H = 4.9, y0 = -3.05; let f = 0; cs.forEach((c, i) => { if (i) f += easeInOut((p - c + 0.75) / 0.95); }); const side = (s.idx || 0) % 2 ? 1 : -1, z = -f * G;
    const S = it.map((_, i) => { const fall = i < n - 1 ? clamp((p - cs[i + 1] + 0.8) / 0.75) : 0, a = 1.46 * fall * fall, hit = i ? clamp((p - cs[i] + 0.12) / 0.7) : 1, rock = i && hit > 0 && hit < 1 ? 0.12 * Math.sin(hit * 9) * (1 - hit) : 0, b = a + rock; return { b, Y: [0, Math.cos(b), -Math.sin(b)], Z: [0, Math.sin(b), Math.cos(b)], o: [0, y0, -i * G] }; });
    shown(() => { K.look([side * (2.6 * Math.cos(p * 0.3)), 1.5 + 0.25 * Math.sin(p * 0.6), z + 11.8 - 0.1 * p], [0, -0.75, z], 55, 0); back(t); K.floor(y0, t, m => { for (let i = n - 1; i >= 0; i--) { if (i < f - 1.3) continue; const { Y, Z, o } = S[i], at = (y, q) => add(o, add(mul(Y, y), mul(Z, q))), hot = i === Math.round(f) ? 1 : 0; plate(4.7, H, 0.42, at(H / 2, -0.03), { X: [1, 0, 0], Y, Z }, mix3(GREY, gold(), 0.2 + 0.4 * hot), { emis: 0.25 * hot }); plate(4.5, H - 0.2, 0.46, at(H / 2, 0), { X: [1, 0, 0], Y, Z }, mix3(DARK, [0.13, 0.19, 0.32], hot)); if (!m) thing(it[i], at(H * 0.68, 0.75), 1.0, t, i, 1 - clamp(S[i].b * 1.6)); } }); }, t);
    it.forEach((q, i) => { const { Y, Z, o, b } = S[i], near = 1 - clamp(Math.abs(i - f) * 1.8 - 0.4); if (near > 0 && b < 0.9) words(q.text || q.display, add(o, add(mul(Y, H * 0.24), mul(Z, 0.26))), { size: 66, maxW: 610, lines: 2, color: "#ffffff", alpha: near }, { X: [1, 0, 0], Y }); });
  }
  // causes: a glowing ball drops from ledge to ledge
  function ledges(s, p, d, t) {
    const it = s.items, n = it.length, cs = cuesOf(s, n, d), step = Math.min(2.2, 6.2 / n), y0 = (n - 1) * step / 2 - 0.35, x = i => (i % 2 ? 1 : -1) * 1.75, P = i => [x(i), y0 - i * step, 0], i0 = lastOf(cs, p), hop = i0 < n - 1 ? clamp((p - cs[i0 + 1] + 0.55) / 0.55) : 0, A = P(i0), B = P(Math.min(n - 1, i0 + 1)), R = step * 0.36;
    const ball = add([lerp(A[0], B[0], hop) * (hop ? 1 : 1), lerp(A[1], B[1], hop * hop) + 0.32 + 1.0 * Math.sin(Math.PI * hop) * (1 - hop), 1.05], [(1 - hop) * -0.0, hop ? 0 : 0.14 * Math.abs(Math.sin(t * 4)), 0]);
    shown(() => { cam(s, p, d, { az0: 0.6, az: -0.22, el0: 0.34, el: 0.16 }); back(t); K.floor(-3.7, t, m => { it.forEach((q, i) => { const k = backOut((p - cs[i] + 0.35) / 0.5), o = P(i); if (k <= 0) return; const hot = i === i0 ? 1 : 0; K.solid(K.rbox(2.7, 0.24, 2.3, 0.1), { at: add(o, [-(1 - Math.min(1, k)) * (i % 2 ? -4 : 4), 0, 0]), col: mix3(DARK, GREY, 0.4), gloss: 0.8 }); plate(2.76, 0.07, 2.36, add(o, [-(1 - Math.min(1, k)) * (i % 2 ? -4 : 4), 0.12, 0]), {}, gold(), { emis: 0.2 + 0.7 * hot }); thing(q, add(o, [0, 0.12 + R * 1.05, -0.1]), R, t, i, backOut((p - cs[i]) / 0.5)); }); if (!m) { K.solid("ball", { at: ball, s: 0.2, col: WHITE3, emis: 1 }); K.sprite(ball, 0.75, gold(), 0.9, 2); } }); }, t);
    it.forEach((q, i) => words(q.text || q.display, add(P(i), [-x(i) * 1.88, 0.35, 0.3]), { size: 58, maxW: 430, lines: 2, color: i === i0 ? YELLOW : "#ffffff", alpha: on(p, cs[i]) }));
  }
  LOOKS.chain = [dominoes, ledges];

  // two things on pillars with light from above
  function podiums(s, p, d, t) {
    const it = s.items.slice(0, 2), cs = cuesOf(s, 2, d), C = [COLD, HOT], a = num(it[0].display), b = num(it[1].display), same = a != null && b != null && unit(it[0].display) === unit(it[1].display), hs = same && a !== b ? (a > b ? [2.5, 1.3] : [1.3, 2.5]) : [1.8, 1.8];
    const P = it.map((_, i) => { const k = easeOut((p - cs[i] + 0.2) / 0.8); return { k, o: [i ? 1.72 : -1.72, -3 + hs[i] * k, i ? -0.1 : 0.1] }; });
    shown(() => { cam(s, p, d, { az0: 0.75, az: -0.3, el0: 0.4, el: 0.14 }); back(t); K.floor(-3, t, m => { it.forEach((q, i) => { const { k, o } = P[i]; if (k <= 0.02) return; podium(o, 1.15, hs[i] * k, on(p, cs[i]), C[i]); thing(q, add(o, [0, 1.3, 0]), 1.12, t, i * 2, backOut((p - cs[i]) / 0.6), C[i]); if (!m) beam(add(o, [0, 0.4, -0.6]), on(p, cs[i]), C[i]); }); }); it.forEach((q, i) => { if (q.display && P[i].k > 0.5) letters("p" + s.idx + "_" + i, counting(q.display, easeOut((p - cs[i]) / 1.1)), add(P[i].o, [0, 3.05, 0.2]), 0.78 * on(p, cs[i]), 3, hex(mix3(C[i], [1, 1, 1], 0.25)), 0.1 * Math.sin(t + i)); }); }, t);
    it.forEach((q, i) => words(q.text, [P[i].o[0], -3.3, 1.35], { size: 54, maxW: 440, lines: 2, color: hex(mix3(C[i], [1, 1, 1], 0.35)), alpha: on(p, cs[i]) }));
  }
  // weights are laid on a balance
  function balance(s, p, d, t) {
    const it = s.items.slice(0, 2), cs = cuesOf(s, 2, d), a = num(it[0].display), b = num(it[1].display), same = a != null && b != null && unit(it[0].display) === unit(it[1].display), w = same ? Math.sign(b - a) : 0, u = clamp((p - cs[1]) / 1.6), one = clamp((p - cs[0]) / 0.7) * (1 - clamp((p - cs[1]) / 0.5)), g = -0.26 * one + w * 0.3 * (1 - Math.exp(-4 * u) * Math.cos(u * 9)) + (1 - u) * 0.05 * Math.sin(t * 3), top = [0, 2.1, 0], E = m => add(top, [m * 2.05 * Math.cos(g), -m * 2.05 * Math.sin(g) * 1, 0]), C = [COLD, HOT];
    const pan = i => sub(E(i ? 1 : -1), [0, 2.5, 0]); const gg = [Math.cos(g), -Math.sin(g), 0];
    shown(() => { cam(s, p, d, { az0: 0.6, az: -0.26, el0: 0.32, el: 0.12 }); back(t); K.floor(-3.3, t, () => { K.solid("cyl", { at: [0, -3.2, 0], s: [1.1, 0.1, 1.1], col: DARK }); K.rod([0, -3.2, 0], top, 0.11, { col: mix3(GREY, gold(), 0.5), gloss: 0.9 }); K.solid("ball", { at: top, s: 0.24, col: gold(), emis: 0.3 }); K.rod(E(-1), E(1), 0.09, { col: gold(), gloss: 0.9 });
      [0, 1].forEach(i => { const e = E(i ? 1 : -1), o = pan(i); for (const [x, z] of [[-0.95, 0], [0.95, 0], [0, 0.9], [0, -0.9]]) K.rod(e, add(o, [x, 0, z]), 0.02, { col: WHITE3 }); K.solid("cyl", { at: o, s: [1.12, 0.06, 1.12], col: C[i], emis: 0.3 }); thing(it[i], add(o, [0, 1.0 + 3 * (1 - easeOut((p - cs[i] + 0.15) / 0.45)), 0]), 0.9, t, i * 2, p > cs[i] - 0.15 ? 1 : 0, C[i]); }); }); }, t);
    it.forEach((q, i) => { const o = pan(i), k = on(p, cs[i]); words(q.display ? counting(q.display, easeOut((p - cs[i]) / 1)) : "", add(o, [0, -0.55, 1.1]), { size: 66, maxW: 420, lines: 1, color: hex(mix3(C[i], [1, 1, 1], 0.3)), alpha: k }); words(q.text, add(o, [0, q.display ? -1.15 : -0.65, 1.1]), { size: 50, maxW: 420, lines: 2, alpha: k }); });
  }
  LOOKS.versus = [podiums, balance];

  // an amount as two glass pipes that fill up
  LOOKS.meter = [(s, p, d, t) => {
    const v = Number(s.value) || 0, ref = Number(s.ref_value) || 0, c0 = cue(s, 0, 2, d), c1 = cue(s, 1, 2, d), hi = Math.max(v, ref) || 1, T = 4.7, y0 = -2.75, k0 = easeInOut((p - c0) / 0.8), k1 = easeInOut((p - c1) / 1.6), S = [[-1.65, ref, k0, COLD, 0.72], [1.45, v, k1, HOT, 1.02]], hs = S.map(q => Math.max(0.07, T * q[1] / hi) * q[2]);
    shown(() => { cam(s, p, d, { az0: 0.75, az: -0.3, el0: 0.38, el: 0.13 }); back(t); K.floor(y0 - 0.2, t, () => S.forEach(([x, , k, c, r], i) => { K.solid("cyl", { at: [x, y0 - 0.1, 0], s: [r * 1.2, 0.1, r * 1.2], col: DARK }); if (k > 0.01) { K.solid("cyl", { at: [x, y0 + hs[i] / 2, 0], s: [r * 0.9, hs[i] / 2, r * 0.9], col: c, emis: 0.55 }); K.solid("cyl", { at: [x, y0 + hs[i], 0], s: [r * 0.9, 0.03, r * 0.9], col: mix3(c, [1, 1, 1], 0.5), emis: 0.9 }); K.sprite([x, y0 + hs[i], 0.5], r * 1.5, c, 0.5 * k, 2); for (let j = 0; j < 9; j++) { const q = (j / 9 + t * 0.35) % 1; if (hs[i] > 0.5) K.solid("ball", { at: [x + r * 0.55 * Math.sin(j * 2.3), y0 + hs[i] * q, r * 0.75], s: 0.045 + 0.02 * (j % 3), col: WHITE3, emis: 0.8 }); } } K.solid("cyl", { at: [x, y0 + T / 2 + 0.08, 0], s: [r, T / 2 + 0.1, r], col: [0.75, 0.88, 1], glass: true }); }));
      if (k1 > 0) letters("m" + s.idx, counting(s.display, k1), [0.6, y0 + T + 0.95, 0.3], 0.95 * on(p, c1), 4.6, hex(mix3(HOT, [1, 1, 1], 0.15)), 0.1 * Math.sin(t)); }, t);
    const yr = Math.min(y0 + hs[0] + 0.45, y0 + T - 0.2); words(s.ref_display, [-1.65, yr, 0.85], { size: 58, maxW: 380, lines: 1, alpha: on(p, c0) }); words(s.ref_label, [-1.65, y0 - 0.55, 0.85], { size: 48, maxW: 400, lines: 2, alpha: on(p, c0) }); words(s.label, [1.45, y0 - 0.55, 1.05], { size: 50, maxW: 460, lines: 2, color: YELLOW, alpha: on(p, c1) });
  }];

  // a share: a ring that closes, or a tank that fills
  LOOKS.share = [(s, p, d, t) => {
    const v = clamp(Number(s.value) || 0, 0, 100), c = cue(s, 1, 2, d), k = easeInOut((p - c) / 1.5), N = 60, R = 2.45, o = [0, 0.2, 0], tl = 0.25 * Math.sin(t * 0.6);
    shown(() => { cam(s, p, d, { az0: 0.8, az: -0.25, el0: 0.3, el: 0.1 }); back(t); K.floor(-3.3, t, m => { for (let i = 0; i < N; i++) { const a = Math.PI / 2 - (i + 0.5) / N * TAU, e = [Math.cos(a) * Math.cos(tl), Math.sin(a), Math.cos(a) * Math.sin(tl)], lit = (i + 0.5) / N * 100 <= v * k, z = backOut((p - i * 0.008) / 0.4); K.solid(K.rbox(0.72, 0.2, 0.55, 0.06), { at: add(o, mul(e, R * (lit ? 1.05 : 1))), s: Math.max(0.01, z) * (lit ? 1.1 : 0.92), X: e, Y: norm([-Math.sin(a) * Math.cos(tl), Math.cos(a), -Math.sin(a) * Math.sin(tl)]), col: lit ? gold() : [0.2, 0.26, 0.36], emis: lit ? 0.6 : 0 }); } const a = Math.PI / 2 - v * k / 100 * TAU; if (k > 0 && !m) K.sprite(add(o, [Math.cos(a) * R, Math.sin(a) * R, 0.5]), 1.1, gold(), 0.8, 2); }); if (p > c) letters("m" + s.idx, counting(s.display, k), add(o, [0, 0, 0.3]), 1.25 * on(p, c), 3.5, YELLOW, 0.14 * Math.sin(t)); }, t);
    words(s.label, [0, -3.35, 0.6], { size: 58, maxW: 900, lines: 1, alpha: on(p, 0.3) });
  }, (s, p, d, t) => {
    const v = clamp(Number(s.value) || 0, 0, 100), c = cue(s, 1, 2, d), k = easeInOut((p - c) / 1.7), R = 1.75, T = 4.6, y0 = -2.7, h = Math.max(0.03, T * v / 100 * k), blue = [0.12, 0.5, 0.95];
    shown(() => { cam(s, p, d, { az0: 0.7, az: -0.3, el0: 0.42, el: 0.2 }); back(t); K.floor(y0 - 0.15, t, () => { K.solid("cyl", { at: [0, y0 - 0.08, 0], s: [R * 1.12, 0.08, R * 1.12], col: DARK }); K.solid("cyl", { at: [0, y0 + h / 2, 0], s: [R * 0.96, h / 2, R * 0.96], col: blue, emis: 0.35 }); K.solid("cyl", { at: [0, y0 + h, 0], X: norm([1, 0.03 * Math.sin(t * 2.2), 0]), Y: norm([-0.03 * Math.sin(t * 2.2), 1, 0.03 * Math.cos(t * 1.9)]), Z: [0, 0, 1], s: [R * 0.96, 0.05, R * 0.96], col: mix3(blue, [1, 1, 1], 0.45), emis: 0.6 });
      for (let i = 0; i < 16; i++) { const q = (i / 16 + t * 0.22) % 1; if (h > 0.4) K.solid("ball", { at: [R * 0.75 * Math.sin(i * 2.4), y0 + h * q, R * 0.62 * Math.abs(Math.cos(i * 1.7)) + 0.4], s: 0.05 + 0.02 * (i % 3), col: WHITE3, emis: 0.7 }); } for (let i = 0; i <= 10; i++) K.solid(K.tube(K.circle([0, y0 + T * i / 10, 0], R * 1.01), i % 5 ? 0.012 : 0.03, "dyn_mark"), { col: WHITE3, emis: 0.5 }); if (k > 0 && k < 1) K.rod([0, y0 + T + 1.2, 0], [0, y0 + h, 0], 0.14, { col: mix3(blue, [1, 1, 1], 0.3), emis: 0.5 }); K.solid("cyl", { at: [0, y0 + T / 2, 0], s: [R, T / 2 + 0.05, R], col: [0.8, 0.92, 1], glass: true }); });
      if (p > c) letters("m" + s.idx, counting(s.display, k), [0, y0 + Math.max(1.1, h * 0.55), R + 0.35], 1.2 * on(p, c), 4, YELLOW, 0.12 * Math.sin(t)); }, t);
    words(s.label, [0, -3.75, 1.2], { size: 60, maxW: 900, lines: 1, alpha: on(p, 0.3) });
  }];

  // a stream winding down from one thing to the other
  LOOKS.flow = [(s, p, d, t) => {
    const c0 = cue(s, 0, 3, d), c1 = cue(s, 1, 3, d), c2 = cue(s, 2, 3, d), k = on(p, c1, 1.3), F = FLOW[s.kind] || FLOW.matter, up = s.kind === "heat" || s.kind === "gas", A = [0, up ? -2.05 : 2.35, 0], B = [0, up ? 2.35 : -2.05, 0], a = s.from || {}, b = s.to || {}, path = q => { const w = 0.95 * Math.sin(Math.PI * q), g = q * TAU * 1.5 + 0.7 * t; return [Math.cos(g) * w, up ? lerp(-1.1, 1.35, q) : lerp(1.35, -1.1, q), Math.sin(g) * w]; };
    shown(() => { cam(s, p, d, { az0: 0.6, az: -0.4, el0: 0.35, el: 0.12 }); back(t); K.floor(-3.35, t, m => { podium([0, -3.0, 0], 1.3, 0.3, on(p, c1), F[0]); thing(a, A, 1.0, t, 0, backOut((p - c0 + 0.3) / 0.5), F[0]); thing(b, B, 1.0, t, 2, backOut((p - Math.min(c1, 0.8)) / 0.5), WHITE3); if (k <= 0.02) return;
      for (const h of [0, Math.PI]) K.solid(K.tube(Array.from({ length: 40 }, (_, i) => { const q = path(k * i / 39); return [q[0] * Math.cos(h) - q[2] * Math.sin(h), q[1], q[0] * Math.sin(h) + q[2] * Math.cos(h)]; }), q => 0.11 * (1 + 0.3 * Math.sin(q * 26 - t * 9)), "dyn_f" + (h ? 1 : 0)), { col: F[h ? 1 : 0], emis: 0.8 });
      K.specks(m ? 100 : 420, 172, (i, r) => { const q = (r() + t * (0.22 + 0.2 * r())) % 1, o = path(q), g = r() * TAU, w = 0.35; return [o[0] * (i % 2 ? 1 : -1) + Math.cos(g) * w * r(), o[1] + Math.sin(g) * w * r(), o[2] * (i % 2 ? 1 : -1), ...F[i % 2], q < k ? 0.8 * Math.sin(Math.PI * q) : 0, 0.05 + 0.06 * r()]; }); }); }, t);
    words(a.text, [up ? -1.95 : 1.95, up ? -2.1 : 2.5, 0], { size: 54, maxW: 330, lines: 2, alpha: on(p, c0) }); words(b.text, [up ? 1.95 : -1.95, up ? 2.5 : -2.1, 0], { size: 54, maxW: 330, lines: 2, alpha: on(p, c1) }); words(s.label, [2.15, 0.15, 0.9], { size: 54, maxW: 280, lines: 3, color: hex(F[0]), glow: hex(F[0]), alpha: on(p, c2) });
  }];

  // steps on a turntable that comes round and round
  LOOKS.cycle = [(s, p, d, t) => {
    const it = s.items, n = it.length, cs = cuesOf(s, n, d), all = cs[n - 1] + 1.3; let f = 0; cs.forEach((c, i) => { if (i) f += easeInOut((p - c + 0.45) / 0.8); }); f += Math.max(0, p - all) * 0.55; const now = Math.round(f) % n, R = 2.25, a = i => Math.PI / 2 - (i - f) / n * TAU, P = i => [Math.cos(a(i)) * R, -0.4, Math.sin(a(i)) * R];
    shown(() => { cam(s, p, d, { az0: 0.35, az: -0.12, el0: 0.62, el: 0.36, D: 13 }); back(t); K.floor(-1.75, t, m => { K.solid("cyl", { at: [0, -1.62, 0], s: [3.15, 0.12, 3.15], col: mix3(DARK, GREY, 0.3), gloss: 0.9 }); K.solid(K.tube(K.circle([0, -1.48, 0], 3.12), 0.05), { col: gold(), emis: 0.8 }); for (let j = 0; j < 12; j++) { const g = -t * 0.9 - j / 12 * TAU; K.solid("ball", { at: [Math.cos(g) * 1.15, -1.42, Math.sin(g) * 1.15], s: 0.05 + 0.07 * (j % 4) / 4, col: gold(), emis: 0.9 }); }
      it.forEach((q, i) => { const k = backOut((p - cs[i] + 0.2) / 0.5), hot = i === now ? 1 : 0; podium(add(P(i), [0, -0.75, 0]), 0.78, 0.35, hot * clamp(k)); thing(q, add(P(i), [0, 0.2 + 0.1 * hot, 0]), 0.8 + 0.15 * hot, t, i, k); }); }); if (p > cs[0]) letters("c" + s.idx + "_" + now, bnDigits(String(now + 1)), [0, 2.9, 0], 1.1, 2, YELLOW, 0.3 * Math.sin(t)); }, t);
    it.forEach((q, i) => { const w = Math.abs((((f - i) % n) + n) % n), near = 1 - clamp(Math.min(w, n - w) * 2.6 - 0.3); if (p > cs[i] - 0.1) words(q.text, [0, -2.75, 1.6], { size: 72, maxW: 860, lines: 2, color: "#ffffff", alpha: near }); });
  }];

  // amounts racing side by side
  LOOKS.bars = [(s, p, d, t) => {
    const it = (s.items || []).slice(0, 4), n = it.length, max = Math.max(...it.map(q => Number(q.value) || 0), 1e-9), g = Math.min(1.75, 5.8 / n), ys = it.map((_, i) => (n - 1) * g / 2 - i * g - 0.1), ks = it.map((_, i) => easeInOut((p - (s.cues ? cue(s, i, n, d) : 0.4 + i * 0.5)) / 1.3)), L = it.map((q, i) => Math.max(0.15, 5.6 * (Number(q.value) || 0) / max * ks[i]));
    shown(() => { cam(s, p, d, { az0: 0.55, az: -0.3, el0: 0.36, el: 0.14, D: 13 }); back(t); K.floor(-3.5, t, () => it.forEach((q, i) => { const last = i === n - 1, c = last ? gold() : mix3([0.3, 0.55, 0.9], [0.5, 0.75, 0.95], i / n); plate(6, 0.1, 0.7, [0, ys[i] - 0.33, 0], {}, DARK); if (ks[i] <= 0) return; K.solid(K.rbox(L[i], 0.42, 0.5, 0.1, "dyn_bar"), { at: [-2.95 + L[i] / 2, ys[i] - 0.05, 0], col: c, emis: 0.35, gloss: 0.8 }); K.solid("ball", { at: [-2.95 + L[i], ys[i] - 0.05, 0.05], s: 0.33, col: mix3(c, [1, 1, 1], 0.35), emis: 0.6 }); K.sprite([-2.95 + L[i], ys[i] - 0.05, 0.4], 0.9, c, 0.6, 2); })); }, t);
    it.forEach((q, i) => { const a = clamp(ks[i] * 3), last = i === n - 1; words(q.label, [-2.95, ys[i] + 0.5, 0.2], { size: 50, maxW: 480, lines: 1, align: "left", alpha: a }); words(q.display || fmtNum(Number(q.value) || 0, 0), [1.9, ys[i] + 0.5, 0.2], { size: 58, maxW: 330, lines: 1, color: last ? YELLOW : "#ffffff", alpha: a }); });
  }];

  // forces: two heavy plates press, the thing between them pushes back
  LOOKS.forces = [(s, p, d, t) => {
    const cin = s.in_label ? cue(s, 0, 2, d) : 99, cout = s.out_label ? cue(s, 1, 2, d) : 99, kin = easeInOut((p - cin) / 0.9), kout = easeInOut((p - cout) / 0.9), late = easeInOut((p - Math.max(cin < 99 ? cin : 0, cout < 99 ? cout : 0) - 0.8) / 1.6), R = 1.2 * (1 + (s.wins === "in" ? -0.32 : s.wins === "out" ? 0.32 : 0) * late), sh = 0.03 * Math.sin(t * 31) * kin, G = R + 0.28 + 1.15 * (1 - kin), o = [0, 0.05, 0];
    shown(() => { cam(s, p, d, { az0: 0.8, az: -0.42, el0: 0.32, el: 0.14 }); back(t); K.floor(-3.5, t, () => { thing(s.body ? { body: s.body } : { icon: s.icon || "⚖️" }, add(o, [sh, 0, 0]), R, t, 0, backOut(p / 0.6)); for (const m of [1, -1]) { if (s.in_label) { plate(4.2, 0.4, 2.6, add(o, [0, m * (G + 0.2), 0]), {}, mix3(DARK, COLD, 0.35), { emis: 0.1 * kin }); for (const x of [-1.3, 0, 1.3]) K.arrow3(add(o, [x, m * (G + 1.65 + 0.1 * Math.sin(t * 6)), 0]), add(o, [x, m * (G + 0.45), 0]), kin, 0.12, { col: COLD, emis: 0.5 }); } if (s.out_label) for (const y of [-0.55, 0.55]) K.arrow3(add(o, [m * (R + 0.15), y, 0.2]), add(o, [m * (R + 1.35 + 0.1 * Math.sin(t * 6)), y * 1.5, 0.2]), kout, 0.13, { col: HOT, emis: 0.5 }); } }); }, t);
    say(s.out_label, W / 2, 330, { size: 66, maxW: 760, lines: 1, color: "#ff6a55", glow: "#ff6a55", alpha: on(p, cout) }); say(s.in_label, W / 2, 1310, { size: 66, maxW: 900, lines: 1, color: "#5cc8ff", glow: "#5cc8ff", alpha: on(p, cin) });
  }];

  // years on a great block that turns over
  LOOKS.history = [(s, p, d, t) => {
    const it = s.items, n = it.length, cs = cuesOf(s, n, d), i = lastOf(cs, p), k = i ? easeInOut((p - cs[i]) / 0.7) : 1, a = (1 - k) * Math.PI / 2, j = k < 0.5 && i ? i - 1 : i, g = k < 0.5 && i ? -k * Math.PI / 2 * 2 * 0.5 : a, Y = [0, Math.cos(g), Math.sin(g)], Z = [0, -Math.sin(g), Math.cos(g)], o = [0, 1.75, 0], pop = i ? backOut((p - cs[i] - 0.2) / 0.5) : backOut(p / 0.5);
    shown(() => { cam(s, p, d, { az0: 0.6, az: -0.28, el0: 0.3, el: 0.12 }); back(t); K.floor(-3.4, t, () => { plate(5.6, 2.2, 1.5, o, { X: [1, 0, 0], Y, Z }, mix3(DARK, [0.13, 0.19, 0.32], 0.7)); plate(5.75, 0.09, 1.6, add(o, mul(Y, -1.1)), { X: [1, 0, 0], Y, Z }, gold(), { emis: 0.8 }); for (const m of [1, -1]) K.solid("cyl", { at: add(o, [m * 2.95, 0, 0]), s: [0.35, 0.14, 0.35], X: [0, 1, 0], Y: [1, 0, 0], Z: [0, 0, 1], col: gold(), emis: 0.3 }); podium([0, -2.75, 0.2], 1.4, 0.6, 1); thing(it[i], [0, -1.35, 0.2], 1.25, t, i, pop);
      it.forEach((_, q) => K.solid("ball", { at: [(q - (n - 1) / 2) * 0.6, 0.38, 1.0], s: q === i ? 0.14 : 0.09, col: q <= i ? gold() : GREY, emis: q <= i ? 0.8 : 0 })); }); }, t);
    if (Math.abs(g) < 1.2) words(it[j].display || it[j].text, add(o, add(mul(Z, 0.77), [0, 0, 0])), { size: 150, maxW: 780, lines: 1, color: YELLOW, alpha: clamp(1.4 - Math.abs(g)) }, { X: [1, 0, 0], Y }); if (it[i].display) words(it[i].text, [0, -3.2, 1.7], { size: 60, maxW: 880, lines: 2, alpha: on(p, cs[i] + 0.15) });
  }];

  // stages on pillars in a row, the camera moves along
  LOOKS.evolve = [(s, p, d, t) => {
    const it = s.items, n = it.length, cs = cuesOf(s, n, d), G = 5.4; let f = 0; cs.forEach((c, i) => { if (i) f += easeInOut((p - c + 0.5) / 0.9); }); const x = f * G, i = lastOf(cs, p), side = (s.idx || 0) % 2 ? 1 : -1;
    shown(() => { K.look([x + side * 2.2 * Math.cos(p * 0.4), 1.5, 11.6 - 0.08 * p], [x, -0.5, 0], 55, 0); back(t); K.floor(-3.1, t, m => { K.rod([0, -3.02, 0], [f * G, -3.02, 0], 0.07, { col: gold(), emis: 0.9 }); it.forEach((q, j) => { if (Math.abs(j - f) > 1.35) return; const o = [j * G, -1.9, 0], k = on(p, cs[j]); podium(o, 1.45, 1.1, k); if (!m) beam(add(o, [0, 0.4, -0.8]), k, gold()); thing(q, add(o, [0, 1.75, 0]), 1.45, t, j, 0.4 + 0.6 * backOut((p - cs[j] + 0.3) / 0.5)); if (j) K.arrow3([(j - 0.68) * G, -0.6, 0.4], [(j - 0.36) * G, -0.6, 0.4], on(p, cs[j] - 0.4), 0.15, { col: gold(), emis: 0.6 }); }); if (it[i].display) letters("e" + s.idx + "_" + i, it[i].display, [i * G, 2.75, 0.2], 0.9 * on(p, cs[i]), 5.6, YELLOW, 0.12 * Math.sin(t)); }); }, t);
    it.forEach((q, j) => words(q.text, [j * G, -3.05, 1.7], { size: 64, maxW: 820, lines: 2, alpha: on(p, cs[j]) * clamp(1.5 - Math.abs(j - f) * 3) }));
  }];

  // ---------- kinds of their own ----------
  // so many of one thing: from one to all of them
  NEW.times = (s, p, d, t) => {
    const n = clamp(Math.round(Number(s.value) || 10), 2, 1000), c0 = cue(s, 0, 2, d), c1 = cue(s, 1, 2, d), k = easeInOut((p - c1) / 1.8), M = Math.min(n, 125), per = M <= 10 ? Math.min(M, 5) : M <= 40 ? 5 : 8, deep = M <= 10 ? 1 : M <= 40 ? 2 : 3, g = 5.2 / per, r = g * 0.52, rows = Math.ceil(M / per / deep), q = { icon: s.icon, body: s.body }, one = 1 - easeInOut((p - c1 + 0.2) / 0.7), many = M > 40;
    shown(() => { cam(s, p, d, { az0: 0.75, az: -0.42, el0: 0.42, el: 0.2, D0: 13, D: 13.4 }); back(t); K.floor(-3.2, t, m => { if (one > 0.02) thing(q, [0, 0.1, 0.6], 1.7, t, 0, one * backOut((p - c0) / 0.5)); for (let i = 0; i < M; i++) { const a = backOut((k * 1.15 - i / M) / 0.15); if (a <= 0 || (m && i > per * deep)) continue; const x = i % per, z = Math.floor(i / per) % deep, y = Math.floor(i / per / deep), o = [(x - (per - 1) / 2) * g, -3.1 + r + y * Math.min(g, 5.2 / rows), (1 - z) * g * 0.95 + (1 - clamp(a)) * 0]; if (many && z) K.solid(K.rbox(r * 1.5, r * 1.5, r * 1.5, r * 0.3), { at: o, s: Math.min(1, a), col: mix3(gold(), [1, 1, 1], 0.15 * (i % 3)), emis: 0.2 }); else thing(q, add(o, [0, (1 - clamp(a)) * 2, 0]), r, t, i, Math.min(1.1, a)); } }); if (p > c1) letters("m" + s.idx, counting(s.display, k), [0, 2.75, 0.4], 1.15 * on(p, c1), 5.8, YELLOW, 0.12 * Math.sin(t)); }, t);
    words(s.ref_label, [0, 2.6, 0.5], { size: 62, maxW: 820, lines: 1, alpha: on(p, c0) * one }); words(s.label, [0, -3.45, 1.8], { size: 60, maxW: 900, lines: 1, alpha: on(p, c1 + 0.2) });
  };
  // time runs: a great clock whose hands race
  NEW.clock = (s, p, d, t) => {
    const c0 = cue(s, 0, 2, d), c1 = cue(s, 1, 2, d), k = easeInOut((p - Math.min(c0, 0.6)) / Math.max(1.6, c1 - c0 + 1.1)), R = 2.3, o = [0, 0.35, 0], ty = 0.18 * Math.sin(t * 0.5), ax = turn(ty), V = (a, r, z = 0) => add(o, add(mul(ax.X, Math.sin(a) * r), add([0, Math.cos(a) * r, 0], mul(ax.Z, z)))), run = TAU * 7 * k + t * 0.1, short = run / 12 + 0.8;
    shown(() => { cam(s, p, d, { az0: 0.7, az: -0.3, el0: 0.32, el: 0.1 }); back(t); K.floor(-3.35, t, () => { K.solid("cyl", { at: o, s: [R + 0.12, 0.3, R + 0.12], X: ax.X, Y: ax.Z, Z: [0, -1, 0], col: mix3(DARK, [0.1, 0.16, 0.3], 0.6), gloss: 0.8 }); K.solid(K.tube(Array.from({ length: 61 }, (_, i) => V(i / 60 * TAU, R + 0.12, 0.25)), 0.13, "dyn_rim"), { col: gold(), emis: 0.35 }); for (let i = 0; i < 60; i++) { const a = i / 60 * TAU, big = i % 5 === 0, lit = i / 60 < ((run / TAU) % 1); plate(big ? 0.13 : 0.05, big ? 0.36 : 0.17, 0.08, V(a, R - 0.3, 0.34), { X: add(mul(ax.X, Math.cos(a)), [0, -Math.sin(a), 0]), Y: add(mul(ax.X, Math.sin(a)), [0, Math.cos(a), 0]), Z: ax.Z }, lit ? gold() : WHITE3, { emis: lit ? 0.9 : 0.35 }); }
      for (let j = 0; j < 7; j++) { const a = run - j * 0.09 * (k > 0 && k < 1 ? 1 : 0); K.arrow3(V(a + Math.PI, 0.3, 0.55), V(a, R - 0.55, 0.55), 1, 0.055 * (1 - j / 8), { col: mix3(gold(), DARK, j / 8), emis: 0.7 * (1 - j / 7) }); } K.arrow3(V(short + Math.PI, 0.25, 0.45), V(short, R * 0.55, 0.45), 1, 0.09, { col: WHITE3, emis: 0.5 }); K.solid("ball", { at: V(0, 0, 0.55), s: 0.2, col: gold(), emis: 0.5 }); }); if (p > c1) letters("m" + s.idx, counting(s.display, easeOut((p - c1) / 0.9)), [0, -2.75, 0.9], 1.05 * on(p, c1), 5.8, YELLOW, 0.12 * Math.sin(t)); }, t);
    words(s.label, [0, 3.35, 0.2], { size: 60, maxW: 760, lines: 1, alpha: on(p, c0) });
  };
  // things in a row, each as big as it really is beside the others
  NEW.ladder = (s, p, d, t) => {
    const it = s.items, n = it.length, cs = cuesOf(s, n, d), v = it.map(q => Math.max(1e-9, Number(q.value) || 1)), i = lastOf(cs, p), k = i ? easeInOut((p - cs[i] + 0.35) / 1.0) : 1, r = v.map(q => q / v[0]), X_ = []; let x = 0; r.forEach((q, j) => { if (j) x += r[j - 1] + q * 1.0 + 0.35 * q; X_.push(x); }); const at = j => ({ x: j ? (X_[j] * r[j] + X_[j - 1] * r[j - 1]) / (r[j] + r[j - 1]) : 0, z: j ? (r[j] + 0.9 * r[j - 1]) / 1.75 : 1 / 1.7 }), A = at(Math.max(0, i - 1)), B = at(i), Z = Math.exp(lerp(Math.log(A.z), Math.log(B.z), k)), mid = lerp(A.x, B.x, clamp(k * 1.0)), pos = j => [(X_[j] - mid) / Z, -2.6 + r[j] / Z, 0];
    shown(() => { cam(s, p, d, { az0: 0.45, az: -0.2, el0: 0.28, el: 0.1, D: 13 }); back(t); K.floor(-2.6, t, () => it.forEach((q, j) => { const o = pos(j), R = r[j] / Z; if (p < cs[j] - 0.35 || R < 0.012 || Math.abs(o[0]) - R > 7 || R > 9) return; thing(q, o, R, t, j, j ? easeOut((p - cs[j] + 0.35) / 0.6) : backOut(p / 0.5)); })); if (it[i].display) letters("l" + s.idx + "_" + i, it[i].display, [0, 2.9, 0.6], 1.05 * on(p, cs[i]), 5.6, YELLOW, 0.1 * Math.sin(t)); }, t);
    it.forEach((q, j) => { const o = pos(j), R = r[j] / Z; if (j < i - 1 || Math.abs(o[0]) > 3.4) return; words(q.text, [clamp(o[0], -2, 2), -3.1, 0.8], { size: j === i ? 60 : 44, maxW: j === i ? 520 : 300, lines: 2, color: j === i ? "#ffffff" : "#b9c6da", alpha: on(p, cs[j]) * (j === i ? 1 : 0.9) }); });
  };
  // what stands behind the things: 0 nothing but light, or one of these
  EX3.ROOMS = [
    t => { for (let i = 0; i < 5; i++) K.line(K.circle([0, 0.6, -9 - i * 2.5], 3.2 + i * 1.5 + 0.2 * Math.sin(t * 0.7 + i), [Math.cos(t * 0.15), Math.sin(t * 0.15), 0], [-Math.sin(t * 0.15), Math.cos(t * 0.15), 0]), 7, [...gold(), 0.34 - 0.05 * i]); K.lines(false); },
    t => { for (let i = 0; i < 7; i++) for (const m of [1, -1]) { const z = 1 - ((i * 3 + t * 0.35) % 21), o = [m * (5.2 + 0.1 * i), -3.4, z]; K.line([o, add(o, [0, 11, 0])], 9, [...mix3(gold(), COLD, i / 7), 0.4 * clamp((z + 21) / 8)]); } K.lines(false); },
    t => { const R = K.rnd(41); for (let i = 0; i < 16; i++) K.sprite([(R() - 0.5) * 15 + 0.5 * Math.sin(t * 0.2 + i), (R() - 0.3) * 11 + 0.4 * Math.cos(t * 0.24 + i * 2), -7 - 6 * R()], 0.5 + 1.1 * R(), i % 3 ? mix3(gold(), [1, 1, 1], 0.2) : COLD, 0.13 + 0.1 * R(), 0.9); },
    t => { for (let i = 0; i < 6; i++) for (const m of [1, -1]) { const x = m * (3.9 + 1.1 * (i % 3)), z = -5 - i * 2.2; plate(1.1, 12, 1.1, [x, 1, z], turn(0.5 * m), mix3(DARK, GREY, 0.15)); plate(0.08, 12, 0.08, [x - m * 0.72, 1, z + 0.5], {}, gold(), { emis: 0.7 }); } },
  ];
  Object.assign(EX3.SHOW, NEW); EX3.LOOKS = LOOKS;
})();
