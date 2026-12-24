(() => {
  // More for the procedural sky: geese, hot air balloons, and a plane towing a banner that explains it all.
  // sky-engine.js calls each function in skyMore as it plans a new stretch of sky; sky.kit is its set of brushes.
  const { sin, cos, PI, sqrt, pow, max, min, floor } = Math, still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const many = (n, f) => Array.from({ length: n }, (_, i) => f(i)), W = () => sky.weather(), dry = () => !W().rain && !W().snow;
  const bend = (a, b, c, n = 8) => many(n + 1, i => { const t = i / n, u = 1 - t; return [0, 1].map(k => u * u * a[k] + 2 * u * t * b[k] + t * t * c[k]); });

  // Geese, heading left. They rarely hold a true V, so kind picks how the flock has strung itself out:
  // 0 hook (one long bent arm, one stub), 1 wavering line, 2 shallow bow, 3 loose bunch, 4 hook with a few catching up
  function geese(n, kind) {
    const { r, stroke } = sky.kit, flip = r(0, 1) < .5 ? -1 : 1, stub = floor(r(1, 2.9)), wave = r(0, 6), late = kind == 4 ? floor(n / 2) : 0, p = [];
    const hook = k => k < n - late - stub ? [k * r(8.5, 10.5), 26 * sin(k / 7)] : [(k - n + late + stub + 1) * 9, -(k - n + late + stub + 1) * 5.5];
    for (let i = 0, tries = 0; i < n && tries < 300; tries++) {
      const j = i - floor(n * .4);
      let [x, y] = i >= n - late && late ? [(n - late) * 9 + 14 + r(0, 26), r(-6, 24)] : kind == 1 ? [i * 9.5, i * 2.2 + 5 * sin(i * .75 + wave)] : kind == 2 ? [pow(j < 0 ? -j : j, 1.6) * 2.3, j * 6.4] : kind == 3 ? [r(0, n * 6.5), r(-.5, .5) * n * 4] : hook(i);
      x += r(-2.2, 2.2); y = y * flip + r(-1.8, 1.8);
      if (p.some(q => sqrt(pow(q[0] - x, 2) + pow((q[1] - y) * 1.5, 2)) < 8.5)) { if (tries % 12 < 11) continue; i++; continue; }   // no room: try again, then leave a gap
      p.push([x, y]); i++;
    }
    const left = min(...p.map(q => q[0])) - 8, top = min(...p.map(q => q[1])) - 9, H = max(...p.map(q => q[1])) - top + 8;
    let s = "", w = 0;
    for (const q of p) {
      const x = q[0] - left, y = q[1] - top, z = r(.85, 1.12);
      const at = (a, b) => [x + a * z, y + b * z], wing = (a, b, c, d) => stroke(bend(at(0, 0), at(a, b), at(c, d)), .7, .72, t => pow(1 - t, .5), .2);
      s += stroke(bend(at(-5, -.7), at(-1.6, .1), at(3, .1)), .42, .8, t => .45 + pow(sin(t * PI), 3), .15);
      s += `<g class="wing" style="transform-origin:${x.toFixed(1)}px ${y.toFixed(1)}px;animation-delay:${(-r(0, 1.3)).toFixed(2)}s">${wing(1, -4.4, 5.6, -4)}${wing(-1.4, -4, -3.4, -5)}</g>`;
      w = max(w, x + 8);
    }
    return { w, h: H, art: s };
  }

  // Balloon: gores of wash with ink seams, closing on the mouth, and a basket below. kind: 0 gores, 1 bands, 2 plain
  function balloon(kind) {
    const { r, stroke, fill, soft, seg } = sky.kit, R = r(9.5, 13), H = R * 2.35, c = R + 3, turn = r(-.18, .18);
    const wide = t => R * (t < .42 ? sqrt(1 - pow((.42 - t) / .42, 2)) : .17 + .83 * pow(max(0, cos((t - .42) / .58 * PI / 2)), .85));
    const at = (q, t) => [c + wide(t) * sin(q), 3 + H * t + cos(q) * R * .1 * t], seam = (q, a = 0, b = 1) => many(15, i => at(q, a + (b - a) * i / 14)), across = t => many(13, i => at((i / 12 - .5) * PI, t));
    const q = i => max(-PI / 2, min(PI / 2, (i / 8 - .5) * PI + turn));
    let s = fill([...seam(-PI / 2), ...seam(PI / 2).reverse()], 1).replace("<path", '<path fill="#fff"') + fill([...seam(-PI / 2), ...seam(PI / 2).reverse()], .1);
    if (!kind) for (let i = 0; i < 9; i += 2) s += fill([...seam(q(i)), ...seam(q(i + 1)).reverse()], .32);
    if (kind == 1) for (const [a, b] of [[.3, .44], [.52, .6]]) s += fill([...across(a), ...across(b).reverse()], .38);
    s += soft(fill([...seam(.5), ...seam(PI / 2).reverse()], .22));
    for (let i = 0; i < 9; i++) s += stroke(seam(q(i), 0, r(.85, 1)), r(.25, .4), r(.3, .5));
    for (const k of [-1, 1]) s += stroke(seam(k * PI / 2), .55, .6, () => 1, .6);
    const y = 3 + H, b = R * .19, d = R * .42;                     // ropes, then the basket
    for (const k of [-1, 1]) s += stroke(seg([c + k * R * .17, y], [c + k * b, y + d]), .25, .6, () => 1, .1);
    s += fill([[c - b, y + d], [c + b, y + d], [c + b * .85, y + d + R * .3], [c - b * .85, y + d + R * .3]], .75);
    return { w: c * 2, h: y + d + R * .3 + 2, art: s };
  }

  // Banner plane: a biplane, a slack line and a strip of cloth. Drawn in pixels, since its words must stay readable
  const LONG = 96, layer = document.querySelector(".tow"), box = layer.querySelector("dialog"), $ = q => box.querySelector(q);
  function banner() {
    const { r, plane, PLANES, stroke, fill, seg } = sky.kit, o = plane(PLANES[1]), z = 1.5, tail = o.w * z + 6, x = tail + 34;
    const edge = y => many(31, i => [x + LONG * i / 30, y + 1.6 * sin(i / 30 * 9) * (.3 + i / 30)]), cloth = [...edge(9), ...edge(35).reverse()];
    let s = `<g transform="translate(0 ${22 - 17 * z}) scale(${z})">${o.art}</g>` + stroke(bend([tail - 8, 21], [tail + 12, 27], [x + 1.5, 22]), .5, .7, () => 1, .1);
    s += fill(cloth, 1).replace("<path", '<path class="cloth"') + fill([...edge(32.8), ...edge(35).reverse()], .08);
    const top = edge(9), low = edge(35).reverse(), side = seg(low[30], top[0], 8);      // one line all the way round, starting and ending halfway up the left side
    s += stroke([...side.slice(4, 8), ...top, ...seg(top[30], low[0], 8).slice(1, 8), ...low, ...side.slice(1, 7)], .75, .75, () => 1, .5);
    return { w: x + LONG + 4, h: 44, x, art: s };
  }
  let clear = new AbortController(), caller, back;                                                 // caller = resumes the banner that opened the panel, back = the wait before it returns
  const REST = 3;                                                   // seconds between leaving on the left and coming back in on the right
  // The first plane starts anywhere from the left edge of the heading to the right end of the music line: a new spot on every load
  const spot = Math.random();
  function middle(wide) {
    const title = document.querySelector("#home-section h1 mark"), np = [...document.querySelectorAll(".np")].pop();
    const box = title ? title.getBoundingClientRect() : { width: 0 }, end = np ? np.getBoundingClientRect().right : 0;
    return box.width ? box.left + wide / 2 + spot * max(0, (end || innerWidth - 24) - box.left - wide) : 0;
  }
  // Keep geese and balloons out of its way: now, and on its next time round
  function reserve(from, wide) {
    const { place, tall } = sky.kit, u = 200 / tall(), x = sky.seen() + (from + wide / 2) * u, y = max(54, 54 * u);
    window.skyMore.tow = y + 22 * u;
    for (const at of [x, x + (wide + innerWidth) * u + REST * 7.5]) place("tow", at, 0, wide * u, y, y, 44 * u);
  }
  function fly(over) {                                             // over = it starts on screen; else it comes in from the right
    const { svg, tall } = sky.kit, k = tall() / 200, o = banner(), s = svg({ w: o.w, h: o.h, art: o.art }), b = document.createElement("button");
    const tow = document.createElement("div");
    if (over) over = middle(o.w);
    s.style.cssText = `width:${o.w}px;height:${o.h}px`;
    b.type = "button"; b.textContent = "Click Me!"; b.setAttribute("aria-label", "Click Me! How this sky is made"); b.style.cssText = `left:${o.x}px;width:${LONG}px`;
    b.setAttribute("aria-haspopup", "dialog");
    tow.append(s, b); layer.prepend(tow);
    const from = over || still ? max(8, min((over || innerWidth) - o.w / 2, innerWidth - o.w - 8)) : innerWidth;
    reserve(from, o.w);
    tow.style.cssText = `top:${max(tall() * .27, 54)}px;transform:translateX(${from}px)`;
    b.onclick = () => open(b);
    let was = innerWidth, x = from;
    clear.abort(); clear = new AbortController();
    addEventListener("resize", () => {                             // a narrower window takes the banner along instead of leaving it out of reach
      const cut = was - innerWidth, left = move ? tow.getBoundingClientRect().left : x, room = innerWidth - o.w - 8;
      was = innerWidth;
      if (cut <= 0 || left <= room || !tow.isConnected) return;
      x = max(8, room, left - cut);
      if (move) move.currentTime = (from - x) / (from + o.w) * move.effect.getTiming().duration; else tow.style.transform = `translateX(${x}px)`;
    }, { signal: clear.signal });
    let move;
    if (still) return;
    move = tow.animate({ transform: [`translateX(${from}px)`, `translateX(${-o.w}px)`] }, (from + o.w) / k / 7.5 * 1000);
    move.onfinish = () => { tow.remove(); back = setTimeout(() => { back = 0; fly(); }, REST * 1000); }; if (sky.paused()) move.pause();
    if (over && document.body.matches(".is-loading")) { move.pause(); const up = setInterval(() => { if (!document.body.matches(".is-loading")) { clearInterval(up); go(); } }, 100); }   // it waits for the page to show
    const hold = () => move.pause(), go = () => box.open || sky.paused() || !tow.isConnected || b.matches(":hover, :focus-visible") || move.play();
    b.onpointerenter = b.onfocus = hold; b.onpointerleave = b.onblur = () => setTimeout(go);
    b.onclick = () => { hold(); open(b, go); };
    b.inert = true; const look = setInterval(() => { if (!tow.isConnected || tow.getBoundingClientRect().left + o.x < innerWidth) { b.inert = false; clearInterval(look); } }, 500);
  }

  // The panel: the real cloud noise over the screen right now, and a slider that moves the line it has to beat
  let timer, wait;
  // The sky engine marks a US state with "US ", so that the country of Georgia keeps its name
  const STATES = Object.fromEntries("Alabama:AL|Alaska:AK|Arizona:AZ|Arkansas:AR|California:CA|Colorado:CO|Connecticut:CT|Delaware:DE|District of Columbia:DC|Florida:FL|Georgia:GA|Hawaii:HI|Idaho:ID|Illinois:IL|Indiana:IN|Iowa:IA|Kansas:KS|Kentucky:KY|Louisiana:LA|Maine:ME|Maryland:MD|Massachusetts:MA|Michigan:MI|Minnesota:MN|Mississippi:MS|Missouri:MO|Montana:MT|Nebraska:NE|Nevada:NV|New Hampshire:NH|New Jersey:NJ|New Mexico:NM|New York:NY|North Carolina:NC|North Dakota:ND|Ohio:OH|Oklahoma:OK|Oregon:OR|Pennsylvania:PA|Rhode Island:RI|South Carolina:SC|South Dakota:SD|Tennessee:TN|Texas:TX|Utah:UT|Vermont:VT|Virginia:VA|Washington:WA|West Virginia:WV|Wisconsin:WI|Wyoming:WY".split("|").map(s => s.split(":")));
  function graph() {
    const { field, LEVEL, peak, tall } = sky.kit, a = sky.seen(), wide = innerWidth / tall() * 200, y = v => max(5, min(79, 76 - (v - .23) * 130)), line = LEVEL.cloud(), w = W();
    const p = many(81, i => [i * 4, y(field.cloud(a + wide * i / 80))]), d = p.map(q => q[0] + " " + q[1].toFixed(1)).join("L");
    let dots = "";
    for (let x = Math.ceil(a / 10) * 10; x < a + wide; x += 10) if (peak("cloud", x)) dots += `<circle r="4" cx="${((x - a) / wide * 320).toFixed(1)}" cy="${y(field.cloud(x)).toFixed(1)}"/>`;
    $("svg").innerHTML = `<path class="hill" d="M${d}L320 80L0 80z"/><path class="ink" d="M${d}"/><path class="bar" d="M0 ${y(line)}H320"/>${dots}`;
    const [name, real] = sky.where(), us = navigator.language == "en-US", known = w.temp != null;
    const temp = known ? Math.round(us ? w.temp * 1.8 + 32 : w.temp) + (us ? "\u00b0F and " : "\u00b0C and ") : "";
    const kind = w.rain ? "Rain" : w.snow ? "Snow" : w.low > .8 ? "Overcast" : w.low > .3 ? "Some Clouds" : w.high > .5 ? "Thin Clouds" : "Mostly Clear";
    $("label span").textContent = Math.round(w.low * 100) + "%";
    $(".undo").hidden = real;
    $(".place").textContent = !real ? "Custom Sky" : known ? name.replace(/^(.+),\sUS\s\1$/, "$1").replace(/US\s(.*)/, (all, s) => STATES[s] || s || "USA") : "Sample sky";
    $(".now").textContent = real && !known ? "The weather could not be loaded." : (real ? temp : "") + kind;
  }
  const sync = () => { $("input").value = W().low * 100; graph(); };
  function open(b, go) { caller = { b, go }; box.show(); sync(); clearInterval(timer); timer = setInterval(graph, 1000); }
  function close() { box.close(); clearInterval(timer); if (caller.go) setTimeout(caller.go); }
  const shut = () => { close(); caller.b.focus({ preventScroll: true }); };
  $(".x").onclick = shut;
  addEventListener("hashchange", () => { if (box.open) close(); });   // it does not wait behind when the page changes
  box.onkeydown = e => { if (e.key == "Escape") shut(); };

  $("input").oninput = e => {
    const low = e.target.value / 100, w = W();
    clearTimeout(wait);
    sky.weather({ ...w, low, rain: low > .8 ? w.rain : 0, snow: low > .8 ? w.snow : 0 });
    graph();
    wait = setTimeout(() => sky(document.querySelector(".sky").dataset.seed, sky.seen()), 250);     // the same sky, with more or fewer clouds in it
  };
  $(".undo").onclick = () => { clearTimeout(wait); $("input").focus(); sky.live().then(sync); };

  // When each turns up. a = where the new stretch of sky begins, fresh = it's the first of a new sky
  let last = {};
  const chance = (a, k, odds, gap) => sky.kit.r(0, 1) < odds && !(a - last[k] < gap) && (last[k] = a, 1);
  window.skyMore = Object.assign([(a, put, fresh) => {
    const { r, place, hour } = sky.kit, w = W(), t = hour(), tow = layer.querySelector(".tow > div");
    if (fresh) {
      last = {};
      if (tow && box.open) reserve(tow.getBoundingClientRect().left, tow.firstChild.clientWidth);
      else { layer.querySelectorAll(".tow > div").forEach(e => e.remove()); clearTimeout(back); back = 0; fly(1); }       // in any weather: it is the only way into the panel
    }
    if (w.day && dry() && chance(a, "geese", .3, 1100)) {
      const o = geese(floor(r(3, 6)), floor(r(0, 5))), p = place("geese", a + r(0, 300), 120, o.w, 24, max(30, 104 - o.h), o.h);
      if (p) { const s = put(o, p, 3); if (!still) s.animate({ translate: ["0", "-2em"] }, { duration: 2e5, fill: "forwards" }); }   // a little faster than the clouds
    }
    if (w.day && dry() && w.low < .6 && (t < 10.5 || t > 15.5) && chance(a, "balloon", .4, 700)) {      // calm, fair mornings and evenings
      for (let i = r(0, 1) < .35 ? 2 : 1; i > 0; i--) {
        const o = balloon(floor(r(0, 3))), p = place("balloon", a + r(0, 300), 120, o.w, 34, 92, o.h);
        if (p) { const s = put(o, p, 3); if (!still) s.animate({ translate: ["0 0", "0 -.025em"] }, { duration: r(7000, 11000), iterations: 1 / 0, direction: "alternate", easing: "ease-in-out" }); }
      }
    }
  }], { geese, balloon, banner });
})();
