"""Kontrola vlastniho pisma v main.py.

Pouziti:  python fontcheck.py ../main.py [nahled.txt]
Vypise znaky z textu programu, ktere ve FONT chybi (MISSING: [] = vse OK),
a volitelne ulozi ASCII nahled pisma.
"""
import ast, sys
src = open(sys.argv[1], encoding='utf-8').read()
tree = ast.parse(src)
ns = {}
for node in tree.body:
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id in ('FONT', 'GREETING', 'ANSWERS'):
        ns[node.targets[0].id] = ast.literal_eval(node.value)
FONT = ns['FONT']
texts = [ns['GREETING']] + ns['ANSWERS'] + ['PANNA', 'OREL', 'VÁNOCE', 'MAZLÍČEK', 'VLOČKY', 'NÁHODA', '0123456789']
for n in ast.walk(tree):
    if isinstance(n, ast.Call) and getattr(n.func, 'id', '') in ('scroll', 'show_char'):
        for a in n.args:
            if isinstance(a, ast.Constant) and isinstance(a.value, str):
                texts.append(a.value)
            if isinstance(a, ast.BinOp) and isinstance(a.left, ast.Constant):
                texts.append(a.left.value.replace('%d', '').replace('%s', ''))
missing = sorted({c for t in texts for c in t if c not in FONT})
print('texts:', texts)
print('MISSING:', missing)
# validate glyph shapes
for k, v in FONT.items():
    rows = v.split(':')
    assert len(rows) in (4, 5) and len({len(r) for r in rows}) == 1, k
def render(text):
    cols = []
    for ch in text:
        rows = FONT[ch].split(':')
        if len(rows) == 4: rows.insert(0, '.' * len(rows[0]))
        for x in range(len(rows[0])): cols.append(''.join(rows[y][x] for y in range(5)))
        cols.append('.....')
    return '\n'.join(''.join(c[y] for c in cols).replace('.', ' ') for y in range(5))
out = []
for line in ['VESELÉ VÁNOCE,', 'ANEŽKO A BĚTKO!', 'ABCDEFGHIJKLM', 'NOPQRSTUVWXYZ', 'ÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ', '0123456789 !?:.,-=']:
    out.append(render(line)); out.append('')
if len(sys.argv) > 2:
    open(sys.argv[2], 'w', encoding='utf-8').write('\n'.join(out))
else:
    print('\n'.join(out))
