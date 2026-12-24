// The application side of AG-UI. The official HttpAgent does the protocol work:
// it posts RunAgentInput, parses and verifies the stream, and keeps
// `agent.messages` and `agent.state` current. This file renders those two,
// runs the frontend tools and answers interrupts.
import { HttpAgent, buildResumeArray, randomUUID } from "/static/vendor/ag-ui-client.js";
import { logEvent, logLocal, logRunInput, clearLog } from "./inspector.js";

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c != null));
  return node;
};
const euro = (n) => `€${Number(n || 0).toLocaleString("en", { maximumFractionDigits: 2 })}`;
const parse = (text) => {
  try { return JSON.parse(text); } catch { return null; }
};

const agent = new HttpAgent({
  url: "/agent",
  fetch: (url, init) => {
    logRunInput(JSON.parse(init.body));
    return fetch(url, init);
  },
});

// ------------------------------------------------------------ frontend tools
// Advertised to the agent on every run. The browser executes them.
// `run` returns a result, or a promise that waits for the user.

const frontendTools = {
  set_theme: {
    description: "Switch the app between light and dark mode.",
    parameters: {
      type: "object",
      properties: { theme: { type: "string", enum: ["light", "dark"] } },
      required: ["theme"],
    },
    run: ({ theme }) => {
      if (!["light", "dark"].includes(theme)) throw new Error("theme must be light or dark");
      document.documentElement.dataset.theme = theme;
      return { ok: true, theme };
    },
  },
  choose_hotel: {
    description: "Show the user a hotel picker. Returns the hotel they chose and puts it on the board.",
    parameters: {
      type: "object",
      properties: {
        options: {
          type: "array",
          items: {
            type: "object",
            properties: {
              name: { type: "string" },
              price: { type: "number", description: "EUR per night" },
              blurb: { type: "string" },
            },
            required: ["name", "price"],
          },
        },
      },
      required: ["options"],
    },
    run: ({ options }) => {
      const valid = (Array.isArray(options) ? options : [])
        .filter((o) => o && typeof o.name === "string" && Number(o.price) >= 0);
      if (!valid.length) throw new Error("options must list hotels with a name and a price");
      return pickHotel(valid);
    },
  },
};

// ------------------------------------------------------------------ running

let answers = null; // resolves the open hotel picker, if any
let queue = Promise.resolve();

async function run(resume) {
  let pending = [];
  setBusy(true);
  try {
    await agent.runAgent(
      {
        tools: Object.entries(frontendTools).map(([name, { description, parameters }]) => ({
          name, description, parameters,
        })),
        context: [{ description: "Today's date", value: new Date().toDateString() }],
        forwardedProps: { brain: $("brain").value },
        ...(resume ? { resume } : {}),
      },
      {
        onRunFinishedEvent: (p) => {
          if (p.outcome === "success") pending = p.pendingToolCallIds;
        },
        onRunErrorEvent: ({ event }) => {
          if (!stopped) notice(`The run failed: ${event.message}`, true);
        },
      },
    );
  } catch (error) {
    if (error.name !== "AbortError" && !stopped) notice(`Connection problem: ${error.message}`, true);
    pending = [];
  }
  if (stopped) notice("Stopped. What arrived so far is kept.");
  stopped = false;
  setBusy(false);
  if (agent.pendingInterrupts.length) return showApproval();
  if (pending.length && (await answerFrontendCalls(pending))) return run();
}

let stopped = false;

/** Runs each pending call, adds a tool message for it, and says whether to continue. */
async function answerFrontendCalls(ids) {
  const calls = agent.messages.flatMap((m) => m.toolCalls ?? []);
  let proceed = true;
  for (const id of ids) {
    const call = calls.find((c) => c.id === id);
    const tool = frontendTools[call?.function.name];
    const message = { id: randomUUID(), role: "tool", toolCallId: id };
    try {
      if (!tool) throw new Error(`This app has no tool ${call?.function.name}`);
      const result = await tool.run(parse(call.function.arguments) ?? {});
      if (result === RESET) return false;
      if (result === DISMISSED) proceed = false; // the user typed instead; send() continues
      message.content = result === DISMISSED
        ? "The user did not choose and sent a message instead."
        : JSON.stringify(result);
    } catch (error) {
      Object.assign(message, { content: error.message, error: error.message });
    }
    agent.addMessage(message);
  }
  render();
  return proceed;
}

const DISMISSED = Symbol("dismissed");
const RESET = Symbol("reset");

async function send(text) {
  if (agent.isRunning || !text.trim()) return;
  // A thread may not continue over open questions, so close them first.
  answers?.(DISMISSED);
  await queue;
  const resume = agent.pendingInterrupts.length ? answerAll({ status: "cancelled" }) : undefined;
  closeDock();
  agent.addMessage({ id: randomUUID(), role: "user", content: text.trim() });
  start(resume);
}

const start = (resume) => (queue = run(resume));

const answerAll = (answer) =>
  buildResumeArray(
    agent.pendingInterrupts,
    Object.fromEntries(agent.pendingInterrupts.map((i) => [i.id, answer])),
  );

// -------------------------------------------------- dock: picker and approval

function openDock(...nodes) {
  $("dock").replaceChildren(...nodes);
  $("dock").hidden = false;
}
function closeDock() {
  $("dock").hidden = true;
  $("dock").replaceChildren();
}

function pickHotel(options) {
  return new Promise((resolve) => {
    answers = (value) => {
      answers = null;
      closeDock();
      resolve(value);
    };
    const pick = (o) => {
      // The app writes to the shared state too. The next run's input carries it.
      const hotel = { name: o.name, price: Number(o.price) };
      editState((s) => (s.hotel = hotel));
      answers({ ok: true, chosen: hotel });
    };
    openDock(
      el("h2", { textContent: "Choose a hotel" }),
      el("div", { className: "hotels" }, ...options.map((o) =>
        el("button", { type: "button", onclick: () => pick(o) },
          el("strong", { textContent: o.name }),
          el("span", { textContent: `${euro(o.price)} a night` }),
          el("small", { textContent: o.blurb ?? "" })))),
    );
  });
}

/** One card for all open interrupts. The form comes from the interrupt's own schema. */
function showApproval() {
  const calls = agent.messages.flatMap((m) => m.toolCalls ?? []);
  const cards = agent.pendingInterrupts.map((interrupt) => {
    const call = calls.find((c) => c.id === interrupt.toolCallId);
    const args = parse(call?.function.arguments ?? "") ?? {};
    const fields = interrupt.responseSchema?.properties?.editedArgs?.properties ?? {};
    const inputs = Object.keys(fields).map((name) =>
      el("input", { name, value: args[name] ?? "", maxLength: fields[name].maxLength ?? 300 }));
    const node = el("div", {},
      el("h2", { textContent: interrupt.message ?? "The agent needs your approval" }),
      ...inputs.map((input) => el("label", {}, input.name, input)));
    return { interrupt, inputs, node };
  });
  const answer = (approved) => {
    const responses = Object.fromEntries(cards.map(({ interrupt, inputs }) => [interrupt.id, {
      status: "resolved",
      payload: approved
        ? { approved, editedArgs: Object.fromEntries(inputs.map((i) => [i.name, i.value])) }
        : { approved },
    }]));
    closeDock();
    start(buildResumeArray(agent.pendingInterrupts, responses));
  };
  openDock(
    ...cards.map((c) => c.node),
    el("div", { className: "row" },
      el("button", { type: "button", className: "primary", textContent: "Approve and book", onclick: () => answer(true) }),
      el("button", { type: "button", textContent: "Decline", onclick: () => answer(false) })),
  );
  render();
}

// --------------------------------------------------------------------- chat

const nodes = new Map(); // message id -> { node, key }

function renderChat() {
  const feed = $("feed");
  const nearEnd = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 80;
  $("suggestions").hidden = agent.messages.length > 0;
  const results = new Map(agent.messages.filter((m) => m.role === "tool").map((m) => [m.toolCallId, m]));
  for (const m of agent.messages) {
    if (m.role === "tool") continue;
    const key = JSON.stringify([m, (m.toolCalls ?? []).map((c) => results.get(c.id)?.content)]);
    const old = nodes.get(m.id);
    if (old?.key === key) continue;
    const node = messageNode(m, results, old?.node);
    old ? old.node.replaceWith(node) : feed.append(node);
    nodes.set(m.id, { node, key });
  }
  if (nearEnd) feed.scrollTop = feed.scrollHeight;
}

function messageNode(m, results, old) {
  if (m.role === "user") return el("div", { className: "msg user", textContent: m.content });
  if (m.role === "reasoning") {
    return el("details", { className: "msg reasoning", open: old?.open ?? false },
      el("summary", { textContent: "Reasoning" }), el("p", { textContent: m.content }));
  }
  if (m.role === "activity") {
    const { title = m.activityType, sources = [] } = m.content;
    return el("div", { className: "msg activity" }, el("strong", { textContent: title }),
      ...sources.map((s) => el("span", { className: s.done ? "done" : "", textContent: `${s.done ? "✓" : "…"} ${s.name}` })));
  }
  return el("div", { className: "msg assistant" },
    m.content ? el("p", { textContent: m.content }) : null,
    m.toolCalls?.length
      ? el("div", { className: "calls" }, ...m.toolCalls.map((c, i) => {
          const result = results.get(c.id)?.content;
          return el("details", { open: old?.querySelectorAll("details")[i]?.open ?? false },
            el("summary", { textContent: `${result === undefined ? "…" : "✓"} ${c.function.name}` }),
            el("code", { textContent: c.function.arguments }),
            result === undefined ? null : el("code", { textContent: `→ ${result}` }));
        }))
      : null);
}

function notice(text, isError = false) {
  $("feed").append(el("p", { className: `notice${isError ? " error" : ""}`, textContent: text }));
  $("feed").scrollTop = $("feed").scrollHeight;
}

// -------------------------------------------------------------------- board

const known = new Set(); // item ids already shown, so only new ones animate

function editState(change) {
  const next = structuredClone({ budget: 600, days: [], hotel: null, booking: null, ...agent.state });
  change(next);
  agent.setState(next);
  logLocal(next);
  render();
}

function renderBoard() {
  const s = { destination: null, budget: 600, days: [], hotel: null, booking: null, ...agent.state };
  const locked = agent.isRunning || agent.pendingInterrupts.length > 0 || !!s.booking;
  const nights = Math.max(s.days.length - 1, 1);
  const total = s.days.flatMap((d) => d.items).reduce((sum, i) => sum + i.cost, 0)
    + (s.hotel ? s.hotel.price * nights : 0);

  const budget = el("input", {
    type: "number", min: 0, step: 10, value: s.budget, disabled: locked, ariaLabel: "Budget in euros",
    onchange: (e) => editState((n) => (n.budget = Math.max(0, Number(e.target.value) || 0))),
  });
  $("board").replaceChildren(
    el("div", { className: "board-head" },
      el("h2", { textContent: s.destination ? `${s.days.length} ${s.days.length === 1 ? "day" : "days"} in ${s.destination}` : "No trip yet" }),
      el("label", { className: "budget" }, "Budget €", budget)),
    el("div", { className: `total${total > s.budget ? " over" : ""}` },
      el("progress", { max: Math.max(s.budget, 1), value: total, ariaLabel: "Budget used" }),
      el("span", { textContent: `${euro(total)} of ${euro(s.budget)}${total > s.budget ? ", over budget" : ""}` })),
    s.booking
      ? el("p", { className: "booked", textContent: `Booked for ${s.booking.traveller}. Reference ${s.booking.ref}, ${euro(s.booking.total)}.` })
      : "",
    s.hotel
      ? el("p", { className: "hotel", textContent: `${s.hotel.name}, ${nights} ${nights === 1 ? "night" : "nights"} at ${euro(s.hotel.price)}` })
      : "",
    s.days.length
      ? el("div", { className: "days" }, ...s.days.map((d, n) => dayNode(d, n, locked)))
      : el("p", { className: "hint", textContent: "Ask for a trip and the agent fills this board live. You can edit it between runs, and the agent sees your changes." }),
  );
  $("state").textContent = JSON.stringify(agent.state, null, 2);
}

function dayNode(day, n, locked) {
  const items = day.items.map((i) => {
    const fresh = !known.has(i.id);
    known.add(i.id);
    return el("li", { className: fresh ? "fresh" : "" },
      el("time", { textContent: i.time }),
      el("span", { className: "title", textContent: i.title }),
      i.by === "you" ? el("span", { className: "tag", textContent: "yours" }) : null,
      el("span", { className: "cost", textContent: euro(i.cost) }),
      el("button", {
        type: "button", disabled: locked, textContent: "×", ariaLabel: `Remove ${i.title}`,
        onclick: () => editState((s) => (s.days[n].items = s.days[n].items.filter((x) => x.id !== i.id))),
      }));
  });
  const form = el("form", {
    className: "add",
    onsubmit: (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      editState((s) => {
        s.days[n].items.push({
          id: randomUUID().slice(0, 8), time: f.get("time"), title: f.get("title").trim(),
          cost: Number(f.get("cost")) || 0, by: "you",
        });
        s.days[n].items.sort((a, b) => a.time.localeCompare(b.time));
      });
    },
  },
    el("input", { name: "time", type: "time", value: "13:00", required: true, ariaLabel: "Time" }),
    el("input", { name: "title", placeholder: "Add your own plan", required: true, pattern: ".*\\S.*", maxLength: 120, ariaLabel: "Plan" }),
    el("input", { name: "cost", type: "number", min: 0, step: "any", placeholder: "€", ariaLabel: "Cost in euros" }),
    el("button", { type: "submit", textContent: "Add" }));
  form.querySelectorAll("input, button").forEach((c) => (c.disabled = locked));
  return el("section", { className: "day" }, el("h3", { textContent: `Day ${n + 1}` }), el("ul", {}, ...items), form);
}

// -------------------------------------------------------------------- wiring

function render() {
  renderChat();
  renderBoard();
}

function setBusy(busy) {
  $("send").hidden = busy;
  $("stop").hidden = !busy;
  $("brain").disabled = busy;
  $("new-trip").disabled = busy;
  render();
}

agent.subscribe({
  onEvent: ({ event }) => logEvent(event),
  onMessagesChanged: renderChat,
  onStateChanged: renderBoard,
});

$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  if (agent.isRunning) return;
  send($("prompt").value);
  $("prompt").value = "";
});
$("suggestions").addEventListener("click", (e) => {
  if (e.target.matches("button")) send(e.target.textContent);
});
$("stop").addEventListener("click", () => {
  stopped = true;
  agent.abortRun();
});
$("new-trip").addEventListener("click", () => {
  answers?.(RESET);
  closeDock();
  agent.threadId = randomUUID();
  agent.pendingInterrupts = [];
  agent.setMessages([]);
  agent.setState({});
  nodes.clear();
  known.clear();
  $("feed").replaceChildren($("suggestions"));
  clearLog();
  render();
});
for (const tab of document.querySelectorAll("[data-tab]")) {
  tab.addEventListener("click", () => {
    for (const t of document.querySelectorAll("[data-tab]")) {
      t.setAttribute("aria-selected", String(t === tab));
      $(t.dataset.tab).hidden = t !== tab;
    }
  });
}

const config = await fetch("/api/config").then((r) => r.json());
const llm = $("brain").querySelector("[value=llm]");
if (config.llm) {
  llm.disabled = false;
  llm.textContent = config.model;
  $("brain").value = "llm";
}
render();
