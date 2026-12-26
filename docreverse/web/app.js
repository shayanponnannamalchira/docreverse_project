"use strict";

/* ---------- helpers ---------- */
// All text goes in through text nodes, never innerHTML: document content is untrusted.
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...kids.flat(Infinity).filter((k) => k != null && k !== false));
  return el;
}
function s(tag, props) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(props || {})) el.setAttribute(k, v);
  return el;
}
const $ = (id) => document.getElementById(id);
const plural = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
const words = (t) => t.replace(/_/g, " ");

// `docreverse snapshot` writes the answers into the page, so it works from any static host
const snapshot = window.SNAPSHOT;
function fromSnapshot(path, options) {
  const [name, query] = path.split("?q=");
  if (name === "topic") {
    const q = decodeURIComponent(query).trim().toLowerCase();
    const all = Object.values(snapshot.topics);
    const hit = snapshot.topics[q] || all.find((t) => t.label.toLowerCase() === q) || all.find((t) => t.label.toLowerCase().includes(q));
    if (hit) return hit;
    throw new Error(`Nothing in the documents matches “${decodeURIComponent(query)}”.`);
  }
  if (name === "ask") {
    const answer = snapshot.answers[JSON.parse(options.body).question];
    if (answer) return answer;
    throw new Error("This is a read-only snapshot, so only the example questions have answers. Run DocReverse to ask your own.");
  }
  return snapshot[name];
}

async function api(path, options = {}) {
  if (snapshot) return fromSnapshot(path, options);
  let res;
  try {
    res = await fetch("/api/" + path, { ...options, headers: { "X-DocReverse": "1" } });
  } catch {
    throw new Error("DocReverse is not responding. Check that it is still running in the terminal.");
  }
  const data = await res.json();
  if (!res.ok) throw new Error(data.error);
  return data;
}

let toastTimer;
function toast(message) {
  $("toast").textContent = message;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").textContent = ""), 3000 + message.length * 45);
}

const kind = (k) => h("span", { class: `kind k-${k}` }, k);
const topicLink = (label, id) => h("button", { class: "link", type: "button", onclick: () => go("explore", id || label) }, label);
const head = (title, text, ...actions) => h("div", { class: "head" },
  h("div", {}, h("h1", {}, title), text && h("p", {}, text)), actions.length ? h("div", { class: "row" }, actions) : null);
const panel = (title, ...kids) => h("section", { class: "panel stack" }, h("h2", {}, title), kids);

/* ---------- routing ---------- */
const VIEWS = { overview: "Overview", processes: "Processes", raci: "Responsibilities", explore: "Explore", issues: "Issues", ask: "Ask", documents: "Documents" };
let summary = null;
let issues = [];
let visit = 0;
let startGraph = null;
let stopGraph = () => {};

function go(view, arg) {
  const hash = "#" + view + (arg != null ? "/" + encodeURIComponent(arg) : "");
  if (location.hash === hash) render();
  else location.hash = hash;
}

async function refresh() {
  [summary, issues] = await Promise.all([api("summary"), api("issues")]);
}

function drawNav(current) {
  const count = { processes: summary.overview.processes, issues: issues.length, documents: summary.overview.documents };
  $("nav").replaceChildren(...Object.entries(VIEWS).map(([id, label]) =>
    h("a", { href: "#" + id, "aria-current": id === current && "page" }, label, count[id] ? h("span", { class: "n" }, String(count[id])) : null)));
}

async function render() {
  const me = ++visit;
  stopGraph();
  startGraph = null;
  const [name, raw] = location.hash.slice(1).split("/");
  const view = Object.hasOwn(VIEWS, name) ? name : "overview";
  let arg = null;
  try { arg = raw ? decodeURIComponent(raw) : null; } catch { /* malformed link: ignore the argument */ }
  let content;
  try {
    if (!summary) await refresh();
    drawNav(view);
    document.title = VIEWS[view] + " · DocReverse";
    content = summary.overview.documents ? await views[view](arg) : welcome();
  } catch (e) {
    content = [head("This page could not load", e.message, h("button", { class: "btn", onclick: render }, "Try again"))];
  }
  if (me !== visit) return; // the user has moved on while this was loading
  $("view").replaceChildren(...content);
  if (startGraph) startGraph();
}

/* ---------- adding documents ---------- */
async function busy(button, work) {
  if (button) button.disabled = true;
  try {
    await work();
  } catch (e) {
    toast(e.message);
  } finally {
    if (button) button.disabled = false;
  }
}

async function upload(files) {
  let done = 0;
  const problems = [];
  for (const f of files) {
    toast(`Reading ${f.name}…`);
    try {
      await api("documents?name=" + encodeURIComponent(f.name), { method: "POST", body: f });
      done++;
    } catch (e) {
      problems.push(e.message);
    }
  }
  await refresh();
  await render();
  toast([done && `Added ${plural(done, "document")}.`, ...problems].filter(Boolean).join("\n"));
}

function dropZone(title, text) {
  if (snapshot) return h("p", { class: "muted" }, "This is a read-only snapshot. Run DocReverse on your computer to add your own documents.");
  const input = h("input", {
    type: "file", multiple: true, hidden: true, accept: summary.extensions.join(","),
    onchange: () => input.files.length && busy(null, () => upload([...input.files])),
  });
  const addSamples = (e) => busy(e.currentTarget, async () => {
    await api("samples", { method: "POST", body: "" });
    await refresh();
    await render();
    toast("Sample documents added.");
  });
  const zone = h("div", { class: "drop" }, h("h2", {}, title), h("p", { class: "muted" }, text),
    h("div", { class: "row" },
      h("button", { class: "btn primary", type: "button", onclick: () => input.click() }, "Choose files"),
      summary.samples && h("button", { class: "btn", type: "button", onclick: addSamples }, "Add the sample documents")),
    input);
  zone.addEventListener("dragover", () => zone.classList.add("over"));
  zone.addEventListener("dragleave", () => zone.classList.remove("over"));
  zone.addEventListener("drop", (e) => {
    zone.classList.remove("over");
    const files = [...e.dataTransfer.files];
    if (files.length) busy(null, () => upload(files));
  });
  return zone;
}
// a file dropped anywhere must not navigate away from the app
for (const type of ["dragover", "drop"]) addEventListener(type, (e) => e.preventDefault());

const FORMATS = "Word, Excel, PowerPoint, PDF, HTML, CSV, e-mail, Markdown or plain text.";

function welcome() {
  return [
    head("See how your organisation works, from its documents", "Add policies, procedures, runbooks or spreadsheets. DocReverse finds who does what, in which system and in what order, and where the documents disagree."),
    dropZone("Drop documents here", FORMATS + " Files stay on this computer."),
  ];
}

/* ---------- views ---------- */
function issueItem(i) {
  return h("li", {},
    h("div", { class: "split" }, h("span", {}, i.message), h("span", { class: i.severity === "warn" ? "tag warn" : "tag" }, words(i.kind))),
    i.evidence.map((e) => h("p", { class: "quote" }, e)));
}

function askForm(value = "") {
  const input = h("input", { type: "text", "aria-label": "Your question", placeholder: "Who approves expense claims?", autocomplete: "off" });
  input.value = value;
  return h("form", { class: "ask", onsubmit: (e) => { e.preventDefault(); if (input.value.trim()) go("ask", input.value.trim()); } },
    input, h("button", { class: "btn primary" }, "Ask"));
}

const views = {
  overview() {
    const o = summary.overview;
    const warns = issues.filter((i) => i.severity === "warn");
    const figure = (n, label) => h("div", {}, h("dt", {}, label), h("dd", {}, String(n || 0)));
    const people = (o.graph_nodes.role || 0) + (o.graph_nodes.team || 0);
    return [
      head("Overview", "Everything here was extracted from the documents. Check it against the quoted evidence.",
        h("a", { class: "btn", href: snapshot ? "docreverse-report.md" : "/api/report", download: "docreverse-report.md" }, "Download report")),
      askForm(),
      h("dl", { class: "panel figures" }, figure(o.documents, "documents"), figure(o.processes, "processes"), figure(o.relations, "relations"),
        figure(o.rules, "rules"), figure(o.graph_nodes.system, "systems"), figure(people, "roles and teams")),
      h("div", { class: "cols" },
        panel("Needs attention", warns.length
          ? h("ul", { class: "list" }, warns.slice(0, 4).map(issueItem))
          : h("p", { class: "muted" }, "No serious problems found."),
          issues.length ? h("a", { href: "#issues" }, `See all ${plural(issues.length, "issue")}`) : null),
        panel("Biggest knock-on effect", h("p", { class: "muted" }, "If one of these changes or fails, this much is affected."),
          summary.critical.length
            ? h("ul", { class: "list" }, summary.critical.map((c) => h("li", { class: "split" },
                h("span", {}, topicLink(c.name), " ", kind(c.kind)), h("span", { class: "muted" }, plural(c.downstream, "item")))))
            : h("p", { class: "muted" }, "Not enough relations to rank yet."))),
    ];
  },

  async processes(arg) {
    const list = await api("processes");
    if (!list.length) return [head("Processes", "No step-by-step processes were found. They are read from numbered lists, or from text using words such as first, then and finally.")];
    const cur = list.find((p) => String(p.id) === arg) || list[0];
    const fact = (label, ...value) => [h("dt", {}, label), h("dd", {}, value)];
    const links = (names) => (names.length ? names.map((n, i) => [i ? ", " : "", topicLink(n)]) : "None found");
    const stepNote = (st) => (st.actor || st.systems.length || st.is_decision) && h("div", { class: "row" },
      st.is_decision && h("span", { class: "tag warn" }, "decision"),
      st.actor && h("span", { class: "kind k-role" }, st.actor),
      st.systems.map((x) => h("span", { class: "kind k-system" }, x)));
    return [
      head("Processes", "Steps, people and systems recovered from the documents."),
      h("div", { class: "two" },
        h("ul", { class: "pick" }, list.map((p) => h("li", {},
          h("button", { type: "button", "aria-current": p === cur && "true", onclick: () => go("processes", p.id) },
            h("strong", {}, p.name), h("span", { class: "muted" }, `${plural(p.steps.length, "step")}, ${p.owner || "no owner"}`))))),
        h("article", { class: "panel stack" },
          h("h2", {}, cur.name),
          h("dl", { class: "facts" },
            cur.owner ? fact("Owner", topicLink(cur.owner), cur.owner_source === "inferred" && " (a guess from the steps)") : fact("Owner", "Not stated"),
            cur.trigger && fact("Starts", cur.trigger),
            fact("Systems", links(cur.systems)),
            fact("Source", cur.document)),
          h("ol", { class: "flow" }, cur.steps.map((st) => h("li", { class: st.is_decision && "decision" },
            h("span", { class: "num" }, h("span", {}, String(st.n))), h("p", {}, st.text), stepNote(st)))))),
    ];
  },

  async raci() {
    const m = await api("raci");
    const intro = head("Responsibilities", "Who does what in each process, worked out from the steps and the stated owner.");
    if (!m.rows.length) return [intro, h("p", { class: "muted" }, "No processes were found, so there is nothing to assign yet.")];
    const meaning = { A: "accountable: owns the process", R: "responsible: carries out steps", C: "consulted: approves or reviews", I: "informed" };
    return [intro,
      h("div", { class: "row" }, Object.entries(meaning).map(([k, v]) => h("span", { class: "muted" }, h("span", { class: `raci r-${k}` }, k), " " + v))),
      h("div", { class: "panel wide", tabindex: 0, role: "region", "aria-label": "Responsibility matrix" }, h("table", { class: "matrix" },
        h("thead", {}, h("tr", {}, h("td", {}), m.rows.map((r) => h("th", { scope: "col" },
          h("button", { class: "link", type: "button", onclick: () => go("processes", r.id) }, r.process),
          r.problems.map((x) => h("div", {}, h("span", { class: "tag warn" }, x))))))),
        h("tbody", {}, m.people.map((p) => h("tr", {}, h("th", { scope: "row" }, topicLink(p)),
          m.rows.map((r) => h("td", {}, (r.cells[p] || "").split("/").filter(Boolean).map((k) =>
            h("span", { class: `raci r-${k}`, title: meaning[k] + (k === "A" && r.inferred_owner ? " (a guess from the steps)" : "") }, k)))))))))];
  },

  async explore(arg) {
    const g = await api("graph");
    const detail = h("aside", { class: "panel detail stack" },
      h("h2", {}, "Pick anything in the map"),
      h("p", { class: "muted" }, "You will see what it does, what it depends on and what is affected if it changes. Drag to move the map and scroll to zoom."));
    const box = h("div", { class: "panel canvas" });
    const search = h("input", { type: "search", list: "names", "aria-label": "Find a person, team, system or process", placeholder: "Find a person, system or process" });
    const form = h("form", { class: "ask", onsubmit: (e) => { e.preventDefault(); if (search.value.trim()) select(search.value.trim()); } },
      search,
      h("datalist", { id: "names" }, [...new Set(g.nodes.map((n) => n.label))].sort().map((n) => h("option", { value: n }))),
      h("button", { class: "btn primary" }, "Find"));
    const graph = makeGraph(box, g, (id) => select(id));
    const chips = ["role", "team", "system", "process", "document", "artifact"].filter((k) => g.nodes.some((n) => n.kind === k));
    const chipRow = h("div", { class: "row" });
    const drawChips = () => chipRow.replaceChildren(...chips.map((k) =>
      h("button", { class: `chip k-${k}`, type: "button", "aria-pressed": String(graph.shown(k)), onclick: () => { graph.toggle(k); drawChips(); } }, h("i"), k)));
    drawChips();

    let request = 0;
    async function select(topic) {
      const mine = ++request;
      try {
        const t = await api("topic?q=" + encodeURIComponent(topic));
        if (mine !== request || !detail.isConnected) return;
        history.replaceState(null, "", "#explore/" + encodeURIComponent(t.id || topic));
        detail.replaceChildren(...topicDetail(t, select));
        detail.scrollTop = 0;
        graph.select(t.id);
        drawChips();
      } catch (e) {
        if (mine === request) toast(e.message);
      }
    }
    startGraph = () => { graph.start(); if (arg) select(arg); };
    return [head("Explore", "How people, systems and processes connect."), form, chipRow, h("div", { class: "explore" }, box, detail)];
  },

  issues() {
    if (!issues.length) return [head("Issues", "No missing owners, conflicting numbers, broken references or out-of-date documents were found.")];
    const group = (severity, title) => {
      const items = issues.filter((i) => i.severity === severity);
      return items.length ? [panel(`${title} (${items.length})`, h("ul", { class: "list" }, items.map(issueItem)))] : [];
    };
    return [head("Issues", "Places where the documents conflict, are out of date or leave something out. Treat each one as a question to check."),
      ...group("warn", "Check these first"), ...group("info", "Worth knowing")];
  },

  async ask(question) {
    const intro = head("Ask", summary.ai
      ? "Answers are written by AI from your documents. Recognisable personal details are removed before sending."
      : "Finds the facts and passages that answer your question. No AI is used.");
    if (!question) {
      const examples = snapshot ? Object.keys(snapshot.answers) : ["Who approves expense claims over $2,500?", "How does a vendor get approved?", "What happens in a Severity 1 incident?"];
      return [intro, askForm(), h("div", { class: "row" }, "Try:", examples.map((q) => h("button", { class: "chip", type: "button", onclick: () => go("ask", q) }, q)))];
    }
    const a = await api("ask", { method: "POST", body: JSON.stringify({ question }) });
    const out = [intro, askForm(question)];
    if (a.mode === "llm") out.push(panel("Answer", h("p", { class: "answer" }, a.text)));
    else if (summary.ai && a.passages.length) out.push(h("p", { class: "muted" }, a.text.split("\n")[0]));
    if (a.facts.length) out.push(panel("Facts found", h("ul", { class: "list" }, a.facts.map((f) => h("li", {}, f)))));
    if (a.passages.length) out.push(panel("From the documents", h("ul", { class: "list" }, a.passages.map((p) =>
      h("li", {}, h("h3", {}, `${p.title}, ${p.section}`), h("p", { class: "answer" }, p.text))))));
    if (out.length === 2) out.push(h("p", { class: "muted" }, "Nothing in the documents relates to that question. Try the names or words the documents use."));
    return out;
  },

  documents() {
    const remove = (d) => (e) => {
      if (!confirm(`Remove “${d.title}” from DocReverse? Your original file is not touched.`)) return;
      busy(e.currentTarget, async () => {
        await api("documents?id=" + d.id, { method: "DELETE" });
        await refresh();
        await render();
        toast(`Removed ${d.title}.`);
      });
    };
    return [
      head("Documents", "What DocReverse has read so far."),
      dropZone("Add more documents", FORMATS + " Adding a file with the same name replaces the one you added earlier."),
      h("div", { class: "panel" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, "Document"), h("th", {}, "Type"), h("th", { class: "hide-s" }, "Owner"), h("td", {}))),
        h("tbody", {}, summary.documents.map((d) => h("tr", {},
          h("td", {}, h("strong", {}, d.title), h("div", { class: "muted" }, d.file)),
          h("td", {}, words(d.type)),
          h("td", { class: "hide-s" }, d.owner || "Not stated"),
          h("td", {}, !snapshot && h("button", { class: "link", type: "button", "aria-label": `Remove ${d.title}`, onclick: remove(d) }, "Remove"))))))),
    ];
  },
};

function topicDetail(t, select) {
  const reach = (items) => h("ul", { class: "tight" }, items.slice(0, 25).map((n) => h("li", { class: `split d${n.depth}` },
    h("button", { class: "link", type: "button", onclick: () => select(n.id) }, n.label), kind(n.kind))));
  const part = (title, body) => [h("h3", {}, title), body];
  const relation = (r) => h("li", {}, `${r.subject} ${words(r.relation)} ${r.object}`, r.evidence.map((e) => h("p", { class: "quote" }, e)));
  return [
    h("div", {}, h("h2", {}, t.label), t.kind && kind(t.kind)),
    t.terms.map((d) => h("p", {}, h("strong", {}, d.term), ": " + d.definition)),
    part("If it changes or fails, this is affected", t.affects.length ? reach(t.affects) : h("p", { class: "muted" }, "Nothing found.")),
    t.depends_on.length ? part("It depends on", reach(t.depends_on)) : [],
    t.processes.length ? part("Processes", h("ul", { class: "tight" }, t.processes.map((p) =>
      h("li", {}, h("button", { class: "link", type: "button", onclick: () => go("processes", p.id) }, p.name))))) : [],
    t.relations.length ? part("What the documents say", h("ul", { class: "list" }, t.relations.slice(0, 20).map(relation))) : [],
    t.rules.length ? part("Rules", h("ul", { class: "list" }, t.rules.map((r) => h("li", {}, r)))) : [],
    t.documents.length ? part("Mentioned in", h("p", {}, t.documents.join("; "))) : [],
  ].flat(Infinity);
}

/* ---------- the map: a small force-directed graph ---------- */
function makeGraph(box, data, onSelect) {
  const svg = s("svg", { role: "group", "aria-label": "Map of people, systems and processes" });
  const layer = s("g");
  svg.append(layer);
  const hidden = new Set(["artifact", "document"]); // the noisiest kinds start switched off
  const cam = { x: 0, y: 0, z: 1 };
  let selected = null, drag = null, frame = 0, heat = 1;

  // golden-angle spiral: an even, repeatable starting layout
  const nodes = data.nodes.map((n, i) => {
    const r = 26 * Math.sqrt(i + 1);
    return { id: n.id, kind: n.kind, label: n.label, degree: 0, x: Math.cos(i * 2.4) * r, y: Math.sin(i * 2.4) * r, vx: 0, vy: 0 };
  });
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const links = [];
  const pairs = new Set();
  for (const e of data.edges) {
    const key = [e.source, e.target].sort().join("\n");
    if (pairs.has(key)) continue; // one line per pair, however many relations join them
    pairs.add(key);
    const l = { a: byId.get(e.source), b: byId.get(e.target), el: s("line") };
    l.a.degree++;
    l.b.degree++;
    links.push(l);
    layer.append(l.el);
  }
  for (const n of nodes) {
    const r = 6 + Math.min(Math.sqrt(n.degree) * 2.4, 12);
    const label = s("text", { x: r + 4, y: 4 });
    label.textContent = n.label.length > 30 ? n.label.slice(0, 29) + "…" : n.label;
    n.el = s("g", { tabindex: 0, role: "button", "aria-label": `${n.label}, ${n.kind}` });
    n.r = r;
    n.chars = label.textContent.length;
    n.el.append(s("circle", { r }), label);
    n.el.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(n.id); }
    });
    layer.append(n.el);
  }
  // a node with nothing to connect to under the current filter only adds clutter
  let linked = new Set();
  const visible = (n) => linked.has(n) || n.id === selected;
  function relink() {
    linked = new Set(links.filter((l) => !hidden.has(l.a.kind) && !hidden.has(l.b.kind)).flatMap((l) => [l.a, l.b]));
  }

  function paint() {
    const near = new Set([selected]);
    for (const l of links) {
      const on = visible(l.a) && visible(l.b);
      const mine = on && selected && (l.a.id === selected || l.b.id === selected);
      if (mine) { near.add(l.a.id); near.add(l.b.id); }
      l.el.style.display = on ? "" : "none";
      l.el.setAttribute("class", mine ? "on" : selected ? "dim" : "");
    }
    for (const n of nodes) {
      n.el.style.display = visible(n) ? "" : "none";
      const state = selected && (n.id === selected ? "sel" : near.has(n.id) ? "near" : "dim");
      n.el.setAttribute("class", ["node", `k-${n.kind}`, n.quiet && "minor", state].filter(Boolean).join(" "));
    }
  }
  // show a name only where it fits; the best-connected nodes choose first, the rest appear on hover
  function thin() {
    const em = 12 / Math.min(cam.z, 1.3);
    const live = nodes.filter(visible).sort((a, b) => b.degree - a.degree);
    const taken = live.map((n) => [n.x - n.r, n.y - n.r, n.x + n.r, n.y + n.r, n]);
    for (const n of live) {
      const t = [n.x + n.r + 4, n.y - em * 0.7, n.x + n.r + 4 + n.chars * em * 0.56, n.y + em * 0.5, n];
      n.quiet = taken.some((o) => o[4] !== n && t[0] < o[2] && o[0] < t[2] && t[1] < o[3] && o[1] < t[3]);
      if (!n.quiet) taken.push(t);
    }
    paint();
  }
  function place() {
    layer.setAttribute("transform", `translate(${box.clientWidth / 2 + cam.x} ${box.clientHeight / 2 + cam.y}) scale(${cam.z})`);
    layer.style.fontSize = 12 / Math.min(cam.z, 1.3) + "px"; // labels stay readable when zoomed out
    for (const { a, b, el } of links) {
      el.setAttribute("x1", a.x); el.setAttribute("y1", a.y);
      el.setAttribute("x2", b.x); el.setAttribute("y2", b.y);
    }
    for (const n of nodes) n.el.setAttribute("transform", `translate(${n.x} ${n.y})`);
  }
  function push(a, b, fx, fy) {
    a.vx += fx; a.vy += fy;
    b.vx -= fx; b.vy -= fy;
  }
  function step() {
    const live = nodes.filter(visible);
    for (let i = 0; i < live.length; i++) {
      const a = live[i];
      a.vx -= a.x * 0.008; // pull towards the middle, a little harder vertically: the box is wide
      a.vy -= a.y * 0.014;
      for (let j = i + 1; j < live.length; j++) {
        const b = live[j];
        const dx = a.x - b.x || 0.1, dy = a.y - b.y || 0.1, d = Math.hypot(dx, dy);
        const f = Math.min(9000 / (d * d), 8);
        push(a, b, (dx / d) * f, (dy / d) * f);
      }
    }
    for (const { a, b } of links) {
      if (!visible(a) || !visible(b)) continue;
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
      const f = (d - 130) * 0.02;
      push(a, b, (dx / d) * f, (dy / d) * f);
    }
    for (const n of live) {
      n.vx *= 0.8;
      n.vy *= 0.8;
      if (n !== drag?.node) { n.x += n.vx * heat; n.y += n.vy * heat; }
    }
    heat *= 0.985;
  }
  // settle before painting, so nothing flies around; fewer rounds for big graphs keeps it quick
  function settle() {
    heat = 1;
    relink();
    const rounds = Math.max(30, Math.min(260, Math.round(2e6 / nodes.length ** 2)));
    for (let i = 0; i < rounds; i++) step();
    paint();
    fit();
  }
  function tick() {
    step();
    place();
    frame = heat > 0.03 ? requestAnimationFrame(tick) : 0;
  }
  function fit() {
    const live = nodes.filter(visible);
    if (!live.length || !box.clientWidth) return place();
    const xs = live.map((n) => n.x), ys = live.map((n) => n.y);
    const x0 = Math.min(...xs) - 30, x1 = Math.max(...xs) + 190, y0 = Math.min(...ys) - 30, y1 = Math.max(...ys) + 30;
    cam.z = Math.min(1.3, box.clientWidth / (x1 - x0), box.clientHeight / (y1 - y0));
    cam.x = -((x0 + x1) / 2) * cam.z;
    cam.y = -((y0 + y1) / 2) * cam.z;
    place();
    thin();
  }
  function zoom(factor, px = box.clientWidth / 2, py = box.clientHeight / 2) {
    const z = Math.min(4, Math.max(0.15, cam.z * factor)), k = z / cam.z;
    const ox = px - box.clientWidth / 2, oy = py - box.clientHeight / 2;
    cam.x = ox - (ox - cam.x) * k;
    cam.y = oy - (oy - cam.y) * k;
    cam.z = z;
    place();
    thin();
  }

  svg.addEventListener("pointerdown", (e) => {
    const el = e.target.closest("g.node");
    drag = { node: el && nodes.find((n) => n.el === el), x: e.clientX, y: e.clientY, moved: false };
    svg.setPointerCapture(e.pointerId);
  });
  svg.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;
    Object.assign(drag, { moved: true, x: e.clientX, y: e.clientY });
    if (drag.node) {
      drag.node.x += dx / cam.z;
      drag.node.y += dy / cam.z;
      heat = Math.max(heat, 0.25);
      if (!frame) frame = requestAnimationFrame(tick);
    } else {
      cam.x += dx;
      cam.y += dy;
      place();
    }
  });
  svg.addEventListener("pointerup", () => {
    const d = drag;
    drag = null;
    if (!d || d.moved) return;
    if (d.node) onSelect(d.node.id);
    else { selected = null; paint(); }
  });
  svg.addEventListener("pointercancel", () => (drag = null));
  svg.addEventListener("wheel", (e) => {
    e.preventDefault();
    const r = svg.getBoundingClientRect();
    zoom(Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });

  const btn = (text, label, fn) => h("button", { class: "btn", type: "button", "aria-label": label, onclick: fn }, text);
  box.append(svg, h("div", { class: "zoom" }, btn("−", "Zoom out", () => zoom(0.8)), btn("+", "Zoom in", () => zoom(1.25)), btn("Fit", "Fit the map to the window", fit)));
  const observer = new ResizeObserver(fit);

  function toggle(k) {
    if (!hidden.delete(k)) hidden.add(k);
    settle();
  }
  return {
    start() {
      settle();
      observer.observe(box);
      stopGraph = () => { cancelAnimationFrame(frame); observer.disconnect(); stopGraph = () => {}; };
    },
    shown: (k) => !hidden.has(k),
    toggle,
    select(id) {
      selected = byId.has(id) ? id : null;
      if (selected && hidden.has(byId.get(id).kind)) toggle(byId.get(id).kind);
      else paint();
    },
  };
}

addEventListener("hashchange", () => { render(); $("view").focus({ preventScroll: true }); scrollTo(0, 0); });
render();
