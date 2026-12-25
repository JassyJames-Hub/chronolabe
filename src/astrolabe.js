/**
 * Astrolabe: a round plate with a post for every hour, midnight at the back
 * and noon at the front. A post is as tall as the AI work in that hour; a lit
 * dot on the rim is an hour you were active. The rule turns to the hour under
 * the pointer and its post lifts. The slider is how far it lifts.
 */
const {
  Cam, circ, facing, fit, flatDot, hull, open, poly, prism, proj, ringAt, rrect, unproj,
  tdone, tset, tval, tween, disposer, mk, place, pointer, put, register, solid,
} = HL;

const N = 24, PLATE = 86, THICK = 7, ROW = 63, POST = 6.4, TALL = 46, S = 1.7, STEP = 35;
// A made-up day, for the figure on its own page. Chronolabe replaces it with the real one.
const SAMPLE = [.1, 0, 0, 0, 0, 0, 0, .2, .35, .7, .9, .6, .3, .5, .8, 1, .75, .4, .2, .15, .45, .6, .3, .2];

/** The direction of hour h (0 to 24), clockwise on screen from the back. */
const angle = (h) => ((225 + h * 15) * Math.PI) / 180;
const at = (h, r) => [Math.cos(angle(h)) * r, Math.sin(angle(h)) * r];
const shift = (ring, x, y) => ring.map((q) => ({ ...q, u: q.u + x, v: q.v + y }));
const turn = (ring, a) => {
  const c = Math.cos(a), s = Math.sin(a);
  return ring.map((q) => ({ ...q, u: q.u * c - q.v * s, v: q.u * s + q.v * c, nu: q.nu * c - q.nv * s, nv: q.nu * s + q.nv * c }));
};

function mount({ stage, svg, read }, value) {
  const bag = disposer(), C = Cam(45, 0.5, S);
  let lift = value, act = -1;
  const rim = [0, 3, 6, 9, 12, 15, 18, 21].map((h) => at(h, PLATE));
  fit(C, [...rim.map(([x, y]) => [x, y, -THICK]), [...at(0, PLATE + 18), 0], ...rim.map(([x, y]) => [x * 0.73, y * 0.73, TALL + 16])], 200, 166);
  const P = proj(C), front = facing(C), g = mk("g", {}, svg);
  const line = (ring, z, cls) => mk("path", { d: poly(ringAt(P, ring, z)), class: cls }, g);

  // the throne, the loop an astrolabe hangs from, then the plate over its foot
  const [tx, ty] = at(0, PLATE + 5);
  put(solid(g), prism(P, front, shift(circ(12, 40), tx, ty), shift(circ(10.6, 40), tx, ty), -THICK, 0));
  line(shift(circ(5, 30), tx * 1.055, ty * 1.055), 0, "");
  put(solid(g), prism(P, front, circ(PLATE), circ(PLATE - 1.8), -THICK, 0));
  line(circ(PLATE - 14), 0, "nf lo");
  line(circ(ROW - 14), 0, "nf lo");
  // the sun's yearly path, off centre as it is on the real thing
  const [ex, ey] = at(0, 14);
  line(shift(circ(33), ex, ey), 0, "nf lo");

  // the rim: a dot an hour, and a longer mark at midnight, six, noon and eighteen
  const dots = [];
  for (let h = 0; h < N; h++) { const d = flatDot(g, C, 1.7, "dot off"); place(d, P(...at(h + 0.5, PLATE - 7.5), 0)); dots.push(d); }
  for (const h of [0, 6, 12, 18]) mk("path", { d: open([P(...at(h, PLATE - 2), 0), P(...at(h, PLATE - 14), 0)]), class: "nf" }, g);

  const posts = [];
  for (let h = 0; h < N; h++) {
    const [x, y] = at(h + 0.5, ROW);
    posts.push({ h, x, y, ring: shift(circ(POST, 28), x, y), inner: shift(circ(POST - 1.2, 28), x, y), want: SAMPLE[h] * TALL, z: tween(SAMPLE[h] * TALL), up: tween(0), drawn: "" });
  }
  const order = posts.slice().sort((a, b) => a.x + a.y - b.x - b.y);
  const add = (p) => { p.el = solid(g); p.el.g.classList.add("post"); };
  order.filter((p) => p.x + p.y < 0).forEach(add);
  // the rule: long towards the hour, short behind the pin
  const rule = solid(g), RULE = rrect(-20, -2.8, ROW - 13, 2.8, 2.8, 6), EDGE = rrect(-18.8, -1.6, ROW - 14.2, 1.6, 1.6, 6);
  put(solid(g), prism(P, front, circ(6, 40), circ(4.6, 40), 0, 9));
  order.filter((p) => p.x + p.y >= 0).forEach(add);

  const peak = () => posts.reduce((a, b) => (b.want > a.want ? b : a)).h;
  let toward = peak() + 0.5, ruleAt = NaN;
  const hand = tween(toward);

  const B = register(stage, (_dt, now) => {
    let moving = !tdone(hand, now);
    for (const p of posts) {
      const h = Math.max(0.9, tval(p.z, now)), z = tval(p.up, now), key = h + "/" + z;
      if (!tdone(p.z, now) || !tdone(p.up, now)) moving = true;
      if (key !== p.drawn) { p.drawn = key; put(p.el, prism(P, front, p.ring, p.inner, z, z + h)); }
    }
    const a = tval(hand, now);
    if (a !== ruleAt) { ruleAt = a; put(rule, prism(P, front, turn(RULE, angle(a)), turn(EDGE, angle(a)), 2, 5)); }
    return moving;
  });
  bag.add(B.unregister);

  /** The post under a point, in its rest pose and nearest first; between posts, the hour in that direction. */
  function hit([x, y]) {
    for (const p of order.slice().reverse()) {
      const base = P(p.x, p.y, 0), top = P(p.x, p.y, Math.max(0.9, p.want));
      if (Math.abs(x - base[0]) <= POST * S && y <= base[1] + POST * S * 0.5 && y >= top[1] - POST * S * 0.5) return p.h;
    }
    const [u, v] = unproj(C, x, y, 0), r = Math.hypot(u, v);
    if (r > PLATE || r < 8) return -1;
    return Math.floor(((((Math.atan2(v, u) * 180) / Math.PI - 225) % 360) + 360) % 360 / 15) % N;
  }

  function aim(now) {
    const chosen = act < 0 ? peak() : act;
    toward += ((chosen + 0.5 - toward + 36) % 24 + 24) % 24 - 12; // the short way round
    tset(hand, toward, now, 0);
    for (const p of posts) {
      const away = Math.min((p.h - chosen + N) % N, (chosen - p.h + N) % N);
      tset(p.up, act < 0 ? 0 : lift * ([1, 0.3, 0.1][away] || 0), now, away * STEP);
      p.el.sil.classList.toggle("hi", p.h === chosen);
    }
    read.textContent = act < 0 ? "rest" : String(act).padStart(2, "0") + ":00";
    B.wake();
  }
  const pick = (h) => { if (h !== act) { act = h; aim(performance.now()); } };

  aim(performance.now());
  bag.add(pointer(stage, { move: (p) => pick(hit(p)), leave: () => pick(-1) }));
  bag.add(() => svg.replaceChildren());

  return {
    set: (v) => { lift = v; aim(performance.now()); },
    destroy: bag.dispose,
    pick,
    /** The real day: 24 shares from 0 to 1 for the AI, and 24 yes or no for you. */
    load(ai, you) {
      const now = performance.now(), top = ai.indexOf(Math.max(...ai));
      posts.forEach((p) => { p.want = ai[p.h] * TALL; });
      posts.forEach((p) => tset(p.z, p.want, now, Math.min(Math.abs(p.h - top), N - Math.abs(p.h - top)) * STEP));
      dots.forEach((d, h) => { d.classList.toggle("off", !you[h]); d.classList.toggle("m", you[h]); });
      aim(now);
    },
  };
}

hairline({
  name: "astrolabe",
  means: "A day as a plate of posts: each is an hour, as tall as the AI's work in it. The rule turns to the hour you point at.",
  rules: [1, 2, 5, 9],
  range: [0, 7, 14],
  tour: [[200, 135], [320, 170], [80, 170], null],
  mount,
});
