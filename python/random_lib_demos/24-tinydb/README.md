# tinydb

**tinydb** is a tiny, document-oriented database written in pure Python: your
records are plain `dict`s, they live in a single JSON file (or in memory), and
you query them with a neat operator API — no server, no SQL, no schema. The
whole codebase is small enough to read in an afternoon.

## Why use it?

- Small apps, tools and tests want persistent structured data without running
  a database server.
- The "database" is one JSON file you can read, diff, back up and version.
- Pure Python, zero dependencies, trivially hackable.

## Key features

- `TinyDB(path)` — file-backed (`JSONStorage`); `TinyDB(storage=MemoryStorage)`
  — in memory, ideal for tests.
- Documents are dicts with auto-assigned `doc_id`s: `insert`,
  `insert_multiple`, `all`, `len(db)`.
- `Query()` — composable conditions: `==`, `<`, `>`, `&`, `|`, `~`,
  `.matches()` (regex), `.search()`, `.test()` (custom predicate),
  `.one_of()`, `.exists()`.
- Mutations: `search`, `get`, `update`, `upsert`, `remove`, `truncate`.
- Swap storage backends (`JSONStorage`, `MemoryStorage`) and stack
  middleware (e.g. `CachingMiddleware` for write caching).
- Note: multiple tables exist but are deprecated — prefer one `TinyDB` per
  purpose.

## Install

```bash
pip install tinydb
```

Demos target **tinydb 4.9.0** (the version installed in this repo's `.venv`).

## Use cases

- Config or seed data for small apps and CLI tools.
- Tests that need a realistic document store without containers or fixtures.
- Prototypes, hackathon projects, single-user tools with persistent state.
- Teaching NoSQL query concepts with zero setup.

## Things you can achieve

- An inventory/book tracker persisted to JSON between runs.
- Composable queries like `db.search((User.age > 40) & User.name.matches("^A"))`.
- Write-cached storage that flushes to disk on close (`CachingMiddleware`).

## References

- Docs: https://tinydb.readthedocs.io/
- GitHub: https://github.com/msiemens/tinydb
