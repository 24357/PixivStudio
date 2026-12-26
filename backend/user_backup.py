"""Portable user metadata only. No database files, image content, credentials or proxy URLs."""
from __future__ import annotations
import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from .config import APP_VERSION, load_settings, save_settings, normalize_settings
from .database import snapshot, SCHEMA_VERSION
from .errors import AppError
from .timeutil import now_iso

PREFS = ("theme","font_size","author_subfolder","work_folder_template","max_parallel_jobs",
         "image_concurrency","feed_refresh_minutes","notifications_enabled",
         "auto_download_scope","auto_download_authors","auto_download_skip_ai","auto_download_r18",
         "auto_download_include_ugoira")
COLUMNS = ("id","work_id","author_id","title","kind","status","total_pages","done_pages",
           "failed_pages","total_bytes","created_at","finished_at")
FLAGS=("favorite","seen","hidden","tags_json","note")


def dump(data):
    return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":"))


def digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def export(db):
    with db._lock:
        conn=db._conn
        settings=load_settings()
        data=dict(version=APP_VERSION,format=1,created=now_iso(),
            preferences={k:settings[k] for k in PREFS},
            images=[dict(row) for row in conn.execute("""SELECT root,path,favorite,seen,hidden,tags_json,note
                FROM wallpaper_index WHERE favorite OR seen OR hidden OR tags_json!='[]' OR note!=''""")],
            jobs=[dict(row) for row in conn.execute("SELECT "+",".join(COLUMNS)+" FROM jobs")],
            views=db.list_saved_views(),
            rules={r[0]:json.loads(r[1]) for r in conn.execute(
                "SELECT key,value FROM cache WHERE key LIKE 'feed.rules.%' OR key='gallery.layout'")})
    body=dump(data)
    return dump({"data":data,"sha256":digest(body)})


def save_export(db,directory):
    dest=Path(directory)/("PixivStudio-"+uuid.uuid4().hex[:10]+".json")
    text=export(db)
    if len(text.encode("utf8"))>64*1024**2:
        raise AppError("备份超过 64 MB，请分库处理",code="too_large")
    with dest.open("x",encoding="utf8") as f:
        f.write(text)
    return str(dest)


def decode(text):
    try:
        envelope=json.loads(text)
        data=envelope["data"]
        if data["format"]!=1 or digest(dump(data))!=envelope["sha256"]:
            raise ValueError()
        if not all(isinstance(data[k],list) for k in ("images","views","jobs")):
            raise ValueError()
        if not set(data["preferences"])<=set(PREFS):
            raise ValueError()
        for row in data["images"]:
            if not isinstance(json.loads(row["tags_json"]),list): raise ValueError()
            if not all(k in row for k in (*FLAGS,"path","root")): raise ValueError()
        for row in data["views"]:
            if not isinstance(json.loads(row["filters_json"]),dict): raise ValueError()
        for key,value in data["rules"].items():
            if key!="gallery.layout" and not re.fullmatch(r"feed[.]rules[.]\d+",key):
                raise ValueError()
            if not isinstance(value,dict):raise ValueError()
        return data
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError) as error:
        raise AppError("备份不完整、校验不符或版本不支持，未写入任何数据",code="bad_backup") from error


def restore(db,text,destinations,mapping,apply=False):
    data=decode(text)
    roots=sorted({r["root"] for r in data["images"]})
    allowed={os.path.normcase(str(Path(p).resolve())) for p in destinations}
    targets={r:mapping.get(r,r if r in allowed else "") for r in roots}
    if any(v and v not in allowed for v in targets.values()):
        raise AppError("只能映射到已登记的图库",code="bad_mapping")
    choices=[v for v in targets.values() if v]
    if len(set(choices))!=len(choices):
        raise AppError("多个来源不能指向同一目录",code="duplicate_mapping")
    with db._lock:
        conn=db._conn
        changes=[]
        conflicts=missing=0
        for item in data["images"]:
            root=targets[item["root"]]
            local=conn.execute("SELECT * FROM wallpaper_index WHERE root=? AND path=?",(root,item["path"])).fetchone()
            if not root or local is None:
                missing+=1
                continue
            if all(local[k]==item[k] for k in FLAGS):continue
            if any(local[k] for k in ("favorite","seen","hidden","note")) or local["tags_json"]!="[]":
                conflicts+=1
                continue
            changes.append((*[item[k] for k in FLAGS],now_iso(),root,item["path"]))
        existing={v["name"] for v in db.list_saved_views()}
        views=[v for v in data["views"] if v["name"] not in existing]
        job_ids={r[0] for r in conn.execute("SELECT id FROM jobs")}
        jobs=[j for j in data["jobs"] if j["id"] not in job_ids]
        rules={k:v for k,v in data["rules"].items() if db.get_cache(k) is None}
        summary=dict(roots=roots,targets=targets,destinations=sorted(allowed),missing=missing,
            changes=len(changes),conflicts=conflicts,views=len(views),jobs=len(jobs),rules=len(rules),
            skipped=len(data["views"])+len(data["jobs"])+len(data["rules"])-len(views)-len(jobs)-len(rules))
        if not apply:return summary
        if conn.execute("SELECT 1 FROM jobs WHERE status IN ('running','queued','paused') LIMIT 1").fetchone():
            raise AppError("请在队列空闲且没有暂停任务时恢复",code="busy")
        original=load_settings()
        settings=normalize_settings({**original,**data["preferences"]})
        # Only merge into empty metadata. Existing annotations and security settings win.
        snapshot(conn,db.path,SCHEMA_VERSION)
        changed=False
        try:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.executemany("""UPDATE wallpaper_index SET favorite=?,seen=?,hidden=?,tags_json=?,note=?,updated_at=?
                              WHERE root=? AND path=?""",changes)
                conn.executemany("INSERT INTO saved_views(name,filters_json,created_at,updated_at) VALUES(?,?,?,?)",
                    [(v["name"],v["filters_json"],now_iso(),now_iso()) for v in views])
                for job in jobs:
                    if job["status"] not in ("completed","cancelled","failed"):
                        job["status"]="cancelled"
                    conn.execute("INSERT INTO jobs("+",".join(COLUMNS)+") VALUES("+",".join("?" for _ in COLUMNS)+")",
                        tuple(job[k] for k in COLUMNS))
                conn.executemany("INSERT INTO cache(key,value,updated_at) VALUES(?,?,?)",
                    [(k,dump(v),now_iso()) for k,v in rules.items()])
                save_settings(settings)
                changed=True
        except Exception:
            if changed:save_settings(original)
            raise
        return summary
