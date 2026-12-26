"""Repeatable 100k synthetic SQLite fixture. This does not measure EXE or GPU startup."""
import os,sys,time,statistics,platform,tempfile,json,sqlite3
from pathlib import Path
from unittest.mock import patch
import psutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sandbox=tempfile.TemporaryDirectory()
root=Path(sandbox.name)
os.environ["PIXIVSTUDIO_DATA_DIR"]=str(root)
from backend.database import Database
from backend.wallpaper_service import WallpaperService

db=Database(root/"gallery.db")
try:
    home=root/"模拟"
    home.mkdir()
    key=os.path.normcase(str(home))
    svc=WallpaperService(db,home,"local")
    with db._conn:
        db._conn.executemany("""INSERT INTO wallpaper_index(root,path,folder,file_name,work_id,title,author_key,width,height,bytes)
        VALUES(?,?,?,?,?,?,?,?,?,?)""",((key,f"{i//50}/{i}.jpg",str(i//50),f"{i}.jpg",i//5,
        f"插图 {i}",str(i%450),1920,1080,50000) for i in range(100000)))
    db.set_cache(svc._cache_key(key),dict(scanned_at=time.time()))
    def measure(fn,n):
        values=[]
        for i in range(n):
            start=time.perf_counter()
            fn(i)
            values.append(round((time.perf_counter()-start)*1000,2))
        return dict(n=n,p50=statistics.median(values),p95=sorted(values)[int((n-1)*.95)],worst=max(values))
    result=dict(hardware=platform.processor(),os=platform.platform(),ram=round(psutil.virtual_memory().total/1024**3,1))
    with patch.object(svc,"_scan",side_effect=AssertionError("scan")):
        result["load"]=measure(lambda i:svc.overview(),1)
        result["first"]=measure(lambda i:svc.browse(page=1),1)
        result["page"]=measure(lambda i:svc.browse(page=i+2),12)
        result["search"]=measure(lambda i:svc.browse(q=str(240+i)),12)
    result["rss_mb"]=round(psutil.Process().memory_info().rss/1024**2,1)
    print(json.dumps(result,ensure_ascii=False))
    if len(sys.argv)>1 and sys.argv[1] in ("before","after"):
        (Path(__file__).resolve().parents[1]/"build"/("bench-"+sys.argv[1]+".json")).write_text(json.dumps(result),encoding="utf8")
finally:
    db.close()
    sandbox.cleanup()
