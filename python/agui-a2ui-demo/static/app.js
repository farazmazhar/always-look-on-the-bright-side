// The shell around the lessons: tabs, sign-in, model picker, composer.
import { clear, el } from "./explain.js";
import { createAguiLesson } from "./lesson-agui.js";
import { createA2uiLesson } from "./lesson-a2ui.js";

const $ = (id) => document.getElementById(id);
const SCRIPTED = "scripted";

const LESSONS = {
  agui: {
    intro: "AG-UI is the connection between an agent and an app. It streams what the agent says and does, but every element you see is drawn by this app's own code.",
    steps: [
      { say: "Plan a vegetarian menu" },
      { do: "Remove a dish or change the guests yourself" },
      { say: "Switch to dark mode" },
      { say: "Order the groceries" },
    ],
  },
  a2ui: {
    intro: "A2UI is a description of user interface. The agent sends JSON that says which components to show, and this app draws them. There is no chat protocol here, only UI.",
    steps: [
      { say: "An RSVP form for my dinner party" },
      { do: "Type a name and watch the line below follow" },
      { do: "Press the main button" },
    ],
  },
  both: {
    intro: "Together, AG-UI delivers and A2UI describes. The agent draws forms and lists inside the conversation, your presses start new runs, and the party panel stays in sync.",
    steps: [
      { say: "Help me plan a dinner party" },
      { do: "Fill in the form and press its button" },
      { do: "Add dishes and watch the party panel" },
      { say: "Order the groceries" },
    ],
  },
};

let current = null; // the running lesson
let lessonKey = "both";
let signedIn = false;
let models = [];
let defaultModel = "";
let chosen = localStorage.getItem("model"); // null = the default

const model = () => (signedIn ? chosen ?? defaultModel : SCRIPTED);

// ---------------------------------------------------------------- lessons

function openLesson(key) {
  lessonKey = key;
  current?.dispose();
  clear();
  $("feed").replaceChildren();
  $("dock").replaceChildren();
  $("party").replaceChildren();
  $("party").hidden = key === "a2ui";
  for (const tab of document.querySelectorAll("[data-lesson]")) {
    tab.setAttribute("aria-selected", String(tab.dataset.lesson === key));
  }
  const { intro, steps } = LESSONS[key];
  $("intro").textContent = intro;
  $("steps").replaceChildren(...steps.map((s) => el("li", {}, s.say
    ? el("button", { type: "button", className: "say", textContent: s.say, onclick: () => current.send(s.say) })
    : s.do)));
  const common = { feed: $("feed"), getModel: model, onBusy: setBusy };
  current = key === "a2ui"
    ? createA2uiLesson(common)
    : createAguiLesson({ ...common, party: $("party"), dock: $("dock"), withUi: key === "both" });
  setBusy(false);
}

function setBusy(busy) {
  $("send").hidden = busy;
  $("stop").hidden = !busy;
  $("model").disabled = busy;
  document.querySelectorAll(".say").forEach((b) => (b.disabled = busy));
}

$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = $("prompt").value.trim();
  if (!text || $("send").hidden) return;
  $("prompt").value = "";
  current.send(text);
});
$("stop").addEventListener("click", () => current.stop());
$("restart").addEventListener("click", () => openLesson(lessonKey));
for (const tab of document.querySelectorAll("[data-lesson]")) {
  tab.addEventListener("click", () => openLesson(tab.dataset.lesson));
}

// ---------------------------------------------------------------- account

function showAccount(me) {
  signedIn = me.signedIn;
  const left = typeof me.creditLeft === "number" ? `$${me.creditLeft.toFixed(2)} left on this key` : "Signed in";
  $("account").replaceChildren(...(signedIn
    ? [
        el("a", { href: me.keyUrl, target: "_blank", rel: "noopener", textContent: left, title: "Manage or delete this key at OpenRouter" }),
        el("button", { type: "button", textContent: "Sign out", onclick: signOut }),
      ]
    : [el("a", { href: "/auth/login", className: "primary", textContent: "Sign in with OpenRouter" })]));
  showModel();
}

async function signOut() {
  await fetch("/auth/logout", { method: "POST" });
  showAccount({ signedIn: false });
}

// ----------------------------------------------------------------- models

function showModel() {
  const id = model();
  $("model").textContent = id === SCRIPTED ? "Scripted agent" : models.find((m) => m.id === id)?.name ?? id;
}

function listModels() {
  const words = $("model-search").value.toLowerCase().split(/\s+/).filter(Boolean);
  const option = (id, name, detail) => el("button", {
    type: "button", className: "option", ariaPressed: String(id === model()),
    disabled: id !== SCRIPTED && !signedIn,
    onclick: () => {
      chosen = id;
      localStorage.setItem("model", id);
      showModel();
      $("models").close();
    },
  }, el("strong", { textContent: name }), el("small", { textContent: detail }));
  const price = (n) => (n < 0 ? "varies" : `$${+n.toFixed(3)}`);
  const found = models
    .filter((m) => words.every((w) => `${m.id} ${m.name}`.toLowerCase().includes(w)))
    .sort((a, b) => (b.id === defaultModel) - (a.id === defaultModel));
  $("model-list").replaceChildren(
    ...(words.length ? [] : [option(SCRIPTED, "Scripted agent", "Fixed answers, no model, free. Good for a first look.")]),
    ...found.map((m) => option(m.id, m.name,
      `${m.id}${m.id === defaultModel ? " (default)" : ""}, ${price(m.in)} in and ${price(m.out)} out per million tokens`)),
    ...(found.length ? [] : [el("p", { className: "hint", textContent: models.length ? "No model matches." : "The model list could not be loaded." })]));
}

$("model").addEventListener("click", () => {
  $("model-search").value = "";
  $("model-note").hidden = signedIn;
  listModels();
  $("models").showModal();
});
$("model-search").addEventListener("input", listModels);
$("models").addEventListener("click", (e) => { if (e.target === $("models")) $("models").close(); });
$("model-close").addEventListener("click", () => $("models").close());

// ------------------------------------------------------------------ start

const loginFailed = new URLSearchParams(location.search).get("login") === "failed";
if (loginFailed) history.replaceState(null, "", "/");
openLesson("agui");
const [me, list] = await Promise.all(["/api/me", "/api/models"].map((u) => fetch(u).then((r) => r.json())));
models = list.models;
defaultModel = list.default;
if (!models.some((m) => m.id === defaultModel)) models.unshift({ id: defaultModel, name: defaultModel, in: -1, out: -1 });
showAccount(me);
if (loginFailed || me.expired) {
  $("feed").append(el("p", {
    className: "notice error",
    textContent: loginFailed ? "Sign-in did not complete. Please try again." : "Your OpenRouter key expired or was deleted. Please sign in again.",
  }));
}
