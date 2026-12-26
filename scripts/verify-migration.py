"""Crash and restore rehearsal on disposable SQLite files only."""
from pathlib import Path
import os, sqlite3, subprocess, sys, tempfile
from contextlib import closing
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.database import Database, SCHEMA_VERSION

if len(sys.argv)>1 and sys.argv[1]=="--interrupt":
    class Interrupted(Database):
        def _finish_migration(self):
            self._conn.execute("DELETE FROM jobs")
            self._conn.execute("UPDATE wallpaper_index SET favorite=0, note=''")
            os._exit(43)
    Interrupted(Path(sys.argv[2]))
    raise AssertionError()

def state(conn):
    assert conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    return (tuple(conn.execute("SELECT favorite,note,tags_json FROM wallpaper_index").fetchone()),
            conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])

with tempfile.TemporaryDirectory() as directory:
    root=Path(directory)
    path=root/"测试库.db"
    old=Database(path)
    with old._conn:
        old._conn.execute("PRAGMA user_version=0")
        old._conn.execute("INSERT INTO jobs(id,work_id) VALUES ('job',5)")
        old._conn.execute("INSERT INTO wallpaper_index(root,path,favorite,note,tags_json) VALUES (?,?,?,?,?)",
                          ("gallery","1.png",1,"样本备注",'["星空"]'))
    before=state(old._conn)
    # Retain a live WAL connection while the separate migration process is killed.
    assert subprocess.run([sys.executable,__file__,"--interrupt",str(path)]).returncode==43
    assert state(old._conn)==before
    assert old._conn.execute("PRAGMA user_version").fetchone()[0]==0
    old.close()
    snap, = (root/"migration-backups").glob("*.db")
    with closing(sqlite3.connect(snap)) as src, closing(sqlite3.connect(root/"还原.db")) as dst:
        src.backup(dst)
        assert state(dst)==before and dst.execute("PRAGMA user_version").fetchone()[0]==0
    for _ in range(2):
        with closing(Database(path)) as new:
            assert state(new._conn)==before
            assert new._conn.execute("PRAGMA user_version").fetchone()[0]==SCHEMA_VERSION
    assert len(list((root/"migration-backups").glob("*.db")))==2
    print("PASS interrupted transaction, WAL snapshot, independent restore, metadata and jobs, idempotent upgrade")
