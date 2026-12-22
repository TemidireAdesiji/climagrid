# ClimaGrid local implementation log

Baseline ae05dbbe4948bb69274fdabcfb3111bdfbf31459, verified via git ls-remote origin. Fresh clean checkout. Local branch feat/local-weather-review. The seven Dependabot branches and feat/forecasting-dl remain untouched. The latter is six commits behind, two ahead and adds an optional LSTM/calibration benchmark for daily targets, with no gridpoint store or UI to reuse. No existing edits, website changes, version bump or remote writes.

Environment Python 3.12.14, Node 24.22.3, npm 11.19.1, system Chromium 156.0.8078.79. Use source .venv/bin/activate and pip install -e ".[dev,operations]". Web commands run inside web with npm ci and PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH=/usr/bin/chromium. Baseline build and 10 browser tests passed. Screenshots in /workspace/before, 1440, 768 and 390 px, all seven pages plus drawer, switch, import, weather, empty and partial. Found redundant subtitles, a repeated method block, overflow within phone tables and a crowded date strip.

## A in progress
Acceptance and risks — reproduce Peshastin 96 vs 87 first. Preserve exact UTC dates, distinguish driver/score gaps, restore focus and filters, verify inspection saves, six arithmetic checks and responsive layout. No schema change. Next run the new browser fixture against baseline.

A verified. Baseline pytest tests/ -m "not integration" -q --tb=short gave 265 passed, 1 optional skip, 10 live deselected. Installed .[report] and ran pytest tests/test_outputs/test_report.py (11 passed). Ruff and mypy clean. npm run test:e2e -- outlook -g Peshastin failed twice on the missing dated section before implementation. After changes npm run test:e2e (includes build) passed 15, including six arithmetic checks, both time zones, keyboard, edit and missing point cases. pytest tests/test_operations -q --no-cov passed 18. Inspected /workspace/phaseA at all three widths. Changed App, Forecast, AssetRecord, shared, ui, Overview, AssetRegister, Reports, Methodology, workflows.css, outlook.spec.ts and docs/operations.md. Reopen DL-107 Aug 19 from Stress forecast. Roll back with the baseline web build. No new requests or storage.

## B in progress
Acceptance and risks — preserve CSV/scoring, store immutable UTC cell versions, attempts, mappings and reviews. Test nulls, unit validation, boundary ambiguity, replay, migration failure, retention and isolation. Next verify documented grid schema, then run parser and disposable SQLite fixtures.

B verified. Added operations/archive.py, gridpoint.py, atomic schema and cascade handling in store.py, legacy.sql, test_archive.py and operations guide. Checked NWS gridpoint FAQ schema without any location request. pytest tests/test_operations -q --no-cov --tb=short passed 22, ruff check src/ tests/ and mypy src/ passed. Replay, rollback from legacy copy, injected migration failure, resets, expiration and foreign workspace tested. Run test_archive.py to reproduce. B onward use the stopped-service full directory restore in docs/operations.md.

## C in progress
Acceptance and risks — workstation-only coordinate consent, cached mappings, conditional bounded fetches, source vs check times, stale data, scheduler overlap/restart, outage and 1,000-site loads. Next mock the documented HTTP protocol. No live data.

C verified. New provider.py, local.py, schedule schema, server lifecycle, WeatherReview.tsx and review.css with App/api integration, grid_fixture.py, test_provider.py and Playwright workstation fixture/config/review test. pytest tests/test_operations -q --no-cov --tb=short passed 28. Ruff and mypy clean. npm run test:e2e passed 16, then the focused review test passed after clearer support labels. Inspected /workspace/Ccheck at 1440, 768, 390. For testing with a separate audit server use CLIMAGRID_E2E_PORT=39271. Baseline port + 1 was occupied by our audit server on the initial attempt.
Scale via pytest tests/test_operations/test_provider.py --no-cov -s -q (synthetic serial transport, Python tracemalloc peak during refresh, excludes fixture allocation and native memory). Shared 2.557 s, 4.98 MiB, 1,000 lookups + 1 grid, 72 intervals. Unique 13.663 s, 4.98 MiB, 1,000 + 1,000, 72,000 intervals. No live provider measurement. See operations guide for consent, recovery and one-process requirement. Disable schedule before rollback.

## D in progress
Acceptance and risks — freeze one decision for the list, map, watch and brief, compare exact like-for-like intervals and protect ties, gaps, age policy and overrides. Test 18 to 23 m/s shared-cell replay, unknowns, DST, clearance and reprint.

D verified. Added review.py, watch/episode tables, local API, provider callback, reports renderer, Shortlist.tsx, MapView integration, Reports link, styles and review tests. pytest tests/test_operations -q --no-cov --tb=short passed 31. npm run test:e2e passed 16 including build and an exact HTML replay. Fixed non-deterministic watch dictionary rendering. After adding grouped source IDs and preserving mapping creation time, reran 7 archive/review tests and the workstation browser test. Ruff and mypy passed. Inspected /workspace/phaseD and rechecked compact layouts. Reproduce with web/e2e/review.spec.ts. Disable watch before directory rollback. Custom windows can align exact support without interpolating peaks.

## E in progress
Acceptance and risks — freeze both lists and cutoff before field evidence, preserve text keys, old completions and corrections. Validate 2/5 vs 3/5, inaccessible bounds, underfill, sampling uncertainty, overlap, GIS reconciliation and privacy. Next exercise the deterministic comparison fixture.

E backend checks passed 35 operations tests and 9 focused findings/archive checks including the subsequent restart and reset test. The first expanded browser run passed 15 tests but the workstation fixture timed out on an exact wrapping label locator. Retesting using the select's accessible role and exact name. The first retry collided with the exiting test server, then restarted on a free port.

E verified. Exact role selection passed. npm run test:e2e passed all 16 with the build, accessibility checks, saved selection → download → refresh → reprint → visit → correction. Inspected /workspace/Echeck at three widths. pytest tests/test_operations tests/test_assets -m 'not integration' --no-cov -q --tb=short passed 56. Ruff and mypy clean. Changed exchange.py, findings.py, review and archive schemas/API, Findings, AssetRecord, Shortlist, CSS, web and Python tests and operations guide. Reproduce with test_findings.py or the workstation browser test. Back up the entire data directory including visit history before rollback.

## F in progress
Acceptance and risks — separate research-only geometry and weather sampling, avoid future context leakage, account for missing pixels and history, compare fixed storm and region splits without changing production ranking. First test deterministic LineStrings and point regression.

F geometry verified first. pytest tests/test_corridors.py tests/test_assets -q --no-cov --tb=short passed 34 after implementing the previously missing module. Ruff and mypy passed. The independent reader preserves the original geometry and text key and rejects multipart records and dateline crossings. Next apply as-of layer vintages, offline storm comparisons and the final audits.

F verified. Added corridors.py, context.py, study.py, opt-in CLI, synthetic example, docs/corridors.md, index and geometry/study tests. After correcting the example generator to emit GeoJSON arrays rather than tuples, pytest tests/test_study.py tests/test_corridors.py tests/test_cli.py tests/test_assets -q --no-cov --tb=short passed 48. Ruff and mypy passed. Ran the documented synthetic command in /workspace/offline-study. Two lines available at gust and wetness, one at canopy. Outcomes unknown. The mean is length-normalized, context is a prespecified tie-breaker, no field or production change. No storage migration. Retire offline outputs to roll back.

## Final audits in progress
Check complete offline suite, browser build and replay, UI widths and evidence, schema and consent safeguards, working tree and local delivery.
