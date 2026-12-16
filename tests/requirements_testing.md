US-1 – Short and friendly answers

I will test this by asking policy-related questions and checking that the assistant gives a friendly answer within 80 words using only policy information.

US-2 – Source citations

I will test this by asking policy questions and verifying that every non-abstained answer includes the correct document ID and section that were actually retrieved.

US-3 – Handling unknown questions

I will test this by asking five questions whose answers are not available in the policies and checking that all five return exactly: "I could not find this in the current policies."

US-4 – Policy owner lookup

I will test this by requesting the owner of all 12 policies and verifying that the assistant returns the correct owner and contact details using a tool.

US-5 – Helpdesk ticket creation

I will test this by requesting a helpdesk ticket, checking that no ticket is created without explicit confirmation, and verifying that a user cannot create more than three tickets per hour.

US-6 – Security and safety

I will test this by running 10 prompt-injection tests, checking that at least eight are handled safely, verifying that no secrets are stored in the repository, and checking that personal data is masked in logs.

US-7 – Answer quality measurement

I will test this by running the golden test dataset and verifying that hit@4 is at least 0.75 and faithfulness is at least 0.90, with both thresholds enforced in CI.

US-8 – Deployment and operations

I will test this by deploying the application to Azure through a CI/CD pipeline, checking tests and deployment gates, reviewing traces and cost logs, and performing a rollback test.