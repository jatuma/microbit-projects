"""Zmensi MicroPython program pred nahranim na micro:bit.

Odstrani komentare a docstringy a zmensi odsazeni ze 4 mezer na 1,
aby se program vesel do ~20 KB souboroveho systemu micro:bitu.

Pouziti:  python -X utf8 tools/minify.py vstup.py vystup.py
"""
import sys, io, tokenize, ast
src = open(sys.argv[1], encoding='utf-8').read()
out = []
prev_end = (1, 0)
toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
# drop comments and docstrings (STRING token that is a whole statement)
keep = []
for i, t in enumerate(toks):
    if t.type == tokenize.COMMENT:
        continue
    if t.type == tokenize.STRING and i > 0 and toks[i-1].type in (tokenize.INDENT, tokenize.NEWLINE, tokenize.NL, tokenize.DEDENT) and toks[i+1].type == tokenize.NEWLINE and t.string.startswith('"""'):
        keep.append(t._replace(string='0'))
        continue
    keep.append(t)
code = tokenize.untokenize(keep)
lines = []
for ln in code.splitlines():
    if not ln.strip():
        continue
    stripped = ln.lstrip(' ')
    ind = len(ln) - len(stripped)
    lines.append(' ' * (ind // 4) + stripped.rstrip())
res = '\n'.join(lines) + '\n'
ast.parse(res)
open(sys.argv[2], 'w', encoding='utf-8', newline='\n').write(res)
print(len(res.encode()), 'bytes')
