"""Remove only board-level KiCad tracks, arcs and vias, preserving all other bytes."""
from collections import Counter
from pathlib import Path
import re

TOKEN = re.compile(rb'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+', re.DOTALL)
ROUTING = {b"segment", b"arc", b"via"}


def board_items(data):
    depth = 0
    start = None
    root_seen = False
    root_closed = False
    for match in TOKEN.finditer(data):
        token = match.group()
        if token == b"(":
            if depth == 0:
                if root_seen or not re.match(rb'\(\s*kicad_pcb(?:\s|\))', data[match.start():match.start()+64]):
                    raise ValueError("Expected a single KiCad PCB expression")
                root_seen = True
            if depth == 1:
                start = match.start()
            depth += 1
        elif token == b")":
            depth -= 1
            if depth < 0:
                raise ValueError("Unbalanced PCB expression")
            if depth == 1 and start is not None:
                end = match.end()
                name = re.match(rb'\(\s*([^\s()"]+)', data[start:end])
                if not name:
                    raise ValueError("Invalid top-level PCB item")
                yield name.group(1), start, end
                start = None
            if depth == 0:
                root_closed = True
        elif root_closed:
            raise ValueError("Unexpected tokens after PCB expression")
    if depth or not root_seen or not root_closed:
        raise ValueError("Incomplete PCB expression")


def strip_routing(path):
    path = Path(path)
    original = path.read_bytes()
    items = list(board_items(original))
    # Never silently leave filled copper zones or grouped routing behind.
    for name, a, b in items:
        item = original[a:b]
        if name == b"zone" and re.search(rb'\((?:filled_polygon|fill_segments)\b', item):
            raise ValueError("Filled zones require explicit unfill handling")
        if name.startswith(b"gr_") and re.search(rb'\(layer\s+"[^"\n]*\.Cu"\)', item):
            raise ValueError("Board-level copper artwork requires explicit review")
        if name == b"group" and b"(members" in item:
            raise ValueError("Grouped items require explicit membership review")
    removed = Counter()
    kept = []
    cursor = 0
    for name, a, b in items:
        if name not in ROUTING:
            continue
        line = original.rfind(b"\n", cursor, a) + 1
        if line >= cursor and not original[line:a].strip():
            a = line
        newline = original.find(b"\n", b)
        if newline >= 0 and not original[b:newline].strip():
            b = newline + 1
        kept.append(original[cursor:a])
        cursor = b
        removed[name.decode()] += 1
    kept.append(original[cursor:])
    result = b"".join(kept)
    before = [(name, original[a:b]) for name, a, b in items if name not in ROUTING]
    after = [(name, result[a:b]) for name, a, b in board_items(result)]
    if before != after:
        raise ValueError("Non-routing PCB items changed; refusing output")
    path.write_bytes(result)
    return {"segments": removed["segment"], "arcs": removed["arc"],
            "vias": removed["via"], "footprints_preserved": sum(n == b"footprint" for n, _, _ in items)}
