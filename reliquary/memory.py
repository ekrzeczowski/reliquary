#!/usr/bin/env python3
"""Reliquary CLI: status, search, recall, capture, relate.

The vault as a complementary memory layer: human-readable, graph-linked,
git-spined. Invoked on demand; writes only additive signed footers and new
notes, and touches nothing in other memory stores.
"""
import argparse, json, os, re, sys, subprocess, urllib.request
from datetime import datetime
from urllib.parse import urlparse

HOME = os.path.expanduser("~")
VAULT = os.environ.get("RELIQUARY_VAULT", os.path.join(HOME, "Obsidian Vault"))
DATA = os.environ.get("RELIQUARY_DATA", os.path.join(HOME, ".reliquary"))
INDEX = os.path.join(DATA, "index.json")
SIG = os.environ.get("RELIQUARY_SIGNATURE", "*Filed by reliquary via the vault-memory lane.*")
QDRANT_URL = os.environ.get("RELIQUARY_QDRANT_URL", "http://127.0.0.1:6333")
OLLAMA_URL = os.environ.get("RELIQUARY_OLLAMA_URL", "http://127.0.0.1:11434")
COLL = os.environ.get("RELIQUARY_COLLECTION", "vault_memory_lane")
EMBED_MODEL = os.environ.get("RELIQUARY_EMBED_MODEL", "nomic-embed-text")

_qurl = urlparse(QDRANT_URL)
QHOST = _qurl.hostname or "127.0.0.1"
QPORT = _qurl.port or 6333

def load_index():
    if not os.path.exists(INDEX):
        print("index missing — run: python reliquary/index.py", file=sys.stderr)
        sys.exit(2)
    return json.load(open(INDEX))

def spine_commit():
    try:
        r = subprocess.run(['git', '-C', VAULT, 'log', '-1', '--format=%h %ci'],
                           capture_output=True, text=True, timeout=15)
        return r.stdout.strip()
    except Exception:
        return 'unknown'

def cmd_status(_):
    idx = load_index()
    bytop = {}
    for f in idx['files']:
        bytop[f['top']] = bytop.get(f['top'], 0) + 1
    print("== Reliquary status ==")
    print(f"index built : {idx['built']}")
    print(f"files       : {idx['file_count']}")
    print(f"spine       : {spine_commit()}")
    print("folders     :")
    for top in sorted(bytop):
        print(f"  {top:45s} {bytop[top]:4d}")
    return 0

def cmd_search(args):
    idx = load_index()
    terms = [t.lower() for t in re.split(r'[\s,]+', args.query.strip()) if t]
    scored = []
    for f in idx['files']:
        name = f['name'].lower()
        score = 0
        for t in terms:
            if t in name:
                score += 6
        if not f['archived']:
            try:
                body = open(f['path'], encoding='utf-8', errors='ignore').read(20000).lower()
            except OSError:
                body = ''
            for t in terms:
                c = body.count(t)
                if c:
                    score += min(c, 5)
        for th in f['themes']:
            if any(t in th or th in t for t in terms):
                score += 2
        if score:
            scored.append((score, f))
    scored.sort(key=lambda x: (-x[0], x[1]['name']))
    print(f"== reliquary search: '{args.query}' — {len(scored)} hits (top {args.limit}) ==")
    for s, f in scored[:args.limit]:
        tag = ' [archive]' if f['archived'] else ''
        th = ','.join(f['themes'][:3])
        print(f"[{s:3d}] {f['rel'][:95]}{tag}  ({th})")
    return 0

CAPTURE_SHELVES = {
    'inbox': ("00 - Inbox", "{date} — {title}.md"),
    'lessons': ("11 - Lessons Learned", "{date} — {title}.md"),
    'memories': ("06 - Memories", "{title}.md"),
}

LESSON_TEMPLATE = """# {date} — {title}

**What broke → why:** ...
**Simple → technical:** ...
**How fixed → why it worked:** ...
**Outcome:** ...

{sig}
"""

def cmd_capture(args):
    if args.shelf not in CAPTURE_SHELVES:
        print(f"shelf must be one of: {', '.join(CAPTURE_SHELVES)}", file=sys.stderr)
        return 2
    folder_tpl, name_tpl = CAPTURE_SHELVES[args.shelf]
    date = datetime.now().strftime('%Y-%m-%d')
    name = name_tpl.format(title=args.title, date=date)
    folder = os.path.join(VAULT, folder_tpl)
    path = os.path.join(folder, name)
    if os.path.exists(path) and not args.force:
        print(f"EXISTS (no overwrite): {os.path.relpath(path, VAULT)}", file=sys.stderr)
        return 1
    body = args.text or (open(args.file, encoding='utf-8').read() if args.file else '')
    if args.shelf == 'lessons':
        content = LESSON_TEMPLATE.format(date=date, title=args.title, sig=SIG)
        if body:
            content = body + "\n\n" + SIG + "\n"
    else:
        heading = f"# {args.title}\n\n" if args.shelf == 'memories' else f"# {date} — {args.title}\n\n"
        content = heading + (body if body else "(empty — fill me)") + "\n\n" + SIG + "\n"
    if args.dry_run:
        print(f"DRY-RUN would write: {os.path.relpath(path, VAULT)}")
        print(content[:400])
        return 0
    os.makedirs(folder, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(content)
    print(f"CAPTURED: {os.path.relpath(path, VAULT)}")
    print("next: commit and push your vault")
    return 0

# ── relate: LLM reasoning over the vault (OpenRouter key + model) ──
REL_SYS = """You are the relationship engine for an Obsidian vault (a personal knowledge base: projects, research, notes, and reference material). Given note dossiers (NAME | folder | themes | excerpt), return STRICT JSON only — no prose outside JSON:

{"relationships": [{"a": "<exact note name>", "b": "<exact note name>", "type": "enacted-by|same-failure-class|study-fed|philosophy-of|extends|contradicts|operationalizes", "rationale": "<=25 words of real shared substance", "confidence": 0.0-1.0}], "patterns": [{"name": "<pattern name>", "members": ["<note names>"], "insight": "<=30 words"}]}

Rules: only relationships with REAL shared substance (a lesson enacting a principle, a study note feeding a build, the same failure class in different subsystems, a philosophy stated in two layers). NEVER keyword coincidence alone. a and b must be exact names from the provided list. 3-8 relationships, 1-4 patterns. If nothing truly deserves connection, return empty arrays."""

def openrouter_key():
    k = os.environ.get("OPENROUTER_API_KEY")
    if k:
        return k
    envfile = os.environ.get("RELIQUARY_ENV_FILE")
    if envfile and os.path.exists(envfile):
        for line in open(envfile, encoding='utf-8', errors='ignore'):
            m = re.match(r'^\s*OPENROUTER_API_KEY\s*=\s*(.+)\s*$', line)
            if m:
                return m.group(1).strip().strip('"').strip("'")
    return None

def main_model():
    return os.environ.get("RELIQUARY_MODEL", "z-ai/glm-5.3-flash")

def _or_chat(model, key, sys_prompt, user_prompt, timeout=90, response_format=None):
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": sys_prompt},
                     {"role": "user", "content": user_prompt}],
        "temperature": 0.2,
        "max_tokens": 8000,
    }
    if response_format:
        payload["response_format"] = response_format
    body = json.dumps(payload).encode()
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions", data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "X-Title": "Reliquary"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())

def _parse_llm_json(txt):
    m = re.search(r'\{.*\}', txt, re.S)
    if not m:
        raise ValueError("no JSON object in response")
    return json.loads(m.group(0))

def _already_linked(path_a, name_b):
    try:
        return f"[[{name_b}]]" in open(path_a, encoding='utf-8', errors='ignore').read()
    except OSError:
        return False

def head_text(p, cap=350):
    try:
        txt = open(p, encoding='utf-8', errors='ignore').read(cap * 3)
    except OSError:
        return ''
    txt = re.sub(r'!\[\[[^\]]*\]\]', ' ', txt)
    txt = re.sub(r'\[\[([^\]|#]+)(\|[^\]]*)?\]\]', r'\1', txt)
    txt = re.sub(r'[`*_>#\[\]]', ' ', txt)
    return re.sub(r'\s+', ' ', txt).strip()[:cap]

def cmd_relate(args):
    idx = load_index()
    key = openrouter_key()
    if not key:
        print("no OpenRouter key found (set OPENROUTER_API_KEY or RELIQUARY_ENV_FILE)", file=sys.stderr)
        return 2
    model = args.model or main_model()
    cand = [f for f in idx['files'] if not f['archived']]
    cand.sort(key=lambda f: -len(f['themes']))
    if args.note:
        cand = [f for f in cand if args.note.lower() in f['name'].lower()] or cand
    pool = cand[:args.limit]
    os.makedirs(os.path.join(DATA, 'proposals'), exist_ok=True)
    all_rels, all_pats = [], []
    name2path = {f['name']: f['path'] for f in pool}
    for i in range(0, len(pool), args.chunk):
        chunk = pool[i:i + args.chunk]
        names = {f['name'] for f in chunk}
        dossier = "\n".join(
            f"- {f['name']} | {f['top']} | themes: {','.join(f['themes']) or '—'} | {head_text(f['path'])[:180]}"
            for f in chunk)
        print(f"== relate chunk {i//args.chunk + 1}: {len(chunk)} notes via {model} ==", file=sys.stderr)
        user_prompt = ("Note dossiers:\n" + dossier +
                       "\n\nReturn the JSON. Only relationships among THESE notes."
                       "\n\nIMPORTANT: your ENTIRE reply must be exactly one JSON object — start with { and end with }. No commentary, no per-note analysis.")
        resp = None
        data = None
        last_err = None
        for rfmt in [{"type": "json_object"}, None]:
            try:
                resp = _or_chat(model, key, REL_SYS, user_prompt, response_format=rfmt)
                msg = resp["choices"][0]["message"]
                content = msg.get("content") or msg.get("reasoning") or ""
                data = _parse_llm_json(content)
                break
            except Exception as e:
                last_err = e
                continue
        if data is None:
            print(f"   chunk {i//args.chunk + 1}: SKIPPED — no parseable JSON ({last_err})", file=sys.stderr)
            continue
        rels = [x for x in data.get("relationships", [])
                if x.get("a") in names and x.get("b") in names and x.get("a") != x.get("b")]
        pats = data.get("patterns", [])
        all_rels += rels
        all_pats += pats
        print(f"   proposed: {len(rels)} relationships, {len(pats)} patterns")
    fresh = [x for x in all_rels
             if not (_already_linked(name2path.get(x['a'], ''), x['b'])
                     or _already_linked(name2path.get(x['b'], ''), x['a']))]
    ts = datetime.now().strftime('%Y%m%d-%H%M%S')
    prop_path = os.path.join(DATA, 'proposals', f'relate-{ts}.md')
    with open(prop_path, 'w', encoding='utf-8') as fh:
        fh.write(f"# Vault relate — {ts}\nmodel: {model} | pool: {len(pool)} notes | fresh: {len(fresh)}/{len(all_rels)} (rest already linked)\n\n")
        for x in fresh:
            fh.write(f"- [{x.get('confidence','?')}] **{x['a']}** {x.get('type','?')} **{x['b']}** — {x.get('rationale','')}\n")
        if all_pats:
            fh.write("\n## Patterns\n")
            for pt in all_pats:
                fh.write(f"- **{pt.get('name','?')}**: {pt.get('insight','')} _({', '.join(pt.get('members', [])[:6])})_\n")
    print(f"proposals: {prop_path}")
    if args.apply:
        applied = 0
        for x in fresh:
            try:
                conf = float(x.get('confidence', 0))
            except (TypeError, ValueError):
                conf = 0
            if conf < args.min:
                continue
            pa = name2path.get(x['a'])
            if pa and os.path.exists(pa):
                with open(pa, 'a', encoding='utf-8') as fh:
                    fh.write(f"\n\n## Related threads\n- [[{x['b']}]] — {x.get('type','related')}: {x.get('rationale','')} *(relate engine, conf {conf:.2f})*\n")
                applied += 1
        print(f"APPLIED {applied} links (threshold {args.min}) — push the spine next")
    return 0

def cmd_recall(args):
    """Semantic recall: embed the question and search the vault lane."""
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request(
            OLLAMA_URL + "/api/embeddings", data=json.dumps({"model": EMBED_MODEL, "prompt": args.query}).encode(),
            headers={"Content-Type": "application/json"}), timeout=60).read().decode())
        vec = r.get("embedding")
        if not vec:
            print("recall: no embedding returned (endpoint up but model missing?)", file=sys.stderr)
            return 1
    except Exception as e:
        print(f"recall: embedding endpoint unavailable ({e}) — silent", file=sys.stderr)
        return 0
    try:
        from qdrant_client import QdrantClient
        c = QdrantClient(host=QHOST, port=QPORT, timeout=15)
        qr = c.query_points(collection_name=COLL, query=vec, limit=args.limit, with_payload=True)
        pts = [{"score": h.score, "payload": {"name": h.payload.get("name", "?"), "rel": h.payload.get("rel", "?"), "text": h.payload.get("text", "")}} for h in qr.points]
    except Exception as e:
        print(f"recall: qdrant unavailable ({e}) — silent", file=sys.stderr)
        return 0
    print(f"== reliquary recall: '{args.query}' — {len(pts)} passages (semantic, collection {COLL}) ==")
    for p in pts:
        pl = p.get("payload", {})
        print(f"[{p.get('score', 0):.3f}] {pl.get('name','?')} ({pl.get('rel','?')[:70]})")
        print(f"      {pl.get('text','')[:220]}")
    return 0

def main():
    ap = argparse.ArgumentParser(prog='reliquary')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('status')
    s = sub.add_parser('search'); s.add_argument('query'); s.add_argument('--limit', type=int, default=10)
    c = sub.add_parser('capture')
    c.add_argument('--shelf', required=True, choices=sorted(CAPTURE_SHELVES))
    c.add_argument('--title', required=True)
    c.add_argument('--text'); c.add_argument('--file'); c.add_argument('--force', action='store_true')
    c.add_argument('--dry-run', action='store_true')
    rl = sub.add_parser('relate')
    rl.add_argument('--limit', type=int, default=30, help='candidate notes (theme-density sorted)')
    rl.add_argument('--chunk', type=int, default=12)
    rl.add_argument('--note', help='focus candidates on notes matching this name fragment')
    rl.add_argument('--model', help='override model (default: RELIQUARY_MODEL or the flash default)')
    rl.add_argument('--apply', action='store_true', help='write high-confidence links (default: stage only)')
    rl.add_argument('--min', type=float, default=0.75, help='auto-apply confidence threshold')
    rc = sub.add_parser('recall')
    rc.add_argument('query')
    rc.add_argument('--limit', type=int, default=6)
    args = ap.parse_args()
    return {'status': cmd_status, 'search': cmd_search, 'capture': cmd_capture, 'relate': cmd_relate, 'recall': cmd_recall}[args.cmd](args)

if __name__ == '__main__':
    sys.exit(main())
