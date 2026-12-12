# Commit Review Service

A FastAPI service that evaluates the engineering value of git commits with a language model
(free local models via Ollama, or Claude) and keeps a
cumulative score per project — like a chess engine evaluation: good engineering decisions raise
it, bad ones lower it, and neutral commits (most of them) leave it unchanged.

## How a commit is evaluated
1. `POST /api/v1/projects/{id}/commits` receives the commit SHA, message, author and diff.
2. If the commit has already been evaluated, the service answers `409` without calling the model:
   every commit is counted exactly once (enforced by a unique MongoDB index).
3. The language model receives the scoring rules, the project's conventions, the architectural decisions
   recorded from earlier commits and the most recent evaluations (so the same improvement is not
   rewarded twice), and returns a structured review: findings with evidence from the diff and points.
4. The scoring rules are enforced in code: insufficient information scores 0, a finding's points
   must agree with its kind (improvement / regression), and a commit's total is limited to [-5, +5].
5. The evaluation is stored in `commit_evaluations` and its score is atomically added to
   `projects.cumulative_score`, which has no upper or lower bound.

| Commit quality | Score change |
|---|---:|
| Neutral / trivial | 0 |
| Minor but genuinely good improvement | +1 |
| Very good | +2 … +3 |
| Exceptional / brilliant engineering | +4 … +5 |
| Minor engineering mistake | −0.1 … −0.5 |
| Significant design or implementation problem | −1 … −3 |
| Serious regression or security issue | −4 … −5 |

## API
| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/projects/` | register a project (name, description, conventions) |
| GET | `/api/v1/projects/{id}` | project with its cumulative score |
| POST | `/api/v1/projects/{id}/commits` | evaluate a commit |
| GET | `/api/v1/projects/{id}/commits?limit=50` | score history, newest first |
| GET | `/api/v1/health` | health check |

Interactive documentation: http://localhost:8000/docs

### Example
```bash
PROJECT_ID=$(curl -s -X POST localhost:8000/api/v1/projects/ \
  -H 'Content-Type: application/json' \
  -d '{"name": "my-service", "engineering_conventions": ["All MongoDB access goes through repositories"]}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')

git show --format= HEAD > /tmp/commit.diff
python3 - "$PROJECT_ID" <<'PY'
import json, subprocess, sys, urllib.request
sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
message = subprocess.check_output(["git", "log", "-1", "--format=%B"], text=True)
body = {"commit_sha": sha, "commit_message": message, "author": "dev", "diff": open("/tmp/commit.diff").read()}
request = urllib.request.Request(f"http://localhost:8000/api/v1/projects/{sys.argv[1]}/commits",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
print(json.dumps(json.load(urllib.request.urlopen(request)), indent=2))
PY
```

## Choosing the language model
The model is chosen in `.env`; the switching logic lives in one file, [`app/llm/model.py`](app/llm/model.py).

| `LLM_PROVIDER` | Cost | Default `LLM_MODEL` | Setup |
|---|---|---|---|
| `ollama` (default) | free, runs locally | `qwen3:8b` | install [Ollama](https://ollama.com), then `ollama pull qwen3:8b` |
| `claude` | paid API | `claude-opus-5-5` | `ant auth login` or `ANTHROPIC_API_KEY` |

Any model from the [Ollama library](https://ollama.com/library) works, e.g. `LLM_MODEL=qwen2.5-coder:7b`;
smaller models are faster but review code less reliably. Claude gives the best evaluations.

To add another provider, implement the `LanguageModel` interface from `app/llm/base.py` in a new
module and register it in `app/llm/model.py` (one factory function and one dictionary entry).

## Project layout
```
app/
  main.py                              # application factory, domain errors → HTTP responses
  __main__.py                          # `python -m app`: starts uvicorn with settings from .env
  core/config.py                       # all settings (.env / environment variables)
  core/database.py                     # MongoDB connection lifecycle and indexes
  api/routes/projects.py               # HTTP endpoints
  api/dependencies.py                  # wiring of repositories and services
  schemas/                             # Pydantic models (AiCommitReview = the LLM's output format)
  repositories/                        # all MongoDB queries
  services/commit_review_service.py    # the main evaluation workflow
  llm/base.py                          # LanguageModel interface
  llm/model.py                         # the one place where the LLM is chosen
  llm/ollama.py, llm/claude.py         # provider implementations
  services/commit_evaluator.py         # prompts → structured review from the configured LLM
  services/commit_evaluation_prompt.py # scoring rules and context sent to the model
  services/commit_scoring.py           # scoring rules enforced in code
tests/                                 # API and unit tests with in-memory fakes;
                                       # MongoDB repository tests run when MongoDB is reachable
```

## Running

### With Docker Compose (MongoDB + Ollama + service, free)
```bash
docker compose up --build           # downloads qwen3:8b (~5 GB) on the first start
```
With Claude instead: `LLM_PROVIDER=claude ANTHROPIC_API_KEY=... docker compose up --build`
(the container cannot use an `ant auth login` profile).

### Locally
```bash
docker run -d -p 27017:27017 --name mongo mongo:8   # if MongoDB is not installed
ollama pull qwen3:8b                                # free model (or set LLM_PROVIDER=claude in .env)
./run.sh          # start the server; creates .venv and .env on first run
./run.sh test     # run the tests (no MongoDB or LLM needed)
```

For Claude: run `ant auth login` (browser sign-in, no key needed) or set `ANTHROPIC_API_KEY`.
Every evaluation with Claude is a paid API request.

## Configuration
All settings live in `.env` (template: `.env.example`) and are read by `app/core/config.py`.
Environment variables take precedence over `.env`: `PORT=9000 ./run.sh`.

| Setting | Default | Description |
|---|---|---|
| HOST | 0.0.0.0 | address the server listens on |
| PORT | 8000 | port |
| RELOAD | false | auto-reload on code changes (development) |
| WORKERS | 1 | worker processes (only when RELOAD=false) |
| LOG_LEVEL | info | critical / error / warning / info / debug / trace |
| ACCESS_LOG | true | log every request |
| PROXY_HEADERS | true | trust X-Forwarded-* headers |
| FORWARDED_ALLOW_IPS | 127.0.0.1 | proxy IPs to trust |
| TIMEOUT_KEEP_ALIVE | 5 | keep-alive timeout, seconds |
| SSL_KEYFILE / SSL_CERTFILE | — | key and certificate paths for HTTPS |
| MONGODB_URL | mongodb://localhost:27017 | MongoDB connection string |
| MONGODB_DATABASE | commit_review | database name |
| LLM_PROVIDER | ollama | `ollama` (free, local) or `claude` (paid) |
| LLM_MODEL | (provider default) | model name; empty = `qwen3:8b` / `claude-opus-5-5` |
| OLLAMA_URL | http://localhost:11434 | Ollama server address |
| CLAUDE_EFFORT | high | Claude reasoning effort: low … max |
| EVALUATION_HISTORY_SIZE | 20 | previous evaluations shown to the model |
| MAX_RECORDED_ENGINEERING_DECISIONS | 50 | architectural decisions kept in a project's context |

## Known limitations
- A commit is evaluated synchronously inside the HTTP request, which can take a while for large diffs.
- The evaluation and the project score are two MongoDB writes. If the process dies between them,
  the evaluation stays stored with `cumulative_score_after = null` and its score is not added.
