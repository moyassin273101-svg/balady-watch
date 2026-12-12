"""A reader for pnpm-lock.yaml, for the Dependabot gate (scripts/pnpm_gate.py).

The gate runs on a bare Python in CI (no PyYAML), so this reads the YAML subset pnpm writes:
block mappings indented with spaces, one-line flow mappings and lists (`{integrity: sha512-…}`,
`[x64]`), block lists of scalars, quoted keys and values, block scalars (`|`, `>`). Anything
else raises LockError and so does a duplicate key: the gate fails closed (the PR then needs an
independent review).
"""

from __future__ import annotations

Node = dict | list | str
_BLOCK = ("|", "|-", "|+", ">", ">-", ">+")


class LockError(ValueError):
    """The text is not YAML this reader understands."""


def _unquote(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        inner = text[1:-1]
        return inner.replace("''", "'") if text[0] == "'" else inner
    return text


def _split(text: str, sep: str) -> list[str]:
    """Split on `sep` outside quotes, {} and []."""
    parts, start, depth, quote = [], 0, 0, ""
    for i, char in enumerate(text):
        if quote:
            quote = "" if char == quote else quote
        elif char in "'\"" and (i == 0 or text[i - 1] in " {[,:"):
            quote = char
        elif char in "{[":
            depth += 1
        elif char in "}]":
            depth -= 1
        elif char == sep and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    if quote or depth:
        raise LockError(f"unbalanced quotes or brackets: {text[:60]}")
    return parts + [text[start:]]


def _pair(text: str) -> tuple[str, str]:
    """(key, rest of the line) of `key: value` or `key:`. A key may hold `:` (a URL)."""
    text = text.strip()
    if text[:1] in ("'", '"'):
        end = text.find(text[0], 1)
        while end > 0 and text[0] == "'" and text[end + 1:end + 2] == "'":
            end = text.find("'", end + 2)
        if end < 0 or text[end + 1:end + 2] != ":":
            raise LockError(f"not a key: {text[:60]}")
        return _unquote(text[:end + 1]), text[end + 2:].strip()
    cut = text.find(": ")
    if cut >= 0:
        return text[:cut], text[cut + 2:].strip()
    if text.endswith(":"):
        return text[:-1], ""
    raise LockError(f"not a key: {text[:60]}")


def _value(text: str) -> Node:
    text = text.strip()
    if text.startswith("{"):
        if not text.endswith("}"):
            raise LockError(f"a mapping over several lines: {text[:60]}")
        pairs = [_pair(part) for part in _split(text[1:-1], ",") if part.strip()]
        if len({key for key, _ in pairs}) != len(pairs):
            raise LockError(f"duplicate key in {text[:60]}")
        return {key: _value(rest) for key, rest in pairs}
    if text.startswith("["):
        if not text.endswith("]"):
            raise LockError(f"a list over several lines: {text[:60]}")
        return [_unquote(part) for part in _split(text[1:-1], ",") if part.strip()]
    if text[:1] in ("&", "*", "!"):
        raise LockError(f"anchors, aliases and tags are not read: {text[:60]}")
    return _unquote(text)


def _indent(line: str) -> int:
    lead = line[:len(line) - len(line.lstrip())]
    if "\t" in lead:
        raise LockError("tab indentation")
    return len(lead)


def parse(text: str) -> dict:
    """The document as nested dicts, lists and strings (every scalar stays a string)."""
    root: dict = {}
    stack: list[tuple[int, Node]] = [(-1, root)]
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        body = line.strip()
        if not body or body.startswith("#"):
            continue
        indent = _indent(line)
        while stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        if body.startswith("- "):
            if not isinstance(parent, list):
                raise LockError(f"a list item outside a list: {body[:60]}")
            parent.append(_value(body[2:]))
            continue
        if not isinstance(parent, dict):
            raise LockError(f"a key inside a list: {body[:60]}")
        key, rest = _pair(body)
        if key in parent:
            raise LockError(f"duplicate key {key[:60]}")
        if rest in _BLOCK:
            start = i
            while i < len(lines) and (not lines[i].strip() or _indent(lines[i]) > indent):
                i += 1
            parent[key] = "\n".join(part.strip() for part in lines[start:i])
        elif rest:
            parent[key] = _value(rest)
        else:
            ahead = next((part.strip() for part in lines[i:] if part.strip()), "")
            child: Node = [] if ahead.startswith("- ") else {}
            parent[key] = child
            stack.append((indent, child))
    return root
