// The right-hand panel: "What just happened" in plain words, and the raw wire log.
// Also creates the badges that connect things on the page to those explanations.
import { FEATURES, PROTOCOLS } from "./features.js";

export const el = (tag, props = {}, ...children) => {
  const { dataset, ...rest } = props;
  const node = Object.assign(document.createElement(tag), rest);
  Object.assign(node.dataset, dataset);
  node.append(...children.filter((c) => c != null && c !== false));
  return node;
};

const story = document.getElementById("story");
const wire = document.getElementById("wire");
let cards = new Map(); // feature key -> card of the current section
let wireRow = null;
let sections = 0;

const short = (value, max = 4000) => {
  const text = typeof value === "string" ? value : JSON.stringify(value, null, 1);
  return text.length > max ? `${text.slice(0, max)}\n… ${text.length - max} more characters` : text;
};

function follow(list, add) {
  const atEnd = list.scrollHeight - list.scrollTop - list.clientHeight < 60;
  add();
  if (atEnd) list.scrollTop = list.scrollHeight;
}

/** A small label for something on the page. Pressing it opens the explanation. */
export function badge(key, label) {
  const f = FEATURES[key];
  return el("button", {
    type: "button", className: `badge ${f.by}`, dataset: { feature: key },
    title: `${PROTOCOLS[f.by]}: ${f.name}. Press for an explanation.`,
    textContent: label ?? f.name,
  });
}

function makeCard(key) {
  const f = FEATURES[key];
  const count = el("span", { className: "count" });
  const now = el("p", { className: "now" });
  const wireBox = el("pre", { tabIndex: 0 });
  const wireLabel = el("p", { className: "wire-label", textContent: "On the wire" });
  const node = el("details", { className: `card ${f.by}`, dataset: { card: key } },
    el("summary", {},
      el("span", { className: "proto", textContent: PROTOCOLS[f.by] }),
      el("strong", { textContent: f.name }), count, now),
    el("dl", {},
      el("dt", { textContent: "What it is" }), el("dd", { textContent: f.what }),
      el("dt", { textContent: "Why it is used here" }), el("dd", { textContent: f.why }),
      el("dt", { textContent: "In the code" }), el("dd", {}, el("code", { textContent: f.code }))),
    wireLabel, wireBox);
  const card = { node, n: 0, data: undefined };
  const fill = () => {
    wireLabel.hidden = wireBox.hidden = card.data === undefined;
    if (node.open && card.data !== undefined) wireBox.textContent = short(card.data);
  };
  node.addEventListener("toggle", fill);
  card.update = (sentence, data) => {
    card.n += 1;
    card.data = data;
    count.textContent = card.n > 1 ? `×${card.n}` : "";
    now.textContent = sentence;
    fill();
  };
  return card;
}

/** A feature was used just now. Repeats within one section update the same card. */
export function note(key, sentence, data) {
  follow(story, () => {
    let card = cards.get(key);
    if (!card) {
      card = makeCard(key);
      cards.set(key, card);
      story.append(card.node);
    }
    card.update(sentence, data);
  });
}

export function section(title) {
  sections += 1;
  cards = new Map();
  follow(story, () => {
    document.getElementById("story-hint")?.remove();
    story.append(el("h3", { textContent: `${sections}. ${title}` }));
  });
}

/** One line in the raw log. Consecutive entries with the same key are folded. */
export function log(by, title, data, key = null) {
  if (key && wireRow?.key === key) {
    wireRow.items.push(data);
    wireRow.count.textContent = `×${wireRow.items.length}`;
    return;
  }
  const row = { key, items: [data], count: el("span", { className: "count" }) };
  const body = el("pre", { tabIndex: 0 });
  const node = el("details", { className: `line ${by}` },
    el("summary", {}, el("code", { textContent: title }), row.count), body);
  node.addEventListener("toggle", () => {
    if (node.open) body.textContent = short(row.items.map((i) => JSON.stringify(i, null, 1)).join("\n"), 20000);
  });
  wireRow = row;
  follow(wire, () => wire.append(node));
}

export function clear() {
  story.replaceChildren(el("p", {
    id: "story-hint", className: "hint",
    textContent: "Nothing yet. Every protocol feature shows up here the moment it is used, with what it is and why this app uses it.",
  }));
  wire.replaceChildren();
  cards = new Map();
  wireRow = null;
  sections = 0;
}

export function showTab(name) {
  for (const tab of document.querySelectorAll("[data-tab]")) {
    const on = tab.dataset.tab === name;
    tab.setAttribute("aria-selected", String(on));
    const panel = document.getElementById(tab.dataset.tab);
    if (on && panel.hidden) {
      panel.hidden = false;
      panel.scrollTop = panel.scrollHeight;
    }
    panel.hidden = !on;
  }
}

/** Opens the newest card for a feature, or adds one if it was not used yet. */
function open(key) {
  showTab("story");
  let node = [...story.querySelectorAll(`[data-card="${key}"]`)].at(-1);
  if (!node) {
    const card = makeCard(key);
    card.update("Not used in this conversation yet.", undefined);
    cards.set(key, card);
    card.n = 0;
    node = card.node;
    story.append(node);
  }
  node.open = true;
  node.scrollIntoView({ block: "nearest", behavior: "smooth" });
  node.classList.remove("flash");
  void node.offsetWidth; // restart the animation
  node.classList.add("flash");
  node.querySelector("summary").focus({ preventScroll: true });
}

document.addEventListener("click", (e) => {
  const target = e.target.closest("[data-feature]");
  if (target) open(target.dataset.feature);
  const tab = e.target.closest("[data-tab]");
  if (tab) showTab(tab.dataset.tab);
});

// ------------------------------------------------- explaining A2UI messages

/** Notes one A2UI message. Used by lessons 2 and 3: the messages are the same. */
export function noteA2UI(msg) {
  const kind = Object.keys(msg).find((k) => k !== "version");
  const body = msg[kind];
  if (kind === "createSurface") {
    note("surface", `The agent opened the surface “${body.surfaceId}”.`, msg);
  } else if (kind === "updateComponents") {
    note("components", `Added: ${body.components.map((c) => `${c.component} “${c.id}”`).join(", ")}.`, msg);
  } else if (kind === "updateDataModel") {
    note("dataModel", `The agent set ${body.path ?? "/"} on “${body.surfaceId}”.`, msg);
  }
}

const has = (value, key) => value != null && typeof value === "object"
  && (key in value || Object.values(value).some((v) => has(v, key)));
const INPUTS = ["TextField", "CheckBox", "ChoicePicker", "Slider", "DateTimeInput"];
const USES = {
  template: (c) => c.children?.componentId,
  twoWay: (c) => INPUTS.includes(c.component) && c.value?.["@path"],
  binding: (c) => !INPUTS.includes(c.component) && has({ ...c, action: 0, "@checks": 0 }, "@path"),
  functions: (c) => has({ ...c, action: 0, "@checks": 0 }, "@call"),
  checks: (c) => c["@checks"]?.length,
  action: (c) => c.action?.event,
};

/** The strip under a surface: which features it uses, and where. Hover to see them. */
export function surfaceLegend(renderer) {
  const row = el("div", { className: "legend" });
  let shown = "";
  const update = () => {
    const parts = [];
    for (const surface of renderer.surfaces.values()) {
      const all = [...surface.components.values()];
      for (const [key, test] of Object.entries(USES)) {
        const found = all.filter(test);
        if (found.length) parts.push({ key, surface, found });
      }
    }
    const signature = JSON.stringify(parts.map((p) => [p.key, p.found]));
    if (signature === shown) return;
    shown = signature;
    row.replaceChildren(el("span", { textContent: "In this surface:" }), ...parts.map(({ key, surface, found }) => {
      const b = badge(key);
      const mark = (on) => found.forEach((c) => surface.el
        .querySelectorAll(`[data-component-id="${CSS.escape(c.id)}"]`)
        .forEach((n) => n.classList.toggle("marked", on)));
      b.onmouseenter = b.onfocus = () => mark(true);
      b.onmouseleave = b.onblur = () => mark(false);
      // Runs before the document listener opens the card.
      b.onclick = () => note(key, `Used by ${found.map((c) => `${c.component} “${c.id}”`).join(", ")}.`, found);
      return b;
    }));
  };
  return { row, update };
}
