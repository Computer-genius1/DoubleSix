#!/usr/bin/env python3
"""Per-second summary of a skeuse_vsynctruth log. usage: python3 -I vsynctruth_decode.py LOG   (or --test)"""
import sys

def new(): return dict(T=0, E=0, D=0, B=0, valid=0, null=0, pending=0, h1=set(), h2=set(), ids=set())

def decode(lines):
    boots, cur = [], None
    for ln in lines:
        f = ln.split()
        if len(f) < 2 or not f[0].isdigit():
            if ln.strip(): print('note:', ln.strip()[:120])
            continue
        if f[1] == 'ARMED': cur = {}; boots.append(cur)
        if f[1] == 'FAIL': print('note:', ln.strip()[:120])
        if f[1] == 'P': print(f"reserve {int(f[0]) / 24e6:7.2f}s {'FAILED' if f[2] == 'id=0' else f[2]}")
        if f[1] == 'S':
            kv = dict(x.split('=') for x in f[2:])
            print(f"surface {int(f[0]) / 24e6:7.2f}s {kv['w']}x{kv['h']} size={kv['size']} {'FAILED' if kv['id'] == '0' else 'id=' + kv['id']} pool={kv.get('pool', '-')} tile={kv.get('tile', '-')} region={kv.get('region', '-')} from={kv['from']}")
        if f[1] == 'N' and cur is not None:
            s = cur.setdefault(int(f[0]) // 24000000, new()); s['pending'] += 'next=7ff00000' not in ln
        if cur is None or f[1] not in ('T', 'E', 'D', 'B', 'L'): continue
        s = cur.setdefault(int(f[0]) // 24000000, new())
        if f[1] != 'L': s[f[1]] += 1; continue
        kv = dict(x.split('=') for x in f[2:])
        if kv['id'] == '0': s['null'] += 1; continue
        s['valid'] += 1; s['ids'].add(kv['id']); s['h1'].add(kv['h1']); s['h2'].add(kv['h2'])
    return boots

def show(boots):
    for i, b in enumerate(boots):
        print(f'== backboardd run {i + 1}\n  sec ticks pending  en dis swap valid null slider_frames rest_frames ids')
        for t, s in sorted(b.items()):
            print(f"{t:5} {s['T']:5} {s['pending']:7} {s['E']:3} {s['D']:3} {s['B']:4} {s['valid']:5} {s['null']:4} {len(s['h1']):13} {len(s['h2']):11} {','.join(sorted(s['ids']))}")

if sys.argv[1] == '--test':
    b = decode(['5 ARMED slide=0x0', '10 E ret=0x0 cb=0x1', '20 T 7', '21 N next=7ff00000:00000000 left=2', '22 N next=40300000:00000000 left=3', '24 P id=0', '25 S w=750 h=1334 size=4042752 id=0 from=0x1', '30 L l=0 id=2 h1=aa h2=bb ret=0x0',
                '40 L l=0 id=2 h1=ac h2=bb ret=0x0', '50 L l=1 id=0 h1=0 h2=0 ret=0x0', '24000001 T 8'])
    assert len(b) == 1 and b[0][0]['T'] == 1 and b[0][1]['T'] == 1
    assert b[0][0]['valid'] == 2 and b[0][0]['null'] == 1 and len(b[0][0]['h1']) == 2 and len(b[0][0]['h2']) == 1
    assert b[0][0]['pending'] == 1
    print('ok')
else:
    show(decode(open(sys.argv[1], errors='replace')))
