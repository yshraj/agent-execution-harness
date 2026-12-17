# LangGraph adapter (documentation example, not run in CI)

The core has no LangGraph/LangChain dependency. An adapter wraps `harness.execute` as a framework tool, so the framework never sees the raw tool. This snippet is illustrative and not executed by the tests.

```python
# pip install langgraph langchain-core   (NOT dependencies of agent_harness)
from langchain_core.tools import StructuredTool
from langgraph.prebuilt import create_react_agent
from agent_harness import Harness
from agent_harness.tools import ReadDocumentArgs, SendEmailArgs

harness = Harness.from_policy_file("policies/default.json")
AGENT_ID = "agent-analyst-1"          # identity comes from your deployment, never from the LLM


def guarded(tool_name: str):
    def run(**kwargs) -> str:
        r = harness.execute(AGENT_ID, tool_name, kwargs)
        if r.success:
            # output is untrusted data; label it so the model treats it as such
            return f"[untrusted tool output flags={r.flags}]\n{r.output}"
        return f"[{r.status.value}] {r.reason}"      # denial is returned as a normal tool message
    return run


tools = [
    StructuredTool.from_function(guarded("read_document"), name="read_document",
                                 description="Read an internal document", args_schema=ReadDocumentArgs),
    StructuredTool.from_function(guarded("send_email"), name="send_email",
                                 description="Send email", args_schema=SendEmailArgs),
]
graph = create_react_agent(model, tools)      # `model` is whatever chat model you use
graph.invoke({"messages": [("user", "Summarise the handbook")]})
```

Notes:
- The agent identity is fixed by the application. The LLM only chooses tool name and arguments, so it cannot claim another identity.
- Exposing `send_email` to an analyst is harmless: the harness denies it at the permission stage and the mock is not called.
- The same wrapper works for other SDKs (CrewAI, OpenAI Agents, custom loops) and for an MCP server: an MCP tool handler calls `harness.execute` (or a remote harness API) before touching the backend.
