"""Zmenší programy pro auto a ovladač, ať se vejdou do micro:bitu (asi 20 KB na desku).

Odstraní komentáře, dokumentaci a zbytečné mezery a zkrátí vlastní názvy.
Soubory jedné desky se zmenšují najednou, aby si názvy mezi nimi odpovídaly.

Použití (ze složky repozitáře):  python -X utf8 wheelbit/tools/zmensi.py
Výsledek je v build/auto a build/ovladac.
"""
import array
import ast
import builtins
import io
import itertools
import keyword
import os
import re
import string
import sys
import tokenize
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "..")
TARGET = os.path.join(HERE, "..", "..", "build")
BOARDS = {"auto": ("main.py", "hledani.py", "rozhled.py", "vysilacka.py"), "ovladac": ("main.py", "../auto/vysilacka.py")}
CHUNK, CHUNKS = 126, 159    # změřeno na desce: 159 kousků po 126 bajtech

# Názvy z MicroPythonu, které se zkrátit nesmí, i když je program používá také pro sebe.
# PLAY_HERE přepíná zkouška tools/jizda.py.
FOREIGN = set(dir(builtins)) | set(keyword.kwlist) | set("""
    pin0 pin1 pin2 pin_logo button_a button_b display compass accelerometer sleep running_time Image
    show set_pixel write_analog read_analog set_analog_period is_touched is_pressed was_pressed
    get_x get_y get_z get_values on off config send send_bytes receive receive_bytes_into receive_full
    pitch stop play mem32 collect mem_free asm_thumb modules pack unpack calcsize
    PLAY_HERE
    pi sqrt atan2 degrees radians exp sin cos microbit gc math music radio struct sys machine micropython
""".split())
for kind in (str, bytes, bytearray, list, dict, set, tuple, int, float, array.array, io.StringIO, io.BytesIO):
    FOREIGN |= set(dir(kind))


def own_names(tree):
    """Názvy, které program sám zavádí."""
    names, keep = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.add(node.name)
            if node.decorator_list:     # funkce v assembleru, zkoušky je hledají podle jména
                keep.add(node.name)
                keep |= {a.arg for a in node.args.args}
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, ast.Store):
            names.add(node.id if isinstance(node, ast.Name) else node.attr)
        elif isinstance(node, ast.keyword):
            keep.add(node.arg)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            keep |= {a.asname or a.name for a in node.names if isinstance(node, ast.Import)}
        assert not isinstance(node, ast.JoinedStr), "f-string se zkrátit neumí"
    return names, keep


def tokens(source):
    skip = (tokenize.COMMENT, tokenize.NL, tokenize.ENCODING, tokenize.ENDMARKER)
    return [t for t in tokenize.generate_tokens(io.StringIO(source).readline) if t.type not in skip]


def short_names():
    first = string.ascii_letters + "_"
    for size in itertools.count(1):
        for name in itertools.product(first, *[first + string.digits] * (size - 1)):
            yield "".join(name)


def squeeze(source, names):
    """Složí program znovu z tokenů s co nejmíň mezerami."""
    out, line, indent, last = [], "", 0, None
    for t in tokens(source):
        if t.type == tokenize.INDENT:
            indent += 1
        elif t.type == tokenize.DEDENT:
            indent -= 1
        elif t.type == tokenize.NEWLINE:
            if line.startswith(('"""', "'''")):     # dokumentace, tělo funkce ale nesmí být prázdné
                line = "0" if out and out[-1].endswith(":") else ""
            if line:
                out.append(" " * indent + line)
            line = ""
        else:
            text = names.get(t.string, t.string) if t.type == tokenize.NAME else t.string
            if line and re.match(r"\w", text) and re.search(r"\w$", line):
                line += " "
            line += text
    return "\n".join(out) + "\n"


def plan(board):
    """Vrátí zdrojové soubory desky a slovník zkrácených názvů."""
    sources = {}
    for name in BOARDS[board]:
        with open(os.path.join(SOURCE, board, name), encoding="utf-8") as f:
            sources[os.path.basename(name)] = f.read()
    own, keep, used = set(), set(FOREIGN), Counter()
    for source in sources.values():
        names, fixed = own_names(ast.parse(source))
        own |= names
        keep |= fixed
        used.update(t.string for t in tokens(source) if t.type == tokenize.NAME)
    own = {n for n in own - keep if not n.startswith("__")}
    taken = (set(used) - own) | keep
    free = (n for n in short_names() if n not in taken)
    return sources, {n: next(free) for n, _ in sorted(used.items(), key=lambda p: (-p[1], p[0])) if n in own}


def build(board):
    sources, names = plan(board)
    os.makedirs(os.path.join(TARGET, board), exist_ok=True)
    chunks = 0
    for name, source in sources.items():
        small = squeeze(source, names)
        ast.parse(small)
        data = small.encode()
        with open(os.path.join(TARGET, board, name), "wb") as f:
            f.write(data)
        chunks += (len(data) + len(name) + 2 + CHUNK - 1) // CHUNK
        print("{}/{}: {} bajtů".format(board, name, len(data)))
    print("{}: obsazeno {} z {} kousků paměti".format(board, chunks, CHUNKS))
    return chunks <= CHUNKS


if __name__ == "__main__":
    sys.exit(not all([build(board) for board in BOARDS]))
