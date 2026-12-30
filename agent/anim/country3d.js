// A country named in the story: from the whole Earth the camera dives until exactly that country fills the picture. It
// rises out of the map and glows, everything round it goes darker, and a light runs along its border again and again.
// The ground is NASA's Blue Marble, the borders are Natural Earth's (countries.py puts both into D.lands).
const LAND3 = (() => {
  const K = S3.KIT, G = K.raw, { add, sub, mul, norm, cross, dot } = K, R = 20, PI = Math.PI, READY = {}; let EYE = [0, 0, 1];
  const cl = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v)), ease = k => { k = cl(k); return k * k * (3 - 2 * k); }, out = k => 1 - Math.pow(1 - cl(k), 3);
  const dir = (lat, lon) => { lat *= PI / 180; lon *= PI / 180; return [-Math.cos(lat) * Math.cos(lon), Math.sin(lat), Math.cos(lat) * Math.sin(lon)]; };
  const GLOW = [[1, .72, .16], [.16, .82, 1], [1, .40, .22]];

  G.shader("country", [`attribute vec3 a; attribute vec2 b; uniform mat4 VP; uniform float r; uniform vec3 eye; varying vec2 q; varying float up; void main(){ q=b; up=dot(a,eye-a*r); gl_Position=VP*vec4(a*r,1.); }`,
`uniform sampler2D tex, texc; uniform vec3 col; uniform float mode, k, k2, lay, time; varying vec2 q; varying float up;
void main(){ vec3 m=texture2D(texc,q).rgb, g=texture2D(tex,q).rgb; g=pow(g,vec3(.78))*1.12;
 if(mode>.5){ if(m.r<.5) discard; if(mode>1.5){ gl_FragColor=vec4(col*(.16+.34*lay)+g*.12,1.); return; }
  float e=smoothstep(.15,.95,m.b), s=smoothstep(.0,.06,abs(fract(q.x*.8+q.y*.6-time*.16)-.5)-.44); vec3 c=mix(g*1.22,col,.20)+col*(.62*e*e+.10*s); gl_FragColor=vec4(c,1.); return; }
 if(up<0.) discard; float f=smoothstep(0.,.10,q.x)*smoothstep(0.,.10,1.-q.x)*smoothstep(0.,.10,q.y)*smoothstep(0.,.10,1.-q.y); float d=dot(g,vec3(.3,.59,.11));
 vec3 c=mix(g,mix(vec3(d),vec3(.10,.17,.30),.45)*.62,.62*k2); c+=vec3(.75,.85,1.)*m.g*.42*k; c+=col*pow(m.b,2.)*.55*k2; gl_FragColor=vec4(c,f*k); }`]);

  const path = (g, ring, X, Y) => { let last = 0; for (let i = 0; i < ring.length; i += 2) { const x = X(ring[i]), y = Y(ring[i + 1]); i && Math.abs(x - last) < 900 ? g.lineTo(x, y) : g.moveTo(x, y); last = x; } g.closePath(); };
  function prepare(l) {  // what the graphics card needs of one country: ground, mask and the mesh they lie on
    if (READY[l.code]) return READY[l.code];
    const [s, w, n, e] = l.box, mid = Math.cos((s + n) / 2 * PI / 180), H = 2048, Wd = Math.round(cl(2048 * (e - w) * mid / (n - s), 512, 2048)), c = document.createElement("canvas"), g = c.getContext("2d"); c.width = Wd; c.height = H;
    const X_ = o => (((o - w) % 360 + 360) % 360 > (e - w) + (360 - (e - w)) / 2 ? ((o - w) % 360 + 360) % 360 - 360 : ((o - w) % 360 + 360) % 360) / (e - w) * Wd, Y_ = a => (n - a) / (n - s) * H, px = Math.max(1.5, H * l.view / (n - s) / 420);
    g.fillStyle = "#000"; g.fillRect(0, 0, Wd, H); g.globalCompositeOperation = "lighter"; g.lineJoin = "round";
    g.strokeStyle = "#0f0"; g.lineWidth = px * 1.1; for (const q of l.others) { g.beginPath(); path(g, q, X_, Y_); g.stroke(); }
    const own = () => { g.beginPath(); for (const q of l.rings) path(g, q, X_, Y_); };
    g.fillStyle = "#f00"; own(); g.fill("evenodd"); g.strokeStyle = "#f00"; g.lineWidth = Math.max(1, px * .6); g.stroke();
    for (const [b, a, z] of [[16, .55, 14], [6, .6, 6], [2, .9, 3]]) { g.save(); g.globalAlpha = a; g.filter = `blur(${b * px}px)`; g.strokeStyle = "#00f"; g.lineWidth = z * px; own(); g.stroke(); g.restore(); }
    let ground = l.pic; if (!ground) {  // no satellite picture: a plain map
      ground = document.createElement("canvas"); ground.width = Wd / 2; ground.height = H / 2; const f = ground.getContext("2d"); f.fillStyle = "#123a66"; f.fillRect(0, 0, Wd, H); f.scale(.5, .5); f.fillStyle = "#5d7a48"; for (const q of [...l.others, ...l.rings]) { f.beginPath(); path(f, q, X_, Y_); f.fill(); }
    }
    const N = Math.round(cl((n - s) * 1.6, 48, 120)), v = [], P = (i, j) => { const u = i / N, t = j / N; return [...dir(s + (n - s) * t, w + (e - w) * u), u, t]; };
    for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) { const a = P(i, j), b = P(i + 1, j), d = P(i, j + 1), f = P(i + 1, j + 1); v.push(...a, ...b, ...d, ...d, ...b, ...f); }
    G.upload("country_" + l.code, new Float32Array(v));
    const len = q => { let z = 0; for (let i = 2; i < q.length; i += 2) z += Math.hypot((q[i] - q[i - 2]) * mid, q[i + 1] - q[i - 1]); return z; }, sorted = l.rings.map(q => [len(q), q]).sort((a, b) => b[0] - a[0]);
    const runs = sorted.filter((q, i) => i < 4 && (!i || q[0] > .25 * sorted[0][0])).map(([z, q]) => {  // evenly spaced points along the border
      const n_ = Math.round(cl(420 * z / sorted[0][0], 60, 420)), o = []; let at = 0, i = 0; for (let j = 0; j <= n_; j++) { const want = z * j / n_; for (;;) { const a = Math.hypot((q[i + 2] - q[i]) * mid, q[i + 3] - q[i + 1]); if (at + a >= want || i + 4 >= q.length) { const f = a ? cl((want - at) / a) : 0; o.push(dir(q[i + 1] + (q[i + 3] - q[i + 1]) * f, q[i] + (q[i + 2] - q[i]) * f)); break; } at += a; i += 2; } } return o; });
    return READY[l.code] = { ground: G.picture(ground), mask: G.picture(c), n: v.length / 5, runs };
  }

  function patch(q, l, r, u) {
    const P = G.use("country", Object.assign({ VP: G.vp(), r, eye: EYE, tex: q.ground, texc: q.mask, col: [1, 1, 1], mode: 0, k: 1, k2: 0, lay: 1, time: 0 }, u)); G.attrs(P, G.buf("country_" + l.code), [["a", 3, 0], ["b", 2, 3]], 5); G.gl().drawArrays(G.gl().TRIANGLES, 0, q.n);
  }

  // where the camera ends up over a country, w: how much of the way has been gone (0: the whole Earth, 1: there)
  function seat(l, w, sway) {
    const P = dir(l.lat, l.lon), E = norm(cross([0, 1, 0], P)), N = cross(P, E), rad = l.view * PI / 180, near = R * Math.max(Math.sin(Math.min(1.35, l.hw * PI / 180)) / (WIDE ? .5 : .293 * .80), Math.sin(Math.min(1.35, l.hh * PI / 180)) / (.5206 * .47), Math.sin(.5 * PI / 180) / .25), D = Math.exp(Math.log(R * 2.6) * (1 - w) + Math.log(Math.min(R * 2.6, near)) * w);
    const lean = .52 * w * cl(1.25 - rad * 1.1, .25, 1); return { P, E, N, D, lean, at: mul(P, R), eye: add(mul(P, R), add(mul(P, D * Math.cos(lean)), add(mul(N, -D * Math.sin(lean) * Math.cos(sway)), mul(E, D * Math.sin(lean) * Math.sin(sway))))) };
  }

  S3.SHOTS.country = (s, p, d, t, v) => {
    const lands = (s.lands || []).map(c => (D.lands || {})[c]).filter(Boolean); if (!lands.length) return S3.SHOTS.globe(s, p, d, t, v);
    const tint = K.tint(), glow = GLOW[(tint + (s.idx || 0)) % GLOW.length], each = d / lands.length, starts = lands.map((_, i) => i ? Math.max(s.cues && s.cues[i] != null ? s.cues[i] - .9 : 0, i * Math.min(each, 2.2)) : 0); let i = 0; starts.forEach((c, j) => { if (p >= c) i = j; });
    const l = lands[i], q = prepare(l), dive = Math.min(i ? 1.5 : 2.5, ((starts[i + 1] ?? d) - starts[i]) * .46), z = p - starts[i], w = ease(z / dive), side = (tint + v) % 2 ? 1 : -1, sway = side * (.5 - .16 * z), here = seat(l, w * (1 + .02 * out((z - dive) / 6)), sway);
    let eye = here.eye, at = here.at, over = here.P; const Y = here.P;
    if (i) {  // on from the country before: up, across and down again
      const from = seat(lands[i - 1], 1, side * .1), k = ease(z / dive), A = norm(add(mul(from.P, 1 - k), mul(here.P, k))), gap = Math.acos(cl(dot(from.P, here.P), -1, 1)), full = seat(l, 1, sway), h = Math.exp(Math.log(from.D) * (1 - k) + Math.log(full.D) * k) + R * Math.min(1.6, gap * 1.1) * Math.sin(PI * k);
      const E = norm(cross([0, 1, 0], A)), N = cross(A, E), lean = full.lean * k + from.lean * (1 - k); over = A; at = mul(A, R); eye = add(at, add(mul(A, h * Math.cos(lean)), add(mul(N, -h * Math.sin(lean) * Math.cos(sway)), mul(E, h * Math.sin(lean) * Math.sin(sway)))));
    } else {  // the Earth turns until the country is in front
      const a = side * 1.15 * Math.pow(1 - ease(z / (dive * .85)), 1.5), c = Math.cos(a), b = Math.sin(a), turn = o => [o[0] * c + o[2] * b, o[1], -o[0] * b + o[2] * c]; eye = turn(eye); at = mul(norm(turn(at)), R * w);
    }
    EYE = eye; G.near(.12); K.look(eye, at, 55, side * .10 * (1 - w)); K.space(1 - .6 * w); const L = mul(norm(add(over, add(mul(here.E, side * .45), mul(here.N, .35)))), 900);
    K.body("earth", [0, 0, 0], R, 0, L, { tilt: 0, phase: 0, amb: .10, air: .75 * (1 - w) });
    const on = ease((w - .35) / .5), up = out((z - dive * .72) / .8), high = R * Math.sin(Math.min(.5, l.view * PI / 180)) * .055 * up, rr = R * 1.0009;
    lands.forEach((o, j) => { if (j !== i && j !== i - 1) return; const f = j === i ? on : 1 - ease(z / dive); if (f <= .01) return; G.blend("alpha"); G.depth(false, false); patch(prepare(o), o, rr, { col: glow, k: f, k2: j === i ? up : f }); });
    if (up > .01) { G.blend(null); G.depth(true, true); const n = 10; patch(q, l, rr + high + R * 2e-4, { col: glow, mode: 1, time: z }); for (let j = n; j >= 0; j--) patch(q, l, rr + high * j / (n + 1), { col: glow, mode: 2, lay: j / n }); }
    // the light on the border: it draws the line on its first round and goes on circling
    const t0 = z - dive * .8, lap = Math.max(1.5, Math.min(2.6, (d - starts[i] - dive) * .55)), run = t0 / lap, top = rr + high + R * 6e-4;
    if (run > 0) q.runs.forEach((o, j) => {
      const n = o.length - 1, size = j ? .55 : 1, head = (run * 1.0 + j * .17), full = Math.min(1, run), pt = u => mul(o[Math.round((((u % 1) + 1) % 1) * n)], top), hw = 5 + 3 * size;
      const line = Array.from({ length: Math.max(2, Math.round(n * full) + 1) }, (_, m) => mul(o[m], top)); if (full > .01) { K.line(line, hw, [...glow, .8]); K.line(line, hw * 2.4, [...glow, .14]); }
      for (const f of run > 1 ? [0, .5] : [0]) { const h = run > 1 ? head + f : run, tail = Math.min(.24, h), C = Array.from({ length: 46 }, (_, m) => pt(h - tail * (1 - m / 45))); K.line(C, hw * 5, a => [...glow, .30 * a * a]); K.line(C, hw * 1.7, a => [.6 + .4 * glow[0], .6 + .4 * glow[1], .6 + .4 * glow[2], a * a]); K.lines(false); const e = pt(h), r = R * Math.sin(l.view * PI / 180) * .075 * size; K.sprite(e, r, [1, .98, .92], 1.5, 2.2, 0, true); K.sprite(e, r * 2.6, glow, .8, 2.4, 0, true); }
    }); K.lines(false);
    if (s.lat != null && s.lon != null && z > dive) { const m = mul(dir(s.lat, s.lon), top), u = R * Math.sin(l.view * PI / 180) * .07, k = (z * .9) % 1; K.sprite(m, u * 1.4, [1, .3, .22], 1.7, 1.2, 0, true); K.line(K.circle(m, u * (.6 + 1.6 * k), here.E, here.N), 7, [1, .35, .25, 1 - k]); K.lines(false); }
    G.near(.1); const o = { at: s.lat != null && s.lon != null ? mul(dir(s.lat, s.lon), top) : mul(Y, top), r: .01, land: l, since: z - dive * .55 }; S3.LAST = o; return o;
  };

  // its name over it, with its flag
  function title(s) {
    const a = S3.LAST; if (!a || !a.land) return; const k = clamp(a.since / 0.5), l = a.land; if (k <= 0) return; X.save(); X.globalAlpha *= easeOut(k);
    const size = 122; X.font = font(size, 800); const wide = X.measureText(l.name).width, z = Math.min(size, size * (l.flag ? 720 : 900) / wide), w = wide * z / size, gap = l.flag ? z * 1.32 : 0, x = W / 2 + gap / 2, y = 372 - 26 * (1 - backOut(k));
    solidly(() => { X.font = font(z, 800); X.textAlign = "center"; X.textBaseline = "middle"; X.lineJoin = "round"; const g = X.createLinearGradient(0, -z / 2, 0, z / 2); g.addColorStop(0, "#ffffff"); g.addColorStop(1, YELLOW); X.strokeStyle = "rgba(0,0,0,0.55)"; X.lineWidth = z * 0.09; X.strokeText(l.name, 0, 0); X.fillStyle = g; X.fillText(l.name, 0, 0); }, x, y, 1000, 260, a.since, "rgba(0,0,0,0.8)", { swing: 0.12, depth: z * 0.16 });
    if (l.flag) { X.font = `${z * 0.98}px 'Noto Color Emoji', 'Apple Color Emoji', sans-serif`; X.textAlign = "center"; X.textBaseline = "middle"; X.shadowColor = "rgba(0,0,0,0.7)"; X.shadowBlur = 18; X.fillStyle = "#fff"; X.fillText(l.flag, x - w / 2 - z * 0.72, y + 4); }
    X.restore();
  }
  return { title, async setup() { for (const l of Object.values(D.lands || {})) if (typeof l.img === "string") { try { const im = new Image(); im.src = l.img; await im.decode(); l.pic = im; } catch (e) { console.log("no satellite picture of " + l.code); } l.img = null; } } };
})();
