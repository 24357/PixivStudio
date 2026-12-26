"""No Pixiv requests. Test journal and recovery using a disposable database."""
import os, sys, tempfile
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sandbox=tempfile.TemporaryDirectory()
root=Path(sandbox.name)
os.environ["PIXIVSTUDIO_DATA_DIR"]=str(root)
from backend.database import Database
from backend.downloader import DownloadManager,JobControl
from backend.errors import AppError

def start():
    db=Database(root/"queue.db")
    return db, DownloadManager(db,Mock(),Mock())

db,manager=start()
received=[]
problems={20:"partial",110:"limit",180:"offline"}
def submit(i,**_):
    issue=problems.pop(i,None)
    if issue=="partial": raise AppError("单件失败")
    if issue=="limit": raise AppError("限流",status_code=429)
    if issue=="offline":raise ConnectionError("断网")
    assert i not in received
    received.append(i)
    return {"job":{"id":str(i)}}

ids=list(range(1,202))
manager.submit=submit
manager.pending(add=ids)
assert manager.submit_staged(ids[:100])["failed"]==1
assert manager.submit_staged(ids[100:200])["failed"]==91
assert set(manager.pending())=={20,*range(110,202)}
with db._conn:
    db._conn.executemany("INSERT INTO jobs(id,work_id,status) VALUES(?,?,'running')",[(str(i),i) for i in range(1,202)])
manager._controls={"1":JobControl(),"2":JobControl()}
manager.pause_job("1")
manager.pause_all()
db.close()
db,manager=start()
try:
    manager.submit=submit
    assert manager.queue_paused
    db.requeue_interrupted_jobs()
    assert len(manager.get_jobs())==201
    manager.resume_all()
    assert db.get_job("1")["status"]=="paused" and db.get_job("2")["status"]=="queued"
    manager.resume_job("1")
    assert db.get_job("1")["status"]=="queued"
    assert manager.submit_staged(manager.pending())["failed"]==22
    assert manager.pending()==list(range(180,202))
    manager.submit_staged(manager.pending())
    assert not manager.pending() and sorted(received)==ids
    assert manager.submit_staged(ids[:100])["skipped"]==100
    print("PASS 201 jobs, 429, disconnect, restart, manual/global pause, partial failure, no duplicate sends")
finally:
    db.close()
    sandbox.cleanup()
