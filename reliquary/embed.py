#!/usr/bin/env python3
"""Reliquary — semantic embedder.

Chunks vault notes, embeds them through a local embedding endpoint (ollama
nomic-embed-text by default) and upserts into a local Qdrant collection
(`vault_memory_lane`) that stays disjoint from any other store. Incremental
by text hash. Silent-green when the embedding endpoint or Qdrant is down.
"""
import os, re, json, sys, hashlib, urllib.request, urllib.error, uuid
from urllib.parse import urlparse

HOME = os.path.expanduser("~")
VAULT = os.environ.get("RELIQUARY_VAULT", os.path.join(HOME, "Obsidian Vault"))
DATA = os.environ.get("RELIQUARY_DATA", os.path.join(HOME, ".reliquary"))
STATE = os.path.join(DATA, "embed-state.json")
QDRANT_URL = os.environ.get("RELIQUARY_QDRANT_URL", "http://127.0.0.1:6333")
OLLAMA_URL = os.environ.get("RELIQUARY_OLLAMA_URL", "http://127.0.0.1:11434")
COLL = os.environ.get("RELIQUARY_COLLECTION", "vault_memory_lane")
EMBED_MODEL = os.environ.get("RELIQUARY_EMBED_MODEL", "nomic-embed-text")
SKIP_DIRS = {'.git', '.obsidian', '.trash'}
EXTS = ('.md', '.canvas', '.base')
CHUNK, OVERLAP, MAXC = 1200, 100, 14
ARCHIVE_PREFIXES = tuple(p.strip() for p in os.environ.get("RELIQUARY_ARCHIVE_PREFIXES", "").split(",") if p.strip())

_qurl = urlparse(QDRANT_URL)
QHOST = _qurl.hostname or "127.0.0.1"
QPORT = _qurl.port or 6333

def http(url, payload=None, method=None, timeout=30):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())

def ollama_ok():
    try:
        tags = http(OLLAMA_URL + "/api/tags", timeout=5)
        return any(EMBED_MODEL in m.get("name", "") for m in tags.get("models", []))
    except Exception:
        return False

# Use the official client for writes: raw REST upserts can ack-then-drop on
# some Qdrant builds, and point counts lag behind so the loss hides.
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct, FieldCondition, MatchValue, FilterSelector, VectorParams, Distance

def qdrant_ready():
    try:
        c = QdrantClient(host=QHOST, port=QPORT, timeout=10)
        try:
            c.get_collection(COLL)
            return True
        except Exception:
            c.create_collection(COLL, vectors_config=VectorParams(size=768, distance=Distance.COSINE))
            return True
    except Exception:
        return False

def embed_batch(texts):
    out = []
    for i in range(0, len(texts), 8):
        batch = [t[:4000] for t in texts[i:i+8]]
        try:
            r = http(OLLAMA_URL + "/api/embed", {"model": EMBED_MODEL, "input": batch}, timeout=180)
            embs = r.get("embeddings", [])
            if len(embs) == len(batch):
                out.extend(embs); continue
        except Exception:
            pass
        for t in batch:  # single fallback
            try:
                r = http(OLLAMA_URL + "/api/embeddings", {"model": EMBED_MODEL, "prompt": t}, timeout=90)
                out.append(r.get("embedding", [0.0]*768))
            except Exception:
                out.append(None)
    return out

def chunk_text(txt):
    txt = re.sub(r'!\[\[[^\]]*\]\]', ' ', txt)
    txt = re.sub(r'\[\[([^\]|#]+)(\|[^\]]*)?\]\]', r'\1', txt)
    paras = [p.strip() for p in re.split(r'\n\s*\n', txt) if len(p.strip()) > 40]
    chunks, cur = [], ""
    for para in paras:
        if len(cur) + len(para) + 2 <= CHUNK:
            cur = (cur + "\n\n" + para).strip()
        else:
            if cur: chunks.append(cur)
            cur = para[:CHUNK]
            while len(cur) > CHUNK:  # giant paragraph
                chunks.append(cur[:CHUNK]); cur = cur[CHUNK-OVERLAP:]
    if cur: chunks.append(cur)
    return [c for c in chunks if len(c) >= 60][:MAXC]

def file_text(rel, p):
    archived = any(rel.startswith(x) for x in ARCHIVE_PREFIXES)
    cap = 1400 if archived else 24000
    try:
        return open(p, encoding='utf-8', errors='ignore').read(cap)
    except OSError:
        return ''

def main():
    os.makedirs(DATA, exist_ok=True)
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    if not ollama_ok():
        print("reliquary embed: embedding endpoint unavailable — silent skip")
        return 0
    if not qdrant_ready():
        print("reliquary embed: qdrant collection unavailable — silent skip")
        return 0
    todo, seen = [], set()
    for dp, dn, fn in os.walk(VAULT):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            if not f.lower().endswith(EXTS):
                continue
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, VAULT)
            seen.add(rel)
            txt = file_text(rel, p)
            h = hashlib.sha256(txt.encode()).hexdigest()
            if state.get(rel, {}).get("hash") == h:
                continue
            todo.append((rel, h, chunk_text(txt)))
    gone = [r for r in state if r not in seen]
    if gone:
        try:
            qc_client = QdrantClient(host=QHOST, port=QPORT, timeout=10)
            for rel in gone:
                qc_client.delete(COLL, FilterSelector(filter=FieldCondition(key="rel", match=MatchValue(value=rel))))
                del state[rel]
        except Exception:
            pass
    embedded = upserted = failed = 0
    for rel, h, chunks in todo:
        embs = embed_batch(chunks)
        pts = []
        for i, (c, e) in enumerate(zip(chunks, embs)):
            if not e:
                continue
            pts.append({"id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{COLL}:{rel}:{i}")),
                        "vector": e,
                        "payload": {"rel": rel, "name": os.path.basename(rel).rsplit('.', 1)[0],
                                    "chunk": i, "text": c[:400]}})
        if pts:
            try:
                c = QdrantClient(host=QHOST, port=QPORT, timeout=15)
                for i in range(0, len(pts), 100):
                    c.upsert(COLL, points=[PointStruct(id=p["id"], vector=p["vector"], payload=p["payload"]) for p in pts[i:i+100]], wait=False)
                state[rel] = {"hash": h, "chunks": len(pts)}
                embedded += len(chunks); upserted += len(pts)
            except Exception:
                failed += 1
        else:
            state[rel] = {"hash": h, "chunks": 0}
        if len(todo) > 6 and embedded and embedded % 400 < 16:
            print(f"  … {embedded} chunks embedded ({upserted} points)", flush=True)
    json.dump(state, open(STATE, 'w'))
    print(f"reliquary embed: files changed {len(todo)} | chunks embedded {embedded} | points upserted {upserted} | failed files {failed} | deleted {len(gone)} | collection now covers {len(state)} files")
    return 0

if __name__ == '__main__':
    sys.exit(main())
