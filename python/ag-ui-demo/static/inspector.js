// Shows what crosses the wire: ↑ one RunAgentInput per run, ↓ every event.
// Repeated streaming events of one message are folded into one row.
const list = document.getElementById("events");
let runs = 0;
let last = null; // { key, count, badge, body, events }

const FAMILY = [
  [/^RUN_|^STEP_/, "life"], [/^TEXT_/, "text"], [/^TOOL_/, "tool"],
  [/^STATE_|^MESSAGES_/, "state"], [/^REASONING_/, "think"], [/^ACTIVITY_/, "act"],
];

function row(className, title, detail, data) {
  const badge = document.createElement("b");
  const summary = document.createElement("summary");
  const name = document.createElement("span");
  name.textContent = title;
  const info = document.createElement("small");
  info.textContent = detail;
  summary.append(name, badge, info);
  const body = document.createElement("pre");
  const details = document.createElement("details");
  const entry = { badge, info, events: [data] };
  details.append(summary, body);
  details.addEventListener("toggle", () => {
    if (details.open) body.textContent = entry.events.map((e) => JSON.stringify(e, null, 1)).join("\n");
  });
  const item = document.createElement("li");
  item.className = className;
  item.append(details);
  const nearEnd = list.scrollHeight - list.scrollTop - list.clientHeight < 80;
  list.append(item);
  if (nearEnd) list.scrollTop = list.scrollHeight;
  return entry;
}

function describe(e) {
  switch (e.type) {
    case "RUN_FINISHED":
      return [e.outcome?.type, e.outcome?.pendingToolCallIds?.length && "frontend call pending"].filter(Boolean).join(", ");
    case "RUN_ERROR": return e.message;
    case "STEP_STARTED": case "STEP_FINISHED": return e.stepName;
    case "TOOL_CALL_START": return e.toolCallName;
    case "TOOL_CALL_RESULT": return String(e.content);
    case "STATE_DELTA": return e.delta.map((p) => `${p.op} ${p.path}`).join(", ");
    case "ACTIVITY_DELTA": return e.patch.map((p) => `${p.op} ${p.path}`).join(", ");
    default: return e.delta ?? "";
  }
}

export function logEvent(event) {
  const id = event.messageId ?? event.toolCallId;
  const streaming = /_(CONTENT|ARGS)$/.test(event.type);
  const key = streaming ? `${event.type}:${id}` : null;
  if (key && last?.key === key) {
    last.events.push(event);
    last.badge.textContent = `×${last.events.length}`;
    last.info.textContent += event.delta;
    return;
  }
  const family = FAMILY.find(([re]) => re.test(event.type))?.[1] ?? "";
  last = { ...row(family, event.type, describe(event), event), key };
}

export function logRunInput(input) {
  runs += 1;
  const what = input.resume ? "resume" : `${input.messages.length} messages`;
  row("input", `↑ Run ${runs}: RunAgentInput`, `${what} + state + ${input.tools.length} tools`, input);
  last = null;
}

export function logLocal(state) {
  row("local", "You edited the state", "sent with the next run", state);
  last = null;
}

export function clearLog() {
  list.replaceChildren();
  runs = 0;
  last = null;
}
