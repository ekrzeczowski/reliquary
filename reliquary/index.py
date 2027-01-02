#!/usr/bin/env python3
"""Reliquary — vault index builder.

Walks an Obsidian vault, extracts titles, heads and theme memberships, and
writes the keyword/theme index used by search and relate. Silent-green.
"""
import os, re, json, sys, subprocess
from collections import defaultdict
from datetime import datetime

HOME = os.path.expanduser("~")
VAULT = os.environ.get("RELIQUARY_VAULT", os.path.join(HOME, "Obsidian Vault"))
DATA = os.environ.get("RELIQUARY_DATA", os.path.join(HOME, ".reliquary"))
INDEX = os.path.join(DATA, "index.json")
SKIP_DIRS = {'.git', '.obsidian', '.trash', 'node_modules'}
EXTS = ('.md', '.canvas', '.base')
# Optional comma-separated path prefixes (vault-relative) that are indexed
# title-only — useful for large archive folders you never want bulk-read.
ARCHIVE_PREFIXES = tuple(p.strip() for p in os.environ.get("RELIQUARY_ARCHIVE_PREFIXES", "").split(",") if p.strip())

THEMES = {
 'discipline-self': r'disciplin|consisten|habit|self-?mastery|emotional (balance|discipline)|delayed gratification|routine',
 'appearance-vs-reality': r'\blies\b|lying|false (positive|success)|reports success|silent(ly)? (fail|no-op)|no-op|verify before|appearance',
 'identity-keys': r'\bssh\b|api token|credential|\bkeys?\b|secret|service account|\bPAT\b|fingerprint|oauth',
 'memory-architecture': r'memory (lane|store|system|architecture|backend)|vector|qdrant|embedding|recall|vector store|\brag\b',
 'resilience-recovery': r'grief|\bloss\b|rebuild|recover|backup|restic|persist|survive|restore',
 'strategy-adversary': r'adversary|negotiat|leverage|\bwar\b|attack|threat|vendor (war|lie)|strategy|seduction',
 'health-body': r'\bpain\b|psoas|chiro|back|stretch|posture|\bdesk\b|sitting|sauna|inflam|sleep|exercise',
 'money-ops': r'\$\d|price|cost|budget|subscription|invoice|billing|spend|purchase',
 'automation-agents': r'watchdog|cron|automat|\bagents?\b|orchestrat|a2a|sub-?agent|pipeline|unattended',
 'learning-study': r'\bhtb\b|cert|study|learn|module|\blab\b|practice|exercise|course|exam',
}
THEME_RX = {k: re.compile(v, re.I) for k, v in THEMES.items()}

def is_archived(rel):
    return any(rel.startswith(p) for p in ARCHIVE_PREFIXES)

def spine_commit():
    try:
        r = subprocess.run(['git', '-C', VAULT, 'log', '-1', '--format=%h %ci'],
                           capture_output=True, text=True, timeout=15)
        return r.stdout.strip()
    except Exception:
        return 'unknown'

def head_text(p, cap=1500):
    try:
        txt = open(p, encoding='utf-8', errors='ignore').read(cap * 2)
    except OSError:
        return ''
    txt = re.sub(r'!\[\[[^\]]*\]\]', ' ', txt)
    txt = re.sub(r'\[\[([^\]|#]+)(\|[^\]]*)?\]\]', r'\1', txt)
    txt = re.sub(r'[`*_>#\[\]]', ' ', txt)
    return txt[:cap]

def build():
    os.makedirs(DATA, exist_ok=True)
    files, docs = [], []
    for dp, dn, fn in os.walk(VAULT):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            if not f.lower().endswith(EXTS):
                continue
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, VAULT)
            top = rel.split(os.sep)[0]
            name = os.path.basename(f).rsplit('.', 1)[0]
            archived = is_archived(rel)
            body = name if archived else head_text(p)
            text = name + ' ' + body
            themes = [k for k, rx in THEME_RX.items() if len(rx.findall(text)) >= 2]
            rec = {'path': p, 'rel': rel, 'top': top, 'name': name,
                   'archived': archived, 'size': os.path.getsize(p),
                   'mtime': datetime.fromtimestamp(os.stat(p).st_mtime).isoformat(timespec='seconds'),
                   'themes': themes}
            files.append(rec)
            docs.append({'rel': rel, 'name': name, 'text': text.lower(), 'themes': themes,
                         'top': top, 'archived': archived})
    idx = {'built': datetime.now().isoformat(timespec='seconds'),
           'spine': spine_commit(), 'file_count': len(files), 'files': files}
    with open(INDEX, 'w') as fh:
        json.dump(idx, fh)
    bytop = defaultdict(int)
    for r in files:
        bytop[r['top']] += 1
    themed = sum(1 for d in docs if d['themes'])
    print(f"reliquary index: {len(files)} files | spine {idx['spine'].split()[0] if idx['spine'] != 'unknown' else 'unknown'} | themed {themed}")
    for top in sorted(bytop):
        print(f"  {top:45s} {bytop[top]:4d}")
    return 0

if __name__ == '__main__':
    sys.exit(build())
