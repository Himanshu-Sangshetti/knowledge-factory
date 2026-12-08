# Design standard

Every diagram is drawn by `docs/diagrams.py`, in a light and a dark version, from the same parts.

| Role | Light | Dark |
|---|---|---|
| Background | `#f6f1e9` | `#16140f` |
| Card | `#fffcf7` | `#221f1a` |
| Line | `#e9e1d5` | `#3a342c` |
| Text | `#2b2621` | `#efe8dc` |
| Muted | `#8c8277` | `#a39a8d` |
| Accent | `#e4572e` | `#f0693f` |

- Type: Inter, falling back to the system sans. Small caps-style labels in the accent name each diagram.
- One accent per diagram: the step or the person the diagram is about.
- Numbered circles mark steps in order. Dashed outlines are things that are dropped or read, not owned.
- Logos are monochrome, from [Simple Icons](https://simpleicons.org) (CC0), in `docs/icons/`.
- One idea per diagram. Text stays inside its card.
