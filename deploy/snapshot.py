"""Take a SQLite online backup and verify a separate restored copy."""
import os
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile

def snapshot(source, destination):
    with destination.open("xb") as file:
        os.fchmod(file.fileno(), 0o600)
    with closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True)) as original, \
         closing(sqlite3.connect(destination)) as backup, tempfile.TemporaryDirectory() as tmp, \
         closing(sqlite3.connect(Path(tmp)/"restore.sqlite")) as restored:
        original.backup(backup)
        backup.backup(restored)
        if restored.execute("PRAGMA integrity_check").fetchall()!=[("ok",)] or restored.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("Restore check failed")
        for table in ("credit_entries","research_schedule","projects","provider_spend"):
            if backup.execute("SELECT 1 FROM sqlite_master WHERE name=?",(table,)).fetchone():
                query="SELECT count(*) FROM "+table
                if backup.execute(query).fetchone()!=restored.execute(query).fetchone():
                    raise RuntimeError("Restored row count differs")
    print("Restore check passed")

if __name__=="__main__":
    snapshot(*map(Path,sys.argv[1:]))
