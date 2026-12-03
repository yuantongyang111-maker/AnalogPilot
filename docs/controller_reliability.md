# Agent controller fault audit

2026-12-01, continuation after delivery commit690c9a0.

The optional controller previously saved its conversation/result only on normal return. A provider timeout or malformed response could leave completed tool events without an end-state summary. Invalid JSON arguments were replaced with `{}`, potentially executing a default design instead of rejecting the call.

Current behavior:

- Save UTF-8 checkpoints before a provider request, after a response and after every tool result. Each JSON file is replaced atomically; the pair is not a multi-file transaction.
- Preserve successful-response usage, attempted requests and real simulation count when a subsequent request fails. Provider failures can still incur unreported cost; missing usage is never treated as zero Tokens.
- Reject malformed argument JSON/non-object arguments without dispatch. Validate a whole turn's function-call envelope and unique IDs before dispatching its first tool.
- Once a server report exists, reject remaining tool calls in that turn. Free-form assistant output still cannot release a verified design.
- On controller/provider exception, retain its type and a generic diagnostic. Do not persist the exception string, which may contain URLs or credentials. The saved final result distinguishes report generation, model stop, turn limit and controller failure.

Validation command, using the workspace Python3.12 environment:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
..\tools\python312\python.exe -m pytest -q -p no:cacheprovider --junitxml=experiments/controller_fault_tests_v1.xml
```

Observed:16passed/1skipped in1.63s. Six new fault cases cover interrupted provider calls, three invalid argument representations, duplicate call IDs and post-report dispatch prevention. These are scripted protocol tests, with no real LLM, network or SPICE calls; they do not establish provider compatibility, LLM task accuracy or citation correctness. The earlier11-test real-SPICE suite remains separate evidence.

External preflight at experiments/external_preflight_v1.json records only presence flags: no configured model/base/key, no ollama/llama-cli command, and no Git remote. No secret values were recorded. A user-authorized compatible model endpoint is still required for plain/RAG/history LLM comparisons; optional deployment checks require their own available infrastructure.

After endpoint setup, start with one bounded request via scripts/run_llm_agent.py, inspect stop_reason, failure, usage, conversation.json and tool_events.jsonl, then freeze a formal comparison before making model-performance claims. The intent parser remains shared/deterministic; its existing results cannot measure LLM specification parsing. Automatic request retries are deliberately absent because retrying may consume provider budget or repeat side effects.
