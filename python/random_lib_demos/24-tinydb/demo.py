"""
tinydb demo — a NoSQL document store in a single JSON file.

Run with:  .venv/bin/python 24-tinydb/demo.py

Documents are plain dicts. Queries are Python expressions built with Query().
The demo uses an in-memory database first, then a real file (in a temp dir
that is deleted afterwards) to show persistence — the raw JSON is printed.
"""

import tempfile
from pathlib import Path

from tinydb import Query, TinyDB
from tinydb.middlewares import CachingMiddleware
from tinydb.storages import JSONStorage, MemoryStorage


def show(title: str) -> None:
    print(f"\n{title}")


# Shared seed data — plain dicts, because tinydb stores documents, not rows.
PEOPLE = [
    {"name": "Ada Lovelace", "age": 36, "language": "Python"},
    {"name": "Grace Hopper", "age": 85, "language": "COBOL"},
    {"name": "Alan Turing", "age": 41, "language": "Mathematics"},
    {"name": "Guido van Rossum", "age": 69, "language": "Python"},
]

# ---------------------------------------------------------------------------
# 1. In-memory database + inserts
# ---------------------------------------------------------------------------
show("1. Insert documents (plain dicts)")

db = TinyDB(storage=MemoryStorage)  # no file at all — perfect for tests
db.insert(PEOPLE[0])
db.insert_multiple(PEOPLE[1:])
print(f"   documents stored: {len(db)}")

# ---------------------------------------------------------------------------
# 2. The Query API — conditions are Python expressions, composable
# ---------------------------------------------------------------------------
show("2. search with Query() — equality, comparison, strings, logic")

User = Query()  # attribute access becomes a field lookup
print("   language == Python :", db.search(User.language == "Python"))
print("   age > 40           :", db.search(User.age > 40))
print("   name matches ^A    :", db.search(User.name.matches(r"^A")))
print("   age one_of [36,85] :", db.search(User.age.one_of([36, 85])))
print("   (age>40) & Python  :", db.search((User.age > 40) & (User.language == "Python")))
print("   ~Python            :", db.search(~(User.language == "Python")))
print("   age.test(even)     :", db.search(User.age.test(lambda v: v % 2 == 0)))

# ---------------------------------------------------------------------------
# 3. Mutations: get, update, upsert, remove, truncate
# ---------------------------------------------------------------------------
show("3. Mutations")

ada = db.get(User.name == "Ada Lovelace")  # get() -> first match (a dict)
print(f"   get() Ada         : {ada}")
db.update({"age": 37}, User.name == "Ada Lovelace")
print(f"   after update      : {db.get(User.name == 'Ada Lovelace')}")

# upsert = update matching docs, or INSERT the doc if nothing matches.
db.upsert({"name": "Linus Torvalds", "age": 55, "language": "C"}, User.name == "Linus Torvalds")
print(f"   docs after upsert : {len(db)}")

db.remove(User.language == "COBOL")
print(f"   docs after remove : {len(db)}")

# ---------------------------------------------------------------------------
# 4. File-backed persistence
# ---------------------------------------------------------------------------
show("4. A real JSON file — data survives between runs")

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "people.json"
    disk_db = TinyDB(path, indent=2)  # JSONStorage is the default; kwargs go to it
    disk_db.insert_multiple(PEOPLE)
    disk_db.close()  # release the file handle

    reopened = TinyDB(path)
    print(f"   reopened the file, documents: {len(reopened)}")
    reopened.close()

    print("   the raw JSON on disk (it is just a file you can read/diff/version):")
    print("   " + path.read_text().replace("\n", "\n   "))

    # ---------------------------------------------------------------------------
    # 5. CachingMiddleware — writes are cached and flushed on close
    # ---------------------------------------------------------------------------
    show("5. CachingMiddleware stacked on JSONStorage")

    cached = TinyDB(Path(tmp) / "cached.json", storage=CachingMiddleware(JSONStorage))
    cached.insert_multiple(PEOPLE)
    # Nothing needed here by hand — tinydb flushes the cache when closed.
    cached.close()
    check = TinyDB(Path(tmp) / "cached.json")
    print(f"   after close, the cached file holds {len(check)} documents")
    check.close()

print(
    "\nDone — tinydb is one JSON file + a query API. Remember: it assumes a\n"
    "single writer (no cross-process locking) and prefers one DB per purpose."
)
