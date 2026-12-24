# Reliquary: connecting an AI agent to a human knowledge base

## The problem

AI agents handle machine memory fine. Vector stores, fact extractors, summarization pipelines all work. But most of the knowledge I actually care about lives somewhere else. In my case that means an Obsidian vault of about 1,200 documents: homelab build notes, incident write-ups, career strategy, industry research, all wiki-linked and versioned in git.

The obvious approach is to merge that content into the agent's memory pipeline. I rejected that. The memory systems I run (Honcho, mem0, MemPalace) each hold a specific role, and anything that writes into them, or reads from them unpredictably, becomes a reliability problem. What I wanted instead was a layer that reads the human knowledge base, serves it to the agent on demand, and writes back nothing a human cannot review in a git diff.

## The design

Reliquary runs four functions against the vault:

1. **Index.** A walker themes every note and tracks the corpus by content hash, so a nightly pass only touches what changed.
2. **Retrieval.** Keyword search plus semantic recall. Chunks embed through a local nomic model into a local Qdrant collection whose namespace stays separate from every other store.
3. **Capture.** New knowledge files into defined shelves with an append-only signature, so the history of every added note shows up in git.
4. **Relate.** A weekly pass sends note summaries to the configured LLM and asks for document relationships with typed justifications and confidence scores. Links above threshold write automatically as signed footers. Everything else waits for human review.

The complementary constraint drove most of the decisions. The layer has no hook into the agent runtime, holds no provider role, and its writes land only as additive footers a human can revert with one commit.

## Numbers

All figures come from the running deployment: 1,211 documents indexed, 4,840 passages embedded at 14.2 chunks per second on CPU only, semantic recall in about 1.1 seconds end to end. The reasoning engine produced 14 relationships and 10 cross-cutting patterns from a 60-document pool in 217 seconds, and the dedupe step rejected 2 of 36 proposals as already connected. Weekly LLM cost is under one cent on a flash-tier model.

## What deployment taught me

- **Acknowledge is not persist.** The local Qdrant build accepts REST upserts without writing them, and async point counting hides the loss. Writes now go through the official client and every write gets verified with a point-level read-back.
- **Test environments lie by inheritance.** A subprocess inherits the session's PYTHONPATH, so a dependency that validates in testing disappears under systemd. Dependency checks now run in a scrubbed environment.
- **Queued is not stalled.** Shared inference serializes requests, so a slow embed pass behind an active GPU workload is a scheduling fact, not a fault.
- **Constrain LLM output structurally.** A two-attempt ladder of native JSON response format, then a hardened retry, plus per-chunk isolation, keeps one malformed response from discarding a completed batch.
- **Divergent configuration fails silently.** When a feature works on one host and not another, diff the same key across every seat before debugging the runtime. The defect is usually a half-applied file.

## Closing thought

Retrieval was the easy part. The hard part was the boundary: how much of a written record an agent should see, and how it should write back. Making the layer read-only by default, additive in its writes, and reviewable through git turned that question into a design I can live with.
