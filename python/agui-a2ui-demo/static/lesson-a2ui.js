// Lesson 2: A2UI without AG-UI. The server streams one A2UI message per line and the
// renderer shows them. The protocol does not cover conversation, so history, errors
// and stopping are this file's own invention.
import { A2UIRenderer } from "./a2ui-renderer.js";
import { badge, el, log, note, noteA2UI, section, surfaceLegend } from "./explain.js";

export function createA2uiLesson({ feed, getModel, onBusy }) {
  const history = []; // {role, content}: our own format
  let running = null; // AbortController
  let disposed = false;

  const renderer = new A2UIRenderer(feed, {
    onAction: (msg) => {
      if (running) return;
      section(`You pressed “${msg.action.name}”`);
      note("action", `“${msg.action.name}” was filled in with the current values.`, msg);
      log("up", "↑ A2UI action", msg);
      feed.append(el("div", { className: "msg pressed" },
        el("span", {}, "You pressed ", el("code", { textContent: msg.action.name })), badge("action")));
      ask(`ACTION: ${JSON.stringify(msg.action)}`);
    },
    onWrite: (path, value) => note("twoWay", `You set ${path} to ${JSON.stringify(value)}. Nothing was sent.`, { path, value }),
    onChange: () => legend.update(),
  });
  const legend = surfaceLegend(renderer);

  function show(msg) {
    const created = msg.createSurface?.surfaceId;
    // Models sometimes create a surface twice, which the spec forbids.
    if (created && renderer.surfaces.has(created)) {
      renderer.process({ version: "1.0", deleteSurface: { surfaceId: created } });
    }
    noteA2UI(msg);
    renderer.process(msg);
    if (created) {
      const surface = renderer.surfaces.get(created).el;
      surface.classList.add("drawn", "a2ui");
      surface.prepend(el("div", { className: "drawn-by" }, "Drawn by the agent", badge("surface", "A2UI surface")));
      feed.append(legend.row);
    }
    feed.scrollTop = feed.scrollHeight;
  }

  async function ask(content) {
    history.push({ role: "user", content });
    const body = { model: getModel(), messages: history };
    note("request", "The app posts to its own endpoint, in its own format.", body);
    log("up", "↑ POST /a2ui", body);
    const controller = (running = new AbortController());
    setBusy(true);
    const lines = [];
    try {
      const reply = await fetch("/a2ui", {
        method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify(body), signal: controller.signal,
      });
      if (!reply.ok) throw new Error((await reply.json()).detail ?? `HTTP ${reply.status}`);
      const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done || disposed) break;
        buffer += value;
        const parts = buffer.split("\n");
        buffer = parts.pop();
        for (const line of parts.filter(Boolean)) {
          const msg = JSON.parse(line);
          if (msg.appError) throw new Error(msg.appError);
          lines.push(line);
          log("a2ui", Object.keys(msg).find((k) => k !== "version"), msg);
          show(msg);
        }
      }
      if (!lines.length && !disposed) notice("The model did not send any A2UI. Try again or pick another model.", true);
    } catch (error) {
      if (!disposed) {
        if (error.name === "AbortError") notice("Stopped. What arrived so far is kept.");
        else notice(error.message, true);
      }
    }
    if (lines.length) history.push({ role: "assistant", content: lines.join("\n") });
    running = null;
    if (!disposed) setBusy(false);
  }

  function notice(text, isError = false) {
    feed.append(el("p", { className: `notice${isError ? " error" : ""}`, textContent: text }));
    feed.scrollTop = feed.scrollHeight;
  }

  function setBusy(busy) {
    feed.classList.toggle("busy", busy);
    onBusy(busy);
  }

  return {
    send(text) {
      if (running) return;
      section(`You wrote “${text}”`);
      feed.append(el("div", { className: "msg user", textContent: text }));
      ask(text);
    },
    stop() { running?.abort(); },
    dispose() { disposed = true; running?.abort(); },
  };
}
