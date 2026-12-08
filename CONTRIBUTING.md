# Contributing

1. `uv sync`, then `uv run pytest`. The tests are end-to-end scenarios; a new behaviour gets a scenario, not a pile of unit tests.
2. Keep code and comments lean. Comments say what the code does in general terms, in a line or two.
3. Diagrams are generated: edit `docs/diagrams.py` and run `uv run python docs/diagrams.py`. Follow `docs/design.md`.
4. Never commit keys, real chat content or anyone's personal details.
