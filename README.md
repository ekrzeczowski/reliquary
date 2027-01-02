<div align="center">

# 🔦 reliquary

**A complementary memory layer for an Obsidian vault.**

*A reliquary is the vessel that holds sacred relics. This one holds a second brain.*

![License](https://img.shields.io/badge/license-Apache--2.0%20%2F%20MIT-blue)
![Python](https://img.shields.io/badge/python-3.11%2B-informational)
![CI](https://github.com/ekrzeczowski/reliquary/actions/workflows/ci.yml/badge.svg)
![Status](https://img.shields.io/badge/status-production--deployed-success)

</div>

---

## Why I built this

LLM agents collect machine memory: vector stores, fact extractors, conversation summaries. The memories I actually care about are the readable ones. A runbook written after a 2 AM outage. A strategy note that changed how I handle a vendor. A letter written on Christmas. Mine live in an Obsidian vault, wiki-linked and backed by git, and no machine memory layer can see any of it.

Reliquary gives an agent a face for that vault without touching anything else in the stack.

- **index**: walks the vault, themes every note, tracks changes by content hash
- **recall**: keyword search and semantic retrieval (local nomic embeddings into a local Qdrant)
- **capture**: files new memories into vault shelves, append only, signed
- **relate**: a weekly LLM pass that reads note dossiers and finds connections you missed. It writes the high confidence ones through the vault's git spine and stages the rest for review.

It works beside whatever memory stack you already run. It is not a memory provider and that is on purpose: it never registers with the agent's memory pipeline, never hooks the gateway, never feeds another store. Every write is a signed additive footer through the vault's git spine. Its Qdrant namespace stays disjoint from every provider's. Complementary is the architecture, not a compromise.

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
        or_("OpenRouter<br/>your key + model")
    end
    notes --> idx --> emb --> q
    notes --> cli
    q --> cli
    cli --> rel --> or_
    rel -->|"signed footers<br/>≥0.85 confidence"| notes
    rel -->|"proposals for review"| staging["proposals/"]
```

## Numbers (from the live deployment, not synthetic runs)

| Operation | Result | Notes |
|---|---|---|
| Full index | **1,211 files** themed, spine-tracked | incremental by content hash |
| Semantic embed | **14.2 chunks/s** | CPU-only nomic, batch of 8, 4,840 chunks total |
| Semantic recall | **~1.1 s end to end** | query embed + vector search + output, CLI included |
| Relate, 20 notes | **5 relationships in 27 s** | strict JSON, single chunk |
| Relate, 60 notes | **14 relationships + 10 patterns in 217 s** | per-chunk resilient: 2 dead chunks skipped, survivors staged |
| Link dedupe | **2 stale links caught out of 36 proposed** | never re-proposes an existing pair |
| Weekly cost | **under a cent** | flash tier model through OpenRouter |

The deployment runs a nightly index and embed timer plus a weekly relate timer, auto-applying links at 0.85 confidence or higher since day one.

## Things that broke, and how they got fixed

1. **Some Qdrant builds ack-then-drop raw REST upserts.** The write returns ok, nothing persists, and points_count lags so it hides the problem. Reliquary writes through qdrant_client and verifies with a GET-back. Never trust a count, never trust an ack.
2. **A session subprocess inherits your PYTHONPATH and lies to you.** An import that works in a shell session can die with ModuleNotFoundError in a clean service env. Test dependencies with `env -i` or trust nothing.
3. **Embed sweeps are queued, not stalled.** On a shared ollama, your nomic call waits behind whoever is running a 35B model at 2 AM. Slow is not broken.
4. **LLMs will write prose instead of JSON.** Reliquary runs a two attempt ladder: `response_format: json_object` first, then a hardened no-commentary retry. Chunks fail independently, a dead chunk is skipped and logged, survivors always stage.
5. **Config symmetry fails silently.** A per seat feature that works on one host and not another is almost never the runtime. It's a half staged config file. Diff the same knob across every seat first.

## Quickstart

```bash
git clone https://github.com/ekrzeczowski/reliquary.git
cd reliquary
pip install qdrant-client pytest
python -m pytest tests/ -q          # 5 tests, no services needed
export RELIQUARY_VAULT="$HOME/Obsidian Vault"   # default, skip if it lives there
python reliquary/index.py
python reliquary/embed.py           # needs an embedding endpoint + Qdrant
python reliquary/memory.py recall "how does the backup strategy work"
python reliquary/memory.py relate --limit 30        # stage proposals
python reliquary/memory.py relate --apply --min 0.85  # write the strong ones
```

Cadence templates live in [`templates/`](templates/): systemd user units for a nightly index and embed plus a weekly relate, with an entrypoint that resolves its own Python overlay so updates can't break it.

## Configuration

Everything reads from the environment, with usable defaults:

| Variable | Default | What it does |
|---|---|---|
| `RELIQUARY_VAULT` | `~/Obsidian Vault` | vault root |
| `RELIQUARY_DATA` | `~/.reliquary` | index, embed state, proposals |
| `RELIQUARY_QDRANT_URL` | `http://127.0.0.1:6333` | Qdrant endpoint |
| `RELIQUARY_OLLAMA_URL` | `http://127.0.0.1:11434` | embedding endpoint |
| `RELIQUARY_EMBED_MODEL` | `nomic-embed-text` | embedding model |
| `RELIQUARY_COLLECTION` | `vault_memory_lane` | Qdrant collection |
| `RELIQUARY_ARCHIVE_PREFIXES` | unset | comma-separated vault-relative prefixes indexed title-only |
| `RELIQUARY_SIGNATURE` | `*Filed by reliquary via the vault-memory lane.*` | footer added to captured notes |
| `OPENROUTER_API_KEY` | unset | relate engine key |
| `RELIQUARY_ENV_FILE` | unset | optional `.env` file to read the API key from |
| `RELIQUARY_MODEL` | `z-ai/glm-5.3-flash` | relate model |

## Requirements

Python 3.11 or newer, Qdrant (local or remote), an embedding endpoint (ollama `nomic-embed-text` by default), an OpenRouter key for the relate engine, and a git backed vault.

## Roadmap

- [x] env-overridable paths (`RELIQUARY_VAULT`, `RELIQUARY_DATA`)
- [ ] multi-vault profiles
- [ ] a `hermes plugins` UI pane
- [ ] recall re-ranking with a cross-encoder

## License

Dual-licensed under either Apache-2.0 or MIT, at your option. See [`LICENSE-APACHE`](LICENSE-APACHE) and [`LICENSE-MIT`](LICENSE-MIT).

---

Built by [Eric Krzeczowski](https://github.com/EricKrzeczowski). I run IT and operations for a logistics company and build AI infrastructure at home for fun. It runs nightly on my home server, where it watches over 1,200 notes and counting.
