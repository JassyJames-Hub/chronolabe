const $ = (id) => document.getElementById(id);
const AREAS = ["Backend", "UI", "UX", "Tests", "Docs", "Other"], VIEWS = [["Today", 1, 0], ["Yesterday", 1, 1], ["Last 7 days", 7, 0]];
const opened = new Set();
let view = [1, 0], data = null, hours = null, dial = null, turn = 0;

const el = (tag, cls, ...kids) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...kids); return e; };
const time = (s) => { const m = Math.round(s / 60); return m < 1 ? (s > 0 ? "<1m" : "0m") : m < 60 ? m + "m" : Math.floor(m / 60) + "h " + String(m % 60).padStart(2, "0") + "m"; };
const clock = (h) => String(h).padStart(2, "0") + ":00";
const day = (t, o) => new Date(t * 1000).toLocaleDateString("en-GB", o);
const length = (spans) => spans.reduce((n, [a, b]) => n + b - a, 0);
const clip = (spans, from, to) => spans.filter(([a, b]) => b > from && a < to).map(([a, b]) => [Math.max(a, from), Math.min(b, to)]);
const next = (t, days, hrs) => { const d = new Date(t * 1000); hrs ? d.setMinutes(60, 0, 0) : d.setHours(24 * days, 0, 0, 0); return d / 1000; };

/** Seconds in each hour of the day, added up over the days shown. */
function byHour(spans) {
  const out = Array(24).fill(0);
  for (const [a, b] of spans) for (let t = a; t < b;) { const end = Math.min(b, next(t, 0, true)); out[new Date(t * 1000).getHours()] += end - t; t = end; }
  return out;
}

function track(from, parts) {
  const t = el("div", "track");
  for (const [spans, color] of parts) for (const [a, b] of clip(spans, from, next(from, 1))) {
    const i = el("i", color); i.style.left = (a - from) / 864 + "%"; i.style.width = (b - a) / 864 + "%"; t.append(i);
  }
  return t;
}
function line(name, tracks, seconds) { return el("div", "line", typeof name == "string" ? named(name) : name, el("div", "", ...tracks), el("span", "num", time(seconds))); }
function named(text) { const n = el("span", "name", text); n.title = text; return n; }

function lines(d) {
  const { you, ai, together } = d.rows, week = view[0] > 1, box = $("lines"), out = [];
  $("linetitle").textContent = week ? "Day by day" : "The day";
  if (week) for (let t = d.start, back = view[0] - 1; back >= 0; t = next(t, 1), back--) {
    const b = el("button", "", day(t, { weekday: "short", day: "numeric", month: "short" })), n = back;
    b.type = "button"; b.setAttribute("aria-label", "Open " + day(t, { weekday: "long", day: "numeric", month: "long" })); b.onclick = () => go([1, n]);
    out.push(line(b, [track(t, [[you, "you"]]), track(t, [[ai, "ai"], [together, "you"]])], length(clip(ai, t, next(t, 1)))));
  } else {
    out.push(line("You", [track(d.start, [[you, "you"]])], d.active), line("All AI work", [track(d.start, [[ai, "ai"], [together, "you"]])], d.ai.clock));
    for (const [name, p] of d.projects.slice(0, 5)) out.push(line(name, [track(d.start, [[p.tasks.flatMap((k) => k.spans), "ai"]])], p.seconds));
  }
  const mark = el("div", "mark", el("i")), axis = el("div", "line axis", el("span"), el("div", "", ...["00", "06", "12", "18", "24"].map((h) => el("span", "", h))), el("span"));
  box.replaceChildren(mark, ...out, axis);
  if (week) box.append(el("p", "soft small", "The time on the right is the AI's. Press a day to open it."));
  else if (d.projects.length > 5) box.append(el("p", "soft small", `${d.projects.length - 5} smaller projects are in the list below.`));
}

/** One hour under the dial, and the same hour marked on the timeline; null goes back to the busiest one. */
function showHour(h) {
  if (!hours) return;
  const top = hours.ai.indexOf(Math.max(...hours.ai)), n = h ?? top, any = hours.ai[top] > 0;
  $("hour").textContent = h == null ? (any ? `Busiest, ${clock(n)} to ${clock((n + 1) % 24)}` : "No AI work yet") : `${clock(n)} to ${clock((n + 1) % 24)}`;
  $("hourai").textContent = "AI " + time(hours.ai[n]); $("houryou").textContent = "You " + time(hours.you[n]);
  const work = hours.tasks.map(([title, by]) => [title, by[n]]).filter((x) => x[1] > 0).sort((a, b) => b[1] - a[1]);
  $("hourwork").textContent = work.length ? work[0][0] + (work.length > 1 ? ` and ${work.length - 1} more` : "") : any ? "No AI work in this hour" : "It will appear here as your AI works";
  $("scrub").value = n; $("scrub").setAttribute("aria-valuetext", `${clock(n)}, AI ${time(hours.ai[n])}, you ${time(hours.you[n])}`);
  const mark = document.querySelector(".mark");
  if (mark) { mark.classList.toggle("on", h != null); mark.firstChild.style.transform = `translateX(${n * 100}%)`; }
}

function rank(rows, color, most = rows[0]?.[1]) {
  return rows.map(([name, s]) => { const bar = el("i", color); bar.style.transform = `scaleX(${s / (most || 1)})`; return el("div", "rank", named(name), el("span", "num", time(s)), el("div", "full", bar)); });
}
/** One bar split into parts, and the same parts as a list. */
function stack(parts) {
  const bar = el("div", "stack"), list = el("dl", "facts");
  for (const [name, s, color] of parts) {
    if (s > 0) { const i = el("i", color); i.style.flex = s; bar.append(i); }
    list.append(el("dt", "", el("i", "key " + color), name), el("dd", "", time(s)));
  }
  return [bar, list];
}

const types = (k) => (k.label ? [[k.label, k.seconds]] : Object.entries(k.areas).sort((a, b) => b[1] - a[1]));
function task(k) {
  const pick = el("select"), list = el("p", "soft types"), about = el("p", "soft types", k.tool);
  pick.setAttribute("aria-label", "Type of work for " + k.title);
  pick.append(new Option("Type: automatic", ""), ...AREAS.map((a) => new Option(a, a))); pick.value = k.label || "";
  pick.onchange = async () => {
    const r = await fetch("/label", { method: "POST", body: JSON.stringify({ key: k.key, area: pick.value }) }).catch(() => ({}));
    if (r.ok) return load();
    pick.value = k.label || ""; about.append(el("span", "", "That type could not be saved"));
  };
  if (k.together > 30) about.append(el("span", "", time(k.together) + " with you beside it"));
  if (k.label) about.append(el("span", "", "Type set by you"));
  else if (k.guessed > k.edited) about.append(el("span", "", "Mostly a guess, from file names in its commands"));
  for (const [a, s] of types(k)) list.append(el("span", "", `${a} ${time(s)}`));
  if (!k.label && k.unknown > 30) list.append(el("span", "", "No file change " + time(k.unknown)));
  return el("div", "task", el("b", "", k.title), pick, el("span", "num", time(k.seconds)), about, list);
}
function project([name, p]) {
  const sum = {}, d = el("details"), s = el("summary");
  for (const k of p.tasks) for (const [a, n] of types(k)) sum[a] = (sum[a] || 0) + n;
  const main = Object.entries(sum).sort((a, b) => b[1] - a[1]).slice(0, 2).map(([a, n]) => `${a} ${time(n)}`);
  s.append(named(name), el("span", "soft", main.length ? "Mostly " + main.join(" and ") : "No file change"), el("span", "num", time(p.seconds)));
  d.append(s, ...p.tasks.map(task)); d.open = opened.has(name);
  d.ontoggle = () => (d.open ? opened.add(name) : opened.delete(name));
  return d;
}

function draw(d) {
  data = d;
  const a = d.ai, week = view[0] > 1, long = { day: "numeric", month: "long" }, tasks = d.projects.flatMap(([, p]) => p.tasks);
  $("title").textContent = week ? `${day(d.start, long)} to ${day(d.end - 1, long)}` : day(d.start, { weekday: "long", ...long });
  $("you").textContent = time(d.active); $("ai").textContent = time(a.clock);
  $("note").textContent = a.untracked > 60 ? `For ${time(a.untracked)} of the AI's work, Chronolabe was not running, so it can't say what you were doing.` : "";
  $("retry").hidden = true;
  hours = { ai: byHour(d.rows.ai), you: byHour(d.rows.you), tasks: tasks.map((k) => [k.title, byHour(k.spans)]) };
  lines(d); showHour(null); start(); // the dial then puts back the hour being pointed at
  $("apps").replaceChildren(...rank(d.apps.slice(0, 10), "you"));
  if (!d.apps.length) $("apps").append(el("p", "soft", "Nothing recorded yet. Your apps appear here while Chronolabe runs."));
  $("split").replaceChildren(...stack([["Working alongside it", a.together, "you"], ["In another app", a.elsewhere, "ai"], ["Away", a.away, "dim"], ["Not known", a.untracked, "quiet"]]));
  const names = { you: "Started by you", schedule: "On a schedule", helper: "By helper agents", automatic: "Automatically" }, starts = el("dl", "facts");
  for (const [n, s] of a.triggers) starts.append(el("dt", "", names[n]), el("dd", "", time(s)));
  $("starts").replaceChildren(a.triggers.length ? starts : el("p", "soft", "No AI work found"));
  $("small").textContent = a.triggers.length ? `Some sessions ran at the same time, so these add up to ${time(a.summed)}. The AI also waited ${time(a.waiting)} for your answers, and ${time(a.uncertain)} of long pauses are left out.` : "";
  const all = (k) => tasks.reduce((n, t) => n + (t.label ? 0 : t[k]), 0), set = tasks.reduce((n, t) => n + (t.label ? t.seconds : 0), 0);
  $("proof").replaceChildren(...(tasks.length ? stack([["Type confirmed by changed files", all("edited"), "ai"], ["Type guessed", all("guessed"), "quiet"], ["No file change", all("unknown"), "dim"], ...(set ? [["Type set by you", set, "you"]] : [])]) : [el("p", "soft", "No AI work found for this period")]));
  $("projects").replaceChildren(...d.projects.map(project));
}

function start() {
  if (!dial && window.figure) {
    HL.inject(document); $("stage").setAttribute("data-hairline", "astrolabe");
    const svg = HL.mk("svg", { viewBox: "0 0 400 320", "aria-hidden": "true" }, $("stage"));
    let text = "rest";
    const read = { get textContent() { return text; }, set textContent(v) { text = v; showHour(v == "rest" ? null : parseInt(v, 10)); } };
    dial = window.figure.mount({ stage: $("stage"), svg, read }, window.figure.range[1]);
  }
  const most = Math.max(...hours.ai) || 1;
  dial?.load(hours.ai.map((s) => s / most), hours.you.map((s) => s >= 30));
}
window.hairline = (f) => { window.figure = f; if (hours) start(); };

async function load() {
  const mine = ++turn;
  try {
    const r = await fetch(`/api?days=${view[0]}&back=${view[1]}`);
    if (!r.ok) throw 0;
    const d = await r.json();
    if (mine == turn) draw(d);
  } catch {
    if (mine != turn) return;
    if (!data) $("title").textContent = "Chronolabe is not answering";
    $("note").textContent = (data ? "These numbers may be old: Chronolabe is not answering. " : "") + "Check that it is still running, then try again."; $("retry").hidden = false;
  }
  if (mine == turn) $("main").setAttribute("aria-busy", "false");
}
function nav() { [...$("nav").children].forEach((b, i) => b.setAttribute("aria-pressed", VIEWS[i][1] == view[0] && VIEWS[i][2] == view[1])); }
function go(v) { view = v; nav(); $("main").setAttribute("aria-busy", "true"); history.replaceState(null, "", "/#" + v.join("-")); load(); }

for (const [name, ...v] of VIEWS) { const b = el("button", "", name); b.type = "button"; b.onclick = () => go(v); $("nav").append(b); }
$("retry").onclick = load;
$("scrub").oninput = () => dial?.pick(+$("scrub").value);
$("scrub").onblur = () => dial?.pick(-1);
$("lines").onpointermove = (e) => {
  const r = $("lines").querySelector(".mark").getBoundingClientRect(), h = Math.floor(((e.clientX - r.left) / r.width) * 24);
  dial?.pick(h >= 0 && h < 24 ? h : -1);
};
$("lines").onpointerleave = () => dial?.pick(-1);
document.querySelector(".logo").onclick = (e) => { e.preventDefault(); go([1, 0]); };
setInterval(() => { if (!document.hidden && document.activeElement?.tagName != "SELECT") load(); }, 60000);
const saved = /^#(1|7)-(\d{1,3})$/.exec(location.hash);
go(saved ? [+saved[1], +saved[2]] : [1, 0]);
