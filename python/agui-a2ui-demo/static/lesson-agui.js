// Lessons 1 and 3: an app that speaks AG-UI. The official HttpAgent posts
// RunAgentInput, checks the event stream, and keeps `messages` and `state` current.
// With `withUi` the agent may also draw A2UI surfaces, which arrive as activities.
import { HttpAgent, buildResumeArray, randomUUID } from "/static/vendor/ag-ui-client.js";
import { A2UIRenderer } from "./a2ui-renderer.js";
import { badge, el, log, note, noteA2UI, section, surfaceLegend } from "./explain.js";

const SURFACE = "a2ui-surface";
const ACTION_PREFIX = "A2UI user action:\n";
const EMPTY = { guests: 4, menu: [], order: null };
const euro = (n) => `€${Number(n || 0).toFixed(2)}`;
const parse = (text) => { try { return JSON.parse(text); } catch { return null; } };

// Offered to the agent with every run, executed here.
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
};

/** Shows the A2UI messages held by one AG-UI activity. */
class SurfaceView {
  constructor(onAction) {
    this.applied = 0;
    this.surfaces = el("div");
    this.renderer = new A2UIRenderer(this.surfaces, {
      onAction,
      onWrite: (path, value) => note("twoWay", `You set ${path} to ${JSON.stringify(value)}. Nothing was sent.`, { path, value }),
      onChange: () => this.legend?.update(),
    });
    this.legend = surfaceLegend(this.renderer);
    this.node = el("div", { className: "drawn a2ui" },
      el("div", { className: "drawn-by" }, "Drawn by the agent", badge("surface", "A2UI surface"), badge("carrier", "inside an AG-UI activity")),
      this.surfaces, this.legend.row);
  }

  restart() {
    this.renderer.reset();
    this.applied = 0;
  }

  /** The list only ever grows, so apply what is new and keep what the user typed. */
  apply(operations = []) {
    for (const op of operations.slice(this.applied)) this.renderer.process(op);
    this.applied = operations.length;
  }
}

export function createAguiLesson({ feed, party, dock, withUi, getModel, onBusy }) {
  let disposed = false;
  let stopped = false;
  let acted = false; // this run was started by an A2UI button
  const nodes = new Map(); // message id -> { node, key }
  const views = new Map(); // message id -> SurfaceView
  const toolNames = new Map();

  const agent = new HttpAgent({
    url: "/agent",
    initialState: structuredClone(EMPTY),
    fetch: (url, init) => {
      const input = JSON.parse(init.body);
      log("up", "↑ RunAgentInput", input);
      note("runInput", `Sent the conversation (${input.messages.length} so far), the shared state and the list of browser tools.`, input);
      note("forwardedProps", `Asked for the model “${input.forwardedProps.model}”.`, input.forwardedProps);
      return fetch(url, init);
    },
  });

  // ------------------------------------------------------------- running

  async function run({ why, resume, action } = {}) {
    section(why);
    acted = !!action;
    if (resume) note("resume", "Your answer starts a new run.", resume);
    if (action) {
      note("action", `“${action.name}” was filled in with the current values.`, action);
      note("actionBack", `You pressed “${action.name}”. The press starts a run.`, { a2uiAction: { userAction: action } });
    }
    let pending = [];
    let failed = false;
    setBusy(true);
    try {
      await agent.runAgent({
        tools: Object.entries(frontendTools).map(([name, t]) => ({
          name, description: t.description, parameters: t.parameters,
        })),
        context: [{ description: "Today's date", value: new Date().toDateString() }],
        forwardedProps: {
          model: getModel(),
          ...(withUi ? { ui: "a2ui" } : {}),
          ...(action ? { a2uiAction: { userAction: action } } : {}),
        },
        ...(resume ? { resume } : {}),
      }, {
        onRunFinishedEvent: (p) => {
          if (p.outcome === "success") pending = p.pendingToolCallIds ?? [];
        },
        onRunErrorEvent: ({ event }) => {
          failed = true;
          if (!stopped) notice(event.message, true);
        },
      });
    } catch (error) {
      pending = [];
      if (!stopped && !failed && error.name !== "AbortError") notice(`Connection problem: ${error.message}`, true);
    }
    if (disposed) return;
    if (stopped) notice("Stopped. What arrived so far is kept.");
    const wasStopped = stopped;
    stopped = false;
    setBusy(false);
    if (wasStopped || failed) return;
    if (agent.pendingInterrupts.length) return askApproval();
    if (pending.length) {
      runFrontendTools(pending);
      return run({ why: "The browser reports its tool result" });
    }
  }

  function runFrontendTools(ids) {
    const calls = agent.messages.flatMap((m) => m.toolCalls ?? []);
    for (const id of ids) {
      const call = calls.find((c) => c.id === id);
      const name = call?.function.name;
      const message = { id: randomUUID(), role: "tool", toolCallId: id };
      try {
        if (!frontendTools[name]) throw new Error(`This app has no tool ${name}`);
        message.content = JSON.stringify(frontendTools[name].run(parse(call.function.arguments) ?? {}));
        note("frontendTool", `The browser ran ${name}. Its result goes back with a new run.`, message);
      } catch (error) {
        Object.assign(message, { content: error.message, error: error.message });
      }
      agent.addMessage(message);
    }
  }

  /** A thread may not continue over an open question, so close it first. */
  const cancelOpen = () => {
    closeDock();
    const open = agent.pendingInterrupts;
    return open.length
      ? buildResumeArray(open, Object.fromEntries(open.map((i) => [i.id, { status: "cancelled" }])))
      : undefined;
  };

  function send(text) {
    if (agent.isRunning) return;
    const resume = cancelOpen();
    agent.addMessage({ id: randomUUID(), role: "user", content: text });
    run({ why: `You wrote “${text}”`, resume });
  }

  function onAction(msg) {
    if (agent.isRunning) return;
    log("a2ui", "A2UI action", msg);
    run({ why: `You pressed “${msg.action.name}”`, resume: cancelOpen(), action: msg.action });
  }

  // ------------------------------------------------------------ approval

  const closeDock = () => dock.replaceChildren();

  function askApproval() {
    const open = agent.pendingInterrupts;
    const answer = (approved) => {
      closeDock();
      run({
        why: approved ? "You approved" : "You declined",
        resume: buildResumeArray(open, Object.fromEntries(
          open.map((i) => [i.id, { status: "resolved", payload: { approved } }]))),
      });
    };
    dock.replaceChildren(el("div", { className: "drawn agui approval" },
      el("div", { className: "drawn-by" }, "Drawn by this app", badge("interrupt", "AG-UI interrupt")),
      ...open.map((i) => el("strong", { textContent: i.message ?? "The agent needs your approval." })),
      el("div", { className: "row" },
        el("button", { type: "button", className: "primary", textContent: "Approve order", onclick: () => answer(true) }),
        el("button", { type: "button", textContent: "Decline", onclick: () => answer(false) }))));
    feed.scrollTop = feed.scrollHeight; // the box takes space away from the chat
  }

  // -------------------------------------------------------- shared state

  function editState(change, sentence) {
    const next = structuredClone({ ...EMPTY, ...agent.state });
    change(next);
    agent.setState(next);
    note("stateEdit", `${sentence} The agent sees it with the next run.`, next);
    renderParty();
  }

  function renderParty() {
    if (disposed) return;
    const s = { ...EMPTY, ...agent.state };
    const locked = agent.isRunning || agent.pendingInterrupts.length > 0 || !!s.order;
    const total = s.menu.reduce((sum, d) => sum + d.price, 0) * s.guests;
    const step = (by) => el("button", {
      type: "button", textContent: by > 0 ? "+" : "−", ariaLabel: by > 0 ? "One more guest" : "One guest less",
      disabled: locked || s.guests + by < 1 || s.guests + by > 20,
      onclick: () => editState((n) => (n.guests += by), `You set the guests to ${s.guests + by}.`),
    });
    party.replaceChildren(
      el("div", { className: "drawn-by" }, "Drawn by this app", badge("state", "AG-UI shared state"),
        withUi && badge("twoModels")),
      el("div", { className: "party-row" },
        el("h2", { textContent: "The party" }),
        el("span", { className: "guests" }, step(-1), el("output", { textContent: `${s.guests} ${s.guests === 1 ? "guest" : "guests"}` }), step(1)),
        el("strong", { className: "total", textContent: s.order ? `Ordered, ${euro(s.order.total)}` : euro(total) })),
      s.menu.length
        ? el("ul", { className: "menu" }, ...s.menu.map((d) => el("li", {},
            el("small", { textContent: d.course }), d.name,
            el("button", {
              type: "button", disabled: locked, textContent: "×", ariaLabel: `Remove ${d.name}`,
              onclick: () => editState((n) => (n.menu = n.menu.filter((x) => x.id !== d.id)), `You removed ${d.name}.`),
            }))))
        : el("p", { className: "hint", textContent: "No dishes yet. You and the agent both edit this panel." }),
    );
  }

  // ---------------------------------------------------------------- chat

  function renderChat() {
    if (disposed) return;
    const nearEnd = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 120;
    const results = new Map(agent.messages.filter((m) => m.role === "tool").map((m) => [m.toolCallId, m.content]));
    for (const m of agent.messages) {
      if (m.role === "tool") continue;
      if (m.role === "activity") {
        if (m.activityType !== SURFACE) continue;
        let view = views.get(m.id);
        if (!view) {
          view = new SurfaceView(onAction);
          views.set(m.id, view);
          feed.append(view.node);
        }
        view.apply(m.content.a2ui_operations);
        continue;
      }
      const key = JSON.stringify([m, (m.toolCalls ?? []).map((c) => results.get(c.id))]);
      const old = nodes.get(m.id);
      if (old?.key === key) continue;
      const node = messageNode(m, results, old?.node);
      if (old) old.node.replaceWith(node);
      else feed.append(node);
      nodes.set(m.id, { node, key });
    }
    if (nearEnd) feed.scrollTop = feed.scrollHeight;
  }

  function messageNode(m, results, old) {
    if (m.role === "user") {
      if (typeof m.content === "string" && m.content.startsWith(ACTION_PREFIX)) {
        const action = parse(m.content.slice(ACTION_PREFIX.length)) ?? {};
        return el("div", { className: "msg pressed" },
          el("span", {}, "You pressed ", el("code", { textContent: action.name ?? "a button" })),
          badge("actionBack", "A2UI action → AG-UI run"), badge("actionEcho", "kept in the thread"));
      }
      return el("div", { className: "msg user", textContent: m.content });
    }
    if (m.role === "reasoning") {
      return el("details", { className: "msg reasoning", open: old?.open ?? false },
        el("summary", {}, "Thinking ", badge("reasoning")), el("p", { textContent: m.content }));
    }
    const tools = (m.toolCalls ?? []).map((c, i) => {
      const name = c.function.name;
      const feature = frontendTools[name] ? "frontendTool" : /a2ui/.test(name) ? "uiTool"
        : name === "order_groceries" ? "interrupt" : "backendTool";
      const result = results.get(c.id);
      return el("details", { className: "tool", open: old?.querySelectorAll("details")[i]?.open ?? false },
        el("summary", {}, el("code", { textContent: name }),
          el("span", { className: "hint", textContent: result === undefined ? "waiting" : "done" }), badge(feature)),
        el("pre", { textContent: c.function.arguments }),
        result !== undefined && el("pre", { textContent: `→ ${result}` }));
    });
    return el("div", { className: "msg assistant" },
      m.content && el("p", {}, m.content, " ", badge("text")), ...tools);
  }

  function notice(text, isError = false) {
    feed.append(el("p", { className: `notice${isError ? " error" : ""}`, textContent: text }));
    feed.scrollTop = feed.scrollHeight;
  }

  // --------------------------------------------- explaining what arrives

  function explain(e) {
    const id = e.messageId ?? e.toolCallId;
    log(e.type.startsWith("ACTIVITY") ? "both" : "agui",
      [e.type, e.toolCallName ?? e.stepName ?? e.activityType].filter(Boolean).join(" "), e,
      /_(CONTENT|ARGS)$|ACTIVITY_DELTA/.test(e.type) ? `${e.type}:${id}` : null);
    switch (e.type) {
      case "RUN_STARTED": return note("run", "The run started.", e);
      case "RUN_ERROR": return note("run", "The run failed.", e);
      case "RUN_FINISHED":
        if (e.outcome?.type === "interrupt") note("interrupt", "The agent stopped to ask you something.", e);
        return note("run", e.outcome?.type === "interrupt" ? "The run ended with a question."
          : e.outcome?.pendingToolCallIds?.length ? "The run ended, waiting for a browser tool." : "The run finished.", e);
      case "REASONING_MESSAGE_CONTENT": return note("reasoning", "The model is thinking, piece by piece.", e);
      case "TEXT_MESSAGE_START":
        if (e.role === "user") note("actionEcho", "The press is now part of the conversation.", e);
        toolNames.set(e.messageId, e.role);
        return;
      case "TEXT_MESSAGE_CONTENT":
        if (toolNames.get(e.messageId) !== "user") note("text", "The answer arrives piece by piece.", e);
        return;
      case "TOOL_CALL_START": {
        const name = e.toolCallName;
        toolNames.set(e.toolCallId, name);
        if (frontendTools[name]) return note("frontendTool", `The agent called ${name}, which lives in this browser.`, e);
        if (withUi && /a2ui/.test(name)) return note("uiTool", `The agent called ${name}.`, e);
        return note("backendTool", `The agent called ${name} on the server.`, e);
      }
      case "TOOL_CALL_RESULT": {
        const name = toolNames.get(e.toolCallId);
        const error = parse(e.content)?.error;
        if (/a2ui/.test(name)) {
          if (error) note("uiTool", "The surface had a mistake. The agent was told and can try again.", e);
          return;
        }
        return note("backendTool", `${name ?? "The tool"} ${error ? "failed" : "answered"}.`, e);
      }
      case "STATE_SNAPSHOT": return note("state", "The agent sent the whole state as a starting point.", e);
      case "STATE_DELTA":
        note("state", `The agent changed ${[...new Set(e.delta.map((p) => p.path.split("/")[1]))].join(" and ")}.`, e);
        if (acted) note("twoModels", "A press on an A2UI surface led to a change of the AG-UI state.", e);
        return;
      case "ACTIVITY_SNAPSHOT":
        if (e.activityType !== SURFACE) return;
        note("carrier", "A new surface arrived inside an activity.", e);
        views.get(e.messageId)?.restart();
        return e.content.a2ui_operations?.forEach(noteA2UI);
      case "ACTIVITY_DELTA":
        if (e.activityType !== SURFACE) return;
        note("carrier", "One more A2UI message was added to the activity.", e);
        return e.patch.forEach((p) => noteA2UI(p.value));
    }
  }

  function setBusy(busy) {
    feed.classList.toggle("busy", busy);
    onBusy(busy);
    renderParty();
  }

  agent.subscribe({
    onEvent: ({ event }) => { if (!disposed) explain(event); },
    onMessagesChanged: renderChat,
    onStateChanged: renderParty,
  });
  renderParty();

  return {
    send,
    stop() { stopped = true; agent.abortRun(); },
    dispose() {
      if (agent.isRunning) { stopped = true; agent.abortRun(); }
      disposed = true;
      closeDock();
    },
  };
}
