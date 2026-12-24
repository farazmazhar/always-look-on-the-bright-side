"""The A2UI part: JSON that describes UI. Knows nothing about AG-UI.

It holds the catalog text for the prompt, a checker, and two ways to get A2UI
out of a model:

    parse_line()      lesson 2: the model writes one A2UI message per line
    SurfaceStream     lesson 3: the model calls render_a2ui, and components are
                      picked out of the half-finished arguments as they stream
"""

from __future__ import annotations

import json
from typing import Any

VERSION = "1.0"
CATALOG_ID = "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"
MESSAGES = {"createSurface", "updateComponents", "updateDataModel", "deleteSurface"}
COMPONENTS = {
    "Text", "Image", "Icon", "Video", "AudioPlayer", "Row", "Column", "List", "Card", "Tabs",
    "Modal", "Divider", "Button", "TextField", "CheckBox", "ChoicePicker", "Slider", "DateTimeInput",
}

CATALOG_GUIDE = r"""
## A2UI components
Components are a FLAT list. Each is {"id":"<identifier>","component":"<Type>", ...props}.
Containers name their children by id. The component with id "root" is shown. Every id you
reference must exist. Ids use letters, digits and underscore.

A text, number or boolean prop is a literal, a binding {"@path":"/json/pointer"} into the
surface's data model, or a function call
{"@call":"formatString","args":{"value":"Hello ${/form/name}"}}.
Inside a template, a path without a leading "/" is relative to the current item.

- Text: text, variant ("h2"|"h3"|"body"|"caption")
- Icon: name (camelCase Material icon, e.g. "restaurant", "check", "schedule")
- Row / Column: children, justify ("start"|"center"|"end"|"spaceBetween"), align ("start"|"center"|"end"|"stretch")
- List: children, direction ("vertical"|"horizontal")
- Card: child (exactly ONE id; wrap several things in a Column)
- Tabs: tabs [{"title":"..","child":"<id>"}]
- Divider
- Button: child (<id> of a Text), variant ("default"|"primary"|"borderless"),
  action {"event":{"name":"snake_case","context":{"key":{"@path":"/x"}}}}
- TextField: label, value {"@path":..}, placeholder, variant ("shortText"|"longText"|"number")
- CheckBox: label, value {"@path":..}
- ChoicePicker: label, options [{"label":"..","value":".."}], value {"@path":..} (always a LIST of
  strings), variant ("mutuallyExclusive"|"multipleSelection"), displayStyle ("checkbox"|"chips")
- Slider: label, value {"@path":..}, min, max, steps (number of intervals, i.e. max - min)
- DateTimeInput: label, value {"@path":..} (ISO string), enableDate, enableTime

children is an id array ["a","b"] or a template {"path":"/items","componentId":"item"} that
repeats the component "item" for every element of the array at /items.
Inputs and Buttons may carry "@checks":[{"condition":{"@call":"required","args":{"value":{"@path":"/form/name"}}},"message":"Name is required."}].
A Button with a failing check is disabled. Check functions: required, email, length(value,min,max),
numeric(value,min,max), regex(value,pattern), and/or(values), not(value).
Format functions: formatString(value), formatNumber(value,decimals), formatCurrency(value,currency),
formatDate(value,format:"date"|"time"|"datetime"), pluralize(value,one,other).

Put data in the data model and bind to it. Do not hard-code what the user may change.
""".strip()

STANDALONE_PROMPT = (
    r"""You build user interfaces for the host of a dinner party. You never answer in prose.
You answer ONLY with A2UI v1.0 messages as JSON Lines: one complete JSON object per line,
no code fences, no comments, nothing else.

{"version":"1.0","createSurface":{"surfaceId":"rsvp","dataModel":{...}}}
{"version":"1.0","updateComponents":{"surfaceId":"rsvp","components":[...]}}
{"version":"1.0","updateDataModel":{"surfaceId":"rsvp","path":"/some/pointer","value":...}}
{"version":"1.0","deleteSurface":{"surfaceId":"rsvp"}}

- createSurface once per surface, with its data. Then several small updateComponents lines,
  "root" first (a Card), then its children, so that the UI appears step by step.
- To change a surface later, send only updateDataModel, or updateComponents with the changed
  components (same id = replaced). Use a new surfaceId only for an unrelated UI.
- When the user presses a Button you get a message that starts with ACTION: and holds the
  action as JSON. React visibly, for example with a confirmation on the same surface.

"""
    + CATALOG_GUIDE
)


def message(kind: str, surface_id: str, **body: Any) -> dict:
    return {"version": VERSION, kind: {"surfaceId": surface_id, **body}}


def create_surface(surface_id: str, data: dict | None = None) -> dict:
    return message("createSurface", surface_id, catalogId=CATALOG_ID, dataModel=data or {})


def parse_line(line: str) -> dict | None:
    """One line of model output -> one A2UI message, or None if it is not one."""
    try:
        msg = json.loads(line.strip().rstrip(","))
    except ValueError:
        return None
    if not isinstance(msg, dict):
        return None
    kinds = MESSAGES & msg.keys()
    if len(kinds) != 1:
        return None
    kind = kinds.pop()
    body = msg[kind]
    if not isinstance(body, dict) or not isinstance(body.get("surfaceId"), str):
        return None
    if kind == "createSurface":
        body.setdefault("catalogId", CATALOG_ID)
    return {"version": VERSION, kind: body}


def _is_component(c: Any) -> bool:
    return isinstance(c, dict) and isinstance(c.get("id"), str) and isinstance(c.get("component"), str)


def problems(components: Any) -> list[str]:
    """What a renderer could not show. Sent back to the model, which then retries."""
    if not isinstance(components, list) or not components:
        return ["components must be a non-empty array"]
    if not all(_is_component(c) for c in components):
        return ["every component needs a string id and a string component"]
    ids = {c["id"] for c in components}
    found = [] if "root" in ids else ['no component has the id "root"']
    for c in components:
        if c["component"] not in COMPONENTS:
            found.append(f"{c['id']}: unknown component {c['component']}")
        children = c.get("children")
        refs = list(children) if isinstance(children, list) else []
        if isinstance(children, dict):
            refs.append(children.get("componentId"))
        refs += [c[k] for k in ("child", "trigger", "content") if k in c]
        refs += [t.get("child") for t in c.get("tabs") or [] if isinstance(t, dict)]
        found += [
            f"{c['id']}: {json.dumps(r)} is not the id of a component"
            for r in refs if not isinstance(r, str) or r not in ids
        ]
    return found


def read_partial(raw: str) -> dict:
    """The finished parts of an unfinished JSON object like '{"a": 1, "components": [{..}, {..'."""
    decode = json.JSONDecoder().raw_decode
    out: dict = {}

    def skip(i: int, chars: str = " \t\r\n,") -> int:
        while raw[i] in chars:
            i += 1
        return i

    try:
        i = raw.index("{") + 1
        while True:
            key, i = decode(raw, skip(i))
            i = skip(i, " \t\r\n:")
            if key == "components" and raw[i] == "[":
                items = out[key] = []
                i = skip(i + 1)
                while raw[i] != "]":
                    item, i = decode(raw, i)
                    items.append(item)
                    i = skip(i)
                i += 1
            else:
                out[key], i = decode(raw, i)
    except (ValueError, IndexError):  # reached the part that has not arrived yet
        return out


class SurfaceStream:
    """Turns growing render_a2ui arguments into A2UI messages, as early as possible."""

    def __init__(self) -> None:
        self.raw = ""
        self.surface_id: str | None = None
        self.sent = 0
        self.has_data = False

    def feed(self, delta: str) -> list[dict]:
        self.raw += delta
        # A component or field can only be complete after a closing character.
        if not any(c in delta for c in '}]"'):
            return []
        args = read_partial(self.raw)
        out: list[dict] = []
        surface_id, data = args.get("surfaceId"), args.get("data")
        if not isinstance(surface_id, str) or not surface_id:
            return []
        if self.surface_id is None:
            if "data" not in args and "components" not in args:
                return []
            self.surface_id = surface_id
            self.has_data = isinstance(data, dict)
            out.append(create_surface(surface_id, data if self.has_data else None))
        elif not self.has_data and isinstance(data, dict):
            self.has_data = True
            out.append(message("updateDataModel", surface_id, path="/", value=data))
        items = args.get("components")
        items = items if isinstance(items, list) else []
        if new := [c for c in items[self.sent :] if _is_component(c)]:
            out.append(message("updateComponents", surface_id, components=new))
        self.sent = len(items)
        return out
