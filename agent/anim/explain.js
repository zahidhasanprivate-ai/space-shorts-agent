// Explanations drawn while the words are spoken: a thermometer that climbs, molecules that are pressed
// together, forces pushing against each other, a chain of causes... scene.html calls SCENES.explain(s, p, d, t):
// s.show says which one; s.cues[i] is the second (from the start of the scene) at which part i is spoken.
const EX = (() => {
  const TAU_ = Math.PI * 2;
  const HOT = "#ff6a55", COLD = "#5cc8ff", GREEN = "#6df2a4";
  const FLOWS = { heat: ["#ff8a3d", "#ffd27a"], light: ["#ffe58a", "#ffffff"], gas: ["#8fd8ff", "#dff4ff"], water: ["#3aa0ff", "#a8dcff"], lava: ["#ff5a1f", "#ffc04d"], electricity: ["#b58cff", "#ffffff"], matter: ["#ffb35c", "#ffe9c9"] };
  const cue = (s, i, n, d) => (s.cues && s.cues[i] != null) ? s.cues[i] : 0.35 + i * Math.max(0.7, (d - 1) / Math.max(1, n));
  const on = (p, c, dur = 0.5) => easeOut((p - c) / dur);
  const rgba = (hex, a) => `rgba(${parseInt(hex.slice(1, 3), 16)},${parseInt(hex.slice(3, 5), 16)},${parseInt(hex.slice(5, 7), 16)},${a})`;
  const say = (str, x, y, o = {}) => text(bnDigits(String(str || "")), x, y, o);

  function glass(x, y, w, h, r, a = 1, edge = "rgba(255,255,255,0.28)") {
    X.save(); X.globalAlpha *= a; roundRect(x, y, w, h, r);
    const g = X.createLinearGradient(x, y, x + w * 0.3, y + h); g.addColorStop(0, "rgba(255,255,255,0.13)"); g.addColorStop(1, "rgba(8,14,30,0.55)");
    X.fillStyle = "rgba(6,10,22,0.5)"; X.fill(); X.fillStyle = g; X.fill(); X.lineWidth = 3; X.strokeStyle = edge; X.stroke(); X.restore();
  }
  function icon(it, x, y, r, k, t, color = YELLOW) {  // a real world, or a little picture, in a glowing ring
    if (k <= 0 || !it) return;
    X.save(); X.translate(x, y); X.scale(k, k);
    if (it.body) drawBody(it.body, 0, 0, r * 0.82, t);
    else {
      X.shadowColor = color; X.shadowBlur = 34; X.lineWidth = 6; X.strokeStyle = color; X.fillStyle = "rgba(8,14,30,0.82)";
      X.beginPath(); X.arc(0, 0, r, 0, 7); X.fill(); X.stroke(); X.shadowBlur = 0;
      if (it.icon) { X.font = `${Math.round(r * 1.08)}px 'Noto Color Emoji', 'Apple Color Emoji', sans-serif`; X.textAlign = "center"; X.textBaseline = "middle"; X.fillStyle = "#fff"; X.fillText(it.icon, 0, r * 0.07 + 5 * Math.sin(t * 2.2)); }
    }
    if (!it.body && !it.icon && it.no) { X.font = font(r * 0.95); X.textAlign = "center"; X.textBaseline = "middle"; X.fillStyle = color; X.fillText(bnDigits(it.no), 0, r * 0.06); }
    X.restore();
  }
  function arrow(x1, y1, x2, y2, k, color, w = 14) {
    if (k <= 0) return; const a = Math.atan2(y2 - y1, x2 - x1), x = lerp(x1, x2, k), y = lerp(y1, y2, k), h = w * 2.4;
    X.save(); X.strokeStyle = X.fillStyle = color; X.shadowColor = color; X.shadowBlur = 22; X.lineWidth = w; X.lineCap = "round";
    X.beginPath(); X.moveTo(x1, y1); X.lineTo(x - Math.cos(a) * h * 0.7, y - Math.sin(a) * h * 0.7); X.stroke();
    X.translate(x, y); X.rotate(a); X.beginPath(); X.moveTo(0, 0); X.lineTo(-h, -h * 0.62); X.lineTo(-h, h * 0.62); X.closePath(); X.fill(); X.restore();
  }

  const SHOW = {
    // a thermometer (temperature) or a dial: first what everybody knows, then how far this one goes
    meter(s, p, d, t) {
      const v = Number(s.value) || 0, has = s.ref_value != null, ref = Number(s.ref_value) || 0, c0 = has ? cue(s, 0, 2, d) : 0, c1 = cue(s, 1, 2, d), k = easeInOut((p - c1) / 1.5), a = clamp(p / 0.4);
      const hi = Math.max(v, ref, 0) * 1.12 || 1, lo = Math.min(v, ref, 0) * 1.12, at = q => (q - lo) / (hi - lo), now = lerp(has ? ref : lo < 0 ? 0 : lo, v, k);
      if (s.what === "temperature") {
        const x = 330, top = 430, bot = 1150, y = q => lerp(bot, top, at(q)), cold = v < 0 || (has && v < ref), col = cold ? COLD : HOT;
        X.save(); X.globalAlpha *= a; X.lineWidth = 6; X.strokeStyle = "rgba(255,255,255,0.75)"; X.fillStyle = "rgba(8,14,30,0.65)";
        roundRect(x - 52, top - 60, 104, bot - top + 90, 52); X.fill(); X.stroke(); X.beginPath(); X.arc(x, bot + 78, 104, 0, 7); X.fill(); X.stroke();
        X.shadowColor = col; X.shadowBlur = 40; X.fillStyle = col; X.beginPath(); X.arc(x, bot + 78, 82, 0, 7); X.fill(); roundRect(x - 30, y(now), 60, bot + 70 - y(now), 30); X.fill(); X.shadowBlur = 0;
        for (let i = 0; i <= 10; i++) { X.fillStyle = "rgba(255,255,255,0.6)"; X.fillRect(x + 62, lerp(bot, top, i / 10) - 2, i % 5 ? 22 : 40, 4); }
        for (let i = 0; i < 16; i++) { const q = (hash("b" + i) % 100 / 100 + t * 0.35) % 1, yy = lerp(bot + 60, y(now), q); X.globalAlpha = a * 0.5 * (1 - q); X.fillStyle = "#fff"; X.beginPath(); X.arc(x + 18 * Math.sin(i * 2.1 + t), yy, 5, 0, 7); X.fill(); } X.restore();
        const near = has && Math.abs(y(ref) - y(v)) < 210, yr = near ? y(ref) + (y(ref) >= y(v) ? 105 : -105) : y(ref);
        if (has) { const b = on(p, c0) * a; X.save(); X.globalAlpha *= b; X.strokeStyle = "rgba(255,255,255,0.8)"; X.lineWidth = 4; X.setLineDash([14, 12]); X.beginPath(); X.moveTo(x - 60, y(ref)); X.lineTo(x + 150, yr); X.stroke(); X.restore(); say(s.ref_display, 500, yr - 32, { size: 62, align: "left", maxW: 520, lines: 1, alpha: b }); say(s.ref_label, 500, yr + 36, { size: 46, align: "left", maxW: 520, lines: 1, alpha: b * 0.85 }); }
        const b = on(p, c1), yy = clamp(y(now), 470, 1180); say(counting(s.display, k), 500, yy - 44, { size: 104, align: "left", maxW: 530, lines: 1, color: col, glow: col, alpha: b }); say(s.label, 500, yy + 50, { size: 54, align: "left", maxW: 530, lines: 1, alpha: b });
        return;
      }
      const x = W / 2, y = 900, R = 385, A = q => Math.PI * (1 + clamp(at(q), 0, 1)), col = HOT; X.save(); X.globalAlpha *= a; X.lineCap = "round";
      X.lineWidth = 58; X.strokeStyle = "rgba(255,255,255,0.13)"; X.beginPath(); X.arc(x, y, R, Math.PI, TAU_); X.stroke();
      const g = X.createLinearGradient(x - R, 0, x + R, 0); g.addColorStop(0, COLD); g.addColorStop(0.55, YELLOW); g.addColorStop(1, HOT); X.strokeStyle = g; X.shadowColor = YELLOW; X.shadowBlur = 30; X.beginPath(); X.arc(x, y, R, Math.PI, Math.max(Math.PI + 0.001, A(now))); X.stroke(); X.shadowBlur = 0;
      for (let i = 0; i <= 20; i++) { const q = Math.PI * (1 + i / 20), r0 = R - 60; X.strokeStyle = "rgba(255,255,255,0.55)"; X.lineWidth = 4; X.beginPath(); X.moveTo(x + Math.cos(q) * r0, y + Math.sin(q) * r0); X.lineTo(x + Math.cos(q) * (r0 - (i % 5 ? 18 : 36)), y + Math.sin(q) * (r0 - (i % 5 ? 18 : 36))); X.stroke(); }
      const q = A(now) + 0.012 * Math.sin(t * 17) * k; X.strokeStyle = "#fff"; X.lineWidth = 12; X.shadowColor = "#fff"; X.shadowBlur = 18; X.beginPath(); X.moveTo(x, y); X.lineTo(x + Math.cos(q) * (R - 95), y + Math.sin(q) * (R - 95)); X.stroke(); X.fillStyle = "#fff"; X.beginPath(); X.arc(x, y, 26, 0, 7); X.fill(); X.restore();
      if (has) { const b = on(p, c0) * a, z = A(ref); X.save(); X.globalAlpha *= b; X.fillStyle = "#fff"; X.beginPath(); X.arc(x + Math.cos(z) * R, y + Math.sin(z) * R, 15, 0, 7); X.fill(); X.restore(); X.save(); X.globalAlpha *= b; X.fillStyle = "#fff"; X.font = font(56); X.beginPath(); X.arc(W / 2 - Math.min(400, X.measureText(bnDigits(s.ref_display)).width / 2 + 40), 352, 13, 0, 7); X.fill(); X.restore(); say(s.ref_display, W / 2, 352, { size: 56, maxW: 720, lines: 1, alpha: b }); say(s.ref_label, W / 2, 422, { size: 46, maxW: 800, lines: 1, alpha: b * 0.85 }); }
      const b = on(p, c1); say(counting(s.display, k), x, y + 130, { size: 130, maxW: 900, lines: 1, color: col, glow: col, alpha: b }); say(s.label, x, y + 250, { size: 60, maxW: 880, lines: 2, alpha: b });
    },

    // molecules in a box: gas, liquid, solid, one turning into the other, hot or cold, pressed or free
    particles(s, p, d, t) {
      const from = s.from || "gas", to = s.to || from, u = easeInOut((p - cue(s, 1, 2, d)) / 1.7), sq = s.squeeze ? u : 0, water = s.kind === "water", n = water ? 48 : 70, cx = W / 2, cy = 780, bw = lerp(760, 560, sq), bh = lerp(720, 540, sq), a = clamp(p / 0.4);
      const heat = { gas: 1, liquid: 0.5, solid: 0 }, h = s.hot ? 1 : lerp(heat[from], heat[to], u), wig = lerp({ gas: 1, liquid: 0.6, solid: 0.12 }[from], { gas: 1, liquid: 0.6, solid: 0.12 }[to], u), cols = water ? 6 : 7, rows = Math.ceil(n / cols), col = `rgb(${Math.round(lerp(92, 255, h))},${Math.round(lerp(200, 112, h))},${Math.round(lerp(255, 80, h))})`;
      glass(cx - bw / 2, cy - bh / 2, bw, bh, 46, a, rgba(s.squeeze ? "#ffcc55" : "#ffffff", 0.5)); X.save(); X.globalAlpha *= a; roundRect(cx - bw / 2, cy - bh / 2, bw, bh, 46); X.clip(); glowCircle(cx, cy, 20, bw * 0.75, h > 0.5 ? "255,110,70" : "90,190,255", 0.22);
      const tri = q => 1 - Math.abs((((q % 2) + 2) % 2) - 1) * 2, spot = (st, i) => {  // where molecule i is in that state
        const r1 = hash("x" + i) % 1000 / 1000, r2 = hash("y" + i) % 1000 / 1000, r3 = hash("z" + i) % 1000 / 1000;
        if (st === "gas") return [tri(r1 * 2 + t * (0.35 + 0.5 * r3)) * (bw / 2 - 40), tri(r2 * 2 + t * (0.3 + 0.55 * r1)) * (bh / 2 - 40)];
        const c = i % cols, r = Math.floor(i / cols), gx = (c - (cols - 1) / 2 + (r % 2 ? 0.25 : -0.25)) * (bw - 90) / cols;
        if (st === "solid") return [gx, (r - (rows - 1) / 2) * (bh - 90) / rows];
        return [clamp(gx * 1.05 + 46 * Math.sin(t * (0.9 + r3) + i), -bw / 2 + 36, bw / 2 - 36), bh / 2 - 44 - (rows - 1 - r) * (bh * 0.56) / rows + 20 * Math.sin(t * 1.7 + i * 1.3)];
      };
      for (let i = 0; i < n; i++) {
        const A = spot(from, i), B = spot(to, i), x = cx + lerp(A[0], B[0], u) + wig * 5 * Math.sin(t * 23 + i * 2), y = cy + lerp(A[1], B[1], u) + (0.12 + wig) * 6 * Math.cos(t * 27 + i), r = water ? 25 : 24;
        X.save(); X.translate(x, y); const g = X.createRadialGradient(-r * 0.35, -r * 0.4, 2, 0, 0, r); g.addColorStop(0, "#fff"); g.addColorStop(0.35, water ? "#ff7a66" : col); g.addColorStop(1, water ? "#a3201c" : `rgba(20,30,60,0.95)`);
        X.shadowColor = col; X.shadowBlur = 18;
        if (water) { X.rotate(lerp(t * (0.6 + i % 3) * wig + i, (i % 2) * Math.PI, to === "solid" ? u : 0)); for (const q of [-0.91, 0.91]) { X.fillStyle = "#eaf6ff"; X.beginPath(); X.arc(Math.sin(q) * 25, Math.cos(q) * 25, 14, 0, 7); X.fill(); } }
        X.fillStyle = g; X.beginPath(); X.arc(0, 0, r, 0, 7); X.fill(); X.restore();
      }
      X.restore();
      if (s.squeeze) for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const o = 12 * Math.sin(t * 7), k = on(p, cue(s, 1, 2, d) - 0.4), hx = bw / 2 + 24 + o, hy = bh / 2 + 24 + o; arrow(cx + dx * (hx + 115), cy + dy * (hy + 115), cx + dx * hx, cy + dy * hy, k, YELLOW, 20); }
      const top = 1318, u2 = on(p, cue(s, 1, 2, d) + 0.3); if (s.from_label && s.to_label) { say(s.from_label, W / 2, top, { size: 64, maxW: 900, lines: 1, alpha: a * (1 - u2) }); say(s.to_label, W / 2, top, { size: 70, maxW: 900, lines: 1, color: YELLOW, glow: YELLOW, alpha: u2 }); }
      else say(s.to_label || s.from_label || s.label, W / 2, top, { size: 66, maxW: 900, lines: 1, alpha: a, color: YELLOW });
    },

    // what pulls inward against what pushes outward; "wins" shows who is stronger
    forces(s, p, d, t) {
      const x = W / 2, y = 800, cin = s.in_label ? cue(s, 0, 2, d) : 99, cout = s.out_label ? cue(s, 1, 2, d) : 99, late = easeInOut((p - Math.max(cin < 99 ? cin : 0, cout < 99 ? cout : 0) - 0.8) / Math.max(1.2, d * 0.4));
      const R = 215 * (1 + (s.wins === "in" ? -0.38 : s.wins === "out" ? 0.3 : 0.02 * Math.sin(t * 3)) * (s.wins ? late : 1)), k0 = backOut(p / 0.6);
      if (s.body) drawBody(s.body, x, y, R * k0, t); else icon({ icon: s.icon || "⚖️" }, x, y, R * 0.9, k0, t);
      for (let i = 0; i < 8; i++) { const w = i / 8 * Math.PI * 2 + Math.PI / 8, c = Math.cos(w), q = Math.sin(w), m = 13 * Math.sin(t * 6), far = 440, near = R + 34;
        if (s.in_label && i % 2 === 0 || s.in_label && !s.out_label) arrow(x + c * far, y + q * far, x + c * (near + m), y + q * (near + m), on(p, cin, 0.7), COLD, s.wins === "in" ? 24 : 16);
        if (s.out_label && i % 2 === 1 || s.out_label && !s.in_label) arrow(x + c * near, y + q * near, x + c * (far - 30 + m), y + q * (far - 30 + m), on(p, cout, 0.7), HOT, s.wins === "out" ? 24 : 16); }
      say(s.out_label, x, 330, { size: 66, maxW: 760, lines: 1, color: HOT, glow: HOT, alpha: on(p, cout) }); say(s.in_label, x, 1295, { size: 66, maxW: 900, lines: 1, color: COLD, glow: COLD, alpha: on(p, cin) });
    },

    // something streaming from one thing to another: heat, light, gas, water, lava, electricity
    flow(s, p, d, t) {
      const A = { x: 300, y: 500 }, B = { x: 770, y: 1080 }, cs = FLOWS[s.kind] || FLOWS.matter, c1 = cue(s, 1, 3, d), c2 = cue(s, 2, 3, d), k = on(p, c1, 1.2), a = s.from || {}, b = s.to || {}, nx = -(B.y - A.y), ny = B.x - A.x, L = Math.hypot(nx, ny);
      icon(a, A.x, A.y, 160, backOut((p - cue(s, 0, 3, d) + 0.3) / 0.5), t, cs[0]); icon(b, B.x, B.y, 160, backOut((p - Math.min(c1, 0.8)) / 0.5), t, "#ffffff");
      X.save(); X.globalCompositeOperation = "lighter";
      for (let i = 0; i < 150; i++) { const r = hash("f" + i) % 1000 / 1000, q = (r + t * (0.28 + 0.2 * (i % 5) / 5)) % 1; if (q > k) continue; const e = 0.2 + 0.6 * q, w = (hash("g" + i) % 200 / 100 - 1) * (30 + 60 * Math.sin(Math.PI * q)), bend = 120 * Math.sin(Math.PI * q), x = lerp(A.x, B.x, e) + nx / L * (w + bend), y = lerp(A.y, B.y, e) + ny / L * (w + bend), z = Math.sin(Math.PI * q);
        const g = X.createRadialGradient(x, y, 0, x, y, 24); g.addColorStop(0, rgba(cs[1], 0.85 * z)); g.addColorStop(0.35, rgba(cs[0], 0.5 * z)); g.addColorStop(1, rgba(cs[0], 0)); X.fillStyle = g; X.fillRect(x - 24, y - 24, 48, 48); }
      X.restore();
      say(a.text, 490, 420, { size: 58, maxW: 520, lines: 2, align: "left", alpha: on(p, cue(s, 0, 3, d)) }); say(b.text, 590, 1150, { size: 58, maxW: 520, lines: 2, align: "right", alpha: on(p, c1) }); say(s.label, 640, 700, { size: 58, maxW: 400, lines: 2, align: "left", color: cs[0], glow: cs[0], alpha: on(p, c2) });
    },

    // one thing leads to the next; the one being spoken of glows
    chain(s, p, d, t) {
      const it = s.items, n = it.length, step = n > 3 ? 250 : 300, y0 = 830 - (n - 1) * step / 2, cs = it.map((_, i) => cue(s, i, n, d)); let now = 0; cs.forEach((c, i) => { if (p >= c) now = i; });
      it.forEach((q, i) => { const k = backOut((p - cs[i]) / 0.5), y = y0 + i * step, a = clamp((p - cs[i]) / 0.3); if (a <= 0) return; const hot = i === now;
        if (i) { arrow(230, y - step + 100, 230, y - 104, easeInOut((p - cs[i] + 0.25) / 0.4), hot ? YELLOW : "rgba(255,255,255,0.7)", 11); }
        X.save(); X.globalAlpha *= hot ? 1 : 0.72; glass(110 + (1 - a) * 80, y - 98, 860, 196, 98, a, hot ? rgba(YELLOW.length === 7 ? YELLOW : "#ffcc55", 0.95) : undefined); icon(q, 230, y, 84, k, t, hot ? YELLOW : "#dfe8f5"); say(q.text, 345 + (1 - a) * 60, y, { size: 60, maxW: 570, lines: 2, align: "left", alpha: a, color: hot ? YELLOW : WHITE }); X.restore(); });
    },

    // something that comes round again and again
    cycle(s, p, d, t) {
      const it = s.items, n = it.length, x = W / 2, y = 815, R = 300, cs = it.map((_, i) => cue(s, i, n, d)), ang = i => -Math.PI / 2 + i / n * TAU_, all = cs[n - 1] + 0.7;
      X.save(); X.lineWidth = 12; X.lineCap = "round"; X.strokeStyle = "rgba(255,255,255,0.16)"; X.beginPath(); X.arc(x, y, R, 0, 7); X.stroke(); X.strokeStyle = YELLOW; X.shadowColor = YELLOW; X.shadowBlur = 24;
      it.forEach((_, i) => { const c = i < n - 1 ? cs[i + 1] : all, k = easeInOut((p - c + 0.45) / 0.6); if (k > 0) { X.beginPath(); X.arc(x, y, R, ang(i), ang(i) + TAU_ / n * k); X.stroke(); } });
      if (p > all) for (let j = 0; j < 3; j++) { const w = (p - all) * 1.5 + j * TAU_ / 3 - 1.57, q = X.fillStyle = "#fff"; X.beginPath(); X.arc(x + Math.cos(w) * R, y + Math.sin(w) * R, 13, 0, 7); X.fill(); } X.restore();
      it.forEach((q, i) => { const w = ang(i), px = x + Math.cos(w) * R, py = y + Math.sin(w) * R, k = backOut((p - cs[i]) / 0.5); icon(q, px, py, 92, k, t); const below = Math.sin(w) > -0.5, side = Math.abs(Math.cos(w)) > 0.3; say(q.text, clamp(px, 260, W - 260), py + (below ? 140 : -140), { size: 50, maxW: side ? 400 : 700, lines: 2, alpha: on(p, cs[i]) }); });
    },

    // two things side by side (one above the other: the screen is tall)
    versus(s, p, d, t) {
      s.items.slice(0, 2).forEach((q, i) => { const c = cue(s, i, 2, d), k = easeOut((p - c) / 0.5), y = i ? 1085 : 570, col = i ? HOT : COLD, dx = (1 - k) * (i ? 500 : -500); if (k <= 0) return; X.save(); X.translate(dx, 0); X.globalAlpha *= k;
        glass(80, y - 200, 920, 400, 56, 1, rgba(col, 0.9)); icon(q, 265, y, 135, backOut((p - c) / 0.6), t, col); if (q.display) { say(counting(q.display, easeOut((p - c) / 1.1)), 440, y - 58, { size: 92, maxW: 530, lines: 1, align: "left", color: col, glow: col }); say(q.text, 440, y + 62, { size: 54, maxW: 530, lines: 2, align: "left" }); } else say(q.text, 440, y, { size: 68, maxW: 530, lines: 3, align: "left", color: col }); X.restore(); });
      const k = backOut((p - cue(s, 1, 2, d)) / 0.5); if (k > 0) { X.save(); X.translate(W / 2, 828); X.scale(k, k); X.fillStyle = YELLOW; X.shadowColor = YELLOW; X.shadowBlur = 40; X.beginPath(); X.arc(0, 0, 50, 0, 7); X.fill(); X.shadowBlur = 0; X.fillStyle = "#101522"; X.font = font(44); X.textAlign = "center"; X.textBaseline = "middle"; X.fillText("VS", 0, 3); X.restore(); }
    },

    // the ground, the sea, the ice or the air cut open, and how far down (or up) it goes
    section(s, p, d, t) {
      const it = s.items, n = it.length, top = 370, h = 930 / n, x0 = 90, w = 900, a = clamp(p / 0.4), P = { ground: ["#6f8f4a", "#8a6440", "#6b4a36", "#4a3430", "#b5432a"], ocean: ["#39b6e6", "#1c7fc0", "#0f4f8c", "#08295a", "#041230"], ice: ["#8fc9e4", "#62aed6", "#3d8cbd", "#28699a", "#1a4a75"], air: ["#0a1030", "#1d3672", "#3468b0", "#6ca6dc", "#a9d3f0"] }[s.kind] || ["#d9c6a0", "#b78f62", "#8f6a4c", "#6a4d3c", "#c24a2a"];
      X.save(); X.globalAlpha *= a; roundRect(x0, top, w, 930, 44); X.clip();
      it.forEach((q, i) => { const c = cue(s, i, n, d), k = on(p, c), y = top + i * h, col = P[Math.round(i * (P.length - 1) / Math.max(1, n - 1))]; X.fillStyle = col; X.beginPath(); X.moveTo(x0, 1310); for (let q2 = 0; q2 <= 30; q2++) X.lineTo(x0 + w * q2 / 30, y + (i ? 13 * Math.sin(q2 * 0.55 + i * 2 + (s.kind === "ground" ? 0 : t)) : 0)); X.lineTo(x0 + w, 1310); X.fill();
        for (let j = 0; j < 26; j++) { const r = hash(i + "q" + j), drift = s.kind === "ground" || s.kind === "ice" ? 0 : t * 14; X.fillStyle = `rgba(255,255,255,${0.05 + (r % 7) / 90})`; X.beginPath(); X.ellipse(x0 + ((r % w) + drift) % w, y + 20 + (r >> 9) % Math.max(20, h - 30), 5 + r % 22, 3 + r % 6, 0, 0, 7); X.fill(); }
        X.fillStyle = `rgba(0,0,0,${0.42 * (1 - k)})`; X.fillRect(x0, y, w, h + 14); });
      X.restore(); X.save(); X.globalAlpha *= a; X.lineWidth = 4; X.strokeStyle = "rgba(255,255,255,0.6)"; roundRect(x0, top, w, 930, 44); X.stroke(); X.restore();
      it.forEach((q, i) => { const k = on(p, cue(s, i, n, d)), y = top + i * h + h / 2; say(q.text, 330 + (1 - k) * 60, y - (q.display ? 28 : 0), { size: 62, maxW: 620, lines: 1, align: "left", alpha: k }); if (q.display) say(q.display, 330 + (1 - k) * 60, y + 42, { size: 46, maxW: 620, lines: 1, align: "left", color: YELLOW, alpha: k }); });
      let y = top, last = top; it.forEach((_, i) => { const k = easeInOut((p - cue(s, i, n, d)) / 0.9), to = top + i * h + h / 2; if (p >= cue(s, i, n, d)) { y = lerp(last, to, k); } last = to; });
      if (s.kind === "air") { /* the marker still follows the words, from the top down */ }
      X.save(); X.globalAlpha *= a; X.strokeStyle = YELLOW; X.shadowColor = YELLOW; X.shadowBlur = 24; X.lineWidth = 9; X.lineCap = "round"; X.beginPath(); X.moveTo(205, top + 14); X.lineTo(205, y); X.stroke(); X.fillStyle = "#fff"; X.beginPath(); X.arc(205, y, 21 + 4 * Math.sin(t * 5), 0, 7); X.fill(); X.restore();
    },

    // how much of the whole: a hundred dots, and so many of them light up
    share(s, p, d, t) {
      const v = clamp(Number(s.value) || 0, 0, 100), c = cue(s, 1, 2, d), k = easeInOut((p - c) / 1.4), g = 84, x0 = W / 2 - g * 4.5, y0 = 620;
      for (let i = 0; i < 100; i++) { const x = x0 + (i % 10) * g, y = y0 + Math.floor(i / 10) * g * 0.82, a = clamp((p - i * 0.004) / 0.3), lit = i < Math.round(v * k); X.save(); X.globalAlpha *= a; X.fillStyle = lit ? YELLOW : "rgba(255,255,255,0.2)"; if (lit) { X.shadowColor = YELLOW; X.shadowBlur = 16; } X.beginPath(); X.arc(x, y, lit ? 27 + 2 * Math.sin(t * 4 + i) : 21, 0, 7); X.fill(); X.restore(); }
      say(counting(s.display, k), W / 2, 460, { size: 150, maxW: 900, lines: 1, color: YELLOW, glow: YELLOW, alpha: on(p, c) }); say(s.label, W / 2, 1330 - 10, { size: 56, maxW: 900, lines: 1, alpha: on(p, 0.3) });
    },

    // years on a line
    history(s, p, d, t) {
      const it = s.items, n = it.length, step = Math.min(300, 880 / n), y0 = 830 - (n - 1) * step / 2, x = 215, cs = it.map((_, i) => cue(s, i, n, d)); let y = y0; cs.forEach((c, i) => { if (i && p >= c - 0.3) y = lerp(y0 + (i - 1) * step, y0 + i * step, easeInOut((p - c + 0.3) / 0.5)); });
      X.save(); X.strokeStyle = "rgba(255,255,255,0.2)"; X.lineWidth = 10; X.lineCap = "round"; X.beginPath(); X.moveTo(x, y0); X.lineTo(x, y0 + (n - 1) * step); X.stroke(); X.strokeStyle = YELLOW; X.shadowColor = YELLOW; X.shadowBlur = 22; X.beginPath(); X.moveTo(x, y0); X.lineTo(x, y); X.stroke(); X.restore();
      it.forEach((q, i) => { const k = on(p, cs[i]), yy = y0 + i * step; if (k <= 0) return; icon(q, x, yy, 88, backOut((p - cs[i]) / 0.5), t); say(q.display, 350 + (1 - k) * 80, yy - 42, { size: 82, maxW: 640, lines: 1, align: "left", color: YELLOW, glow: YELLOW, alpha: k }); say(q.text, 350 + (1 - k) * 80, yy + 46, { size: 50, maxW: 640, lines: 2, align: "left", alpha: k }); });
    },
  };
  return { SHOW };
})();
SCENES.explain = (s, p, d, t) => { X.fillStyle = "rgba(2,5,16,0.45)"; X.fillRect(-100, -100, W + 200, H + 200); (s.items || []).forEach((q, i) => { q.no = i + 1; }); (EX.SHOW[s.show] || EX.SHOW.chain)(s, p, d, t); };
