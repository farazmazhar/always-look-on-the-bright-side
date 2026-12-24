"""The AG-UI part: runs a brain and its tools, and reports everything as events.

One POST is one run:

    RUN_STARTED
      model   REASONING_*  TEXT_MESSAGE_*  TOOL_CALL_START/ARGS/END
      tools   STATE_DELTA  TOOL_CALL_RESULT
      ... repeat until the model calls no more tools ...
    RUN_FINISHED   success | success with pending frontend tools | interrupt

Where A2UI joins in (lesson 3, search for "A2UI:" below):

    down   render_a2ui      -> ACTIVITY_SNAPSHOT, then ACTIVITY_DELTA per component batch
           update_a2ui_data -> ACTIVITY_DELTA that appends one updateDataModel
    up     a button press arrives in forwardedProps.a2uiAction and becomes a user message

The server keeps no conversation. History and state arrive with every run.
"""

from __future__ import annotations

import copy
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

import jsonpatch
from ag_ui import core as ag
from pydantic import BaseModel, ValidationError

import a2ui
import party
from brains import ACTION_PREFIX, Reasoning, Text, ToolPiece

MAX_ROUNDS = 10
APPROVAL = "approve-"  # interrupt id = this + tool call id, so there is no table to keep
SURFACE_ACTIVITY = "a2ui-surface"  # activity type used across the AG-UI ecosystem


class RenderA2UI(BaseModel):
    # `data` comes before `components`, so bindings already have values while painting.
    surfaceId: str
    data: dict = {}
    components: list[dict]


class UpdateA2UIData(BaseModel):
    surfaceId: str
    path: str = "/"
    value: Any


UI_TOOLS = {
    "render_a2ui": (RenderA2UI, "Draw an A2UI surface in the chat. The same surfaceId replaces it."),
    "update_a2ui_data": (UpdateA2UIData, "Set one value (JSON Pointer path) in an existing surface."),
}


def _spec(name: str, description: str, parameters: dict) -> dict:
    return {"type": "function",
            "function": {"name": name, "description": description, "parameters": parameters}}


def _id(kind: str) -> str:
    return f"{kind}_{uuid.uuid4().hex[:8]}"


def _activity(surface_id: str) -> str:
    return f"a2ui-surface-{surface_id}"


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(p.text for p in content or [] if p.type == "text")


class Run:
    def __init__(self, data: ag.RunAgentInput, brain: Any, with_ui: bool) -> None:
        self.data, self.brain, self.with_ui = data, brain, with_ui
        self.state: dict = {**copy.deepcopy(party.EMPTY_STATE), **(data.state or {})}
        self.ui_tools = UI_TOOLS if with_ui else {}
        own = party.TOOLS.keys() | self.ui_tools.keys()
        frontend = [t for t in data.tools or [] if t.name not in own]
        self.frontend = {t.name for t in frontend}
        self.tools = [
            *party.tool_specs(),
            *(_spec(n, text, m.model_json_schema()) for n, (m, text) in self.ui_tools.items()),
            *(_spec(t.name, t.description, t.parameters or {"type": "object", "properties": {}})
              for t in frontend),
        ]
        self.turns: list[dict] = []  # user and assistant messages
        self.results: dict[str, str] = {}  # tool call id -> result
        self._load_history()

    # ------------------------------------------------------------- the run

    async def events(self) -> AsyncIterator[ag.BaseEvent]:
        yield ag.RunStartedEvent(
            thread_id=self.data.thread_id, run_id=self.data.run_id, protocol_version="1.0")
        if self.data.state != self.state:  # first run: give the app a full baseline
            yield ag.StateSnapshotEvent(snapshot=self.state)

        for event in self._user_action():
            yield event
        for event in self._apply_resume():
            yield event
        if waiting := self._waiting_for_approval():  # never skip an open question
            yield self._finish(ag.RunFinishedInterruptOutcome(interrupts=waiting))
            return

        for _ in range(MAX_ROUNDS):
            yield ag.StepStartedEvent(step_name="model")
            async for event in self._model_turn():
                yield event
            yield ag.StepFinishedEvent(step_name="model")

            calls = self.turns[-1].get("tool_calls") or []
            if not calls:
                yield self._finish(ag.RunFinishedSuccessOutcome())
                return

            yield ag.StepStartedEvent(step_name="tools")
            for call in calls:
                for event in self._run_tool(call):
                    yield event
            yield ag.StepFinishedEvent(step_name="tools")

            if waiting := self._waiting_for_approval():
                yield self._finish(ag.RunFinishedInterruptOutcome(interrupts=waiting))
                return
            if pending := [c["id"] for c in calls if c["id"] not in self.results]:
                # Frontend tools. The browser runs them and starts the next run.
                yield self._finish(ag.RunFinishedSuccessOutcome(pending_tool_call_ids=pending))
                return
        raise RuntimeError(f"Stopped after {MAX_ROUNDS} model calls.")

    def _finish(self, outcome: Any) -> ag.RunFinishedEvent:
        return ag.RunFinishedEvent(
            thread_id=self.data.thread_id, run_id=self.data.run_id, outcome=outcome)

    def _user_action(self) -> list[ag.BaseEvent]:
        """A2UI: a button press. forwardedProps lives for one run only, so it is also
        written into the thread as a user message. Later runs then still know about it."""
        props = self.data.forwarded_props
        wrapper = props.get("a2uiAction") if isinstance(props, dict) else None
        action = wrapper.get("userAction") if isinstance(wrapper, dict) else None
        if not (self.with_ui and isinstance(action, dict)):
            return []
        text = ACTION_PREFIX + json.dumps(action, ensure_ascii=False)
        self.turns.append({"role": "user", "content": text})
        mid = _id("action")
        return [
            ag.TextMessageStartEvent(message_id=mid, role="user"),
            ag.TextMessageContentEvent(message_id=mid, delta=text),
            ag.TextMessageEndEvent(message_id=mid),
        ]

    # ------------------------------------------------- model output -> events

    async def _model_turn(self) -> AsyncIterator[ag.BaseEvent]:
        message_id, thought_id = _id("msg"), ""
        text = ""
        calls: dict[str, dict] = {}
        painters: dict[str, a2ui.SurfaceStream] = {}
        speaking: str | None = None  # "reasoning" | "text"

        def close() -> list[ag.BaseEvent]:
            nonlocal speaking
            was, speaking = speaking, None
            if was == "reasoning":
                return [ag.ReasoningMessageEndEvent(message_id=thought_id),
                        ag.ReasoningEndEvent(message_id=thought_id)]
            return [ag.TextMessageEndEvent(message_id=message_id)] if was == "text" else []

        context = [f"- {c.description}: {c.value}" for c in self.data.context or []]
        pieces = self.brain.think(self._history(), self.state, self.tools, context, self.with_ui)
        async for piece in pieces:
            if isinstance(piece, Reasoning):
                if speaking != "reasoning":
                    for event in close():
                        yield event
                    speaking, thought_id = "reasoning", _id("think")
                    yield ag.ReasoningStartEvent(message_id=thought_id)
                    yield ag.ReasoningMessageStartEvent(message_id=thought_id)
                yield ag.ReasoningMessageContentEvent(message_id=thought_id, delta=piece.delta)
            elif isinstance(piece, Text):
                if speaking != "text":
                    for event in close():
                        yield event
                    if text:  # text after more thinking is a new message
                        message_id = _id("msg")
                    speaking = "text"
                    yield ag.TextMessageStartEvent(message_id=message_id, role="assistant")
                text += piece.delta
                yield ag.TextMessageContentEvent(message_id=message_id, delta=piece.delta)
            elif isinstance(piece, ToolPiece):
                if piece.id not in calls:
                    for event in close():
                        yield event
                    calls[piece.id] = {"id": piece.id, "type": "function",
                                       "function": {"name": piece.name, "arguments": ""}}
                    if piece.name == "render_a2ui" and self.with_ui:
                        painters[piece.id] = a2ui.SurfaceStream()
                    yield ag.ToolCallStartEvent(
                        tool_call_id=piece.id, tool_call_name=piece.name, parent_message_id=message_id)
                if piece.args:
                    calls[piece.id]["function"]["arguments"] += piece.args
                    yield ag.ToolCallArgsEvent(tool_call_id=piece.id, delta=piece.args)
                    if painter := painters.get(piece.id):
                        # A2UI: paint while the arguments are still being written.
                        for op in painter.feed(piece.args):
                            yield self._carry(op)
        for event in close():
            yield event
        for call_id in calls:
            yield ag.ToolCallEndEvent(tool_call_id=call_id)

        turn: dict[str, Any] = {"role": "assistant", "content": text or None}
        if calls:
            turn["tool_calls"] = list(calls.values())
        self.turns.append(turn)

    @staticmethod
    def _carry(op: dict) -> ag.BaseEvent:
        """A2UI inside AG-UI. The activity's content is the list of A2UI messages so
        far: a snapshot starts the list, and each delta appends to it."""
        kind = next(k for k in op if k in a2ui.MESSAGES)
        message_id = _activity(op[kind]["surfaceId"])
        if kind == "createSurface":
            return ag.ActivitySnapshotEvent(
                message_id=message_id, activity_type=SURFACE_ACTIVITY, replace=True,
                content={"a2ui_operations": [op]})
        return ag.ActivityDeltaEvent(
            message_id=message_id, activity_type=SURFACE_ACTIVITY,
            patch=[{"op": "add", "path": "/a2ui_operations/-", "value": op}])

    # --------------------------------------------------------------- tools

    def _run_tool(self, call: dict) -> list[ag.BaseEvent]:
        name, raw = call["function"]["name"], call["function"]["arguments"]
        if name in self.frontend:
            return []  # the browser runs it
        if name in party.NEEDS_APPROVAL:
            try:  # do not bother the user with an order that can not work
                party.check_orderable(self.state)
            except party.ToolError as exc:
                return [self._result(call["id"], {"error": str(exc)})]
            return []
        return self._execute(call["id"], name, raw)

    def _execute(self, call_id: str, name: str, raw: str) -> list[ag.BaseEvent]:
        before, events = copy.deepcopy(self.state), []
        try:
            if name in self.ui_tools:
                output, events = self._ui_tool(name, self._parse(self.ui_tools[name][0], raw))
            elif name in party.TOOLS:
                model, function, _ = party.TOOLS[name]
                output = function(self.state, self._parse(model, raw))
            else:
                raise party.ToolError(f"Unknown tool {name}.")
        except party.ToolError as exc:
            self.state = before
            return [self._result(call_id, {"error": str(exc)})]
        if patch := jsonpatch.make_patch(before, self.state).patch:
            events.append(ag.StateDeltaEvent(delta=patch))
        return [*events, self._result(call_id, output)]

    def _ui_tool(self, name: str, args: Any) -> tuple[dict, list[ag.BaseEvent]]:
        if name == "render_a2ui":  # already painted by _model_turn, so only check it
            if found := a2ui.problems(args.components):
                raise party.ToolError(
                    "The surface is broken. Call render_a2ui again with all components. "
                    + "; ".join(found[:8]))
            return {"ok": True}, []
        if args.surfaceId not in self._surfaces():
            raise party.ToolError(f"There is no surface {args.surfaceId}.")
        op = a2ui.message("updateDataModel", args.surfaceId, path=args.path, value=args.value)
        return {"ok": True}, [self._carry(op)]

    def _surfaces(self) -> set[str]:
        """Surfaces drawn so far, read from the history because nothing is stored."""
        calls = [c for t in self.turns for c in t.get("tool_calls") or []]
        return {
            a2ui.read_partial(c["function"]["arguments"]).get("surfaceId")
            for c in calls if c["function"]["name"] == "render_a2ui"
        }

    @staticmethod
    def _parse(model: type[BaseModel], raw: str) -> Any:
        """Tool arguments are model output, so check them like any other input."""
        try:
            return model.model_validate_json(raw or "{}")
        except ValidationError as exc:
            found = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            raise party.ToolError(f"Bad arguments. {found}") from exc

    def _result(self, call_id: str, output: Any) -> ag.ToolCallResultEvent:
        self.results[call_id] = json.dumps(output, ensure_ascii=False)
        return ag.ToolCallResultEvent(
            message_id=_id("tool"), tool_call_id=call_id, content=self.results[call_id])

    # ----------------------------------------------------------- approvals

    def _waiting_for_approval(self) -> list[ag.Interrupt]:
        if self.state["order"] or not self.state["menu"]:
            return []
        return [
            ag.Interrupt(
                id=APPROVAL + call["id"], reason="tool_call", tool_call_id=call["id"],
                message=f"Order groceries for {self.state['guests']} guests "
                        f"for €{party.total(self.state):.2f}?",
                response_schema={"type": "object", "properties": {"approved": {"type": "boolean"}},
                                 "required": ["approved"]})
            for call in self._unanswered() if call["function"]["name"] in party.NEEDS_APPROVAL
        ]

    def _apply_resume(self) -> list[ag.BaseEvent]:
        waiting = {c["id"]: c for c in self._unanswered()
                   if c["function"]["name"] in party.NEEDS_APPROVAL}
        events: list[ag.BaseEvent] = []
        for entry in self.data.resume or []:
            call = waiting.get(entry.interrupt_id.removeprefix(APPROVAL))
            if not call:
                continue
            answer = entry.payload if isinstance(entry.payload, dict) else {}
            if entry.status == "resolved" and answer.get("approved") is True:
                events += self._execute(call["id"], call["function"]["name"], "{}")
            else:
                reason = "The user declined." if entry.status == "resolved" else "The user moved on."
                events.append(self._result(call["id"], {"ok": False, "reason": reason}))
        return events

    # ------------------------------------------------------------- history

    def _load_history(self) -> None:
        for m in self.data.messages:
            if m.role == "user":
                self.turns.append({"role": "user", "content": _text(m.content)})
            elif m.role == "assistant" and (m.content or m.tool_calls):
                turn: dict[str, Any] = {"role": "assistant", "content": m.content or None}
                if m.tool_calls:
                    turn["tool_calls"] = [
                        {"id": c.id, "type": "function", "function": {
                            "name": c.function.name, "arguments": c.function.arguments}}
                        for c in m.tool_calls]
                self.turns.append(turn)
            elif m.role == "tool":
                self.results[m.tool_call_id] = _text(m.content)

    def _unanswered(self) -> list[dict]:
        calls = [c for t in self.turns for c in t.get("tool_calls") or []]
        return [c for c in calls if c["id"] not in self.results]

    def _history(self) -> list[dict]:
        """For the model: every tool result directly after its call, as LLM APIs require."""
        out: list[dict] = []
        for turn in self.turns:
            calls = copy.deepcopy(turn.get("tool_calls") or [])
            for call in calls:
                try:
                    json.loads(call["function"]["arguments"] or "{}")
                except ValueError:  # Stop was pressed in the middle of the arguments
                    call["function"]["arguments"] = "{}"
            out.append({**turn, "tool_calls": calls} if calls else turn)
            out += [
                {"role": "tool", "tool_call_id": c["id"], "content": self.results.get(
                    c["id"], '{"error": "No result: the run was stopped."}')}
                for c in calls
            ]
        return out
