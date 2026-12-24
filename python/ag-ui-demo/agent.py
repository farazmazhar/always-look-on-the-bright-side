"""The AG-UI part: runs a brain and its tools, and tells the story as events.

One call to `run` is one AG-UI run:

    RUN_STARTED
      STEP_STARTED model   REASONING_*  TEXT_MESSAGE_*  TOOL_CALL_START/ARGS/END
      STEP_STARTED tools   ACTIVITY_*   STATE_DELTA     TOOL_CALL_RESULT
      ... repeat until the model stops calling tools ...
    RUN_FINISHED  outcome = success | success with pending frontend calls | interrupt

The server stores nothing between runs. History, state and approvals all arrive
in RunAgentInput, which is why any worker can continue any conversation.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Any

import jsonpatch
from ag_ui.core import (
    ActivityDeltaEvent,
    ActivitySnapshotEvent,
    BaseEvent,
    Interrupt,
    ReasoningEndEvent,
    ReasoningMessageContentEvent,
    ReasoningMessageEndEvent,
    ReasoningMessageStartEvent,
    ReasoningStartEvent,
    ResumeEntry,
    RunAgentInput,
    RunFinishedEvent,
    RunFinishedInterruptOutcome,
    RunFinishedSuccessOutcome,
    RunStartedEvent,
    StateDeltaEvent,
    StateSnapshotEvent,
    StepFinishedEvent,
    StepStartedEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
    TokenUsage,
    ToolCallArgsEvent,
    ToolCallEndEvent,
    ToolCallResultEvent,
    ToolCallStartEvent,
)
from pydantic import ValidationError

import trip
from brains import Reasoning, Text, ToolPiece, Usage

log = logging.getLogger("ag-ui-demo")

PROTOCOL_VERSION = "1.0"
MAX_ROUNDS = 10
APPROVAL_PREFIX = "approve-"  # interrupt id = prefix + tool call id, so no lookup table


def _id(kind: str) -> str:
    return f"{kind}_{uuid.uuid4().hex[:8]}"


class Run:
    def __init__(self, data: RunAgentInput, brain: Any, pace: float = 0.0) -> None:
        self.data = data
        self.brain = brain
        self.pace = pace  # pause between search updates, only so people can see them
        self.state: dict = {**copy.deepcopy(trip.EMPTY_STATE), **(data.state or {})}
        self.frontend = {t.name for t in data.tools or []}
        self.tools = trip.tool_specs() + [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters or {"type": "object", "properties": {}},
                },
            }
            for t in data.tools or []
            if t.name not in trip.TOOLS
        ]
        self.results: dict[str, str] = {}  # tool call id -> result text
        self.turns: list[dict] = []  # user and assistant messages, no tool messages
        self.usage: list[TokenUsage] = []
        self._load_history()

    # ------------------------------------------------------------- the run

    async def events(self) -> AsyncIterator[BaseEvent]:
        yield RunStartedEvent(
            thread_id=self.data.thread_id,
            run_id=self.data.run_id,
            protocol_version=PROTOCOL_VERSION,
        )
        if self.data.state != self.state:  # first run: give the client a full baseline
            yield StateSnapshotEvent(snapshot=self.state)

        async for event in self._apply_resume(self.data.resume or []):
            yield event
        if waiting := self._waiting_for_approval():
            # Not covered by `resume`: never act on it, never drop it. Ask again.
            yield self._finish(interrupts=waiting)
            return

        for _ in range(MAX_ROUNDS):
            yield StepStartedEvent(step_name="model")
            async for event in self._model_turn():
                yield event
            yield StepFinishedEvent(step_name="model")

            calls = self.turns[-1].get("tool_calls") or []
            if not calls:
                yield self._finish()
                return

            yield StepStartedEvent(step_name="tools")
            for call in calls:
                async for event in self._run_tool(call):
                    yield event
            yield StepFinishedEvent(step_name="tools")

            if waiting := self._waiting_for_approval():
                yield StateSnapshotEvent(snapshot=self.state)  # baseline for the resume
                yield self._finish(interrupts=waiting)
                return
            if pending := [c["id"] for c in calls if c["id"] not in self.results]:
                # Frontend tools: the browser answers them in the next run's messages.
                yield self._finish(pending=pending)
                return

        raise RuntimeError(f"Stopped after {MAX_ROUNDS} model calls.")

    def _finish(
        self, pending: list[str] | None = None, interrupts: list[Interrupt] | None = None
    ) -> RunFinishedEvent:
        outcome = (
            RunFinishedInterruptOutcome(interrupts=interrupts)
            if interrupts
            else RunFinishedSuccessOutcome(pending_tool_call_ids=pending)
        )
        return RunFinishedEvent(
            thread_id=self.data.thread_id,
            run_id=self.data.run_id,
            outcome=outcome,
            usage=self.usage or None,
        )

    # ------------------------------------------------- model output -> events

    async def _model_turn(self) -> AsyncIterator[BaseEvent]:
        message_id = _id("msg")
        text = ""
        calls: dict[str, dict] = {}
        open_kind: str | None = None  # "reasoning" | "text"
        reasoning_id = ""

        def close() -> list[BaseEvent]:
            nonlocal open_kind
            kind, open_kind = open_kind, None
            if kind == "reasoning":
                return [
                    ReasoningMessageEndEvent(message_id=reasoning_id),
                    ReasoningEndEvent(message_id=reasoning_id),
                ]
            return [TextMessageEndEvent(message_id=message_id)] if kind == "text" else []

        context = [f"- {c.description}: {c.value}" for c in self.data.context or []]
        async for piece in self.brain.think(self._history(), self.state, self.tools, context):
            if isinstance(piece, Usage):
                self.usage.append(
                    TokenUsage(
                        model=piece.model,
                        input_tokens=piece.input_tokens,
                        output_tokens=piece.output_tokens,
                        total_tokens=piece.input_tokens + piece.output_tokens,
                    )
                )
            elif isinstance(piece, Reasoning):
                if open_kind != "reasoning":
                    for event in close():
                        yield event
                    open_kind, reasoning_id = "reasoning", _id("think")
                    yield ReasoningStartEvent(message_id=reasoning_id)
                    yield ReasoningMessageStartEvent(message_id=reasoning_id)
                yield ReasoningMessageContentEvent(message_id=reasoning_id, delta=piece.delta)
            elif isinstance(piece, Text):
                if open_kind != "text":
                    for event in close():
                        yield event
                    open_kind = "text"
                    yield TextMessageStartEvent(message_id=message_id, role="assistant")
                text += piece.delta
                yield TextMessageContentEvent(message_id=message_id, delta=piece.delta)
            elif isinstance(piece, ToolPiece):
                if piece.id not in calls:
                    for event in close():
                        yield event
                    calls[piece.id] = {
                        "id": piece.id,
                        "type": "function",
                        "function": {"name": piece.name or "", "arguments": ""},
                    }
                    yield ToolCallStartEvent(
                        tool_call_id=piece.id,
                        tool_call_name=piece.name or "",
                        parent_message_id=message_id,
                    )
                if piece.args:
                    calls[piece.id]["function"]["arguments"] += piece.args
                    yield ToolCallArgsEvent(tool_call_id=piece.id, delta=piece.args)
        for event in close():
            yield event
        for call_id in calls:
            yield ToolCallEndEvent(tool_call_id=call_id)

        turn: dict[str, Any] = {"role": "assistant", "content": text or None}
        if calls:
            turn["tool_calls"] = list(calls.values())
        self.turns.append(turn)

    # --------------------------------------------------------------- tools

    async def _run_tool(self, call: dict) -> AsyncIterator[BaseEvent]:
        name, raw = call["function"]["name"], call["function"]["arguments"]
        if name in trip.NEEDS_APPROVAL:
            try:  # do not bother the user with a booking that cannot work
                self._parse(name, raw)
                trip.check_bookable(self.state)
            except trip.ToolError as exc:
                yield self._result(call["id"], {"error": str(exc)})
            return
        if name not in trip.TOOLS and name in self.frontend:
            return  # the application runs it
        if name == "search_places":
            async for event in self._search_progress(raw):
                yield event
        async for event in self._execute(call["id"], name, raw):
            yield event

    async def _execute(self, call_id: str, name: str, raw: str) -> AsyncIterator[BaseEvent]:
        draft = copy.deepcopy(self.state)
        try:
            args = self._parse(name, raw)
            output = trip.TOOLS[name][1](draft, args)
        except trip.ToolError as exc:
            yield self._result(call_id, {"error": str(exc)})
            return
        if patch := jsonpatch.make_patch(self.state, draft).patch:
            self.state = draft
            yield StateDeltaEvent(delta=patch)
        yield self._result(call_id, output)

    @staticmethod
    def _parse(name: str, raw: str) -> Any:
        """Tool arguments are model output, so validate them like any user input."""
        if name not in trip.TOOLS:
            raise trip.ToolError(f"Unknown tool {name}.")
        try:
            return trip.TOOLS[name][0].model_validate_json(raw or "{}")
        except ValidationError as exc:
            problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            raise trip.ToolError(f"Bad arguments. {problems}") from exc

    def _result(self, call_id: str, output: Any) -> ToolCallResultEvent:
        self.results[call_id] = json.dumps(output, ensure_ascii=False)
        return ToolCallResultEvent(
            message_id=_id("tool"), tool_call_id=call_id, content=self.results[call_id]
        )

    async def _search_progress(self, raw: str) -> AsyncIterator[BaseEvent]:
        """An activity: a progress widget in the chat that the model never sees."""
        try:
            kind = json.loads(raw).get("kind", "places")
        except (ValueError, AttributeError):
            return
        message_id = _id("activity")
        sources = ["City guide", "Local blogs", "Price check"]
        yield ActivitySnapshotEvent(
            message_id=message_id,
            activity_type="SEARCH",
            content={
                "title": f"Searching {kind}",
                "sources": [{"name": s, "done": False} for s in sources],
            },
        )
        for n in range(len(sources)):
            await asyncio.sleep(self.pace)
            yield ActivityDeltaEvent(
                message_id=message_id,
                activity_type="SEARCH",
                patch=[{"op": "replace", "path": f"/sources/{n}/done", "value": True}],
            )

    # ----------------------------------------------------------- approvals

    def _waiting_for_approval(self) -> list[Interrupt]:
        found = []
        for call in self._unanswered():
            name, raw = call["function"]["name"], call["function"]["arguments"]
            if name not in trip.NEEDS_APPROVAL:
                continue
            try:
                self._parse(name, raw)
                trip.check_bookable(self.state)
            except trip.ToolError:
                continue  # cut off by Stop, or no longer possible: nothing to approve
            found.append(
                Interrupt(
                    id=APPROVAL_PREFIX + call["id"],
                    reason="tool_call",
                    tool_call_id=call["id"],
                    message=(
                        f"Book {self.state['destination']} with {self.state['hotel']['name']} "
                        f"for €{trip.total_cost(self.state):g}?"
                    ),
                    response_schema={
                        "type": "object",
                        "properties": {
                            "approved": {"type": "boolean"},
                            "editedArgs": trip.TOOLS[name][0].model_json_schema(),
                        },
                        "required": ["approved"],
                    },
                )
            )
        return found

    async def _apply_resume(self, entries: list[ResumeEntry]) -> AsyncIterator[BaseEvent]:
        open_calls = {c["id"]: c for c in self._unanswered()}
        for entry in entries:
            call = open_calls.get(entry.interrupt_id.removeprefix(APPROVAL_PREFIX))
            if not call or call["function"]["name"] not in trip.NEEDS_APPROVAL:
                log.warning("Ignoring answer to unknown interrupt %s", entry.interrupt_id)
                continue
            answer = entry.payload if isinstance(entry.payload, dict) else {}
            if entry.status == "cancelled":
                yield self._result(call["id"], {"ok": False, "reason": "The user moved on."})
            elif answer.get("approved") is True:
                raw = call["function"]["arguments"]
                if "editedArgs" in answer:  # full replacement, not a merge
                    raw = json.dumps(answer["editedArgs"])
                async for event in self._execute(call["id"], call["function"]["name"], raw):
                    yield event
            elif answer.get("approved") is False:
                yield self._result(call["id"], {"ok": False, "reason": "The user declined."})
            else:
                raise ValueError("The approval answer must contain approved: true or false.")

    # ------------------------------------------------------------- history

    def _load_history(self) -> None:
        for m in self.data.messages:
            if m.role == "user":
                content = m.content
                if not isinstance(content, str):
                    content = "\n".join(p.text for p in content if p.type == "text")
                self.turns.append({"role": "user", "content": content})
            elif m.role == "assistant":
                turn: dict[str, Any] = {"role": "assistant", "content": m.content or None}
                if m.tool_calls:
                    turn["tool_calls"] = [
                        {
                            "id": c.id,
                            "type": "function",
                            "function": {
                                "name": c.function.name,
                                "arguments": c.function.arguments,
                            },
                        }
                        for c in m.tool_calls
                    ]
                if turn["content"] or m.tool_calls:
                    self.turns.append(turn)
            elif m.role == "tool":
                content = m.content
                if not isinstance(content, str):
                    content = "".join(p.text for p in content if p.type == "text")
                self.results[m.tool_call_id] = content

    def _unanswered(self) -> list[dict]:
        calls = [c for t in self.turns for c in t.get("tool_calls") or []]
        return [c for c in calls if c["id"] not in self.results]

    def _history(self) -> list[dict]:
        """Messages for the model. Each tool result directly follows its call, as
        model APIs require, even if the user typed something in between."""
        out: list[dict] = []
        for turn in self.turns:
            calls = turn.get("tool_calls") or []
            for call in calls:
                try:
                    json.loads(call["function"]["arguments"] or "{}")
                except ValueError:  # Stop was pressed mid-arguments
                    call["function"]["arguments"] = "{}"
            out.append(turn)
            for call in calls:
                out.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": self.results.get(
                            call["id"], '{"error": "No result: the run was stopped."}'
                        ),
                    }
                )
        return out
