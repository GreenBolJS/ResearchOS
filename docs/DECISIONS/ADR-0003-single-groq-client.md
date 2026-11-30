# ADR-0003: One Groq client module for all LLM calls

- Status: Accepted
- Date: 2026-11-30
- Deciders: project owner

## Context

The project uses Groq's OpenAI-compatible chat-completions endpoint on a free tier.
Three features call it: summaries, the research agent (query planning, answering,
citation checking), and evaluation. Scattering HTTP code would duplicate retry logic
and make provider changes expensive. The free tier also rate-limits aggressively,
requiring one consistent 429 policy.

## Decision

All LLM traffic goes through `researchos/llm/groq_client.py`:

```python
complete(system: str, user: str, api_key: str, model: str) -> str
```

- Single POST to `https://api.groq.com/openai/v1/chat/completions`.
- `temperature=0.2`, 60-second timeout.
- On HTTP 429: print a notice, wait 25 s, retry up to 2 times.
- Non-200, network failure, or unexpected JSON raise `LLMError` with a diagnosable
  message.
- Callers pass `api_key` and `model` explicitly; the module does not read `.env`.
- The model is never hard-coded; it comes from `GROQ_MODEL`.

## Consequences

Positive:

- One place to change provider, headers, timeout, retries, or request shape.
- Tests fake `complete()` or `requests.post` in one module.
- Errors are typed and uniform; callers can degrade gracefully (e.g. keep the answer
  when the citation check fails).

Negative:

- The interface only supports a single system + user message, no streaming, tools, or
  multi-turn message arrays beyond what callers concatenate into `user`.
- Retry policy is global; a long answer and a short query share the same 25 s wait.
- Provider-specific features cannot be used without changing the contract.
- No token accounting, cost logging, or rate-limit budgeting.

## Alternatives considered

- **Direct `requests` calls per feature.** Rejected: duplicated retries and error
  handling.
- **Official provider SDK.** Rejected for now: an extra dependency for one endpoint;
  the HTTP shape is simple.
- **An abstraction layer with multiple providers.** Rejected as premature; a second
  provider is not a requirement. If added, implement the same `complete()` contract
  and record a new ADR.

## Review trigger

Revisit if a second provider, streaming, tool calling, or per-call retry policy is
needed. Record the model and date with any evaluation baseline (KI-21).
