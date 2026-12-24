# Repo Overview

Personal learning repo organized by language/platform. No shared build system — each leaf project/directory is self-contained.

## Structure

- **`go/learning_golang/`** — Go language learning
  - `benchmark/` — cross-language benchmarks (Go vs Python vs Rust)
  - `coursework/` — numbered lesson folders (1_IntroductionAndSetup, 2_YourFirstGoFile, …)
  - `projects/` — standalone Go projects (currently `bill_generator_api`)

- **`azure/`** — Azure cloud learning
  - `AZ-900/` — Microsoft Azure Fundamentals (AZ-900) study notes, organized as numbered markdown files covering cloud concepts, architecture, compute, networking, storage, identity/security, management/governance, plus a cheatsheet and index

- **`python/`** — Python learning & experiments
  - `a2ui-demo/` — A2UI (Agent-to-User Interface) v1.0 playground: an OpenRouter LLM streams declarative UI JSON over SSE (FastAPI) to a hand-written vanilla JS renderer with a protocol inspector
  - `ag-ui-demo/` — AG-UI (Agent-User Interaction Protocol) 1.0 trip planner: a FastAPI agent streams typed events to a vanilla JS app built on the official client, showing shared state, frontend tools, approval interrupts, and an event inspector; runs without an API key
  - `agui-a2ui-demo/` — AG-UI and A2UI in three lessons (each alone, then A2UI carried inside AG-UI) around a dinner-party planner: every on-screen element has a badge explaining the protocol feature behind it; OpenRouter sign-in (OAuth PKCE) and model picker, plus a scripted agent that needs no login
  - `ai-engineering/` — LangChain, LangGraph, and ReAct agent interactive notebooks, with a mock or OpenAI-compatible model backend
  - `enhancing-maingate-ipcam-with-opencv/` — Jupyter notebook for OpenCV + face_recognition on IP camera
  - `prettymaps-demo/` — Jupyter notebook for prettymaps experimentation

- **`ai/`** — AI/ML courses from Udemy & other platforms
  - `AI A-Z [2026] - [Udemy]/` — AI course
  - `LangChain- Agentic AI Engineering - [Udemy]/` — LangChain agentic AI course

## Conventions

- No centralized package manager or build orchestration
- Each project/subfolder manages its own dependencies
- Go projects use `go.mod` / `go.sum`
- Python projects are standalone Jupyter notebooks or scripts
- Coursework folders follow `N_TopicName` naming for linear progression

## Course Note-Taking Conventions (`ai/` courses)

- Each course has a top-level `COURSEDETAILS.md` with metadata and syllabus
- Section folders: `sNN-topic-name` (e.g., `s02-gist-of-langchain`), zero-padded two-digit NN
- Lecture notes: `lecture-NN-lecture-name.md` (e.g., `lecture-06-what-is-langchain.md`)
- When user says "section N, lecture M" — create folder if new, then create lecture file
- When user says only "lecture M" — use the last section that was created
