// Glue: send prompts and actions to the server, read the SSE stream,
// feed each A2UI envelope into the renderer, and log everything in the inspector.

import { A2UIRenderer } from "./renderer.js";

const $ = (sel) => document.querySelector(sel);
const feed = $("#feed");
const log = $("#log");
const promptEl = $("#prompt");
const sendBtn = $("#send-btn");
const empty = $("#empty");

let sessionId = crypto.randomUUID();
let busy = false;

const renderer = new A2UIRenderer(feed, {
  onAction: (msg) => sendAction(msg),
  onWarn: (text) => logWarn(text),
  onChange: () => renderDataModels(),
});

// ------------------------------------------------------------ inspector

function messageKind(msg) {
  return Object.keys(msg).find((k) => k !== "version") ?? "?";
}

function summary(msg) {
  const kind = messageKind(msg);
  const body = msg[kind] ?? {};
  switch (kind) {
    case "createSurface":
      return body.surfaceId;
    case "updateComponents":
      return `${body.surfaceId}: ${(body.components ?? []).map((c) => c.id).join(", ")}`;
    case "updateDataModel":
      return `${body.surfaceId} ${body.path ?? "/"}`;
    case "deleteSurface":
      return body.surfaceId;
    case "action":
      return `${body.name} from ${body.sourceComponentId}`;
    default:
      return "";
  }
}

function logMessage(msg, direction) {
  const li = document.createElement("li");
  const details = document.createElement("details");
  const sum = document.createElement("summary");
  const dir = document.createElement("span");
  dir.className = `dir ${direction}`;
  dir.textContent = direction === "in" ? "↓" : "↑";
  dir.title = direction === "in" ? "agent → renderer" : "renderer → agent";
  const kind = document.createElement("span");
  kind.className = "kind";
  kind.textContent = messageKind(msg);
  const meta = document.createElement("span");
  meta.className = "meta";
  meta.textContent = summary(msg);
  sum.append(dir, kind, meta);
  const pre = document.createElement("pre");
  pre.textContent = JSON.stringify(msg, null, 2);
  details.append(sum, pre);
  li.append(details);
  log.append(li);
  li.scrollIntoView({ block: "nearest" });
}

function logWarn(text) {
  const li = document.createElement("li");
  li.className = "warn";
  li.textContent = `⚠ ${text}`;
  log.append(li);
}

function logTurn(text) {
  const li = document.createElement("li");
  li.className = "turn";
  li.textContent = text;
  log.append(li);
}

function renderDataModels() {
  const box = $("#datamodels");
  box.replaceChildren();
  if (renderer.surfaces.size === 0) {
    box.textContent = "No surfaces yet.";
    return;
  }
  for (const s of renderer.surfaces.values()) {
    const h = document.createElement("h3");
    h.textContent = s.id;
    const pre = document.createElement("pre");
    pre.textContent = JSON.stringify(s.data, null, 2);
    box.append(h, pre);
  }
}

for (const tab of document.querySelectorAll(".insp-tabs button")) {
  tab.onclick = () => {
    for (const t of document.querySelectorAll(".insp-tabs button")) {
      t.setAttribute("aria-selected", String(t === tab));
    }
    $("#tab-stream").hidden = tab.dataset.tab !== "stream";
    $("#tab-data").hidden = tab.dataset.tab !== "data";
    renderDataModels();
  };
}

// ------------------------------------------------------------ feed

function addBubble(text, cls = "") {
  empty.hidden = true;
  const div = document.createElement("div");
  div.className = `bubble ${cls}`;
  div.textContent = text;
  feed.append(div);
  div.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function addNotice(text, cls = "") {
  const div = document.createElement("div");
  div.className = `notice ${cls}`;
  div.textContent = text;
  feed.append(div);
  return div;
}

function setBusy(on) {
  busy = on;
  sendBtn.disabled = on;
  sendBtn.textContent = on ? "Working…" : "Send";
}

// ------------------------------------------------------------ transport (SSE over fetch)

async function stream(url, body) {
  setBusy(true);
  const thinking = addNotice("Agent is building UI", "thinking");
  let count = 0;
  let failed = false;
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += value;
      let cut;
      while ((cut = buf.indexOf("\n\n")) !== -1) {
        const raw = buf.slice(0, cut);
        buf = buf.slice(cut + 2);
        const event = raw.match(/^event: (.*)$/m)?.[1];
        const data = raw.match(/^data: (.*)$/m)?.[1];
        if (!event || data == null) continue;
        const payload = JSON.parse(data);
        if (event === "a2ui") {
          count++;
          logMessage(payload, "in");
          renderer.process(payload);
        } else if (event === "error") {
          failed = true;
          addNotice(payload.message, "error");
          logWarn(payload.message);
        }
      }
    }
  } catch (err) {
    failed = true;
    addNotice(String(err), "error");
  } finally {
    thinking.remove();
    if (count === 0 && !failed) addNotice("The agent sent no A2UI messages.", "error");
    setBusy(false);
  }
}

async function sendPrompt(text) {
  if (busy || !text.trim()) return;
  addBubble(text);
  logTurn(`— prompt: ${text}`);
  await stream("/api/chat", { sessionId, text });
}

async function sendAction(msg) {
  logMessage(msg, "out");
  if (busy) {
    logWarn("agent busy; action not sent");
    return;
  }
  addBubble(`⚡ ${msg.action.name}`, "action");
  logTurn(`— action: ${msg.action.name}`);
  await stream("/api/action", { sessionId, message: msg });
}

// ------------------------------------------------------------ offline replay

async function replaySample() {
  if (busy) return;
  setBusy(true);
  try {
    const text = await (await fetch("/static/samples/booking.jsonl")).text();
    addBubble("(replay) A table booking form", "action");
    logTurn("— replay: samples/booking.jsonl");
    for (const line of text.split("\n")) {
      if (!line.trim()) continue;
      const msg = JSON.parse(line);
      logMessage(msg, "in");
      renderer.process(msg);
      await new Promise((r) => setTimeout(r, 350)); // simulate streaming
    }
  } finally {
    setBusy(false);
  }
}

// ------------------------------------------------------------ wiring

$("#composer").onsubmit = (e) => {
  e.preventDefault();
  const text = promptEl.value;
  promptEl.value = "";
  promptEl.style.height = "";
  sendPrompt(text);
};

promptEl.onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    $("#composer").requestSubmit();
  }
};
promptEl.oninput = () => {
  promptEl.style.height = "auto";
  promptEl.style.height = `${promptEl.scrollHeight}px`;
};

for (const b of document.querySelectorAll("#suggestions button")) {
  b.onclick = () => sendPrompt(b.textContent);
}

$("#replay-btn").onclick = replaySample;

$("#reset-btn").onclick = async () => {
  await fetch("/api/reset", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sessionId }),
  });
  sessionId = crypto.randomUUID();
  renderer.reset();
  feed.replaceChildren(empty);
  empty.hidden = false;
  log.replaceChildren();
  renderDataModels();
};

fetch("/api/config")
  .then((r) => r.json())
  .then((cfg) => {
    const badge = $("#model-badge");
    badge.textContent = `A2UI v${cfg.version} · ${cfg.model}`;
    if (!cfg.hasKey) {
      badge.textContent += " · no API key";
      badge.classList.add("warn");
      badge.title = "Set OPENROUTER_API_KEY in .env. Replay sample still works.";
    }
  });

renderDataModels();
