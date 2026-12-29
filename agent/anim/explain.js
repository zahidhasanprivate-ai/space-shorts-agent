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
    // the ground cut open while it changes: s.kind says how; items name its parts, in the order of ANCHOR
    terrain(s, p, d, t) {
      const it = s.items || [], n = Math.max(1, it.length), x0 = 60, w = 960, top = 370, bot = 1310, a = clamp(p / 0.4), u = easeInOut((p - 0.5) / Math.max(1.5, d - 1.8)), kind = s.kind, bump = (x, c, q) => Math.exp(-Math.pow((x - c) / q, 2)), rough = x => Math.sin(x * 0.045) * 0.5 + Math.sin(x * 0.11 + 1) * 0.3 + Math.sin(x * 0.23) * 0.2;
      const area = (f, g, from, to, fill) => { X.beginPath(); for (let x = from; x <= to; x += 8) X.lineTo(x, f(x)); X.lineTo(to, f(to)); for (let x = to; x >= from; x -= 8) X.lineTo(x, g(x)); X.lineTo(from, g(from)); X.closePath(); X.fillStyle = fill; X.fill(); };
      const ROCK = ["#7d9a55", "#9a7447", "#7c5a3d", "#63483a", "#51403c"], crust = (f, g, from, to, green = true) => ROCK.forEach((c, i) => { if (!green && !i) c = "#8c8f96"; const q = [0, 0.07, 0.32, 0.58, 0.8][i]; area(x => lerp(f(x), g(x), q) + (i ? 5 * Math.sin(x * 0.03 + i * 2) : 0), g, from, to, c); });
      const magma = (x, y, r, k = 1) => { if (k <= 0) return; const g = X.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, `rgba(255,236,150,${k})`); g.addColorStop(0.45, `rgba(255,120,30,${0.95 * k})`); g.addColorStop(1, "rgba(200,30,10,0)"); X.fillStyle = g; X.fillRect(x - r, y - r, 2 * r, 2 * r); };
      const smoke = (x, y, k) => { for (let i = 0; i < 26; i++) { const q = (hash("s" + i) % 100 / 100 + t * 0.16) % 1; X.fillStyle = `rgba(90,85,95,${0.42 * k * (1 - q)})`; X.beginPath(); X.arc(x + q * 90 + 40 * q * Math.sin(i * 2.3 + t), y - q * 270, 18 + 60 * q, 0, 7); X.fill(); } };
      const fountain = (x, y, k) => { for (let i = 0; i < 70; i++) { const q = (hash("l" + i) % 100 / 100 + t * 0.8) % 1, v = (hash("v" + i) % 200 / 100 - 1); X.fillStyle = i % 3 ? "#ff7a24" : "#ffd45e"; X.globalAlpha = a * k * (1 - q); X.beginPath(); X.arc(x + v * 170 * q, y - (330 * q - 330 * q * q) * (0.6 + Math.abs(v) * 0.6), 9 - 5 * q, 0, 7); X.fill(); } X.globalAlpha = a; };
      const sea = (y, from, to, f) => { const g = X.createLinearGradient(0, y, 0, y + 420); g.addColorStop(0, "rgba(62,170,226,0.88)"); g.addColorStop(1, "rgba(8,52,110,0.92)"); area(x => y + 5 * Math.sin(x * 0.03 + t * 2), f, from, to, g); };
      X.save(); X.globalAlpha *= a; roundRect(x0, top, w, bot - top, 44); X.clip();
      const sky = X.createLinearGradient(0, top, 0, 900); sky.addColorStop(0, "#1b3f6e"); sky.addColorStop(1, "#e9b98a"); X.fillStyle = sky; X.fillRect(x0, top, w, bot - top);
      const hot = X.createLinearGradient(0, 900, 0, bot); hot.addColorStop(0, "#7a2415"); hot.addColorStop(1, "#ff8a2e"); X.fillStyle = hot; X.fillRect(x0, 900, w, bot - 900);
      for (let i = 0; i < 24; i++) magma(x0 + (hash("m" + i) % w), 1040 + (hash("n" + i) % 260) + 14 * Math.sin(t + i), 70, 0.22);
      let A = [];  // where the parts are
      if (kind === "collide") {
        const h = x => 790 - 300 * u * bump(x, 540, 150) * (1 + 0.35 * rough(x)) - 8 * rough(x), g = x => 960 + 190 * u * bump(x, 540, 190);
        crust(h, g, x0, x0 + w); X.save(); X.beginPath(); for (let x = x0; x <= x0 + w; x += 8) X.lineTo(x, h(x)); X.lineTo(x0 + w, 610 + 20 * rough(x0 + w)); for (let x = x0 + w; x >= x0; x -= 8) X.lineTo(x, Math.max(h(x), 610 + 26 * rough(x * 2))); X.closePath(); X.fillStyle = "#f3f7ff"; X.fill(); X.restore();
        for (const m of [1, -1]) arrow(540 - m * (430 - 30 * Math.sin(t * 3)), 880, 540 - m * 250, 880, clamp(p / 0.6), "#ffffff", 18); A = [[200, 850], [880, 850], [540, 520]];
      } else if (kind === "subduct") {
        const land = x => 770 - 190 * bump(x, 735, 95) * (0.35 + 0.65 * u) - 9 * rough(x), sl = x => x < 430 ? 860 : 860 + (x - 430) * 0.78;
        sea(740, x0, 560, () => 900); crust(land, x => Math.min(1000, 880 + Math.max(0, x - 470) * 0.5), 470, x0 + w);
        area(sl, x => sl(x) + 110, x0, 960, "#5a6470"); for (let i = 0; i < 12; i++) { const x = x0 + ((i * 90 + p * 42) % 900); X.fillStyle = "rgba(255,255,255,0.22)"; X.save(); X.translate(x, sl(x) + 55); X.rotate(x > 430 ? 0.66 : 0); X.fillRect(-20, -5, 40, 10); X.restore(); }
        for (let i = 0; i < 9; i++) { const q = (i / 9 + t * 0.14) % 1; magma(790 - 50 * q, lerp(1120, 640, q), 34 + 14 * Math.sin(i), clamp(u * 2) * 0.9); } arrow(150, 915, 340, 915, clamp(p / 0.6), "#ffffff", 16); smoke(735, 560, clamp(u * 2 - 0.9)); if (u > 0.6) fountain(735, 590, clamp(u * 3 - 1.8)); A = [[230, 890], [930, 830], [770, 1090, 110], [735, 600, -110]];
      } else if (kind === "rift") {
        const g = 40 + 250 * u, floor = 790 + 120 * u; for (let i = 0; i < 8; i++) magma(540 + 60 * Math.sin(i * 2 + t), lerp(1200, floor + 60, (i / 8 + t * 0.12) % 1), 90, 0.8);
        area(() => floor, () => floor + 120, 540 - g, 540 + g, "#4d3c3a"); if (u > 0.7) sea(floor - 55 * clamp(u * 3.3 - 2.3), 540 - g, 540 + g, () => floor);
        crust(x => 740 + 60 * u * bump(x, 540 - g, 90) + 7 * rough(x), () => 960, x0, 540 - g + 10); crust(x => 740 + 60 * u * bump(x, 540 + g, 90) + 7 * rough(x), () => 960, 540 + g - 10, x0 + w);
        for (const m of [1, -1]) arrow(540 + m * (g + 60), 870, 540 + m * (g + 210), 870, clamp(p / 0.6), "#ffffff", 18); A = [[170, 760], [540, 1090], [540, floor]];
      } else if (kind === "erupt") {
        const h = x => 860 - 330 * Math.max(0, 1 - Math.abs(x - 540) / 330) - 7 * rough(x) + 34 * bump(x, 540, 34); crust(h, () => 1180, x0, x0 + w); const up = clamp(u * 1.9);
        X.save(); X.shadowColor = "#ff7a24"; X.shadowBlur = 50; X.fillStyle = "#ff6a1c"; X.beginPath(); X.ellipse(540, 1140, 250 + 10 * Math.sin(t * 2), 95, 0, 0, 7); X.fill(); const y = lerp(1100, 565, up); X.fillRect(540 - 20, y, 40, 1110 - y); X.restore(); magma(540, 1140, 230, 0.8); for (let i = 0; i < 14; i++) { X.fillStyle = "rgba(255,240,180,0.7)"; X.beginPath(); X.arc(540 + 11 * Math.sin(i * 3 + t * 4), lerp(1110, y, (i / 14 + t * 0.5) % 1), 6, 0, 7); X.fill(); }
        const k = clamp(up * 5 - 4); if (k > 0) { smoke(540, 540, k); fountain(540, 566, k); X.strokeStyle = "#ff5a14"; X.lineWidth = 20; X.lineCap = "round"; for (const m of [1, -1]) { X.beginPath(); X.moveTo(540 + m * 18, h(558)); for (let q = 18; q <= 18 + 250 * clamp(u * 2.2 - 1.2); q += 8) X.lineTo(540 + m * q, h(540 + m * q)); X.stroke(); } } A = [[540, 1140, 100], [540, 860], [540, 480]];
      } else if (kind === "quake") {
        const at = 0.38, k = easeOut((u - at) / 0.12), slip = 74 * k, sh = u > at && u < 0.75 ? 7 * Math.sin(t * 47) * (0.75 - u) * 3 : 0, fx = y => 540 + (y - 760) * 0.28; X.translate(sh, 0);
        for (const m of [0, 1]) { X.save(); X.beginPath(); X.moveTo(fx(top), top); X.lineTo(fx(bot), bot); X.lineTo(m ? 1100 : 0, bot); X.lineTo(m ? 1100 : 0, top); X.closePath(); X.clip(); X.translate(0, m ? slip * 0.6 : -slip * 0.4); crust(x => 760 + 7 * rough(x), () => 1420, x0 - 40, x0 + w + 40); for (let i = 0; i < 4; i++) { const hx = (m ? 700 : 130) + i * 85, hh = 60 + (hash("h" + i + m) % 60); X.fillStyle = "#2b3550"; X.fillRect(hx, 758 - hh, 56, hh + 8); X.fillStyle = "#ffd98a"; for (let j = 0; j < 4; j++) X.fillRect(hx + 10 + (j % 2) * 22, 768 - hh + (j >> 1) * 26, 12, 14); } X.restore(); }
        X.strokeStyle = "#1a0f10"; X.lineWidth = 9; X.beginPath(); X.moveTo(fx(750), 750); X.lineTo(fx(bot), bot); X.stroke(); if (k > 0) { magma(fx(1060), 1060, 90, 0.9); for (let i = 0; i < 5; i++) { const q = ((u - at) * d * 0.55 + i / 5) % 1; X.strokeStyle = `rgba(255,214,102,${0.9 * (1 - q)})`; X.lineWidth = 9; X.beginPath(); X.arc(fx(1060), 1060, 40 + 520 * q, 0, 7); X.stroke(); } } A = [[fx(880), 880], [fx(1060), 1060], [300, 640, -100]];
      } else if (kind === "island") {
        const h = x => 1040 - 480 * u * Math.max(0, 1 - Math.pow(Math.abs(x - 540) / (190 + 170 * u), 0.8)) - 8 * rough(x); for (let i = 0; i < 9; i++) magma(540 + 12 * Math.sin(i + t * 2), lerp(bot, h(540) + 30, (i / 9 + t * 0.13) % 1), 60, 0.95); sea(640, x0, x0 + w, () => 1060); crust(h, () => 1150, x0, x0 + w, false);
        for (let i = 0; i < 9; i++) magma(540 + 8 * Math.sin(i + t * 2), lerp(bot, h(540) + 14, (i / 9 + t * 0.13) % 1), 36, 0.95); if (h(540) < 640) { area(h, x => Math.max(h(x), Math.min(h(x) + 26, 640)), 540 - 90 * u, 540 + 90 * u, "#6f9a4d"); smoke(540, h(540), 0.8); } else for (let i = 0; i < 16; i++) { X.fillStyle = "rgba(255,255,255,0.5)"; const q = (i / 16 + t * 0.4) % 1; X.beginPath(); X.arc(540 + 40 * Math.sin(i * 2.4), lerp(h(540), 645, q), 7, 0, 7); X.fill(); } A = [[540, 1240], [230, 1050], [540, Math.max(520, h(540))]];
      } else {  // valley: a river or glacier cuts into the rock
        const h = x => 620 + 470 * u * Math.pow(bump(x, 540, 120 + 90 * u), 1.4) + 7 * rough(x); X.save(); crust(() => 600, () => 1250, x0, x0 + w); X.beginPath(); for (let x = x0; x <= x0 + w; x += 8) X.lineTo(x, h(x)); X.lineTo(x0 + w, top); X.lineTo(x0, top); X.closePath(); X.clip(); X.fillStyle = sky; X.fillRect(x0, top, w, 900); X.restore();
        const y = h(540); X.save(); X.fillStyle = s.ice ? "#dff3ff" : "#3fb2ee"; X.shadowColor = "#9fe0ff"; X.shadowBlur = 26; X.beginPath(); X.ellipse(540, y - 8, s.ice ? 90 + 40 * u : 62, s.ice ? 42 : 17, 0, 0, 7); X.fill(); X.restore(); A = [[540, y - 6], [790, 900], [540, 660]];
      }
      X.restore(); X.save(); X.globalAlpha *= a; X.lineWidth = 4; X.strokeStyle = "rgba(255,255,255,0.55)"; roundRect(x0, top, w, bot - top, 44); X.stroke(); X.restore();
      it.slice(0, A.length).forEach((q, i) => { const k = on(p, cue(s, i, n, d)), [ax, ay, off] = A[i]; if (k <= 0) return; const str = bnDigits(q.text || ""); X.save(); X.font = font(50); const tw = Math.min(520, X.measureText(str).width), lx = clamp(ax, x0 + tw / 2 + 40, x0 + w - tw / 2 - 40), ly = clamp(ay + (off ?? (i % 2 ? 95 : -100)), top + 56, bot - 56); X.globalAlpha *= k; X.strokeStyle = "#fff"; X.lineWidth = 4; X.beginPath(); X.moveTo(ax, ay); X.lineTo(lerp(ax, lx, k), lerp(ay, ly, k)); X.stroke(); X.fillStyle = "#fff"; X.beginPath(); X.arc(ax, ay, 11, 0, 7); X.fill(); X.fillStyle = "rgba(6,10,22,0.82)"; roundRect(lx - tw / 2 - 26, ly - 40, tw + 52, 80, 40); X.fill(); X.restore(); say(q.text, lx, ly, { size: 50, maxW: 520, lines: 1, color: YELLOW, alpha: k }); });
    },

    // sinking into the sea: the light goes, and at each depth somebody lives
    depth(s, p, d, t) {
      const it = s.items, n = it.length, cs = it.map((_, i) => cue(s, i, n, d)), m = it.map((q, i) => Number(q.depth) || (i ? 1000 * i : 0)); let f = 0; cs.forEach((c, i) => { if (i) f += easeInOut((p - c + 0.7) / 1.0); });
      const i0 = Math.min(n - 1, Math.floor(f)), now = lerp(m[i0], m[Math.min(n - 1, i0 + 1)], f - i0), dark = clamp(Math.log(1 + now / 12) / Math.log(1 + 1000 / 12)), mixc = (a, b, k) => `rgb(${a.map((v, j) => Math.round(lerp(v, b[j], k))).join(",")})`;
      const g = X.createLinearGradient(0, 0, 0, H); g.addColorStop(0, mixc([70, 190, 232], [2, 9, 26], dark)); g.addColorStop(1, mixc([10, 92, 160], [0, 1, 6], dark)); X.fillStyle = g; X.fillRect(-100, -100, W + 200, H + 200);
      X.save(); X.globalCompositeOperation = "lighter"; for (let i = 0; i < 7; i++) { const x = 60 + i * 170 + 40 * Math.sin(t * 0.4 + i); X.fillStyle = `rgba(190,240,255,${0.12 * Math.pow(1 - dark, 1.5)})`; X.beginPath(); X.moveTo(x, -100); X.lineTo(x + 70, -100); X.lineTo(x + 260 - i * 60, H); X.lineTo(x - 60 - i * 60, H); X.fill(); }
      for (let i = 0; i < 60; i++) { const r = hash("w" + i), y = ((r % 1920) - f * 900 * (0.5 + (r % 7) / 9) - t * 12) % 1920; X.fillStyle = `rgba(200,240,255,${0.1 + (r % 5) / 25})`; X.beginPath(); X.arc((r >> 6) % W, (y + 1920) % 1920, 2 + r % 4, 0, 7); X.fill(); } X.restore();
      X.save(); X.strokeStyle = "rgba(255,255,255,0.5)"; X.lineWidth = 4; X.beginPath(); X.moveTo(110, 300); X.lineTo(110, 1340); X.stroke(); for (let i = 0; i < 24; i++) { const y = 300 + (((i * 52 - f * 624) % 1248) + 1248) % 1248; if (y > 1340) continue; X.beginPath(); X.moveTo(110, y); X.lineTo(i % 4 ? 135 : 160, y); X.stroke(); } X.restore();
      it.forEach((q, i) => { const y = 790 + (i - f) * 900, k = on(p, cs[i]); if (y < -300 || y > 1700 || k <= 0) return; const a = k * clamp(1.6 - Math.abs(y - 790) / 420); X.save(); X.globalAlpha *= clamp(a); glowCircle(540, y - 60, 30, 330, dark > 0.6 ? "80,220,255" : "255,255,255", 0.28); icon(q, 540 + 26 * Math.sin(t * 0.9 + i), y - 60, 175, k, t, dark > 0.6 ? "#6fe9ff" : "#ffffff"); say(q.display, 560, y + 205, { size: 104, maxW: 800, lines: 1, color: YELLOW, glow: YELLOW }); say(q.text, 560, y + 305, { size: 58, maxW: 800, lines: 2 }); X.restore(); });
    },

    // one thing turning into the next over a long time: the life of a star, a landscape through the ages
    evolve(s, p, d, t) {
      const it = s.items, n = it.length, cs = it.map((_, i) => cue(s, i, n, d)), SIZE = { nebula: 250, red_star: 285, blue_star: 230, sun: 190, white_dwarf: 80, neutron_star: 66, black_hole: 120, galaxy: 210 }, y = 760; let i = 0; cs.forEach((c, j) => { if (p >= c) i = j; });
      const k = easeOut((p - cs[i]) / 0.9), draw = (q, a, z) => { if (a <= 0.01) return; X.save(); X.globalAlpha *= a; X.translate(W / 2, y); X.scale(z, z); if (q.body) drawBody(q.body, 0, 0, SIZE[q.body] || 210, t); else icon(q, 0, 0, 215, 1, t, "#ffffff"); X.restore(); };
      glowCircle(W / 2, y, 40, 470, GLOW, 0.2); if (i) draw(it[i - 1], 1 - k, 1 + 0.35 * k); draw(it[i], k, 0.7 + 0.3 * k + 0.015 * Math.sin(t * 2)); if (i && k < 1) glowCircle(W / 2, y, 20, 620 * k, "255,240,210", 0.8 * (1 - k));
      say(it[i].display, W / 2, 400, { size: 92, maxW: 900, lines: 1, color: YELLOW, glow: YELLOW, alpha: k }); say(it[i].text, W / 2, 1130, { size: 72, maxW: 900, lines: 2, alpha: k });
      const x1 = 200, x2 = W - 200, X_ = j => lerp(x1, x2, n > 1 ? j / (n - 1) : 0), yy = 1290; X.save(); X.lineWidth = 10; X.lineCap = "round"; X.strokeStyle = "rgba(255,255,255,0.22)"; X.beginPath(); X.moveTo(x1, yy); X.lineTo(x2, yy); X.stroke(); X.strokeStyle = X.fillStyle = YELLOW; X.shadowColor = YELLOW; X.shadowBlur = 20; X.beginPath(); X.moveTo(x1, yy); X.lineTo(i ? lerp(X_(i - 1), X_(i), k) : x1, yy); X.stroke();
      it.forEach((_, j) => { X.fillStyle = j <= i ? YELLOW : "rgba(120,130,150,1)"; X.beginPath(); X.arc(X_(j), yy, j === i ? 22 + 3 * Math.sin(t * 4) : 15, 0, 7); X.fill(); }); X.restore();
    },
  };
  const big = (s, p, d) => { const b = on(p, cue(s, 1, 2, d)); say(s.icon, W / 2, 620, { size: 240, lines: 1, alpha: 1 }); say(s.display, W / 2, 900, { size: 170, maxW: 900, lines: 1, color: YELLOW, glow: YELLOW, alpha: b }); say(s.label, W / 2, 1080, { size: 70, maxW: 880, lines: 2 }); };
  return { SHOW, big, cue, on, say };
})();
SCENES.explain = (s, p, d, t) => { X.fillStyle = "rgba(2,5,16,0.45)"; X.fillRect(-100, -100, W + 200, H + 200); (s.items || []).forEach((q, i) => { q.no = i + 1; }); (EX.SHOW[s.show] || ((s.items || []).length ? EX.SHOW.chain : EX.big))(s, p, d, t); };
