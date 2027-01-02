# Cloud Model Availability

**Checked:** 2027-01-02, from provider documentation. No model was deployed or called, and there is no Azure subscription to check yet.

## Summary

- **Haiku 5.5 and Sonnet 5.6 are both listed in Microsoft Foundry** (Azure) as generally available.
- **They are not listed for any Indian or other Asia Pacific region in Foundry.** They are listed for US regions such as East US 2.
- **Whether ZenAssist can use them is not confirmed.** There is no Azure subscription yet. It depends on a paid account, its quota and a test deployment.
- **The judge model, Nemotron 3 Ultra, was not found** in the Foundry model lists.

"Listed" below means that the provider's page names the model. It does not mean that it works in our account.

## Models being considered

| Model | Role in ZenAssist | Microsoft Foundry | Amazon Bedrock | Google Cloud | OpenRouter (used today) |
|---|---|---|---|---|---|
| **Haiku 5.5** | Routing and answers today | Listed, GA | Listed, active | Listed, GA | Listed |
| **Sonnet 5.6** | Possible model for answers | Listed, GA | Listed, active | Listed, GA | Listed |
| **Nemotron 3 Ultra (free)** | Faithfulness judge, evaluation only | **Not found** | Not checked | Not checked | Listed, served by NVIDIA only |

GA = generally available. OpenRouter lists Azure as one of its suppliers for both Claude models. That does not show that our own Azure subscription can use them.

**Model names differ.** Foundry uses `claude-haiku-5-5` and `claude-sonnet-5-6`. OpenRouter uses `anthropic/claude-haiku-5.5` and `anthropic/claude-sonnet-5.6`.

## Azure details

The same facts apply to both Claude models unless stated. Letters refer to [Sources](#sources).

| Topic | What the documentation says | Source |
|---|---|---|
| Seller | A partner model, bought through Azure Marketplace. Microsoft does not sell it directly | M1, M2 |
| Where it runs | Two versions: hosted on Azure, or hosted by Anthropic. With the second, data may be processed outside Azure | M1, M4 |
| Deployment types | Global Standard for both versions. Data Zone Standard (US only) for the Azure version | M1, M4 |
| Regions | US regions such as East US 2. No Claude model is in the Asia Pacific table. South India is in that table, but only for other models. Central India is not in it | M2 |
| Data location (Azure version) | Stored data stays in the chosen Azure geography. Processing follows the deployment type: global, or US only | M4 |
| Subscription | Must be paid, with a billing account in a supported country. Free trial, student, startup credit, credit-only sponsored and Cloud Solution Provider (CSP) subscriptions are not supported | M5 |
| Price | Same as the Claude API: Haiku $0.10 input and $0.50 output, Sonnet $2 and $10, per million tokens. US Data Zone costs 1.1 times as much | A2 |
| Batch processing | Not supported on Foundry | A1 |
| Earliest retirement | Haiku: October 7, 2027. Sonnet: December 21, 2027 | A3 |

Haiku's price applies to prompts up to 100,000 tokens. ZenAssist's prompts are far smaller.

**Default quota, Global Standard** (M3)

| Model | Pay-as-you-go | Enterprise |
|---|---|---|
| Haiku 5.5 | 40 requests and 40,000 input tokens a minute | 10,000 requests and 10 million input tokens a minute |
| Sonnet 5.6 | 5,000 requests and 5 million input tokens a minute | Same |

The page warns that the default limit can be zero, so check the real quota in the subscription. On pay-as-you-go, Haiku's token limit allows about 15 policy questions a minute. This is an estimate: the Day 16 usage log shows about 1,100 input tokens for routing and about 1,600 for an answer.

## Assumptions that still need verification

| # | Assumption | Status | How to verify |
|---|---|---|---|
| 1 | Our Azure subscription can buy Claude models | **Not possible yet.** There is no Azure subscription. The developer will create an account later | Create a paid pay-as-you-go account. A free trial cannot buy Claude |
| 2 | India is a supported country for buying and using Claude | **India is listed.** Checked by the developer on 2027-01-02 | Confirm the billing country when the Azure account is created. Lists: [Anthropic](https://www.anthropic.com/supported-countries), [Foundry region policy](https://aka.ms/supported_anthropic_regions) |
| 3 | We have enough quota | **Not verified.** Needs the Azure account first | Check the quota page in the Foundry portal |
| 4 | Employee questions and policy text may be processed outside India | **Not verified.** Needs a decision, because Foundry lists no Indian region for Claude | Ask IT Security and Legal |
| 5 | Haiku 5.5 hosted on Azure can be deployed as Global Standard | **Sources conflict.** M1 and M3 say yes. The region table in M2 shows only the Anthropic-hosted version | Try it in the Foundry portal |
| 6 | The current code works with Foundry | **Not verified.** `claude_client.py` is written for OpenRouter through the OpenAI SDK | Test one call with synthetic data, after approval |
| 7 | Prompt caching works on Foundry | **Documented by Microsoft, not tested** | Make two identical calls and check the cached tokens |
| 8 | The judge can move to Azure | **Not supported by the evidence** | Keep it on OpenRouter for evaluation, or choose and re-check another judge |
| 9 | Answers will be as good and as fast on Azure | **Not verified.** All measurements so far are through OpenRouter | Repeat the routing, faithfulness and latency checks |

## What this means for ZenAssist

- **Do not plan on Azure-hosted Claude yet.** Settle items 1, 3 and 4 first, because any one of them could rule it out.
- **The app and the model do not need the same cloud.** ZenAssist could run on Azure and still call the model elsewhere. The approved provider and data location would still need agreement.
- **If data must stay in India,** Bedrock is the only option found so far. It lists an India profile for both models that routes between Mumbai and Hyderabad (B1, B2). Access from our account is not verified.
- **ADR 0001 does not change.** Both of its models are listed on Azure. Known limit: Sonnet not tested with policy text, so it still has to pass the quality test first.
- **Batch savings would not apply on Foundry.** The [caching and batch evaluation](caching_and_batch_evaluation.md) assumes OpenRouter.

## Sources

All were read on 2027-01-02. Microsoft's pages M1 to M5 were last updated on 2026-12-16.

| ID | Page |
|---|---|
| M1 | [Claude models in Foundry](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/claude-models) |
| M2 | [Foundry models from partners](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/models-from-partners) |
| M3 | [Claude quotas and limits](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/claude-models-quotas-limits) |
| M4 | [Claude hosting comparison](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/claude-models-hosting-comparison) |
| M5 | [Use Claude models in Foundry](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/how-to/use-foundry-models-claude) |
| A1 | [Anthropic: Claude in Microsoft Foundry](https://platform.claude.com/docs/en/build-with-claude/claude-in-microsoft-foundry) |
| A2 | [Anthropic: pricing](https://platform.claude.com/docs/en/about-claude/pricing) |
| A3 | [Anthropic: model deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations) |
| B1 | [Bedrock: Haiku 5.5](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-haiku-5-5.html) |
| B2 | [Bedrock: Sonnet 5.6](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html) |
| G1 | [Google Cloud: Claude models](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/partner-models/claude) |
| O1 | OpenRouter: [Haiku 5.5](https://openrouter.ai/anthropic/claude-haiku-5.5), [Sonnet 5.6](https://openrouter.ai/anthropic/claude-sonnet-5.6), [Nemotron 3 Ultra](https://openrouter.ai/nvidia/nemotron-3-ultra-550b-a55b:free) |

The pages were read with an AI tool, which received some parts as summaries. Also, availability changes often. Check again before deploying.
