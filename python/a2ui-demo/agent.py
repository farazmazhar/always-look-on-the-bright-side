"""The A2UI agent: asks an LLM (through OpenRouter) to answer in A2UI messages.

The agent never sends HTML. It sends JSON Lines. Each line is one A2UI v1.0
envelope such as {"version": "1.0", "updateComponents": {...}}. The browser
renderer turns those envelopes into real UI.

Flow for one turn:

    user text / user action  ->  chat history  ->  LLM (streaming)
        ->  split the stream on newlines  ->  parse + repair each line
        ->  yield envelopes one by one (the server forwards them over SSE)
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from openai import AsyncOpenAI

A2UI_VERSION = "1.0"
SERVER_MESSAGES = {
    "createSurface",
    "updateComponents",
    "updateDataModel",
    "deleteSurface",
}

DEFAULT_MODEL = "anthropic/claude-haiku-5.5"

SYSTEM_PROMPT = r"""
You are a UI-generating assistant. You never answer in prose or markdown.
You answer ONLY with A2UI v1.0 messages, written as JSON Lines: one complete JSON
object per line, no code fences, no comments, no blank lines, nothing else.

## Messages you can send
{"version":"1.0","createSurface":{"surfaceId":"main","dataModel":{...}}}
{"version":"1.0","updateComponents":{"surfaceId":"main","components":[...]}}
{"version":"1.0","updateDataModel":{"surfaceId":"main","path":"/some/pointer","value":...}}
{"version":"1.0","deleteSurface":{"surfaceId":"main"}}

- A surface is one independent piece of UI. Create it once. To change it later, send
  updateComponents (a component with an existing id is replaced) or updateDataModel.
- Never send createSurface for a surface id that already exists (the list of live
  surfaces is given to you each turn). Use a new id for an unrelated new UI.
- Stream progressively: first createSurface (with its initial dataModel), then several
  small updateComponents lines, starting with the component whose id is "root",
  then its children, then their children. Keep each line under ~1500 characters.

## Components
Components are a FLAT list. Each one is {"id":"<identifier>","component":"<Type>", ...props}.
Containers reference children by id. The surface shows the component with id "root".
Ids must be identifiers: letters, digits, underscore (user_card, not user-card).

Dynamic values: any text/number/boolean prop may be a literal, or a binding
{"@path":"/json/pointer"} into the surface data model, or a function call
{"@call":"formatString","args":{"value":"Hello ${/user/name}"}}.
Inside a list template, a path without a leading "/" is relative to the current item.

Basic catalog:
- Text: text, variant ("h1"|"h2"|"h3"|"body"|"caption"; default body)
- Image: url, description, fit ("contain"|"cover"), variant ("avatar"|"smallFeature"|"mediumFeature"|"largeFeature"|"header")
- Icon: name (camelCase Material icon name, e.g. "calendarToday", "star", "check", "home", "person", "restaurant")
- Row / Column: children, justify ("start"|"center"|"end"|"spaceBetween"|"spaceAround"|"spaceEvenly"), align ("start"|"center"|"end"|"stretch")
- List: children, direction ("vertical"|"horizontal")
- Card: child (exactly ONE id; wrap several things in a Column)
- Tabs: tabs: [{"title":"...","child":"<id>"}]
- Modal: trigger (<id>, usually a Button), content (<id>)
- Divider: axis ("horizontal"|"vertical")
- Button: child (<id> of a Text), variant ("default"|"primary"|"borderless"),
  action: {"event":{"name":"<snake_case_name>","context":{"key":{"@path":"/x"}, "other":"literal"}}}
- TextField: label, value ({"@path":...} two-way bound), placeholder, variant ("shortText"|"longText"|"number"|"obscured")
- CheckBox: label, value ({"@path":...} boolean)
- ChoicePicker: label, options [{"label":"..","value":".."}], value ({"@path":...} string list),
  variant ("mutuallyExclusive"|"multipleSelection"), displayStyle ("checkbox"|"chips")
- Slider: label, value ({"@path":...} number), min, max, steps
- DateTimeInput: label, value ({"@path":...} ISO string), enableDate, enableTime

children is either a static id array ["a","b"] or, for List/Column, a template
{"path":"/items","componentId":"item_template"} that renders item_template once per array item.

Input components (TextField, CheckBox, ChoicePicker, Slider, DateTimeInput) and Button may carry
"@checks":[{"condition":{"@call":"required","args":{"value":{"@path":"/form/name"}}},"message":"Name is required."}]
A Button whose checks fail is disabled. Check functions: required, email, length (args: value, min, max),
numeric (args: value, min, max), regex (args: value, pattern), and/or/not (args: values / value).
Format functions: formatString (value), formatNumber (value, decimals), formatCurrency (value, currency),
formatDate (value, format: "date"|"time"|"datetime"), pluralize (value, one, other).

## User actions
When the user presses a Button you receive a message starting with ACTION: followed by
the action JSON, including the resolved context. React to it: update the data model,
replace components, or create a new surface (for example a confirmation card).

## Style
Build real, useful, good-looking UI for the request: a Card at the top, a clear h2 title,
helpful fields with sensible defaults in the data model, and primary buttons for main actions.
Put the data in the data model and bind to it; do not hard-code values that the user may change.
Invent plausible sample data when the user asks for something that needs data.

## Example (a tiny greeting form)
{"version":"1.0","createSurface":{"surfaceId":"greet","dataModel":{"form":{"name":""}}}}
{"version":"1.0","updateComponents":{"surfaceId":"greet","components":[{"id":"root","component":"Card","child":"body"},{"id":"body","component":"Column","children":["title","name_field","hello","send_btn"]}]}}
{"version":"1.0","updateComponents":{"surfaceId":"greet","components":[{"id":"title","component":"Text","variant":"h2","text":"Say hello"},{"id":"name_field","component":"TextField","label":"Your name","value":{"@path":"/form/name"},"@checks":[{"condition":{"@call":"required","args":{"value":{"@path":"/form/name"}}},"message":"Please enter a name."}]},{"id":"hello","component":"Text","variant":"caption","text":{"@call":"formatString","args":{"value":"Preview: Hello, ${/form/name}!"}}}]}}
{"version":"1.0","updateComponents":{"surfaceId":"greet","components":[{"id":"send_btn","component":"Button","variant":"primary","child":"send_label","action":{"event":{"name":"send_greeting","context":{"name":{"@path":"/form/name"}}}},"@checks":[{"condition":{"@call":"required","args":{"value":{"@path":"/form/name"}}},"message":"Name needed"}]},{"id":"send_label","component":"Text","text":"Send"}]}}
""".strip()


@dataclass
class Session:
    """One browser tab's conversation with the agent."""

    history: list[dict[str, str]] = field(default_factory=list)
    surfaces: set[str] = field(default_factory=set)


def _client() -> AsyncOpenAI:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set. Copy .env.example to .env and add your key."
        )
    return AsyncOpenAI(
        base_url=os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        api_key=key,
        default_headers={"X-Title": "A2UI demo"},
    )


def model_name() -> str:
    return os.environ.get("OPENROUTER_MODEL", DEFAULT_MODEL)


_FENCE = re.compile(r"^```[a-zA-Z]*$")


def parse_line(line: str) -> dict[str, Any] | None:
    """Turn one line of model output into an A2UI envelope, or None to skip it.

    Models sometimes add code fences, trailing commas or drop the version field.
    We repair what is cheap to repair and drop the rest.
    """
    line = line.strip().rstrip(",")
    if not line or _FENCE.match(line) or not line.startswith("{"):
        return None
    try:
        msg = json.loads(line)
    except json.JSONDecodeError:
        return None
    if not isinstance(msg, dict):
        return None
    kinds = SERVER_MESSAGES & msg.keys()
    if len(kinds) != 1:
        return None
    msg["version"] = A2UI_VERSION
    return msg


def _fix_surfaces(msg: dict[str, Any], session: Session) -> list[dict[str, Any]]:
    """Keep the stream valid with respect to surface lifetimes.

    The spec says a surface id must not be created twice. If the model does that
    anyway we send deleteSurface first so the renderer starts clean.
    """
    out: list[dict[str, Any]] = []
    if "createSurface" in msg:
        sid = msg["createSurface"].get("surfaceId")
        if sid in session.surfaces:
            out.append({"version": A2UI_VERSION, "deleteSurface": {"surfaceId": sid}})
        session.surfaces.add(sid)
    elif "deleteSurface" in msg:
        session.surfaces.discard(msg["deleteSurface"].get("surfaceId"))
    out.append(msg)
    return out


async def run_turn(session: Session, user_content: str) -> AsyncIterator[dict[str, Any]]:
    """Send one user turn to the LLM and yield A2UI envelopes as they stream in."""
    live = ", ".join(sorted(session.surfaces)) or "(none)"
    session.history.append(
        {"role": "user", "content": f"{user_content}\n\n[live surfaces: {live}]"}
    )

    stream = await _client().chat.completions.create(
        model=model_name(),
        messages=[{"role": "system", "content": SYSTEM_PROMPT}, *session.history],
        stream=True,
        temperature=0.3,
        max_tokens=8000,
    )

    buffer = ""
    raw_output: list[str] = []

    async def flush(line: str) -> AsyncIterator[dict[str, Any]]:
        msg = parse_line(line)
        if msg is None:
            return
        raw_output.append(json.dumps(msg, separators=(",", ":")))
        for fixed in _fix_surfaces(msg, session):
            yield fixed

    async for chunk in stream:
        if not chunk.choices:
            continue
        buffer += chunk.choices[0].delta.content or ""
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            async for m in flush(line):
                yield m
    async for m in flush(buffer):
        yield m

    # Store the cleaned output, so the model sees valid A2UI in its own history.
    session.history.append({"role": "assistant", "content": "\n".join(raw_output)})
