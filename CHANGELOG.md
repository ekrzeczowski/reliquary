# Changelog

## 0.1.1 (2027-01-02)

Repository hygiene and portability pass.

- paths, endpoints and the relate model are env-overridable (`RELIQUARY_VAULT`, `RELIQUARY_DATA`, `RELIQUARY_QDRANT_URL`, `RELIQUARY_OLLAMA_URL`, `RELIQUARY_MODEL`, `RELIQUARY_COLLECTION`)
- default theme taxonomy and capture shelves generalized for any vault
- capture signature configurable via `RELIQUARY_SIGNATURE`
- `.gitignore` added; committed bytecode removed
- proper dual-licence files added (`LICENSE-APACHE`, `LICENSE-MIT`)

## 0.1.0 (2026-12-24)

First release, packaged from a production deployment.

- vault index (theme-tagged, incremental by content hash)
- keyword search + semantic recall (nomic → Qdrant, disjoint namespace)
- signed append-only capture
- weekly LLM relate engine (strict-JSON ladder, per-chunk resilience, confidence-gated auto-apply)
- systemd cadence templates (nightly index+embed, weekly relate)
- 5 tests + CI matrix (3.11/3.12/3.13)
