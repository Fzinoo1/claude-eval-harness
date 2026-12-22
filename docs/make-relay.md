# Running the model calls through Make

The harness normally calls the Anthropic API itself. For the run in this repo it could not:
the network it was built on refused authenticated calls to `api.anthropic.com`. The calls were
made by a Make scenario instead, and the answers were scored here.

## The scenario

"Claude eval harness: model relay (on demand)", seven modules:

1. Start (inputs: `model`, `rules`, `cases_json`)
2. Parse JSON: one bundle per test case
3. Transform to JSON: escape the question
4. Transform to JSON: build the system prompt (the `rules` input plus the four documents)
5. Anthropic > Make an API Call: `POST /v1/messages` with the `record_answer` tool forced
6. Array aggregator: keep `id`, the tool output, token counts, `md5(answer)`, `md5(system)`
7. Return output

`python -m evalharness.runner --relay-inputs` prints the exact `rules` and `cases_json` to pass in.

## Why the checksums

The answers come back as a scenario output and are saved to `results/recorded/<prompt>.json`.
Two things could go wrong on that route, so both are checked when the file is scored:

- **The prompt drifts.** The documents are typed into module 4. If they differ from
  `data/documents` by one character, `md5(system)` will not match and every case errors.
- **An answer is altered in transit.** Each answer carries the md5 Make computed. A changed
  character fails that case with "Answer checksum mismatch".

Both runs in this repo pass both checks for all 31 cases.

## What this route does not cover

Quotes inside `citations` are not checksummed separately. A mistake copying a quote would
show up as a failed `citations_grounded` check, which counts against the model, not for it.
