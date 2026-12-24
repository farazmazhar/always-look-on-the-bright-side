# A2UI demo

A small, complete [A2UI](https://a2ui.org) (Agent-to-User Interface) playground:
an LLM on OpenRouter answers **only** with A2UI v1.0 messages, and a hand-written
renderer in the browser turns them into a real, interactive UI.

```
 you ──prompt──▶ server.py ──▶ agent.py ──▶ OpenRouter LLM
                    ▲                           │ JSON Lines (A2UI envelopes)
                    │                           ▼
   action ◀── renderer.js ◀──── SSE ◀──── parse + repair each line
```

## The idea in one paragraph

The agent does not send HTML or code. It sends declarative JSON: *"there is a
surface `booking`; its `root` is a Card whose child is a Column with these
children; this TextField is bound to `/form/name`"*. The client owns the
component implementations and the styling, so the UI is safe (no code
execution), native to the app, and can stream in piece by piece. When the user
presses a button, the renderer sends an `action` back with the resolved data.

## Run it

```bash
cd python/a2ui-demo
python -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # then put your OpenRouter key in .env
.venv/bin/python server.py  # http://127.0.0.1:8765
```

No key yet? Press **Replay sample** in the page. It plays
`static/samples/booking.jsonl` through the same renderer with no LLM call.

Change the model with `OPENROUTER_MODEL` in `.env` (any OpenRouter model id).
The default, `anthropic/claude-haiku-5.5`, is cheap and good at strict JSON.

## Files

| File | What it does |
| --- | --- |
| `agent.py` | System prompt (protocol rules + component catalog + example), streaming OpenRouter call, line-by-line parsing and light repair, surface bookkeeping. |
| `server.py` | FastAPI. `/api/chat` and `/api/action` stream A2UI envelopes as SSE events. Keeps one chat history per browser session in memory. |
| `static/renderer.js` | The A2UI renderer: message processing, JSON Pointer data model, `@path` bindings, templates, functions, `@checks`, and all 18 basic-catalog components. No framework. |
| `static/app.js` | Glue: reads the SSE stream, feeds the renderer, sends actions, and fills the inspector. |
| `static/styles.css` | The look. Everything under "A2UI components" styles renderer output: same JSON, different app = different look. |
| `static/samples/booking.jsonl` | A hand-written stream that uses most features. Good to read first. |

## The protocol, as used here (v1.0)

Every message is one JSON object with `"version": "1.0"` and one message key.

**Agent → renderer**

```jsonc
{"version":"1.0","createSurface":{"surfaceId":"booking","dataModel":{"form":{"name":""}}}}
{"version":"1.0","updateComponents":{"surfaceId":"booking","components":[
  {"id":"root","component":"Card","child":"body"},
  {"id":"body","component":"Column","children":["name_field","book_btn"]}]}}
{"version":"1.0","updateDataModel":{"surfaceId":"booking","path":"/form/name","value":"Ada"}}
{"version":"1.0","deleteSurface":{"surfaceId":"booking"}}
```

- Components are a **flat list** linked by id. The surface shows the one with id `root`.
  Children can arrive later; the renderer shows a shimmer placeholder until they do.
- Values can be literals, bindings `{"@path": "/form/name"}`, or function calls
  `{"@call": "formatString", "args": {"value": "Hello ${/form/name}"}}`.
- `children` can be a template `{"path": "/dishes", "componentId": "dish_row"}`.
  Inside it, paths without a leading `/` are relative to the current item.
- Inputs are two-way bound: typing writes into the data model, and everything
  bound to that path updates.
- `@checks` validate inputs. A Button whose checks fail is disabled.

**Renderer → agent** (when a Button is pressed)

```json
{"version":"1.0","action":{"name":"book_table","surfaceId":"booking",
 "sourceComponentId":"book_btn","timestamp":"2026-11-22T09:33:15.786Z",
 "context":{"name":"Ada","guests":2}}}
```

The server forwards it to the LLM as `ACTION: {...}`. The LLM answers with more
A2UI: usually a data model update or a new confirmation surface.

## Things to try

1. Press **Replay sample**. Open the inspector entries to see each message.
   Switch to **Data model** and type in the form: the model changes live, and
   the button label (`formatString`) and disabled state (`@checks`) follow it.
2. Ask: *"A table booking form for an Italian restaurant"*. Fill it in and press
   the main button: watch the `↑ action` go out and the agent's reply come in.
3. Ask for a follow-up change: *"add a field for a phone number"*. The agent
   should send `updateComponents` for the existing surface instead of a new one.
4. Edit `styles.css` (for example `--accent` or `.a2ui-Card`) and reload: the
   same agent output now looks different. That separation is the point of A2UI.

## Notes and limits

- The renderer also accepts `h1`–`h5` as Text variants. The v1.0 basic catalog
  lists only `body` and `caption`; headings are a small extension here because
  they make generated UIs much easier to read.
- Not implemented: `callRendererFunction` / `callAgentFunction`, custom
  catalogs, the A2A / AG-UI transports. The transport here is plain SSE plus
  POST for actions, which the spec allows.
- The server stores chat history in memory. Restarting it forgets everything.
- `agent.py` repairs small model slips (code fences, a missing `version`,
  trailing commas, re-creating an existing surface) and drops lines it cannot
  parse. Malformed output shows up as a missing piece, not a crash.
