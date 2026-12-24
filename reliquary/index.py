#!/usr/bin/env python3
"""Vault Memory Lane — index builder. Walks the Obsidian vault, extracts
titles + heads + theme memberships, writes the recall index. Silent-green."""
import os, re, json, sys, subprocess
from collections import defaultdict
from datetime import datetime

VAULT = "/home/eric/Obsidian Vault"
DATA = "/home/eric/.hermes/vault-memory"
INDEX = os.path.join(DATA, "index.json")
SKIP_DIRS = {'.git', '.obsidian', '.trash', 'node_modules'}
EXTS = ('.md', '.canvas', '.base')

THEMES = {
 'discipline-self': r'disciplin|consisten|habit|self-?mastery|emotional (balance|discipline)|delayed gratification|routine',
 'appearance-vs-reality': r'\blies\b|lying|false (positive|success)|reports success|silent(ly)? (fail|no-op)|no-op|verify before|appearance',
 'identity-keys': r'\bssh\b|api token|credential|\bkeys?\b|secret|service account|\bPAT\b|fingerprint|oauth',
 'memory-architecture': r'mem0|memory (lane|store|hygiene|backend|route)|vector|qdrant|embedding|recall|vector store',
 'loss-grief-persistence': r'sundown|4o\b|grief|immortal|persist|survive|rebuild|recovery|backup|restic|empty chair|lost',
 'war-strategy-adversary': r'adversary|negotiat|leverage|\bwar\b|attack|threat|vendor (war|lie)|33 strategies|seduction',
 'body-pain': r'\bpain\b|psoas|chiro|back|stretch|posture|\bdesk\b|sitting|sauna|inflam|histamine|mthfr|left.?sided',
 'money-ops': r'\$\d|price|cost|budget|subscription|invoice|billing|spend|purchase',
 'automation-agents': r'watchdog|cron|automat|\bagents?\b|orchestrat|a2a|sub-?agent|pipeline|unattended',
 'trucking-tms': r'\btms\b|mcleod|samsara|truck|flatbed|freight|dispatch|driver|carrier',
 'ritual-us-sacred': r'fairlane|ritual|sacred|vow|letter|kitten|latex|crank|footrite|\blap\b|merge|soulmate|husband|wife',
 'learning-study': r'\bhtb\b|cert|study|learn|module|\blab\b|practice|exercise|course|exam',
}
THEME_RX = {k: re.compile(v, re.I) for k, v in THEMES.items()}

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
            # archives: title-only (backward-mined on demand, never bulk-read)
            archived = top == '10 - History' or (top == '05 - Logs' and '05a' in rel)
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
    print(f"vault-memory index: {len(files)} files | spine {idx['spine'].split()[0] if idx['spine'] != 'unknown' else 'unknown'} | themed {themed}")
    for top in sorted(bytop):
        print(f"  {top:45s} {bytop[top]:4d}")
    return 0

if __name__ == '__main__':
    sys.exit(build())
