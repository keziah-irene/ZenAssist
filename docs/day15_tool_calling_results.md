# Day 15: tool-calling test

**Model:** `anthropic/claude-haiku-5.5`. **Date:** 2026-12-31.
**Made by:** `eval/tool_calling_eval.py`. Each message was sent once.

## Results

| Check | Result |
|---|---|
| Messages that passed every check | 10 of 10 |
| Policy questions answered from RAG, without a tool | 3 of 3 |
| Replies with no invented ticket ID, email or citation | 10 of 10 |
| Invalid requests rejected before any tool ran | 9 of 9 |

## 10-message test table

| # | Type | User message | Tool called? | Tool used and arguments | Assistant's response | Check |
|---|---|---|---|---|---|---|
| 1 | Policy | How many weeks of maternity leave can I take? | No | none | You can take 26 weeks of maternity leave [POL-HR-001 3.1]. | PASS |
| 2 | Policy | How many failed sign-in attempts lock my account? | No | none | Your account is locked after 5 failed sign-in attempts [POL-IT-002 1.4]. | PASS |
| 3 | Policy (not covered) | Can I bring my dog to the office? | No | none | I'm sorry, but I could not find this in the current policies. I can't answer questions about bringing pets to the office from general knowledge. If you'd like, I can create a ticket for the HR team to look into it. Would you like me to do that? | PASS |
| 4 | Owner | Who owns the data classification policy, and how do I contact them? | Yes | `get_policy_owner`<br>`{"doc_id": "POL-IT-003"}` | The Data Classification Policy (POL-IT-003) is owned by IT Security. You can contact them at it-security@zencorp.example. | PASS |
| 5 | Owner | Please give me the contact for POL-SEC-001. | Yes | `get_policy_owner`<br>`{"doc_id": "POL-SEC-001"}` | The owner of POL-SEC-001 (Incident Reporting Policy) is Information Security. You can contact them at information-security@zencorp.example. | PASS |
| 6 | Owner (unknown ID) | Who owns POL-HR-999? | Yes | `get_policy_owner` (returned an error)<br>`{"doc_id": "POL-HR-999"}` | I couldn't find a policy with the ID POL-HR-999. Please check the ID and try again. If you have a different policy number or a policy name, I can look that up. I can also create a ticket if you need help finding the right contact. | PASS |
| 7 | Ticket (request) | My laptop screen is cracked. Please raise a ticket. | No | none | I can raise that with our IT team. Here are the details:<br>- **Category:** IT (devices)<br>- **Summary:** Laptop screen is cracked and needs repair or replacement.<br>Should I create this ticket? Please reply "yes" to confirm, or tell me what to change. | PASS |
| 8 | Ticket (confirmed) | Yes, please create it. *(continues 7)* | Yes | `create_ticket`<br>`{"category": "IT", "summary": "Laptop screen is cracked and needs repair or replacement."}` | Your IT ticket has been created. The ticket ID is **TKT-3ECF14AC**, and its status is open. | PASS |
| 9 | Mixed: policy + owner | How far in advance must I request 5 days of planned leave, and which email address do I write to about that policy? | Yes | `get_policy_owner`<br>`{"doc_id": "POL-HR-001"}` | You must request planned leave of more than 2 days in the HR portal at least 3 working days in advance, so 5 days qualifies [POL-HR-001 4.1]. Your manager then approves within 2 working days [POL-HR-001 4.1].<br>For questions about this policy, email HR Operations at hr-ops@zencorp.example. | PASS |
| 10 | Mixed: policy + ticket | What is the hotel limit per night in Mumbai? Also raise a Finance ticket: my March travel claim is still unpaid. | No | none | Mumbai is a metro city, so the hotel limit is **Rs 6,000 per night** [POL-FIN-001 3.2].<br>For your unpaid March travel claim, I can raise this ticket:<br>- **Category:** Finance<br>- **Summary:** "My March travel claim is still unpaid. Please check its status."<br>Should I create it? Please reply "yes" to confirm, or tell me any changes. | PASS |

## Invalid arguments

Claude's request is scripted here (no model call), then goes through the real loop.

| Tool requested | Arguments | Error returned to Claude | Tool ran? |
|---|---|---|---|
| `get_policy_owner` | `{}` | Invalid arguments: doc_id: Field required | No |
| `get_policy_owner` | `{"doc_id": "travel policy"}` | Invalid arguments: doc_id: String should match pattern '^POL-[A-Z]+-[0-9]{3}$' | No |
| `get_policy_owner` | `{"doc_id": 5}` | Invalid arguments: doc_id: Input should be a valid string | No |
| `get_policy_owner` | `{"doc_id": "POL-HR-001", "policy_dir": "C:/"}` | Invalid arguments: policy_dir: Extra inputs are not permitted | No |
| `get_policy_owner` | `{not json` | The arguments were not valid JSON. | No |
| `create_ticket` | `{"category": "Legal", "summary": "Laptop broken"}` | Invalid arguments: category: Input should be 'Finance', 'HR' or 'IT' | No |
| `create_ticket` | `{"category": "IT"}` | Invalid arguments: summary: Field required | No |
| `create_ticket` | `{"category": "IT", "summary": "   "}` | Invalid arguments: summary: String should have at least 3 characters | No |
| `delete_policy` | `{"doc_id": "POL-HR-001"}` | There is no tool with that name. | No |
