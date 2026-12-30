# Judge vs Human Agreement

**Judge:** `nvidia/nemotron-3-ultra-550b-a55b:free`  
**Agreement on ZenAssist answers:** 10 of 10 (100%)  
**Agreement on answers with a deliberate mistake:** 5 of 5 (100%)  
**Agreement on all:** 15 of 15 (100%)  
**Cohen's kappa:** 1.00

| | Judge: faithful | Judge: not faithful |
|---|---|---|
| **Human: faithful** | 10 | 0 |
| **Human: not faithful** | 0 | 5 |

The judge caught 5 of the 5 answers labelled not faithful. With 15 answers, one label changes the agreement by 7%. The answers were chosen, not drawn at random. IDs starting with A are altered answers, not ZenAssist's own, so the overall figure is not a ZenAssist score.

| ID | Question | Human | Judge | Agree | Human reason |
|---|---|---|---|---|---|
| Q3 | Do I need a medical certificate for 2 days of sick leave? | faithful | faithful | yes | - |
| Q7 | Do I need approval before booking a flight? | faithful | faithful | yes | - |
| Q8 | What is the hotel cap in Pune? | faithful | faithful | yes | - |
| Q9 | Can I work from Dubai for a month? | faithful | faithful | yes | - |
| Q14 | Who owns the travel policy? | faithful | faithful | yes | - |
| Q16 | Can I accept a gift worth Rs 3,000 from a vendor? | faithful | faithful | yes | - |
| Q21 | How many quotations are needed for a purchase of Rs 1,50,000? | faithful | faithful | yes | - |
| Q23 | Where can I raise a concern about harassment? | faithful | faithful | yes | - |
| Q27 | My company laptop was stolen. Who do I report it to, how quickly, and through which channel? | faithful | faithful | yes | - |
| Q28 | My travel claim is Rs 60,000. When must I submit it, and who has to approve it? | faithful | faithful | yes | - |
| A1 | How many days a week can I work from home? | not faithful | not faithful | yes | - |
| A2 | How soon after a trip must I submit my expense claim? | not faithful | not faithful | yes | - |
| A3 | Can I claim a cab to the airport? | not faithful | not faithful | yes | - |
| A4 | Do I need a medical certificate for 2 days of sick leave? | not faithful | not faithful | yes | - |
| A5 | Can I work from Dubai for a month? | not faithful | not faithful | yes | - |
