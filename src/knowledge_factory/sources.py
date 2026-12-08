"""Read what OpenWiki pulled from a company's tools (its local folder), as evidence with access labels.
"""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

PREFIX = "src:openwiki:"
TEXT = {".md", ".json", ".jsonl", ".txt", ".yaml", ".yml", ".csv", ".html"}


def home() -> Path:
    configured = os.environ.get("OPENWIKI_CONFIG_DIR", "").strip()
    return Path(configured).expanduser() if configured else Path.home() / ".openwiki"


@dataclass(frozen=True)
class Source:
    id: str            # src:openwiki:raw/<connector>/<run>/<file> or src:openwiki:wiki/<page>.md
    connector: str     # "slack", "notion", ... or "wiki" for OpenWiki's summary pages
    path: Path
    size: int
    modified: float
    access: str


def catalog(cfg: dict, hours: int | None = None, root: Path | None = None) -> list[Source]:
    """Every readable file, summary pages first, then newest raw files. With `hours`, older raw
    files are left out."""
    root = root or home()
    since = time.time() - hours * 3600 if hours else 0
    default, by = cfg.get("access", "org"), cfg.get("access_by", {})
    out: list[Source] = []
    for p in (root / "wiki").rglob("*.md") if (root / "wiki").is_dir() else []:
        st = p.stat()
        out.append(Source(PREFIX + p.relative_to(root).as_posix(), "wiki", p, st.st_size, st.st_mtime, default))
    base = root / "connectors"
    for conn in sorted(d for d in base.iterdir() if d.is_dir()) if base.is_dir() else []:
        for p in (conn / "raw").rglob("*") if (conn / "raw").is_dir() else []:
            if not p.is_file() or p.suffix.lower() not in TEXT:
                continue
            st = p.stat()
            if st.st_mtime >= since:
                rel = "raw/" + p.relative_to(base).as_posix().replace("/raw/", "/", 1)
                out.append(Source(PREFIX + rel, conn.name, p, st.st_size, st.st_mtime,
                                  by.get(conn.name, default)))
    return sorted(out, key=lambda s: (s.connector != "wiki", -s.modified))


def search(items: list[Source], query: str, limit: int = 20) -> list[tuple[Source, str]]:
    """Files ranked by how many words of `query` they contain, with the best matching line.
    A file needs at least half the words."""
    words = {w.lower().strip(",.;:'\"()") for w in query.split() if len(w) > 2}
    words.discard("")
    hits = []
    for s in items:
        text = s.path.read_text(errors="replace")
        low = text.lower()
        found = [w for w in words if w in low]
        if words and len(found) * 2 >= len(words):
            line = max(text.splitlines() or [""], key=lambda l: sum(w in l.lower() for w in found))
            hits.append((len(found), s, line.strip()[:200]))
    hits.sort(key=lambda h: -h[0])
    return [(s, line) for _, s, line in hits[:limit]]


def read(source: Source, max_chars: int = 12000, offset: int = 0) -> str:
    text = source.path.read_text(errors="replace")
    part = text[offset:offset + max_chars]
    more = len(text) - offset - len(part)
    if more > 0:
        part += f"\n\n[... {more} more characters; read again with offset={offset + len(part)}]"
    return part


def render(items: list[Source], root: Path | None = None) -> str:
    if not items:
        return (f"No OpenWiki data in {root or home()}. Set up sources with `openwiki personal --init`, "
                "then run `openwiki ingest all`.")
    by: dict[str, list[Source]] = {}
    for s in items:
        by.setdefault(s.connector, []).append(s)
    lines = []
    for conn, group in by.items():
        lines.append(f"## {'summary pages' if conn == 'wiki' else conn} ({len(group)} files)")
        lines += [f"- {s.id} ({s.size} bytes, {s.access})" for s in group[:20]]
        if len(group) > 20:
            lines.append(f"- ... {len(group) - 20} more; use search_openwiki")
    return "\n".join(lines)


def ingest(timeout: int = 1800) -> str:
    """Run `openwiki ingest all`. OpenWiki uses its own model setting."""
    try:
        done = subprocess.run(["openwiki", "ingest", "all"], capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return "OpenWiki is not installed: npm install -g openwiki"
    except subprocess.TimeoutExpired:
        return f"openwiki ingest all did not finish in {timeout} seconds."
    tail = (done.stdout + done.stderr).strip().splitlines()[-15:]
    return f"openwiki ingest all exited {done.returncode}\n" + "\n".join(tail)
