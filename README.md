# ProjectPilot AI

A manager submits one user story and gets up to three feasible owners with source evidence, a dated capacity calculation and any support to confirm. The demo includes 14 fictional developers, 26 experience records and three stories. Its planning window is **7–11 December 2026**, independent of the computer clock.

**What runs where.** Next.js serves the browser UI locally. A local FastAPI service embeds text on the CPU and queries MongoDB Vector Search. Only the backend reads the MongoDB URI. The pretrained model is downloaded once. No paid AI key or Azure DevOps PAT is required.

## Windows quick start

Use **64-bit Python 3.12**, **Node 24.12 or later in the 24.x series**, npm and PowerShell. Extract the ZIP into a short path, such as `C:\ProjectPilotAI`. Run the following from the directory containing this README. The first setup needs internet for packages and model weights.

### 1. Install dependencies

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-test.txt
Copy-Item .\backend\.env.example .\backend\.env
Copy-Item .\frontend\.env.example .\frontend\.env.local
Push-Location frontend
npm.cmd ci
Pop-Location
```

### 2. Choose a database

**Hosted Atlas is the lighter choice for an 8 GB Windows laptop.** Create a project and cluster with MongoDB Vector Search and exact nearest-neighbor search enabled. Use a current Atlas MongoDB 8.0-series cluster or newer with that capability. Add your current IP to the project's network access list. Create a dedicated database user with `readWrite` on `projectpilot_demo` (and `projectpilot_demo_test` for the optional live integration test). Copy the Drivers connection URI into `backend\.env` as `MONGODB_URI`. Substitute the user's URL-encoded credentials. Keep the URI in this backend file.

On an Atlas Free cluster, create the index in the Atlas UI and set `INDEX_MODE=manual` in `backend\.env`. In Data Explorer create the `projectpilot_demo` database and the `experience` collection. In Search & Vector Search, create a **Vector Search** index against that collection, choose the JSON editor, name the index **pp_evidence_384_v1**, and paste the complete contents of `infra/vector-index.json`. Wait for **Ready**. Repeat for `projectpilot_demo_test.experience` before the live test. On deployments that permit programmatic index management, use `INDEX_MODE=auto` with a user authorized to create and inspect search indexes. [Atlas index setup](https://www.mongodb.com/docs/atlas/atlas-vector-search/create-index/) · [MongoDB index troubleshooting](https://www.mongodb.com/docs/vector-search/troubleshooting/)

**Fully local option.** If Docker Desktop is already configured for Linux containers and has sufficient free resources, keep `backend\.env` at its supplied loopback URI and `INDEX_MODE=auto`. From the project root run the following and wait for the Atlas Local service to become healthy. The Compose file uses MongoDB's Atlas Local image with its search process, persistent database and index volumes, and a loopback-only port. A plain MongoDB installation needs a compatible search service as well. [MongoDB's Compose example](https://www.mongodb.com/docs/atlas/cli/current/atlas-cli-docker-compose/) · [Local deployment requirements](https://www.mongodb.com/docs/atlas/cli/current/atlas-cli-deploy-local/)

```powershell
docker compose up -d
docker compose ps
```

### 3. Download the model, seed and start FastAPI

```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m projectpilot.embedding
..\.venv\Scripts\python.exe -m projectpilot.seed
..\.venv\Scripts\python.exe -m projectpilot.seed
..\.venv\Scripts\python.exe -m uvicorn projectpilot.api:app --host 127.0.0.1 --port 8000
```

A clean seed publishes 14 developers and 26 passages. The second run should report `new_embeddings: 0`. The seed checks search visibility before making a roster active. Leave this terminal open. API documentation is at [localhost:8000/docs](http://127.0.0.1:8000/docs).

### 4. Open the manager workspace

In a second PowerShell terminal, starting from the project root:

```powershell
cd frontend
npm.cmd run dev
```

Open [localhost:3000](http://127.0.0.1:3000). The local Next.js server forwards `/api/*` to the backend. For a built frontend, set `BACKEND_ORIGIN` first, then use `npm.cmd run build` and `npm.cmd start`. Stop the servers with Ctrl+C. For the Docker option, `docker compose stop` preserves the seeded data.

## Two-minute InventX walkthrough

1. Choose **Load sample story → Reporting discrepancy**. QA is comparing a dashboard and an export ahead of the Phase 1 handoff. The lead estimates six hours. Choose **Analyze and recommend**.
2. Read the reported problem, the outcome specified in the acceptance criteria and the questions to confirm. The cause remains open pending investigation.
3. Expand **Priya Nair → Evidence & capacity calculation**. Her FIN-104 record describes reconciling reporting discrepancies. Her five day-level allowances sum to eight hours. Six hours of work leave two hours. Compare **Mira**, whose plan includes two ramp-up hours and a confirmed reviewer slot. Open **Relevant but constrained** to see a specialist who lacks sufficient time.
4. Simulate a competing commitment for Priya. Open a third PowerShell at the project root and run the commands below. Click **Analyze and recommend** again. Under **Relevant but constrained**, Priya now has three hours against a six-hour estimate. Her source ID and similarity stay the same. The variant changes only Priya's five daily capacity entries and preserves the canonical fixture.

```powershell
.\.venv\Scripts\python.exe .\tools\make_demo_variant.py
Push-Location backend
..\.venv\Scripts\python.exe -m projectpilot.seed --data ..\data\developers.priya-three-hours.json
Pop-Location
```

5. Restore the baseline by running `python -m projectpilot.seed` again from `backend` using the project virtual environment. Try the keyboard-accessibility and deployment-rollback samples. Then clear **Est. hours** and analyze again to see which inputs a lead must confirm.

## How a recommendation is made

| Step | Behavior |
| --- | --- |
| Analyze | FastAPI validates the manual story. The English analyzer extracts the first descriptive sentence and preserves the acceptance criteria. A small, inspectable vocabulary suggests skills and returns the phrase behind each inference. It asks for missing inputs and leaves defect causes open. |
| Retrieve | A pinned **all-MiniLM-L6-v2** encoder generates 384-dimensional unit vectors for the story and each original experience passage. Tokenization, attention-mask mean pooling and normalization run locally through ONNX Runtime. Overflow windows contribute to long stories. MongoDB executes an exact cosine `$vectorSearch` over active passages. |
| Group | Convert MongoDB cosine scores to raw cosine via `2 × score − 1`. Keep evidence at or above **0.34** and group by developer. Show up to two distinct source records per person. |
| Check feasibility | Sum daily **net hours after booked work and leave**, from the window start through the deadline inclusive, for weekdays. Explicit zero means fully booked. A missing day or null means unknown. Compare available hours with confirmed effort plus any learner ramp-up. |
| Check growth | Missing inferred skills must be covered by declared goals for a growth plan. Check the mentor covers the gaps, has a confirmed review date through the cutoff, and has enough hours on that date. Check the learner's hours through an earlier review date as well. Hour totals are day-level estimates. The team confirms the order of work within a day. |
| Rank and explain | Among feasible alternatives, sort by `0.70 × best cosine + 0.18 × skill coverage + 0.08 × headroom + 0.04 × aligned goal`. Headroom is `min(1, available / (2 × required))`. An aligned goal contributes 1 or 0. Break ties by stable developer ID. Return at most three feasible owners. Conditional and blocked matches appear separately with reasons. |

The threshold and weights are demo assumptions. Similarity describes the text match. It does not measure the chance of delivery. Explanations use source text, computed values and templates. The pretrained encoder supplies semantic retrieval. The app uses no generative LLM and performs no custom training. Interest alone cannot make someone eligible. Each card describes one alternative for the same story. The manager and team retain the assignment decision.

## Data and integration boundaries

- `data/developers.json` holds fictional profiles, dated net hours, support plans and evidence IDs. `data/workspace.json` contains the planning window and sample inputs.
- `backend/projectpilot/analysis.py` accepts the source-independent `Story` schema. A future read-only Azure DevOps adapter can map work-item title, description, criteria and sprint dates to that schema. Someone still needs to confirm effort in hours.
- `backend/projectpilot/seed.py` accepts a validated `Roster`. A future employee or Planifier adapter can map role, evidenced work, learning goals and forward allocations into the same schema. Historical timesheets can corroborate previous work. Capacity requires future commitments or directly supplied net hours.
- `records.py` isolates the retrieval interface. `mongo.py` stores immutable passages in `experience` and publishes one active roster pointer in `rosters`. Evidence keys include the model version, developer ID, source ID and original text. Content changes re-embed only affected passages. Retired passages can remain cached and are excluded from the active query. Repeated or overlapping seed runs publish complete snapshots. Concurrent different inputs use the last published snapshot.
- To change models, update the model ID, revision, dimensionality and pooling identifier in `config.py` and the corresponding loader/tokenizer settings in `embedding.py`. Update `infra/vector-index.json`, create/select a new index name, download the new model, reseed and verify sample stories and thresholds before serving assessments. The current model, pooling and dimension choices follow the [model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2). The pinned [model revision](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) is recorded on every vector.
- The MVP supports up to 100 developers and 500 distinct evidence records per snapshot. The exact search considers every active passage. This prevents a specialist with many records from crowding out other candidates. The application is a local, single-manager demo. Live synchronization, enterprise access control, and assignment write-back are future integration work.

## Automated verification

From the project root, after setup:

```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:PP_MODEL_TEST = "1"
..\.venv\Scripts\python.exe -m unittest tests.test_pretrained -v
$env:PP_LIVE_TEST = "1"
..\.venv\Scripts\python.exe -m unittest tests.test_live_mongo -v
Pop-Location
Push-Location frontend
npm.cmd test
npm.cmd run typecheck
npm.cmd run build
Pop-Location
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe .\tools\test_browser.py
```

The live Mongo test uses `projectpilot_demo_test` and restores its baseline fixture. Set `MONGODB_TEST_DB` to an isolated name ending in `_test` if necessary. The live test seeds twice, verifies that every vector is searchable, calls the API with the real model and database, changes Priya's capacity, and checks that her evidence survives reranking.

Browser tests start their own Next.js and FastAPI servers on loopback ports. **Stop any running Next.js dev server for this checkout first** to release its dev lock. Normal browser tests use test-only in-memory retrieval. With `PP_MODEL_TEST=1` they also use the real MiniLM model. To exercise the browser through the real database, restore the baseline seed, then run:

```powershell
$env:PP_BROWSER_LIVE = "1"
.\.venv\Scripts\python.exe .\tools\test_browser.py
```

See [TEST-RESULTS.md](TEST-RESULTS.md) for the actual verification record. The production API always calls MongoDB Vector Search.

## If setup stops

| Symptom | Check |
| --- | --- |
| Index command unknown or denied | Confirm Vector Search support and index privileges. On Atlas Free, create the index in the UI and use `INDEX_MODE=manual`. |
| Seed times out waiting for search results | Check the database, collection and index name, index status, dimensions (384), `cosine` and the `evidence_key` filter. Wait for the build and retry. |
| Server selection timeout | Check the backend URI, encoded password and Atlas IP access, or the local Docker container health and port 27017. |
| Embedding model unavailable | Run `python -m projectpilot.embedding` from `backend` under the same virtual environment and cache location used by FastAPI. |
| Workspace or assessment unavailable | Verify the local FastAPI docs, the baseline seed and `BACKEND_ORIGIN`. Retry the request from the UI. |
| No recommendations | Open the conditional and constrained groups. Check the estimate, cutoff, roster evidence, skill gaps, coverage and mentoring slot. |
