# SPDX-License-Identifier: GPL-3.0-or-later
"""A plugin's control ports from its TTL without lilv: a small regex reader (control ports and
lv2:Parameter properties). Used by the test harness, uw-check and uniwidgets.standalone."""

import re
from pathlib import Path


def ttl_ports(path, uri=None):
    """[{symbol, name, out, min, max, default, toggled, integer, enum, log, trigger, points [(value, label)],
    group}] in file order (control ports, then lv2:Parameter properties). uri: only that plugin's
    ports (a TTL with several plugins)"""
    text = Path(path).read_text(errors="replace")
    return ttl_ports_text(text, subject_section(text, uri) if uri else None)


def ttl_ports_text(text, section=None):
    """ttl_ports of a TTL text; section: the part of it that holds the plugin's ports"""
    ports = []
    # nested scale point blocks contain brackets: take each port block by balancing brackets
    for block in _port_blocks(text if section is None else section):
        if "ControlPort" not in block:
            continue
        sym = re.search(r'lv2:symbol\s+"([^"]+)"', block)
        if not sym:
            continue
        name = re.search(r'lv2:name\s+"([^"]+)"', block)
        ports.append(_port(block, sym.group(1), name.group(1) if name else sym.group(1), "OutputPort" in block))
    # lv2:Parameter properties (patch:writable), e.g. JUCE / DPF plugins: symbol = the local name
    for m in re.finditer(r'^(\S+:(\w+))\s*\n\s*a lv2:Parameter\s*;(.*?)\.\s*$', text, re.M | re.S):
        lbl = re.search(r'rdfs:label\s+"([^"]+)"', m.group(3))
        ports.append(_port(m.group(3), m.group(2), lbl.group(1) if lbl else m.group(2), False))
    return ports


def _port(block, symbol, name, out):
    def num(key, default):
        m = re.search(rf"lv2:{key}\s+(-?[0-9.eE+-]+)", block)
        try:
            return float(m.group(1)) if m else default
        except ValueError:
            return default
    points = [(float(v), lbl) for lbl, v in re.findall(
        r'rdfs:label\s+"([^"]*)"\s*;\s*rdf:value\s+(-?[0-9.eE+-]+)', block)]
    points += [(float(v), lbl) for v, lbl in re.findall(
        r'rdf:value\s+(-?[0-9.eE+-]+)\s*;\s*rdfs:label\s+"([^"]*)"', block)]
    lo, hi = num("minimum", 0.0), num("maximum", 1.0)
    grp = re.search(r"pg:group\s+(?:<[^>]*?[#/:]([\w.-]+)>|\S+?:([\w.-]+))", block)
    return {
        "group": (grp.group(1) or grp.group(2)) if grp else None,
        "symbol": symbol, "name": name, "out": out, "min": lo, "max": hi if hi > lo else lo + 1.0,
        "default": num("default", lo), "toggled": "lv2:toggled" in block,
        "integer": "lv2:integer" in block or "enumeration" in block, "enum": "enumeration" in block,
        "log": "logarithmic" in block, "trigger": "pprops:trigger" in block,
        "points": sorted(points)}


def _port_blocks(text):
    """The top-level [ ... ] blocks (ports, and other blank nodes the caller filters out)"""
    depth, start, i, n = 0, 0, 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            if text.startswith('"""', i):
                j = text.find('"""', i + 3)
                i = n if j < 0 else j + 3
                continue
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        if c == "#" and (i == 0 or text[i - 1] in " \t\n"):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "[":
            if depth == 0:
                start = i
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                yield text[start:i + 1]
        i += 1


def subject_section(text, uri):
    """The statement about uri (written <uri> or with a prefix) up to its closing '.', or None"""
    prefixes = re.findall(r"@prefix\s+([\w-]*):\s*<([^>]*)>", text)
    names = ["<" + uri + ">"] + [p + ":" + uri[len(base):] for p, base in prefixes if base and uri.startswith(base)]
    for nm in names:
        m = re.search(r"^" + re.escape(nm) + r"(?=\s)", text, re.M)
        if m:
            return text[m.start():_statement_end(text, m.end())]
    return None


def _statement_end(text, i):
    depth, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            if text.startswith('"""', i):
                j = text.find('"""', i + 3)
                i = n if j < 0 else j + 3
                continue
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        if c == "<":
            j = text.find(">", i)
            i = n if j < 0 else j + 1
            continue
        if c == "#" and text[i - 1] in " \t\n":
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if c in "[(":
            depth += 1
        elif c in "])":
            depth -= 1
        elif c == "." and depth == 0 and (i + 1 >= n or text[i + 1] in " \t\r\n"):
            return i + 1
        i += 1
    return n
