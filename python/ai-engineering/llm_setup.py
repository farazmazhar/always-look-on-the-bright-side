"""Shared model setup for the demo notebooks.

This module gives the notebooks two kinds of language model:

1. ``mock`` - a small local model. It needs no API key and no network.
2. ``openai`` - a real model behind an OpenAI-compatible HTTP API.

The notebooks call :func:`get_chat_model`. The function reads the
``LLM_BACKEND`` environment variable. The default is ``mock``.

The module also gives the notebooks two kinds of embedding model. The
notebooks call :func:`get_embeddings`.

Environment variables
---------------------
LLM_BACKEND              "mock" or "openai". Default "mock".
OPENAI_API_KEY           API key for the OpenAI-compatible service.
OPENAI_BASE_URL          Base URL of the service, for example
                         "http://localhost:11434/v1" for a local server.
OPENAI_MODEL             Model name, for example "gpt-4o-mini".
EMBEDDINGS_BACKEND       "mock" or "openai". Default follows LLM_BACKEND.
OPENAI_EMBEDDINGS_MODEL  Embedding model name.

Copy ``.env.example`` to ``.env`` and edit it to use a real service.
"""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Iterator, Sequence
from typing import Any

# Load a local .env file when python-dotenv is present. This keeps the
# notebook cells free of API keys.
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
)
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from pydantic import Field, PrivateAttr

DEFAULT_MOCK_REPLY = (
    "This is a deterministic mock reply. Set the LLM_BACKEND variable to "
    "'openai' to use a real model."
)


# --------------------------------------------------------------------------
# Mock chat model
# --------------------------------------------------------------------------
class MockChatModel(BaseChatModel):
    """A deterministic chat model for offline lessons.

    The model answers in one of three ways:

    1. It returns the next item from ``script``, if the script has an item.
    2. It calls a tool, if a bound tool name appears in the user message.
    3. It returns ``fallback`` text in all other cases.

    Parameters
    ----------
    script:
        A list of planned replies. One item is one model turn. An item can
        be a string, an ``AIMessage``, or a dict for ``AIMessage``.
    fallback:
        The reply text for a turn that the script does not cover.
    tool_args:
        Default arguments for each tool name. The heuristic tool call uses
        these arguments.
    call_tools:
        If True, the model can call a bound tool. If False, it never calls.
    """

    model_name: str = "mock-chat-model"
    script: list[Any] = Field(default_factory=list)
    fallback: str = DEFAULT_MOCK_REPLY
    tool_args: dict = Field(default_factory=dict)
    call_tools: bool = True

    _cursor: int = PrivateAttr(default=0)
    _bound_tools: list[Any] = PrivateAttr(default_factory=list)
    _tool_choice: str | None = PrivateAttr(default=None)

    @property
    def _llm_type(self) -> str:
        return "mock-chat-model"

    # -- setup helpers ----------------------------------------------------
    def reset(self) -> MockChatModel:
        """Return the script cursor to the start. Use it before a new run."""
        self._cursor = 0
        return self

    def bind_tools(
        self,
        tools: Sequence[dict | type | Any],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ):
        """Attach tool schemas to the model. The base class leaves this open."""
        from langchain_core.utils.function_calling import convert_to_openai_tool

        formatted = [convert_to_openai_tool(tool) for tool in tools]
        self._bound_tools = formatted
        self._tool_choice = tool_choice
        return self.bind(tools=formatted, tool_choice=tool_choice, **kwargs)

    # -- reply helpers ----------------------------------------------------
    @staticmethod
    def _coerce(item: Any) -> AIMessage:
        """Turn one script item into an AIMessage."""
        if isinstance(item, AIMessage):
            return item
        if isinstance(item, BaseMessage):
            return AIMessage(content=item.content)
        if isinstance(item, dict):
            return AIMessage(**item)
        return AIMessage(content=str(item))

    def _script_reply(self) -> AIMessage | None:
        if self._cursor < len(self.script):
            item = self.script[self._cursor]
            self._cursor += 1
            return self._coerce(item)
        return None

    @staticmethod
    def _tool_names(tools: list[Any] | None) -> list[str]:
        names = []
        for tool in tools or []:
            spec = tool.get("function", tool) if isinstance(tool, dict) else {}
            if "name" in spec:
                names.append(spec["name"])
        return names

    @staticmethod
    def _message_text(message: BaseMessage) -> str:
        content = message.content
        return content if isinstance(content, str) else str(content)

    def _match_tool(self, text: str, names: list[str]) -> str | None:
        """Pick a tool whose name shares a keyword with the user message."""
        lowered = text.lower()
        for name in names:
            keywords = [w for w in re.split(r"[_\s]+", name.lower()) if len(w) > 2]
            if any(word in lowered for word in keywords):
                return name
        return None

    def _tool_call_message(self, name: str) -> AIMessage:
        args = self.tool_args.get(name, {})
        call = {"name": name, "args": args, "id": f"call_mock_{name}"}
        return AIMessage(content="", tool_calls=[call])

    def _heuristic_reply(
        self,
        messages: list[BaseMessage],
        tools: list[Any] | None,
        tool_choice: str | None,
    ) -> AIMessage:
        names = self._tool_names(tools)

        # An explicit tool choice from the caller wins.
        if tool_choice and tool_choice not in ("auto", "none") and tool_choice in names:
            return self._tool_call_message(tool_choice)

        last = messages[-1]
        # Call a tool only on a fresh user turn, never right after a tool.
        if self.call_tools and names and isinstance(last, HumanMessage):
            chosen = self._match_tool(self._message_text(last), names)
            if chosen:
                return self._tool_call_message(chosen)

        return AIMessage(content=self.fallback)

    # -- core methods -----------------------------------------------------
    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        tools = kwargs.get("tools") or self._bound_tools
        tool_choice = kwargs.get("tool_choice") or self._tool_choice

        message = self._script_reply()
        if message is None:
            message = self._heuristic_reply(messages, tools, tool_choice)

        return ChatResult(generations=[ChatGeneration(message=message)])

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        message = self._generate(messages, stop, run_manager, **kwargs).generations[0].message
        text = self._message_text(message)

        if message.tool_calls:
            chunk = AIMessageChunk(content=text, tool_calls=message.tool_calls)
            yield ChatGenerationChunk(message=chunk)
            return

        for piece in re.findall(r"\S+\s*", text):
            if run_manager:
                run_manager.on_llm_new_token(piece)
            yield ChatGenerationChunk(message=AIMessageChunk(content=piece))


# --------------------------------------------------------------------------
# Mock embeddings
# --------------------------------------------------------------------------
class MockEmbeddings(Embeddings):
    """A deterministic embedding model for offline lessons.

    The model hashes each word to a position in a fixed-size vector. Two
    texts that share words get vectors that point in a similar direction.
    """

    def __init__(self, dimension: int = 256) -> None:
        self.dimension = dimension

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            index = int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dimension
            vector[index] += 1.0
        norm = sum(value * value for value in vector) ** 0.5
        if norm:
            vector = [value / norm for value in vector]
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


# --------------------------------------------------------------------------
# Factories used by the notebooks
# --------------------------------------------------------------------------
def get_chat_model(backend: str | None = None, **mock_options: Any) -> BaseChatModel:
    """Return a chat model.

    ``backend`` is "mock" or "openai". A value of None reads the
    ``LLM_BACKEND`` variable. The default is "mock".

    Extra keyword arguments go to :class:`MockChatModel`. The real model
    ignores them, because the real model takes its settings from the
    environment.
    """
    backend = (backend or os.getenv("LLM_BACKEND", "mock")).strip().lower()

    if backend in ("mock", ""):
        return MockChatModel(**mock_options)

    if backend in ("openai", "openai_compatible", "openai-compatible"):
        try:
            from langchain_openai import ChatOpenAI
        except ImportError as error:  # pragma: no cover
            raise ImportError(
                "Install langchain-openai to use the real backend."
            ) from error

        base_url = os.getenv("OPENAI_BASE_URL") or None
        return ChatOpenAI(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            base_url=base_url,
            api_key=os.getenv("OPENAI_API_KEY", "not-needed"),
            temperature=0,
        )

    raise ValueError(f"Unknown backend: {backend!r}. Use 'mock' or 'openai'.")


def get_embeddings(backend: str | None = None) -> Embeddings:
    """Return an embedding model.

    ``backend`` is "mock" or "openai". A value of None reads the
    ``EMBEDDINGS_BACKEND`` variable, then the ``LLM_BACKEND`` variable.
    The default is "mock".
    """
    backend = (
        backend
        or os.getenv("EMBEDDINGS_BACKEND")
        or os.getenv("LLM_BACKEND", "mock")
    )
    backend = backend.strip().lower()

    if backend in ("mock", ""):
        return MockEmbeddings()

    if backend in ("openai", "openai_compatible", "openai-compatible"):
        try:
            from langchain_openai import OpenAIEmbeddings
        except ImportError as error:  # pragma: no cover
            raise ImportError(
                "Install langchain-openai to use the real backend."
            ) from error

        base_url = os.getenv("OPENAI_BASE_URL") or None
        return OpenAIEmbeddings(
            model=os.getenv("OPENAI_EMBEDDINGS_MODEL", "text-embedding-3-small"),
            base_url=base_url,
            api_key=os.getenv("OPENAI_API_KEY", "not-needed"),
        )

    raise ValueError(f"Unknown backend: {backend!r}. Use 'mock' or 'openai'.")


def describe_backend() -> str:
    """Return a short text that tells the reader which backends are active."""
    llm = (os.getenv("LLM_BACKEND", "mock")).strip().lower() or "mock"
    emb = (
        os.getenv("EMBEDDINGS_BACKEND")
        or os.getenv("LLM_BACKEND", "mock")
    ).strip().lower() or "mock"
    return f"chat model backend = {llm!r}, embedding backend = {emb!r}"


__all__ = [
    "DEFAULT_MOCK_REPLY",
    "MockChatModel",
    "MockEmbeddings",
    "describe_backend",
    "get_chat_model",
    "get_embeddings",
]
