<div align="center">

# 🔦 reliquary

**A complementary memory layer for an Obsidian vault.**

*A reliquary is the vessel that holds sacred relics. This one holds a second brain.*

![License](https://img.shields.io/badge/license-Apache--2.0%20%2B%20MIT-blue)
![Python](https://img.shields.io/badge/python-3.11%2B-informational)
![CI](https://github.com/ekrzeczowski/reliquary/actions/workflows/ci.yml/badge.svg)
![Status](https://img.shields.io/badge/status-production--deployed-success)

</div>

---

## The thesis

LLM agents accumulate machine memory — vector stores, fact extractors, conversation summaries. But the memories that matter most to a life are **human-readable**: the runbook you wrote after a 2 AM outage, the strategy note that changed how you negotiate, the letter you wrote at Christmas. They live in an Obsidian vault, wiki-linked and git-spined, and no machine memory layer can see them.

**Reliquary gives your agent a face for that vault** — without touching a single existing memory system:

- **index** — walks the vault, themes every note, tracks it incrementally by content hash
- **recall** — keyword search *and* semantic retrieval (local nomic embeddings → local Qdrant)
- **capture** — files new memories into sacred shelves, append-only, signed
- **relate** — a weekly LLM pass that reads note dossiers and *finds the connections you missed*, writes high-confidence ones through your git spine, and stages the rest for review

It complements Honcho, mem0, MemPalace, or whatever your stack runs. **It is deliberately not a memory provider** — it never registers with the agent's memory pipeline, never hooks the gateway, never feeds another store. Every write is a signed additive footer through the vault's git spine. Its vector namespace is disjoint from every provider's. Complementary is the architecture, not a compromise.

## Architecture

```mermaid
flowchart LR
    subgraph vault["Obsidian Vault (git spine)"]
        notes["1,200+ notes<br/>wiki-linked"]
    end
    subgraph lane["Reliquary lane"]
        idx["index.py<br/>theme-tag, incremental"]
        emb["embed.py<br/>chunk → nomic → Qdrant"]
        cli["memory.py<br/>status / search / recall /<br/>capture / relate"]
        rel["relate engine<br/>strict-JSON ladder"]
    end
    subgraph stores["Vector store"]
        q[("Qdrant<br/>vault_memory_lane<br/>(disjoint namespace)")]
    end
    subgraph llm["LLM reasoning"]
        or_("OpenRouter<br/>your main key + model")
    end
    notes --> idx --> emb --> q
    notes --> cli
    q --> cli
    cli --> rel --> or_
    rel -->|"signed footers<br/>≥0.85 confidence"| notes
    rel -->|"proposals for review"| staging["proposals/"]
```

## Benchmarks (measured, not claimed)

| Operation | Result | Notes |
|---|---|---|
| Full index | **1,211 files** themed, spine-tracked | incremental by content hash |
| Semantic embed | **14.2 chunks/s** | CPU-only nomic, batch-8, 4,840 chunks total |
| Semantic recall | **~1.1 s end-to-end** | query embed + vector search + format, CLI-inclusive |
| Relate (20 notes) | **5 relationships in 27 s** | strict-JSON, single chunk |
| Relate (60 notes) | **14 relationships + 10 patterns in 217 s** | per-chunk resilient, 2 dead chunks skipped, survivors staged |
| Link dedupe | **2 stale links caught / 36 proposed** | never re-proposes an existing pair |
| Weekly cost | **fractions of a cent** | flash-tier model via OpenRouter |

*Deployment-proven: nightly index+embed timer, weekly relate timer, auto-applying links ≥ 0.85 confidence since day one.*

## Design lessons (each cost a real outage)

1. **Some Qdrant builds ack-then-drop raw-REST upserts.** The write returns ok, nothing persists, `points_count` lies by lag. Reliquary writes through `qdrant_client` and verifies by GET-back — never by a count, never by an ack.
2. **A session subprocess inherits your PYTHONPATH and lies to you.** An import that "works in session" can die with `ModuleNotFoundError` in a clean service env. Test dependencies with `env -i` or trust nothing.
3. **Embed sweeps are queued, not stalled.** On a shared ollama, your nomic call waits behind whoever's running a 35B model at 2 AM. Slow is not broken.
4. **LLMs will prose-out instead of JSON.** Reliquary runs a two-attempt ladder — `response_format: json_object`, then a hardened no-commentary retry — and per-chunk resilience: a dead chunk is skipped and logged, survivors always stage.
5. **Config symmetry is silent.** A per-seat feature that works on one host and not another is almost never the runtime — it's a half-staged config file. Diff the same knob across every seat first.

## Quickstart

```bash
git clone https://github.com/EricKrzeczowski/reliquary.git
cd reliquary
pip install qdrant-client pytest
python -m pytest tests/ -q          # 5 tests, no services needed
python reliquary/index.py           # point VAULT at your vault first
python reliquary/embed.py           # needs ollama nomic-embed-text + Qdrant
python reliquary/memory.py recall "how does the backup strategy work"
python reliquary/memory.py relate --limit 30        # stage proposals
python reliquary/memory.py relate --apply --min 0.85  # write the strong ones
```

Cadence templates live in [`templates/`](templates/) (nightly index+embed, weekly relate) — systemd user units with a regen-proof entrypoint that resolves its own Python overlay.

## Requirements

- Python 3.11+ · Qdrant (local or remote) · an embedding endpoint (ollama `nomic-embed-text` by default) · an OpenRouter key for the relate engine · a git-spined vault

## Roadmap

- [ ] env-overridable paths (`RELIQUARY_VAULT`, `RELIQUARY_DATA`)
- [ ] multi-vault profiles
- [ ] a `hermes plugins` UI pane
- [ ] recall re-ranking via cross-encoder

## License

Dual-licensed Apache-2.0 / MIT — take either.

---

*Built by [Eric Krzeczowski](https://github.com/EricKrzeczowski) — IT & operations engineer, AI infrastructure obsessive. The benchmarks are real because the deployment is real: this runs nightly on homeserver01, where it watches over 1,211 notes and counting.*
