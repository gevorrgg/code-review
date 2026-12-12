# Commit Review Service — engineering rules

FastAPI service that evaluates git commits with a language model (Ollama or Claude) and keeps
a cumulative, chess-engine-like engineering score per project (MongoDB storage).

## Architecture
- `app/api/routes/` — HTTP only. No business logic, no database access, no try/except for domain errors.
- `app/services/` — workflows and business rules (`commit_review_service.py` is the main workflow).
  Domain errors live in `services/errors.py` and are mapped to HTTP status codes in `app/main.py`.
- `app/repositories/` — all MongoDB queries, behind `Protocol` interfaces so tests use in-memory fakes.
- `app/schemas/` — Pydantic models. `AiCommitReview` is the structured output requested from the LLM.
- `app/llm/` — LLM providers behind the `LanguageModel` interface (`base.py`). The provider is chosen
  only in `llm/model.py` (from `LLM_PROVIDER` / `LLM_MODEL`). Prompts live in services, never in providers.
- Scoring rules are enforced in code (`services/commit_scoring.py`), not only in the prompt.
- Tests never call a real LLM; MongoDB tests are skipped when it is not reachable: see `tests/fakes.py` and `tests/conftest.py`.

## Scoring principles (must stay true)
- Score engineering value, never size, line count, "it compiles" or commit-message quality.
- Most commits score 0; a typical good commit ≈ +1; exceptional work +4..+5.
  Minor mistake -0.1..-0.5, significant problem -1..-3, serious regression/security issue -4..-5.
- Per-commit change is limited to [-5, +5]; the cumulative score is unbounded.
- Insufficient information → 0. Every non-zero finding needs evidence from the diff.
- A commit is scored at most once (unique index on project_id + commit_sha);
  previous evaluations are given to the model so the same improvement is not rewarded twice.

## Code readability rules
Readability for future maintainers is the top priority.

1. **Names** — descriptive and intention-revealing; no cryptic abbreviations or generic names.
   Prefer a longer explicit name over a short one that needs interpretation.
2. **Meaningful abstractions** — high-level functions read as a workflow of well-named steps;
   group hard-to-read low-level operations into a helper named after their intent.
3. **Consistent abstraction levels** — don't mix HTTP handling, database queries, business logic,
   serialization and external API calls in one function. Extract complex conditions into named functions.
   But don't add wrappers or layers for trivial operations: every abstraction must make code easier to read.
4. **Hide complexity behind clear interfaces** — MongoDB queries, LLM request construction and response
   validation, retries, scoring calculations, serialization.
5. **Doxygen-style docstrings** for classes, public interfaces, important functions, business rules,
   non-obvious algorithms and configuration: `@brief`, `@param`, `@return`, `@throws`, `@note`, `@warning`.
   Explain intent, assumptions and non-obvious behavior; never restate the obvious.
6. **Readability over cleverness** — no clever one-liners, early returns over deep nesting,
   explicit error paths, small focused functions, visible dependencies and side effects.

Comments and docstrings are written in English.
