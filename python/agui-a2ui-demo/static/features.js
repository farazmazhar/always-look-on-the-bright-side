// Every protocol feature this app uses, explained once. Badges on the page and
// cards in the "What just happened" panel both read from here.
//   by: "agui" | "a2ui" | "both"

export const PROTOCOLS = { agui: "AG-UI", a2ui: "A2UI", both: "AG-UI + A2UI" };

export const FEATURES = {
  // ------------------------------------------------------------------ AG-UI
  runInput: {
    by: "agui", name: "Run input",
    what: "The one message an app sends to an agent: all messages, the shared state, the tools the browser offers, and context.",
    why: "The server stores nothing between runs. Because everything arrives each time, any server can continue any conversation.",
    code: "static/lesson-agui.js, run()",
  },
  forwardedProps: {
    by: "agui", name: "Forwarded props",
    what: "An open field in the run input for things the protocol does not define.",
    why: "Your model choice travels here. AG-UI has no idea what a model is, and does not need to.",
    code: "server.py, agent()",
  },
  run: {
    by: "agui", name: "Run lifecycle",
    what: "Each run opens with RUN_STARTED and closes with RUN_FINISHED or RUN_ERROR. The finish also says how it ended.",
    why: "The app knows exactly when to lock the inputs, show Stop, and unlock again. A plain text stream just goes quiet.",
    code: "agent.py, Run.events()",
  },
  reasoning: {
    by: "agui", name: "Reasoning",
    what: "The model's thinking, streamed separately from its answer.",
    why: "The app can fold it away. If it were mixed into the text, you could not tell the two apart.",
    code: "agent.py, _model_turn()",
  },
  text: {
    by: "agui", name: "Streamed text",
    what: "A message arrives as start, many small content pieces, and end.",
    why: "You can read along while the model writes. The message id tells the app which bubble each piece belongs to.",
    code: "agent.py, _model_turn()",
  },
  backendTool: {
    by: "agui", name: "Backend tool call",
    what: "The agent runs a function on the server. The app sees its name, its arguments as they are written, and its result.",
    why: "You can see what the agent did, not only what it says it did.",
    code: "agent.py, _run_tool()",
  },
  frontendTool: {
    by: "agui", name: "Frontend tool",
    what: "A function that lives in the browser. The app advertises it, the agent calls it, the browser runs it.",
    why: "Only the browser can change its own theme. The run ends with the call pending, the browser runs it, and a new run carries the result back.",
    code: "static/lesson-agui.js, frontendTools",
  },
  state: {
    by: "agui", name: "Shared state",
    what: "One JSON object that the app and the agent both hold. The agent changes it with small JSON Patches.",
    why: "The party panel is ordinary app code that draws this object. The agent never touches the panel, only the data.",
    code: "agent.py, _execute() and static/lesson-agui.js, renderParty()",
  },
  stateEdit: {
    by: "agui", name: "Shared state, your edit",
    what: "You changed the same object the agent changes. Nothing is sent yet: it goes along with the next run.",
    why: "The agent always works with what you see, so you do not have to describe your edit in words.",
    code: "static/lesson-agui.js, editState()",
  },
  interrupt: {
    by: "agui", name: "Interrupt",
    what: "The run ends with a question. The tool that asked is not executed.",
    why: "Ordering costs money. The app draws this question itself, so the model can not restyle it, reword the buttons, or skip it.",
    code: "agent.py, _waiting_for_approval()",
  },
  resume: {
    by: "agui", name: "Resume",
    what: "A new run that carries your answer to an interrupt.",
    why: "There is no channel into a run that already ended. The interrupt's id connects your answer to the waiting tool call.",
    code: "agent.py, _apply_resume()",
  },

  // ------------------------------------------------------------------- A2UI
  request: {
    by: "a2ui", name: "Not part of A2UI: the request",
    what: "A2UI describes UI and actions. It leaves the transport open, so this app made up its own POST /a2ui.",
    why: "Compare lesson 1. History, errors, stopping and progress are all things this app has to invent here, and AG-UI already defines.",
    code: "server.py, plain_a2ui()",
  },
  surface: {
    by: "a2ui", name: "Surface",
    what: "createSurface opens one independent piece of UI, names its component catalog, and can bring its first data.",
    why: "The id lets the agent change or remove this UI later without touching any other.",
    code: "static/a2ui-renderer.js, #createSurface()",
  },
  components: {
    by: "a2ui", name: "Components from a catalog",
    what: "updateComponents sends a flat list of components that point to each other by id.",
    why: "It is data, not code: the agent can only name components this app already has, and the app decides how they look. A flat list also lets UI appear piece by piece.",
    code: "static/a2ui-renderer.js, #updateComponents()",
  },
  dataModel: {
    by: "a2ui", name: "Data model update",
    what: "updateDataModel changes one value in the surface's own data.",
    why: "Everything bound to that value updates, and no component has to be sent again.",
    code: "static/a2ui-renderer.js, #updateDataModel()",
  },
  binding: {
    by: "a2ui", name: "Data binding",
    what: "{\"@path\": \"/form/name\"} means: use whatever is at this place in the data model.",
    why: "Structure and data stay apart, so either one can change alone.",
    code: "static/a2ui-renderer.js, resolve()",
  },
  twoWay: {
    by: "a2ui", name: "Two-way binding",
    what: "An input writes what you enter straight into the data model.",
    why: "Text that is bound to the same path follows at once. No request is sent and no model is asked.",
    code: "static/a2ui-renderer.js, #write()",
  },
  template: {
    by: "a2ui", name: "List template",
    what: "One component description, repeated for every item of an array.",
    why: "The model describes a row once instead of ten times. That is faster, cheaper, and leaves less room for mistakes.",
    code: "static/a2ui-renderer.js, #renderChildren()",
  },
  functions: {
    by: "a2ui", name: "Function call",
    what: "{\"@call\": \"formatString\"} asks the app to run one of the functions in its catalog.",
    why: "The agent gets live, formatted text without ever sending code.",
    code: "static/a2ui-renderer.js, FUNCTIONS",
  },
  checks: {
    by: "a2ui", name: "Checks",
    what: "Rules attached to an input or button, with a message for when they fail.",
    why: "The form validates while you type, in the browser. A button whose check fails stays disabled.",
    code: "static/a2ui-renderer.js, #failedChecks()",
  },
  action: {
    by: "a2ui", name: "Action",
    what: "The button names an event and the values to send with it. The bindings are filled in when you press it.",
    why: "The agent receives clean, structured data such as {\"guests\": 6}, not a sentence it has to interpret.",
    code: "static/a2ui-renderer.js, #dispatch()",
  },

  // ---------------------------------------------------------------- together
  uiTool: {
    by: "both", name: "Drawing UI is a tool call",
    what: "The agent gets a tool named render_a2ui. Its arguments are A2UI.",
    why: "The model can now mix text, tools and UI in one answer. For AG-UI it is a tool call like any other.",
    code: "agent.py, UI_TOOLS",
  },
  carrier: {
    by: "both", name: "A2UI travels as an activity",
    what: "An AG-UI activity of type a2ui-surface holds the list of A2UI messages. Each delta appends to that list.",
    why: "AG-UI delivers, A2UI describes. Neither has to know the other: AG-UI sees some JSON, and the renderer never sees an AG-UI event.",
    code: "agent.py, _carry() and static/lesson-agui.js, SurfaceView",
  },
  actionBack: {
    by: "both", name: "A2UI action starts an AG-UI run",
    what: "The button press rides to the agent in forwardedProps.a2uiAction.",
    why: "A2UI says what was pressed. AG-UI brings it to the agent, along with the history and the shared state.",
    code: "static/lesson-agui.js, onAction and agent.py, _user_action()",
  },
  actionEcho: {
    by: "both", name: "The press is written into the thread",
    what: "The agent sends the action back as a user message.",
    why: "Forwarded props last for one run. As a message, the press stays in the history, so later runs know about it.",
    code: "agent.py, _user_action()",
  },
  twoModels: {
    by: "both", name: "Shared state or data model?",
    what: "The party is AG-UI shared state: it belongs to the app and outlives any surface. What you type into a form is A2UI data: it belongs to that surface.",
    why: "Form input stays local until you press a button. The agent then moves what matters into the shared state.",
    code: "agent.py, _execute() next to _ui_tool()",
  },
};
