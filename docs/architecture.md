# ZenAssist Architecture

This diagram shows what the code does today. The dashed grey box is not built yet.

```mermaid
flowchart TB
    subgraph UI["UI and clients"]
        WEB["Web UI<br/>(not built yet)"]
        HTTP["HTTP client"]
        TERM1["Terminal chat<br/>python -m app.router"]
        TERM2["Terminal chat<br/>python -m app.conversation"]
        MCPC["MCP client<br/>e.g. Claude Code"]
    end

    API["API (FastAPI)<br/>/ask, /ask/stream, /health<br/>app/main.py"]

    subgraph CHAT["Chat (terminal only)"]
        ROUTER["Router<br/>code picks the path<br/>app/router.py"]
        LOOP["Conversation + tool loop<br/>Claude picks the tool<br/>app/conversation.py<br/>app/tool_loop.py"]
    end

    MCP["MCP server (read-only)<br/>search_policies, get_policy_owner<br/>mcp_server/server.py"]

    subgraph RAG["RAG"]
        ANSWER["Answer with citations<br/>app/rag_answer.py"]
        RETRIEVE["Retriever switch<br/>vector, hybrid, rerank, rewrite, filter<br/>app/retriever_switch.py"]
    end

    TOOLS["Tools<br/>get_policy_owner, propose_ticket, create_ticket<br/>app/tools.py"]
    LLM["Model client<br/>claude_client.py"]
    OPENROUTER["OpenRouter API<br/>(external)"]

    subgraph DATA["Data"]
        VECTOR[("Vector store<br/>ChromaDB, data/chroma")]
        INGEST["Ingestion<br/>app/ingestion.py"]
        POLICIES[/"Policy files<br/>data/policies"/]
        CONTACTS[/"Owner contacts<br/>config/policy_contacts.json"/]
        TICKETS[("Mock tickets<br/>tickets.jsonl")]
    end

    subgraph LOGS["Logging"]
        DECISIONS[("Decision log<br/>logs/agent_decisions.jsonl")]
        USAGE[("Model usage and cost<br/>logs/llm_usage.jsonl")]
    end

    HTTP --> API
    TERM1 --> ROUTER
    TERM2 --> LOOP
    MCPC -->|stdio| MCP

    API --> ANSWER
    ROUTER -->|policy question| ANSWER
    LOOP -->|policy search| RETRIEVE
    CHAT -->|owner or ticket| TOOLS
    CHAT --> LLM
    MCP --> RETRIEVE
    MCP -->|owner lookup only| TOOLS

    ANSWER --> RETRIEVE
    ANSWER --> LLM
    LLM --> OPENROUTER
    RETRIEVE --> VECTOR

    POLICIES --> INGEST --> VECTOR
    TOOLS --> POLICIES
    TOOLS --> CONTACTS
    TOOLS -->|after user says yes| TICKETS

    CHAT -.-> DECISIONS
    LLM -.->|logged by the calling module| USAGE

    classDef planned fill:#f5f5f5,stroke:#999,color:#666,stroke-dasharray:5 5
    class WEB planned
```

Solid arrows are calls or data flow. Dotted arrows are log writes. An arrow from the Chat box applies to both parts inside it.

To follow a policy question or a ticket request step by step, see [data_flow.md](data_flow.md).

## Components

| Component | What it does today |
|---|---|
| UI | No web UI exists. Users reach ZenAssist through HTTP, two terminal chats or an MCP client |
| API | Answers policy questions only. It calls RAG directly and does not use the router |
| Router | Sorts a message into policy question, owner lookup, ticket, out of scope or unclear. Code then runs the matching path. Runs from the terminal only |
| Conversation + tool loop | A separate chat that remembers earlier turns. Claude chooses the tool, but code creates the ticket |
| RAG | Finds the 4 closest policy chunks and asks Claude for a cited answer. Replies "not found" if the best match is too weak |
| Tools | Look up a policy owner, and propose or create a mock ticket. A ticket needs the user's yes |
| MCP server | Gives MCP clients policy search and owner lookup. It makes no model calls and cannot create tickets |
| Vector store | ChromaDB on local disk, filled by `python -m app.ingestion` |
| Logging | Decision log for the router and conversation chat. Usage log for successful model calls |

The API and the MCP server do not write to the decision log. They use standard Python logging, as do the other modules; this is not drawn.
