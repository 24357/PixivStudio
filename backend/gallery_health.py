"""Read-only report. Do not refresh the index before comparing it to disk."""
from pathlib import Path
import json, os, hashlib
from PIL import Image
from .wallpaper_service import IMAGE_SUFFIXES, METADATA_DIR


def inspect_root(db,root,cancel=None):
    by_size={}
    seen=set()
    def digest(file):
        with file.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    root=Path(root).resolve()
    groups={k:{"count":0,"examples":[]} for k in ("损坏图片","作品缺页","路径丢失","索引失效","缺少元数据","无法检查","重复文件")}
    def add(k,path):
        group=groups[k]
        group["count"]+=1
        if len(group["examples"])<12:
            group["examples"].append(str(path))
    def offline():
        return {"root":str(root),"state":"离线","groups":{}}
    if not root.is_dir():return offline()
    rows=db.wallpaper_index_rows(os.path.normcase(str(root)))
    indexed={Path(i["path"]):i for i in rows}
    found=set()
    errors=[]
    for base,dirs,names in os.walk(root,onerror=errors.append):
        folder=Path(base)
        dirs[:]=[d for d in dirs if not d.startswith(".") and d!=METADATA_DIR and
                 not (folder/d).is_symlink() and not (folder/d).is_junction()]
        if not folder.resolve().is_relative_to(root):continue
        manifest=folder/"metadata.json"
        if manifest.is_file() and not manifest.is_symlink():
            try:
                if manifest.stat().st_size>8*1024**2:raise ValueError()
                data=json.loads(manifest.read_text("utf-8-sig"))
                for page in data.get("pages",[]):
                    name=page.get("filename","")
                    if name and Path(name).name==name and not (folder/name).is_file():
                        add("作品缺页",(folder/name).relative_to(root))
            except (TypeError,AttributeError,OSError,ValueError):
                add("无法检查",manifest.relative_to(root))
        for name in names:
            if cancel and cancel():raise InterruptedError()
            path=folder/name
            rel=path.relative_to(root)
            if path.suffix.lower() not in IMAGE_SUFFIXES or name.lower().endswith("_ugoira.webp") or path.is_symlink():
                continue
            found.add(rel)
            row=indexed.get(rel)
            try:
                stat=path.stat()
                if not row or row["mtime_ns"]!=stat.st_mtime_ns or row["bytes"]!=stat.st_size:
                    add("索引失效",rel)
                with Image.open(path) as image:
                    image.verify()
                first=by_size.setdefault(stat.st_size,path)
                if first!=path:
                    if isinstance(first,Path):
                        seen.add(digest(first))
                        by_size[stat.st_size]=None
                    h=digest(path)
                    if h in seen:add("重复文件",rel)
                    seen.add(h)
            except PermissionError:
                add("无法检查",rel)
            except (OSError,ValueError,Image.DecompressionBombError,SyntaxError):
                add("损坏图片",rel)
    if not root.is_dir():return offline()
    for err in errors:add("无法检查",err.filename)
    for rel,row in indexed.items():
        if rel not in found and not errors:
            add("路径丢失",rel)
        elif row["source"]=="library" and not (root/rel.parent/"metadata.json").is_file():
            add("缺少元数据",rel)
    return {"root":str(root),"state":"部分完成" if errors else "已检查","groups":groups}
