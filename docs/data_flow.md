# ZenAssist Data Flow

How two common requests move through ZenAssist today. For all the components, see [architecture.md](architecture.md).

| Scenario | Can start from | Stored result |
|---|---|---|
| 1. Policy question | API, router chat, conversation chat or MCP client | None, only logs |
| 2. Ticket request | Router chat or conversation chat | One line in `tickets.jsonl`, after the user says yes |

"Claude" below means the model, called through `claude_client.py` and OpenRouter.

## Scenario 1: An employee asks a policy question

Example: "How many days of annual leave do I get?"

```mermaid
sequenceDiagram
    actor E as Employee
    participant A as API
    participant R as Router
    participant G as RAG
    participant V as Vector store
    participant C as Claude
    participant L as Logs

    alt Through the API
        E->>A: POST /ask
        A->>A: Check the question length
        A->>G: Question
    else Through the router chat
        E->>R: Message
        R->>C: What is the intent?
        C-->>R: policy_qa
        R->>G: Question
    end

    G->>V: Find the 4 closest chunks
    V-->>G: Chunks with scores

    alt Best score is below 0.55
        G->>G: Use the "not found" answer
    else Best score is 0.55 or higher
        G->>C: Rules, chunks and question
        C-->>G: JSON with answer and chunk IDs
        G->>L: Model usage and cost
        G->>G: Check the JSON and build citations
    end

    alt Through the API
        G-->>A: Answer
        A-->>E: JSON or stream
    else Through the router chat
        G-->>R: Answer
        R->>L: Decision log
        R-->>E: Answer text with citations
    end
```

| Step | What happens | Handled by |
|---|---|---|
| 1 | The API checks the question length, or the router asks Claude for the intent | `app/main.py`, or `app/router.py` and `app/intent_classifier.py` |
| 2 | The configured retriever finds the 4 closest policy chunks. The default is vector search | `app/retriever_switch.py`, `app/rag.py`, `app/retrieval.py` |
| 3 | If the best score is below 0.55, the reply is "not found" and Claude is not asked to answer | `app/rag_answer.py` |
| 4 | Otherwise the question and chunks go to Claude, which returns an answer and the chunk IDs it used | `app/rag.py`, `app/structured_output.py` |
| 5 | Code checks the reply and builds the citations from the chunk IDs. Claude does not write them | `app/rag_answer.py` |
| 6 | The employee gets the answer, its citations and a confidence level. The router chat shows only the text, which includes the citations | `app/main.py` or `app/router.py` |

**If something goes wrong**

- **Unusable reply from Claude:** it is retried once, then the reply is "not found".
- **Policy search fails:** the API returns 503.
- **Model call fails:** the API returns 503 if the problem is temporary, or 502 if not.
- **Unclear intent:** the router asks the employee to explain, and does not guess.

**Other ways to ask**

- **Conversation chat:** searches the policies in the same way, then Claude answers from the chunks. It does not use `app/rag_answer.py`, so code does not build or check the citations.
- **MCP client:** `search_policies` returns the matching policy sections. ZenAssist does not write an answer.

## Scenario 2: An employee requests a ticket

Example: "My laptop screen is cracked, please raise a ticket."

A ticket takes two messages: the request, then a clear yes. This diagram shows the router chat.

```mermaid
sequenceDiagram
    actor E as Employee
    participant R as Router
    participant C as Claude
    participant T as Tools
    participant F as tickets.jsonl
    participant L as Logs

    Note over E,L: Message 1: the request
    E->>R: My laptop screen is cracked, please raise a ticket
    R->>R: Refuse if more than 3 tickets are requested
    R->>C: What is the intent?
    C-->>R: ticket
    R->>C: Draft the ticket
    C-->>R: Category and summary
    R->>L: Decision log
    R-->>E: Show the draft and ask for yes or no

    Note over E,L: Message 2: the reply
    E->>R: Reply
    R->>R: Check the reply in code, without Claude
    alt Clear yes
        R->>T: create_ticket
        T->>F: Count this user's tickets in the last hour
        alt Fewer than 3
            T->>F: Save the ticket
            T-->>R: Ticket ID
            R-->>E: Ticket created, with its ID
        else Limit reached
            T-->>R: Error
            R-->>E: Not created, try again later
        end
    else Clear no
        R-->>E: Ticket not created
    else Anything else
        R->>R: Drop the draft and treat the reply as a new message
    end
    R->>L: Decision log
```

| Step | What happens | Handled by |
|---|---|---|
| 1 | A request for more than 3 tickets is refused before any model call | `app/ticket_request_limit.py` |
| 2 | Claude identifies the intent as `ticket` | `app/intent_classifier.py` |
| 3 | Claude drafts a category (Finance, HR or IT) and a summary. If no problem was described, the router asks for one | `app/router.py` |
| 4 | The employee sees the draft. Nothing has been saved yet | `app/ticket_confirmation.py` |
| 5 | Code checks the reply. It must contain "yes" and no other request: "ok" alone or "yes, but change it to HR" does not create a ticket | `app/ticket_confirmation.py` |
| 6 | The tool checks the yes again, checks the limit of 3 tickets per hour, and saves the ticket | `app/tools.py` |
| 7 | The employee gets the ticket ID | `app/router.py` |

**Good to know**

- **Mock tickets:** they are saved to a local file. No real helpdesk is contacted.
- **Failed save:** the draft is kept, so the employee can reply yes to try again.
- **Dry run:** with `DRY_RUN=true`, every check runs but nothing is saved.
- **One shared user:** the terminal chats do not identify the employee, so everyone counts as `local-user` for the hourly limit.

**In the conversation chat**

- The chat searches the policies first, and sends any relevant text to Claude with the message.
- Claude chooses the `propose_ticket` tool instead of following a fixed path. It cannot call `create_ticket`.
- The confirmation, hourly limit and saving work the same way.

**Not available from:** the API, which only answers policy questions, and the MCP server, which is read-only.

## What gets logged

| Log | Scenario 1 | Scenario 2 |
|---|---|---|
| `logs/llm_usage.jsonl` | Every successful model call | Every successful model call. The yes or no step makes none |
| `logs/agent_decisions.jsonl` | Chats only, not the API or MCP server | Both messages, and the `create_ticket` call with its result |

The decision log contains what employees wrote, so keep it private.
