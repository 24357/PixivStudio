"""Optional read-only periodic health check. One scan at a time, never clean automatically."""
from threading import Event, Lock, Thread
import time
from . import gallery_sources
from .runtime import db,images,wallpapers
from .errors import AppError
from .config import load_settings
from .gallery_health import inspect_root

wake=Event()
closing=Event()
busy=Lock()
worker=None

def config():
    return db.get_cache("health.options") or {"days":0,"threshold":2048}

def status():
    result=db.get_cache("health.report") or {}
    opts=config()
    # Never display the previous user's paths after a source is removed.
    allowed={str(wallpapers.root()),*[s["path"] for s in gallery_sources.rows() if not s["paused"]]}
    if result:
        result["results"]=[r for r in result["results"] if r["root"] in allowed]
    return dict(**opts,report=result or None,busy=busy.locked(),error=db.get_cache("health.error") or "",
                last=db.get_cache("health.last") or 0)

def configure(options):
    db.set_cache("health.options",options)
    wake.set()
    return status()

def inspect(automatic=False):
    if not busy.acquire(False):
        raise AppError("正在巡检，请稍后查看报告",code="checking")
    try:
        def cancel():
            return closing.is_set() or (automatic and wake.is_set())
        results=[inspect_root(db,wallpapers.root(),cancel)] if load_settings().get("library_root") else []
        for s in gallery_sources.sources():
            if not s["online"] or s["paused"]:
                results.append(dict(root=s["path"],state="已暂停" if s["paused"] else "离线",groups={}))
            else:
                results.append(inspect_root(db,gallery_sources.service(s["id"]).root(),cancel))
        report=dict(results=results,cache=images.info())
        if cancel():raise InterruptedError()
        db.set_cache("health.report",report)
        db.set_cache("health.last",time.time())
        db.set_cache("health.error","")
        return report
    finally:
        busy.release()

def loop():
    while not closing.is_set():
        wake.clear()
        delay=3600
        try:
            days=config()["days"]
            if days:
                delay=days*86400+(db.get_cache("health.last") or 0)-time.time()
                if delay<=0:
                    inspect(True)
                    delay=days*86400
        except InterruptedError:
            delay=1
        except AppError:
            delay=60
        except Exception:
            db.set_cache("health.error","巡检未完成，将在 15 分钟后重试。可先检查图库连接。")
            delay=900
        wake.wait(max(1,min(delay,3600)))

def start():
    global worker
    closing.clear()
    worker=Thread(target=loop,name="gallery-health",daemon=True)
    worker.start()

def stop():
    closing.set()
    wake.set()
    if worker:worker.join(2)
