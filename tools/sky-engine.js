(() => {
  // A procedural sky, built the way shan-shui builds its land. Noise fields run along an endless strip;
  // a peak in a field grows something there, and every cloud, plane, star and flake is drawn on the spot
  // with ports of the generator's brushes (noise, stroke, blob, poly). Nothing is stored or repeated.
  // Units: the footer strip is 200 tall. The footer moves 6 strips in 160s = 7.5 units a second; so does this.
  // On the page 1em = the strip's height, so when the window changes size everything rescales by itself and nothing starts over.
  const root = document.querySelector(".sky"), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const SPEED = 7.5, CHUNK = 300, STEP = 10;
  // Whose sky: latitude, longitude, name. The visitor's own once find() has it, else this. Live weather comes from Open-Meteo: no key, no worker.
  let PLACE = [43.7, -72.29, "Hanover, NH"];
  // The weather decides what kind of sky it is; the noise fields only decide where things go in it.
  // low / high = cloud cover, rain / snow = how hard, all 0 to 1. This one is used if the weather can't be had.
  const hour = () => W && W.hour || (Date.now() / 36e5 + PLACE[1] / 15 + 24) % 24;   // sun time there: noon = sun at its highest
  let W, held;
  W = { low: .35, high: .3, rain: 0, snow: 0, day: hour() % 18 > 6 };
  // How high a field must rise (they run from about .25 to .75) before it grows something, in this weather.
  const LEVEL = {
    cloud: () => .67 - .25 * W.low,
    veil: () => W.rain || W.snow || W.low > .8 ? 1 : .68 - .24 * W.high,   // hidden behind overcast
    stars: () => W.day || W.low > .8 ? 1 : .4 + .15 * max(W.low, W.high / 2),
    snow: () => W.snow ? .5 - .3 * W.snow : 1,
    meteors: () => W.day || W.low > .6 ? 1 : .56,
  };
  const GAP = 20;                                   // a peak must top everything this many steps (of 10 units) either side: higher = more open sky
  const ODDS = { plane: () => .013 * (1.5 - W.low) * (W.rain || W.snow ? .3 : 1) };   // chance per 10 units of sky
  let seed, rand, T, reg, chunk, t0, x0, h, w, timer, next;

  const { sin, cos, PI, max, min, floor, abs, pow, hypot } = Math;
  const rng = a => () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const r = (a, b) => a + (b - a) * rand(), clamp = v => max(0, min(1, v)), many = (n, f) => Array.from({ length: n }, (_, i) => f(i));
  let off = 0, lost = 0;                            // off = when the sky was paused, lost = how long it has been paused in all
  const now = () => (off || performance.now()) / 1000 - lost, seen = () => x0 + (still ? 0 : (now() - t0) * SPEED);
  const ease = v => .5 - cos(v * PI) / 2;
  function noise(x, y = 0) {                        // the generator's Perlin noise: four octaves, cosine blended
    let v = 0, amp = .5;
    for (let o = 0; o < 4; o++, x *= 2, y *= 2, amp /= 2) {
      const i = floor(x), j = floor(y), u = ease(x - i), at = (a, b) => T[a + b * 57 & 4095];
      const p = at(i, j) + u * (at(i + 1, j) - at(i, j)), q = at(i, j + 1) + u * (at(i + 1, j + 1) - at(i, j + 1));
      v += amp * (p + ease(y - j) * (q - p));
    }
    return v;
  }

  // ---- brushes
  const fill = (p, a) => `<path opacity="${a.toFixed(2)}" d="M${p.map(q => q[0].toFixed(1) + " " + q[1].toFixed(1)).join("L")}z"/>`;
  const taper = t => pow(1 - t, .7), swell = t => sin(t * PI), even = () => 1;
  function stroke(p, wid, a, fun = swell, noi = .5) {
    const n0 = r(0, 10), up = [], dn = [];
    for (let i = 1; i < p.length - 1; i++) {
      const s = wid * fun(i / p.length) * (1 - noi + noi * noise(i * .5, n0)), dx = p[i + 1][0] - p[i - 1][0], dy = p[i + 1][1] - p[i - 1][1], l = hypot(dx, dy) || 1;
      up.push([p[i][0] - dy / l * s, p[i][1] + dx / l * s]); dn.push([p[i][0] + dy / l * s, p[i][1] - dx / l * s]);
    }
    return fill([p[0], ...up, p[p.length - 1], ...dn.reverse()], a);
  }
  const blob = (x, y, d, a, sq = .85) => { const n0 = r(0, 10), t = r(0, 3); return fill(many(14, i => {
    const q = i * PI / 7, k = d / 2 * (.55 + .9 * noise(1 + cos(q), n0 + sin(q) + 1)), u = cos(q) * k, v = sin(q) * k * sq;
    return [x + u * cos(t) - v * sin(t), y + u * sin(t) + v * cos(t)]; }), a); };
  const seg = (a, b, n = 6) => many(n + 1, i => [a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n]);
  const soft = s => `<g filter="url(#sky-z)">${s}</g>`;

  // ---- things in the sky. Each returns { w, h, art } drawn from 0,0
  // Cloud: staggered wash bands with broken hairlines along the top. v = how big the noise peak is, dark and rain = 0..1.
  // thin = drawn out flat: long ones are the veils of high cloud, short dark ones the scraps torn off under a bank
  function cloud(len, v, dark, rain, thin) {
    const n = floor(r(2, 3.4) + v * 6), tall = thin ? r(6, 9) : r(15, 21) * (1 + dark * .3) * (.7 + v * 1.6), gap = thin ? 6 : 9.5, H = tall * 1.3 + n * gap, ink = 1 + dark * 1.3;
    let wash = "", hair = "";
    for (let k = 0; k < n; k++) {
      const last = k == n - 1, L = len * (thin ? r(.55, .85) : r(.5, .72)) * (last ? 1.1 : 1), cx = len / 2 + (len - L) * r(-.5, .5), cy = tall + k * r(.85, 1.15) * gap, hei = last ? tall * .45 : tall * r(.8, 1.15), n0 = r(0, 100);
      const edge = (f, side) => many(25, i => { const u = i / 24; return [cx + (u - .5) * L * f, cy + side * hei * f * pow(sin(u * PI), .8) * (.25 + 1.1 * noise(u * (side < 0 ? 5.5 : 2.5) + (side < 0 ? 0 : 40), n0)) * (side < 0 ? 1 : .35)]; });
      for (const f of [1, .66]) wash += fill([...edge(f, -1), ...edge(f, 1).reverse()], .1 * ink);
      for (let i = floor(r(1, 3) + v * 4); i > 0; i--) {   // long broken lines that follow the top
        const m = floor(r(10, 17)), s = floor(r(1, 23 - m));
        hair += stroke(edge(1 - r(.02, .34), -1).slice(s, s + m), r(.4, .65) * pow(ink, .5), r(.2, .42) * pow(ink, .5));
      }
      for (let i = thin ? 2 : 1; i > 0; i--) {         // and flat ones that run out past the wash
        const l = L * r(.55, .9), x = cx - l / 2 + L * r(-.2, .2), y = cy + hei * r(-.15, .25);
        hair += stroke(seg([x, y], [x + l, y + r(-1, 1)], 14), .5, .28);
      }
    }
    if (rain) for (let i = floor(len * (.4 + rain) / r(11, 16)); i > 0; i--) {   // a few slanting dry strokes
      const x = len * r(.22, .78), y = H - r(2, 8), l = r(12.5, 37.5);
      hair += stroke(seg([x, y], [x - l * .28, y + l]), r(.4, .6), r(.16, .34), taper);
    }
    return { w: len, h: H, art: soft(wash) + hair };
  }
  // Star: a prick of ink; some have dry rays, some a halo
  function star() {
    const d = r(1.6, 3.6), c = 10;
    let s = blob(c, c, d, r(.6, .85));
    if (rand() < .4) { const n = rand() < .7 ? 4 : 6, a = r(-.2, .2); for (let i = 0; i < n; i++) { const q = a + i * 2 * PI / n, l = r(4.5, 9), p = k => [c + k * cos(q), c + k * sin(q)]; s += stroke(seg(p(d * .9), p(l), 5), r(.4, .7), r(.4, .6), taper); } }
    else if (rand() < .3) s += blob(c, c, d * r(3, 5), .1) + blob(c, c, d * 2, .1);
    return { w: 20, h: 20, art: s };
  }
  // Meteor: one loaded stroke and dry hairs, all closing on the head at the lower left
  function meteor() {
    const big = rand() < .08, W = big ? r(95, 115) : r(40, 100), H = W * r(.33, .4);
    const at = (t, o) => [6 + (W - 8) * t, H - 5 - (H - 8) * pow(t, 1.12) + o], run = (a, b, o, n) => many(n + 1, i => { const t = a + (b - a) * i / n; return at(t, o * min(1, t * 5)); });
    let s = stroke(run(0, 1, 0, 24), r(.9, 1.3) * (big ? 1.4 : 1), .62, taper);
    for (let i = floor(W / 24 + r(0, 3)); i > 0; i--) { const q = r(.04, .5); s += stroke(run(q, q + r(.15, .42), r(-3.2, 3.2), 9), r(.35, .6), r(.2, .42)); }
    return { w: W, h: H, art: s + [9, 6.5, 4.2].map(d => blob(6, H - 5, d, .07)).join("") + blob(6, H - 5, 3.4, .72) };
  }
  // Planes, in metres (x back from the nose, y out along the wing, z up): z = drawing scale, b = body stations
  // [x, radius, rise], w = wings [root x, chord, tip x, chord, half span, z, tip z], t = tailplane, f = fin,
  // e = engines [x, y, z, length, radius], p = propellers [x, y, z, diameter], r = struts and wheels
  const both = (a, b, c) => [1, -1].map(k => [[a[0], a[1] * k, a[2]], [b[0], b[1] * k, b[2]], c]);
  const PLANES = [
    { n: "Cessna 172", z: 3.6, b: [[0, .12], [.35, .42], [1.6, .55], [2.6, .7, .1], [4, .62, .1], [5.6, .36, .1], [8.1, .1, .15]], w: [[2.2, 1.63, 2.35, 1.13, 5.5, .85, 1]], t: [6.95, 1.2, 7.2, .8, 1.7, .2], f: [[5.9, .3], [7.1, 1.55], [7.8, 1.55], [8.28, .1]], p: [[0, 0, 0, 1.9]],
      r: [...both([2.9, .5, -.5], [2.9, 2.6, .9], .35), ...both([3.2, .5, -.4], [3.4, 1.25, -1.2], .45), [[1, 0, -.4], [.95, 0, -1.2], .4]] },
    { n: "Stearman", z: 3.6, b: [[0, .3], [.3, .55], [1.4, .5], [3.6, .52], [5.4, .32], [7.3, .1, .1]], w: [[1.25, 1.5, 1.45, 1.35, 4.9, 1.25, 1.25], [1.95, 1.5, 2.15, 1.35, 4.75, -.45, -.25]], t: [6, 1.3, 6.3, .9, 1.9, .15], f: [[5.7, .3], [6.5, 1.2], [7.2, 1.25], [7.54, .4], [7.4, 0]], p: [[0, 0, 0, 2.6]],
      r: [...both([1.9, 3.4, 1.25], [2.6, 3.4, -.3], .35), ...both([2.6, 3.4, 1.25], [3.2, 3.4, -.3], .35), ...both([1.7, .4, -.4], [1.5, 1, -1.3], .5)] },
    { n: "DC-3", z: 2.05, b: [[0, .3], [.8, .85], [2.6, 1.2, .1], [6, 1.3], [11, 1.2], [15, .8, .25], [19.6, .2, .6]], w: [[5.2, 4.4, 8.4, 1.6, 14.5, -.9, .3]], t: [16.3, 2.4, 17.6, 1.2, 4.1, .6], f: [[14.2, 1], [16.4, 3.6], [17.6, 4], [18.9, 3.1], [19.7, .7]], e: [3.4, 2.85, -.6, 4.6, .72], p: [[3.3, 2.85, -.6, 3.5], [3.3, -2.85, -.6, 3.5]] },
    { n: "A320", z: 1.3, trail: 1, b: [[0, .3], [1.5, 1.3], [5, 2], [24, 2], [31, 1.4, .4], [37.6, .3, 1]], w: [[11.5, 7, 20.6, 1.6, 17.9, -1, .6]], t: [31.4, 4, 35, 1.5, 6.2, 1.1], f: [[27.6, 1.8], [33.4, 7.7], [36, 7.7], [36.2, 1.2]], e: [10.8, 5.75, -2.4, 4.4, 1.1] },
  ];
  function plane(m = PLANES[floor(r(0, 4))]) {
    const far = m.trail && rand() < .5 ? r(.45, .65) : r(.92, 1.08), z = m.z * far * .7, yaw = r(.3, .55), up = r(.45, .75);   // seen from a new angle each time
    const lie = Math.atan(sin(yaw) * sin(up) / cos(yaw)) + r(-.03, .07), len = m.b[m.b.length - 1][0], ox = 6, oy = 17;
    const at = ([x, y, q]) => { const X = x * cos(yaw) + y * sin(yaw), Y = q * cos(up) + (y * cos(yaw) - x * sin(yaw)) * sin(up); return [ox + z * (X * cos(lie) - Y * sin(lie)), oy - z * (X * sin(lie) + Y * cos(lie))]; };
    const wing = ([a, c, b, d, s, q, e = q], o) => [1, -1].map(k => fill([[a, 0, q], [b + d * .12, k * s * .97, e], [b + d * .5, k * s, e], [b + d, k * s * .96, e], [a + c, 0, q]].map(at), k > 0 ? o : o * .82)).join("");
    const tube = (b, y, q, o) => { const c = b.map(([x, s, d = 0]) => [at([x, y, q + d]), max(.35, s * z)]), e = c[c.length - 1][0], l = hypot(e[0] - c[0][0][0], e[1] - c[0][0][1]), nx = (c[0][0][1] - e[1]) / l, ny = (e[0] - c[0][0][0]) / l;
      const side = k => c.map(([p, s]) => [p[0] + nx * s * k * r(.92, 1.06), p[1] + ny * s * k * r(.92, 1.06)]); return fill([...side(-1), ...side(1).reverse()], o); };
    let s = "", W = len * z;
    if (m.trail) {                                  // vapour: hairlines that spread and pale with distance
      const [x, y] = at([len + 2, 0, 1]), L = r(80, 210), rise = r(3, 11), n = floor(L / 10);
      for (let i = 0; i < n; i++) { const t = i / n, l = L * r(.14, .3), a = x + L * t, b = y - rise * t + r(-1, 1) * (.4 + 2.2 * t) * far; s += stroke(seg([a, b], [a + l, b - rise * l / L], 8), .4 + .5 * t, .42 * (1 - t * .75)); }
      W += L;
    }
    s += m.w.map(q => wing(q, .6)).join("");
    if (m.e) { const [x, y, q, l, d] = m.e; for (const k of [1, -1]) s += tube([[x, d * .8], [x + l * .3, d], [x + l, d * .4]], k * y, q, .6); }
    s += tube(m.b, 0, 0, .66) + wing(m.t, .58) + fill(m.f.map(([x, q]) => at([x, 0, q])), .62);
    if (far > .9) for (const [a, b, c] of m.r || []) s += stroke(seg(at(a), at(b)), c * .8, .6, even, .1);
    const spin = r(0, PI);
    for (const [x, y, q, d] of m.p || []) { const e = a => at([x, y + cos(a) * d / 2, q + sin(a) * d / 2]); s += fill(many(16, i => e(i * PI / 8)), .15) + stroke(seg(e(spin), e(spin + PI)), .45, .62, even, .1); }
    return { w: W, h: 34, art: s };
  }

  // Sun and moon, after the generator's: a pale disc in a soft halo. Clouds pass in front.
  // They stand still, where the real time puts them from left to right, and move on with the clock: just under the
  // music line and above the page titles, rising to the top in the middle where the window is wide enough to be clear of both.
  // the sun by Hanover's solar time, the moon by its age, so a new moon is up with the sun, a full one all night,
  // and on some nights there is none. The shaded part is its real phase.
  const orb = document.createElement("div");
  orb.className = "orb";
  function shine() {
    const age = W.age || (Date.now() / 864e5 - 10962.76) / 29.530589 % 1, p = ((hour() - (W.day ? 6 : 6 + age * 24)) % 24 + 24) % 24 / 12;
    const up = (W.day || p < 1) && W.low <= .8 && !W.rain && !W.snow, c = 26, R = 13, q = min(.94, max(.06, p)),  south = PLACE[0] < 0, x = w * (q - .5) / max(1, w / 2 - 450), y = w < 737 ? 2.8 : 3.7 - 1.7 * max(0, 1 - x * x), ring = k => many(40, i => [c + R * k * cos(i * PI / 20), c + R * k * sin(i * PI / 20)]);
    let s = many(12, i => fill(ring(1.72 - i * .06), .02)).join("") + fill(ring(1), 1).replace("<path", '<path fill="#fff"');
    if (!W.day) {
      const side = age < .5 == south ? 1 : -1, k = cos(age * 2 * PI), half = f => many(21, i => { const a = PI * (i / 20 - .5); return [c + side * f * R * cos(a), c + R * sin(a)]; });
      s += fill([...half(1), ...half(-k).reverse()], .3);
    }
    s += stroke([...ring(1), ...ring(1).slice(0, 3)], .8, .4, even, .9);         // the generator's thin, uneven ink line round the disc
    orb.innerHTML = "";
    orb.append(svg({ w: 52, h: 52, art: s }));
    orb.style.cssText = `left:${(south ? 1 - q : q) * 100}%;top:calc(${y}rem - ${c / 200}em);opacity:${up ? 1 - W.low * .5 : 0}`;
  }

  // ---- putting it on the page
  function svg(o, x = 0, y = 0) {
    const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), e = v => v / 200 + "em";
    s.setAttribute("viewBox", `0 0 ${o.w} ${o.h}`);
    s.style.cssText = `left:${e(x)};top:${e(y)};width:${e(o.w)};height:${e(o.h)}`;
    s.innerHTML = o.art;
    return s;
  }
  function drift(nodes, x, wide, layer) {           // from strip position x, leftwards until it has gone by
    const el = document.createElement("div"), from = (x - seen()) / 200, to = -(wide + 60) / 200;
    if (from < to) return el;
    el.append(...nodes);
    el.style.zIndex = layer;
    el.style.transform = `translateX(${from}em)`;
    root.append(el);
    if (!still) el.animate({ transform: [`translateX(${from}em)`, `translateX(${to}em)`] }, { duration: (from - to) * 2e5 / SPEED, fill: "forwards" }).onfinish = () => el.remove();
    return el;
  }

  // ---- the planner, after shan-shui's mountplanner. Each kind of thing has its own field
  const field = { cloud: x => noise(x / 240, 5), veil: x => noise(x / 300, 17), stars: x => noise(x / 260, 23), snow: x => noise(x / 420, 29), meteors: x => noise(x / 480, 31) };
  const over = (k, x) => field[k](x) - LEVEL[k]();
  // one weather, one kind of cloud: fair is pale, overcast is grey, rain is dark; neighbours differ only slightly
  const gloom = x => clamp((W.rain ? .65 + .3 * W.rain : W.snow ? .3 : max(0, W.low - .6) * .9) + (noise(x / 380, 11) - .47) * .5);
  const peak = (k, x) => { const v = over(k, x); return v > 0 && many(2 * GAP + 1, i => i - GAP).every(i => over(k, x + i * STEP) <= v); };
  // find room near x: up to six tries, then leave it out, as the generator does with its mountains
  function place(tag, x, spread, wide, lo, hi, tall) {
    for (let i = 0; i < 6; i++) {
      const a = { tag, x: x + (i || spread > 50 ? r(-1, 1) * spread : 0) - wide / 2, y: r(lo, hi), w: wide, h: tall };
      const hit = reg.some(b => { if (b.tag == "tow" && tag == "cloud") return; const X = min(a.x + a.w, b.x + b.w) - max(a.x, b.x), Y = min(a.y + a.h, b.y + b.h) - max(a.y, b.y); return X > (tag == b.tag ? .3 : .12) * min(a.w, b.w) && Y > 0; });
      if (!hit || tag == "tow") { reg.push(a); return a; }      // the banner always flies
    }
  }
  // One plane on screen at a time besides the banner's, so two at most, and never level with it
  function fly(x, put) {
    if (reg.some(b => b.tag == "plane" && abs(b.x - x) < w / h * 200 + 260)) return;
    const o = plane(), tow = (window.skyMore || {}).tow;
    for (let i = 0; i < 9; i++) {
      const y = r(22, 98), p = (!tow || abs(tow - y - 16) > 28) && place("plane", x, 0, o.w, y, y, 32);
      if (p) return put(o, p, 3);
    }
  }
  function plan(c) {
    rand = rng(seed + c * 7919);
    const a = c * CHUNK, stars = [], flakes = [];
    reg = reg.filter(b => b.x + b.w > a - w / h * 200 - 900);
    const put = (o, p, layer, fade = 1) => { const s = svg(o, 0, p.y); s.style.opacity = fade; drift([s], p.x, o.w, layer); return s; };
    for (const f of window.skyMore || []) f(a, put, !(c - floor(x0 / CHUNK) + 2));   // geese, balloons and the banner plane, from sky-more.js
    for (let x = a; x < a + CHUNK; x += STEP) {
      if (peak("cloud", x)) {                       // a peak grows a whole bank; its height sets how many and how big
        const v = over("cloud", x), n = 1 + floor(v * 9 + rand() * 1.1);
        for (let i = 0; i < n; i++) {
          const o = cloud(r(90, 190) * (.8 + v * 3), v, gloom(x), W.rain), p = place("cloud", x, i ? 200 : 20, o.w, 38, max(42, (W.rain ? 130 : 138) - o.h), o.h);
          if (p) put(o, p, 2, r(.8, 1));
        }
        if (W.low > .6) { const o = cloud(r(50, 90), 0, gloom(x) + .3, 0, 1), p = place("scrap", x, 160, o.w, 96, 122, o.h); if (p) put(o, p, 2); }
      }
      if (peak("veil", x)) { const v = over("veil", x), o = cloud(r(260, 420), v / 2, 0, 0, 1), p = place("veil", x, 60, o.w, 28, 100, o.h); if (p) put(o, p, 1); }
      if (rand() < ODDS.plane()) fly(x, put);
      if (rand() < over("stars", x)) stars.push([x + r(0, STEP) - a, r(14, 140)]);
      if (rand() < over("snow", x)) flakes.push([x + r(0, STEP) - a, r(0, 600)]);
    }
    if (stars.length) drift(stars.map(([x, y]) => { const s = svg(star(), x - 10, y - 10); s.style.animation = `sky-twinkle ${r(2.5, 7)}s ease-in-out ${-r(0, 7)}s infinite`; return s; }), a, CHUNK, 0);
    if (flakes.length) {                            // a column of flakes, stacked so that it can fall without a seam
      const art = flakes.map(([x, y]) => { const d = r(1.6, 4.6), f = blob(x, y, d, d > 3.6 ? .22 : r(.35, .6)); return f; }).join(""), tiles = Math.ceil(innerHeight / h / 3) + 2;
      const s = svg({ w: CHUNK, h: 600 * tiles, art: many(tiles, i => `<g transform="translate(0 ${i * 600})">${art}</g>`).join("") }, 0, -600);
      s.style.animation = "sky-fall 80s linear infinite"; s.style.animationDelay = -r(0, 80) + "s";
      drift([s], a, CHUNK, 0).className = "snow";   // snow falls down the whole window; the rest scrolls away with the page
    }
  }
  // Meteors happen in time, not at a place: rare in most skies, a shower where their field runs high
  function shoot(delay = 0) {
    if (root.querySelectorAll(".met").length > 3) return;
    const o = meteor(), s = svg(o, 0, r(14, 140)), cut = (a, b) => `inset(-20% ${a}% -20% ${b}%)`;
    s.classList.add("met"); s.style.rotate = r(-7, 2) + "deg";
    drift([s], seen() + r(20, w / h * 200 - 60), o.w, 1);
    if (still) return;
    s.animate([
      { clipPath: cut(-10, 110), opacity: 1, easing: "cubic-bezier(.3,0,.5,1)" }, { clipPath: cut(-10, -10), opacity: 1, offset: .12 },
      { clipPath: cut(20, -10), opacity: .8, offset: .45 }, { clipPath: cut(95, -10), opacity: 0 }], { duration: r(5000, 8000), delay, fill: "both" }).onfinish = () => s.parentNode.remove();
  }
  function tick() {
    if (document.hidden && !still) return;
    const x = seen(), wide = w / h * 200;
    while (chunk * CHUNK < x + wide + 500) plan(chunk++);
    if (LEVEL.meteors() == 1) return;
    const m = clamp(over("meteors", x + wide / 2) * 6);
    if (still) { if (!next) { next = 1; for (let i = floor(m * 5 + rand() * 1.5); i > 0; i--) shoot(); } return; }
    if (now() < next) return;
    if (next) for (let i = rand() < m * .2 ? 2 : 1; i > 0; i--) shoot(i * r(100, 450));
    next = now() + (next ? r(.4, 1.6) : r(.1, .8)) * 40 * pow(.09, m);
  }
  const size = () => { w = innerWidth; h = parseFloat(getComputedStyle(probe).height); };
  // sky() = a new sky, sky(42) = that one again, sky(42, 3000) = the same one, 3000 units further on
  function start(n, at) {
    seed = n >>> 0 || floor(Math.random() * 1e6) + 1;
    rand = rng(seed); T = many(4096, rand); reg = []; next = 0; t0 = now(); x0 = +at || 0;
    root.replaceChildren(probe, defs, orb);
    size();
    shine();
    chunk = floor(x0 / CHUNK) - 2;
    root.dataset.seed = seed;
    if (!document.querySelector(".wait")) root.animate([{ opacity: 0 }, {}], 1500);
    clearInterval(timer); tick();
    if (off) hold(1);
    if (!still) timer = setInterval(() => off || tick(), 400);
    return seed;
  }
  const probe = document.createElement("b"), defs = document.createElement("b");
  probe.style.height = "var(--h)";
  defs.innerHTML = '<svg width="0" height="0"><filter id="sky-z" x="-.1" width="1.2" y="-.4" height="1.8"><feGaussianBlur stdDeviation="2.2"/></filter></svg>';
  // A new window size keeps the sky as it is: only the sun moves over, and any room gained on the right is filled
  addEventListener("resize", () => { if (T) { size(); shine(); tick(); if (off) hold(1); } });
  // Weather codes (WMO): 51-67 and 80-82 rain, 71-77 and 85-86 snow, 95 up thunderstorms; 45 and 48 fog.
  // It is asked again every 15 minutes, and a change drifts in from the right with the new sky.
  // Where the visitor roughly is, from their IP address; if that can't be had, it stays the place at the top
  const find = () => fetch("https://get.geojs.io/v1/ip/geo.json", { signal: AbortSignal.timeout(1500) }).then(a => a.json()).then(g => {
    const a = +g.latitude, b = +g.longitude;
    if (a && b) PLACE = [a.toFixed(1), b.toFixed(1), [g.city || g.region, g.country_code == "US" ? "US " + (g.region || "") : g.country].filter(Boolean).join(", ")];
  }).catch(() => {});
  const load = () => fetch(`https://api.open-meteo.com/v1/forecast?latitude=${PLACE[0]}&longitude=${PLACE[1]}&current=temperature_2m,weather_code,is_day,cloud_cover_low,cloud_cover_mid,cloud_cover_high`, { signal: AbortSignal.timeout(2500) }).then(a => a.json()).then(({ current: c }) => {
    const k = c.weather_code, n = k % 10, hard = k > 94 ? 1 : k > 79 ? [.4, .7, 1, 0, 0, .4, .8][n] : k > 50 && k < 56 ? .25 : n > 4 ? .9 : n > 2 ? .6 : .35, snow = k > 70 && k < 78 || k == 85 || k == 86, rain = k > 50 && !snow;
    if (!held) W = { low: max(rain || snow ? .85 : 0, c.cloud_cover_low / 100, c.cloud_cover_mid / 125), high: c.cloud_cover_high / 100, rain: rain ? hard : 0, snow: snow ? hard : 0, day: !!c.is_day, temp: c.temperature_2m };
  }).catch(() => {});
  const q = new URLSearchParams(location.search);
  // sky.pause(1) freezes everything where it is, sky.pause(0) lets it go on; a new sky made while paused is frozen too
  function hold(on) {
    for (const e of [root, ...document.querySelectorAll(".tow > div")]) for (const a of e.getAnimations({ subtree: true })) if (a.effect.target != root) {
      if (on) a.pause(); else if (a.playState == "paused") a.play();
    }
  }
  function pause(on) {
    if (!on == !off) return;
    if (on) off = performance.now(); else { lost += (performance.now() - off) / 1000; off = 0; }
    hold(on);
  }
  window.sky = Object.assign(start, { pause, paused: () => !!off, where: () => [PLACE[2], !held], seen, weather: o => o ? held = W = o : W, live: () => { held = 0; return load().then(() => start(seed, seen())); },
    kit: { PLANES, LEVEL, orb, shine, fill, stroke, blob, seg, soft, cloud, star, meteor, plane, svg, r, hour, field, peak, place, tall: () => h } });
  setInterval(() => load().then(shine), 9e5);
  setInterval(shine, 6e4);
  find().then(load).then(() => held || start(q.get("seed"), q.get("at")));
})();
