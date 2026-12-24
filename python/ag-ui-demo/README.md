# AG-UI demo: a trip planner you share with an agent

[AG-UI](https://docs.ag-ui.com) (Agent-User Interaction Protocol) is an open
standard for the connection between an agent and the app its user is looking at.
The app sends one JSON message, `RunAgentInput`. The agent answers with a stream
of typed events: text, tool calls, state changes, progress, questions.

It standardises the *conversation*, not the look. It is neither an agent
framework nor a UI library.

| Protocol | Connects | Question it answers |
| --- | --- | --- |
| MCP | agent ↔ tools and data | What can the agent use? |
| A2A | agent ↔ agent | Who can it delegate to? |
| **AG-UI** | **agent ↔ user's app** | **How do the user and the agent work together, live?** |
| A2UI | (a payload, not a connection) | What should this piece of UI look like? |

So this demo and [`../a2ui-demo`](../a2ui-demo) complement each other: A2UI
messages can travel inside an AG-UI stream.

## Run it

```bash
cd python/ag-ui-demo
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python server.py  # http://127.0.0.1:8766
```

No API key is needed: a scripted brain drives the agent. For a real model, copy
`.env.example` to `.env`, add an OpenRouter key and restart. The Brain menu then
switches between the two, and nothing else in the app changes.

## Guided tour

Keep the Events panel on the right in view. Click a row to see its JSON.

| Do this | Watch for | What it shows |
| --- | --- | --- |
| Send "Plan a 3-day trip to Lisbon" | `STATE_DELTA` rows while the board fills | **Shared state.** The agent sends small JSON Patches, not the whole board. |
| Look at the search box in the chat | `ACTIVITY_SNAPSHOT`, `ACTIVITY_DELTA` | **Activities.** Progress widgets that never go back to the model. |
| Pick a hotel | `RUN_FINISHED` "frontend call pending", then Run 2 | **Frontend tools.** The agent called a function that lives in your browser. |
| Add your own plan, set the budget to 300, send "Make it fit the budget" | "You edited the state", then the next `RunAgentInput` | **State goes both ways.** The agent sees your edit and leaves your item alone. |
| Send "Book it", change the name, approve | `RUN_FINISHED` "interrupt", then a run with `resume` | **Interrupts.** The run ends with a question, and the answer starts a new run. |
| Send "Switch to dark mode" | `TOOL_CALL_START set_theme` | A frontend tool that needs no user input. |
| Press Stop during a run | The stream just ends | **Cancellation.** What had arrived is kept. |

The same agent works without this frontend. This is the whole integration:

```bash
curl -N localhost:8766/agent -H 'content-type: application/json' -d '{"threadId":"t1","runId":"r1","messages":[{"id":"1","role":"user","content":"Plan a weekend in Kyoto"}]}'
```

## How it works

```
 browser                                             server
 app.js ── renders messages + state                  agent.py ── Run.events()
   │                                                    │   ▲
 HttpAgent (@ag-ui/client) ──── RunAgentInput ────▶     │   │ neutral pieces
   verifies and applies   ◀──── SSE: typed events ───   │   brains.py (script or LLM)
   events                                               ▼
                                                     trip.py (tools, knows no AG-UI)
```

One run, from request to finish:

```
↑ RunAgentInput {messages, state, tools, context, resume?}
↓ RUN_STARTED
↓   STEP_STARTED model → REASONING_* → TEXT_MESSAGE_* → TOOL_CALL_START/ARGS/END
↓   STEP_STARTED tools → ACTIVITY_* → STATE_DELTA → TOOL_CALL_RESULT
↓   … repeat …
↓ RUN_FINISHED {outcome: success | interrupt}
```

There is no channel into a running run. Anything the agent needs from outside
ends the run, and the reply arrives with the next one. It happens in two ways:

| | Frontend tool (`choose_hotel`) | Interrupt (`book_trip`) |
| --- | --- | --- |
| Who executes the tool | the app | the agent, after approval |
| The run ends with | `success` + `pendingToolCallIds` | `interrupt` + `interrupts[]` |
| The answer travels as | a `tool` message | a `resume` entry |
| Use it for | UI actions, choices, device data | approvals, risky side effects |

| File | What it does |
| --- | --- |
| `agent.py` | **Read this first.** Turns model output and tool effects into events. Handles resume and approval. |
| `static/app.js` | The app side: frontend tools, approval form, board. |
| `brains.py` | The scripted brain and the LLM brain, behind one interface. |
| `trip.py` | State shape, fake travel data, tools. |
| `server.py` | One endpoint, `POST /agent`. |
| `static/inspector.js` | The Events panel. |
| `static/vendor/ag-ui-client.js` | The official `@ag-ui/client` 1.0.7, bundled so that no build step is needed. Rebuild with `npm install && npm run vendor`. |

## Pros

- **Swap either side.** A frontend written once works with any agent that speaks
  AG-UI, and the other way round. Adapters exist for LangGraph, Google ADK, AWS
  Strands, Mastra and others.
- **The hard parts are already specified:** streaming tool arguments, state sync,
  pausing for approval, resuming, errors, cancellation. Teams that invent their
  own SSE format meet these one by one.
- **Human control is part of the protocol.** Approvals are typed and carry a
  schema, so the app can build the form (this one does).
- **More than chat.** Shared state lets the agent work in a document, board or form.
- **The server can be stateless.** History and state arrive with every run, so
  this server stores nothing.
- **Plain transport.** HTTP POST and SSE: works with curl and browser dev tools.

## Cons

- **More to learn than a text stream.** For a simple Q&A chatbot it is overhead.
- **No input during a run.** A user cannot steer a running agent, only stop it.
  Live voice needs something else.
- **No conflict handling for state.** Patches assume that both sides hold the same
  value. If you and the agent edit at once, a patch can hit the wrong place. This
  app locks the board during a run.
- **Requests grow.** The full history and state are sent on every run. Long
  threads need trimming or server-side storage.
- **The client is not trusted, yet it sends the history and state.** The protocol
  does not solve that for you (see below).
- **Young.** 1.0 changed things against 0.x, so expect adapters and tutorials at
  mixed versions. The reference browser client is 350 KB minified.
- **You still build the UI.** You get events, not components. CopilotKit, whose
  team started AG-UI, offers ready-made React ones.

## When to use it

**Good fit:** copilots inside an app, agents that edit something the user also
edits, long tasks with visible progress, actions that need approval, several
agent frameworks behind one frontend.

**Skip it:** plain text chat, background jobs with nobody watching, or one small
app where your framework's own streaming already does the job.

## What a real app must add

- **Do not trust the client.** Here the browser sends the state, so it could change
  a price, and it sends the history, so it could invent the booking call it
  approves. Keep proposals and prices on the server and check them on resume.
- **Make side effects idempotent.** A replayed approval with old state would book
  twice here. Store the interrupt id with the booking.
- Authentication, rate limits, and saved threads (a reload loses the trip).
- Real cancellation: Stop closes the connection. A side effect that is already
  running would need its own handling.

Not shown: subagents, multimodal messages, message snapshots, the protobuf
transport, capability discovery, and carrying A2UI inside AG-UI.
