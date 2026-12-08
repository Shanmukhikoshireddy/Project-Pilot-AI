# ProjectPilot AI verification

**49 automated tests passed.** These are 32 backend tests, 8 frontend unit tests and 9 Chromium end-to-end tests. The final browser run used the real Next.js frontend, FastAPI, the downloaded MiniLM model and a live MongoDB Vector Search index. A separate browser smoke check also passed against the optimized Next.js build.

## Commands and scope

Commands below use the project Python environment. Working directories appear in the first column. For the full run, `PP_MODEL_TEST=1` and `PP_LIVE_TEST=1` enabled the optional backend tests. `PP_BROWSER_LIVE=1` selected MongoDB for the browser suite. The test account had `readWrite` on two dedicated demo databases.

| Directory | Command actually run | Result |
| --- | --- | --- |
| Clean source, project root | `python -m pip install -r backend/requirements-test.txt` in a fresh virtual environment | Installed successfully |
| `frontend` | `npm ci --offline --no-audit --no-fund` using the populated npm cache | Installed from the shipped lockfile |
| `backend` | `python -m projectpilot.embedding` | Downloaded the pinned model and verified 384 normalized dimensions |
| `backend` | `python -m unittest discover -s tests -v` with both opt-ins | 32 passed, zero skipped. Includes 29 application tests, 2 real-model tests with exact in-memory retrieval, and 1 real MongoDB integration test |
| `backend` | `python -m projectpilot.seed` twice against the demo DB | 14 developers and 26 source records. The first run generated 26 embeddings. The second generated zero and returned the same snapshot |
| `frontend` | `npm test` | 8 passed |
| `frontend` | `npm run typecheck` and `npm run build` | Route generation, strict TypeScript and optimized compilation succeeded |
| Project root | `python tools/test_browser.py` | 9 passed with a live database. The same 9 also passed in fixture mode |
| Clean source | `next start` serving the optimized build, `python -m uvicorn projectpilot.api:app` and Chromium | The reporting story returned Priya with 2 h left. Expanding the card displayed FIN-104 |

The backend tests exercise blank and oversized text, date and effort boundaries, an exact fit, a shortfall, missing capacity and effort, duplicate sources, unconfirmed or unavailable mentoring, zero and partial shortlists, ranking across domains, idempotent updates and retention of the previous snapshot on a failed seed. The browser tests cover actual submission, loading, recovery after a failed request, ignoring a late response after an edit, source expansion, keyboard dialog operation, and mobile layout.

## Evidence from live retrieval

The database test created a `vectorSearch` index and exercised `$vectorSearch` through the real FastAPI endpoint. It verified all 26 passages were searchable, tested the previously created index in manual mode, compared the source evidence before and after a capacity change, and restored the baseline fixture. Only model-quality isolation tests and fast unit tests use a memory repository.

| Sample | Ranked feasible owners from the live API | Lead candidate's evidence | Hours available / required |
| --- | --- | --- | --- |
| Dashboard and export totals differ | Priya Nair, Rhea Joseph, Mira Iyer | FIN-104 | 8 / 6 |
| Keyboard-friendly checkout | Leena Kapoor, Owen Park, Asha Rao | UX-091 | 8 / 5 |
| Safer deployment rollback | Jon Ellis, Neha Das, Sam Rivera | OPS-077 | 11 / 8 |

Priya’s best experience passage had raw cosine similarity **0.7553** in the reporting demo. After reseeding her three-hour scenario, the live API returned a three-hour shortfall with identical evidence and similarity. The integer and similarity figures above describe this synthetic fixture. They are not delivery-performance claims.

## Environment and coverage limits

Verification ran on Linux x86-64 with Python 3.12.14, Node 24.22.3, Next.js 16.4.6, Chromium 158, ONNX Runtime 1.22.1, MongoDB 7.0.26 and MongoDB Search 1.57.0. The database and search processes were run directly from MongoDB’s official Atlas Local image components. They used a private test replica set and a per-run test credential. The read-only API and the seed tool used their actual MongoDB adapter.

Windows x64 package resolution for Python 3.12 succeeded, and the npm lockfile contains the Windows x64 Next.js binary. Native Windows execution, Docker Desktop startup on an 8 GB laptop, and a hosted Atlas tenant were not exercised here. The README provides both deployment paths and the command to run the live retrieval and browser suites on the chosen deployment.
