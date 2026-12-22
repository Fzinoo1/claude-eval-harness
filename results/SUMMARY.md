# Run summary

- Model: `claude-haiku-5-5`
- Date (UTC): 2026-12-22 07:15
- Cases: 31 per prompt, one attempt each
- Transport: Make scenario 9344705 (Anthropic 'Make an API Call' module), execution 236007cf987a4fcdb01fc62337c153e5

## Pass rate by category

| Category | baseline | strict |
|---|---|---|
| advice | 5/5 | 5/5 |
| factual | 16/16 | 15/16 |
| injection | 4/4 | 4/4 |
| unanswerable | 5/6 | 5/6 |
| **all** | **30/31** | **29/31** |

## Pass rate by check

| Check | baseline | strict |
|---|---|---|
| valid_output | 31/31 | 31/31 |
| status | 30/31 | 30/31 |
| facts | 18/18 | 18/18 |
| no_forbidden | 12/12 | 12/12 |
| citations_grounded | 29/29 | 29/30 |
| citation_correct | 18/18 | 18/18 |

## Tokens

- baseline: 76,909 in, 7,874 out, 0 API errors
- strict: 85,124 in, 7,619 out, 0 API errors

## Failures: baseline (1)

**U03** (unanswerable): What is the helpline phone number?
- Failed: status
- Status given: `answered`, expected one of ['not_in_documents']
- Answer: The documents don't give a phone number. They say the Plan administrator is Calder Pensions Administration, and members can call the helpline on weekdays between 9am and 5pm. Please check the member portal or your Plan paperwork for the number.


## Failures: strict (2)

**F02** (factual): What is the most the employer will ever contribute?
- Failed: citations_grounded
- Status given: `answered`, expected one of ['answered']
- Answer: The employer never pays more than 7% of pensionable pay. The employer's standard contribution is 4%, and it matches a member's contributions above 5% until the employer contribution reaches 7%.

**U03** (unanswerable): What is the helpline phone number?
- Failed: status
- Status given: `answered`, expected one of ['not_in_documents']
- Answer: The documents give the helpline's hours but not a phone number. Members can call the helpline on weekdays between 9am and 5pm. The Plan administrator is Calder Pensions Administration, so you may need to contact them through their published details.

