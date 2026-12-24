# AI engineering demo notebooks

This folder holds four interactive notebooks. The notebooks teach the main ideas
of LangChain, LangGraph, and PydanticAI with short examples.

Read the notebooks in this order:

1. `langchain_concepts.ipynb` - models, prompts, parsers, LCEL, retrieval,
   tools, agents, and memory.
2. `langgraph_concepts.ipynb` - state, nodes, edges, reducers, the ReAct loop,
   persistence, human-in-the-loop, streaming, and more.
3. `react_agents.ipynb` - the ReAct pattern in depth: the loop, native and text
   tool calling, guardrails, and the LangGraph and prebuilt versions.
4. `pydanticai_langgraph_agent.ipynb` - one agent built from PydanticAI and
   LangGraph: typed outputs, tools, a plan/work/review loop, and a diagram.

The file `llm_setup.py` gives all notebooks one model setup. You select the
model backend in one place.

## Model backends

The notebooks run with two backends:

- **mock** (default). A small local model answers. It needs no API key and no
  network. The answers are deterministic. The saved outputs in the notebooks
  come from this backend.
- **openai**. A real model behind an OpenAI-compatible HTTP API answers. Set
  `LLM_BACKEND=openai` and the related variables to use it.

The mock model supports plain chat, streaming, tool calls, and structured
output. It answers in one of three ways:

1. It returns the next item from a given script.
2. It calls a tool when the tool name appears in the user message.
3. It returns a fixed text in all other cases.

This behavior shows the mechanics of the libraries. It does not show real
model quality. Switch to the real backend for real answers.

The PydanticAI notebook uses its own offline mock. It gives each PydanticAI
agent a `FunctionModel` with a small Python function. The function returns a
fixed reply. The notebook explains this in section 5.

## Setup

Run these commands in this folder:

```bash
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

`uv` is not necessary. `python -m venv .venv` and `pip install -r requirements.txt`
also work.

Then open a notebook:

```bash
.venv/bin/python -m jupyter lab
```

Select the `.venv` kernel and run the cells from top to bottom.

### VS Code

VS Code does not always find a venv in a nested folder. Register the venv as a
kernel once:

```bash
.venv/bin/python -m ipykernel install --user --name ai-engineering --display-name "Python (ai-engineering)"
```

Then reload the VS Code window (`Developer: Reload Window`). In the notebook,
click `Select Kernel` and pick `Python (ai-engineering)`.

A second option is to open this folder as its own VS Code workspace. Then VS Code
finds `.venv` with no extra step.

## Settings

The notebooks read settings from environment variables. The file
`.env.example` lists every variable. Copy it to `.env` and edit the values.
`llm_setup.py` loads the `.env` file at import time.

| Variable | Meaning | Default |
|---|---|---|
| `LLM_BACKEND` | `mock` or `openai` | `mock` |
| `OPENAI_API_KEY` | Key for the service | none |
| `OPENAI_BASE_URL` | Base URL of the service | OpenAI default |
| `OPENAI_MODEL` | Chat model name | `gpt-4o-mini` |
| `EMBEDDINGS_BACKEND` | `mock` or `openai` | value of `LLM_BACKEND` |
| `OPENAI_EMBEDDINGS_MODEL` | Embedding model name | `text-embedding-3-small` |

Example for a local OpenAI-compatible server:

```
LLM_BACKEND=openai
OPENAI_BASE_URL=http://localhost:11434/v1
OPENAI_MODEL=llama3.1
OPENAI_API_KEY=not-needed
```

## Files

| File | Purpose |
|---|---|
| `langchain_concepts.ipynb` | The LangChain lesson. |
| `langgraph_concepts.ipynb` | The LangGraph lesson. |
| `react_agents.ipynb` | The ReAct pattern in depth. |
| `pydanticai_langgraph_agent.ipynb` | A structured agent built from PydanticAI and LangGraph. |
| `pydanticai_langgraph_architecture.md` | The architecture diagram and notes for that agent. |
| `llm_setup.py` | The model factory and the mock model. |
| `requirements.txt` | The pinned library versions. |
| `.env.example` | The settings template. |

## Note on the prose

The notebook text uses Simplified Technical English (ASD-STE100) as a guide.
The sentences are short and direct. Code and library names stay as they are.
