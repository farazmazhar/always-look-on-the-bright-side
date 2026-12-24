# Architecture of the PydanticAI + LangGraph agent

This file describes the agent in `pydanticai_langgraph_agent.ipynb`.
The agent answers a question in four stages. LangGraph controls the stages.
PydanticAI controls the reasoning inside each stage.

## The picture

The diagram uses Mermaid. GitHub and VS Code render Mermaid text as a picture.

```mermaid
flowchart TD
    START([START]) --> plan

    subgraph LG["LangGraph: control flow"]
        plan["plan node<br/>PydanticAI planner<br/>output: Plan"]
        work["work node<br/>PydanticAI worker<br/>tools: lookup, calculator<br/>output: Finding"]
        review["review node<br/>PydanticAI reviewer<br/>output: Verdict"]
        finalize["finalize node<br/>PydanticAI writer<br/>output: Answer"]
    end

    plan --> work
    work --> more{"steps left?"}
    more -- "yes" --> work
    more -- "no" --> review
    review --> ok{"approved or<br/>revisions >= 2?"}
    ok -- "no" --> plan
    ok -- "yes" --> finalize
    finalize --> STOP([END])

    work -. "runs tools" .-> tools[["lookup<br/>calculator"]]
    review -. "writes" .-> state[/"AgentState"/]
    state -. "reads" .-> plan
```

## The two layers

| Layer | Library | Job |
|---|---|---|
| Control flow | LangGraph | Run the nodes. Pick the next node. Keep the state. |
| Reasoning | PydanticAI | Call the model. Validate the output. Run the tools. |
| Data shape | Pydantic | Define `Plan`, `Finding`, `Verdict`, and `Answer`. |
| Tools | Python | `lookup` reads a table. `calculator` does arithmetic. |

## The nodes

| Node | PydanticAI agent | Output type | Job |
|---|---|---|---|
| `plan` | planner | `Plan` | Make an ordered list of steps. |
| `work` | worker | `Finding` | Do one step. Call one tool. Report the result. |
| `review` | reviewer | `Verdict` | Approve or reject the findings. |
| `finalize` | writer | `Answer` | Write the final answer. |

## The shared state

LangGraph moves one `AgentState` between the nodes.

| Field | Type | Meaning |
|---|---|---|
| `question` | `str` | The user question. |
| `plan` | `Plan` or `None` | The current plan. |
| `findings` | `list[Finding]` | One finding per finished step. |
| `verdict` | `Verdict` or `None` | The latest review. |
| `answer` | `str` | The final answer. |
| `revisions` | `int` | The number of reviews. It stops the loop. |

## The data flow

1. `START` sends the state to `plan`.
2. `plan` runs the planner. The planner returns a `Plan`. The node clears the
   findings and stores the plan.
3. The graph goes to `work`.
4. `work` runs the worker on the next step. The worker calls one tool. The node
   appends a `Finding`.
5. The edge after `work` goes back to `work` while steps remain. It goes to
   `review` when the plan is done.
6. `review` runs the reviewer. The reviewer returns a `Verdict`. The node adds
   one to `revisions`.
7. The edge after `review` goes back to `plan` on a reject. It goes to
   `finalize` on an approval or when `revisions` is at the limit.
8. `finalize` runs the writer. The writer returns an `Answer`. The node stores
   the answer text.
9. `finalize` goes to `END`.

## Why the design is split this way

- The typed models make each stage testable on its own.
- The graph makes the order and the loop visible. The trace shows the node names.
- The `revisions` counter bounds the retry loop. A loop without a bound can run
  forever.
- One model per stage keeps each instruction short and each output small.

## Notes

- The default backend is mock. The mock uses a local Python function for each
  agent. It needs no API key and no network.
- Set `LLM_BACKEND=openai` to use a real OpenAI-compatible model.
- `graph.get_graph().draw_mermaid()` prints the same picture from the compiled
  graph. Section 13 of the notebook shows the output.
