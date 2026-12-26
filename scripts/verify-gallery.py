"""Isolated Windows gallery regression, no real user images or profiles."""
from pathlib import Path
import os, sys, tempfile
from PIL import Image
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sandbox=tempfile.TemporaryDirectory()
base=Path(sandbox.name)
os.environ["PIXIVSTUDIO_DATA_DIR"]=str(base/"data")
from backend.config import save_settings, DEFAULT_SETTINGS
from backend.runtime import db
from backend import gallery_sources as src
from backend.routers import media, wallpaper
from backend.errors import AppError

def rejects(fn):
    try: fn()
    except AppError: return
    raise AssertionError("Expected source restriction")

try:
    primary=base/"下载"
    primary.mkdir()
    save_settings(dict(DEFAULT_SETTINGS,library_root=str(primary)))
    other=base/"只读相册"
    other.mkdir()
    (other/"子目录").mkdir()
    photo=other/"同名.png"
    Image.new("RGB",(120,80),"orange").save(photo)
    Image.new("RGB",(120,80),"blue").save(primary/photo.name)
    original=photo.read_bytes()
    with patch("backend.routers.system.select_folder",return_value={"path":str(other)}):
        key=media.edit_source(media.SourceAction(action="add"))["sources"][0]["id"]
    for root in [primary,other,other/"子目录",base]:
        rejects(lambda:src.change("add",path=str(root)))
    rejects(lambda:src.validate_download(other/"子目录"))
    assert wallpaper.wallpaper_overview(True,key)["total_count"]==1
    assert wallpaper.wallpaper_overview(True)["total_count"]==1
    extra=src.service(key)
    assert "gallery="+key in extra.browse()["items"][0]["url"]
    assert extra.serve_image(photo.name)[0]==photo
    assert extra.serve_image(photo.name,50)[0]!=src.service().serve_image(photo.name,50)[0]
    media.update_media(media.MediaUpdatePayload(paths=[extra.browse()["items"][0]["path"]],favorite=True,tags=["保留"],note="副本"),key)
    assert not src.service().browse()["items"][0]["favorite"]
    src.change("pause",key)
    rejects(lambda:src.service(key))
    src.change("resume",key)
    offline=base/"模拟离线"
    other.rename(offline)
    assert not src.sources()[0]["online"]
    rejects(lambda:src.service(key))
    offline.rename(other)
    item=src.service(key).browse(force=True)["items"][0]
    assert item["favorite"] and item["note"]=="副本" and item["tags"]==["保留"]
    with db._lock, db._conn:
        db._conn.execute("UPDATE wallpaper_index SET work_id=42,author_key='id:1',date_local='2026-12-20' WHERE root=?",(src.service(key)._root_key,))
    db.upsert_work({"id":42,"ai_type":2})
    src.change("pause",key)
    src.change("resume",key)
    rules=dict(orientation="landscape",min_width=110,tag="保留",author="id:1",date="2026-12-20",ai="ai",favorite=True,seen="unseen")
    media.create_media_view(media.SavedViewPayload(name="旧视图",filters={"favorite":True}))
    saved=media.create_media_view(media.SavedViewPayload(name="测试合集",filters=rules))["view"]
    assert len(media.list_media_views()["views"])==2
    assert wallpaper.wallpaper_candidates(gallery=key,**saved["filters"])["filtered_count"]==1
    assert not src.service(key).browse(ai="human")["items"]
    src.service(key).update_fields([item["path"]],seen=True)
    assert not src.service(key).browse(**rules)["items"]
    print("PASS W11 saved combinations, live membership, legacy views")
    (other/"副本.png").write_bytes(original)
    Image.new("RGB",(240,160),"orange").save(other/"缩放.png")
    Image.new("RGB",(120,80),"blue").save(other/"无关.png")
    src.service(key).overview(force=True)
    scan=media.find_duplicates(media.DuplicateRequest(),key)
    assert all("gallery="+key in pair[k]["thumb_url"] for pair in scan["pairs"] for k in ("a","b"))
    assert sorted(p["exact"] for p in scan["pairs"])==[False,True],scan
    assert scan["offset"]==4 and scan["errors"]==0
    for p in scan["pairs"]:
        assert not any("无关" in p[k]["path"] for k in ["a","b"])
    print("PASS W12 exact, resized, unrelated")
    src.change("remove",key)
    rejects(lambda:src.service(key))
    assert photo.read_bytes()==original
    assert sorted(p.name for p in other.iterdir())==sorted([photo.name,"子目录","副本.png","缩放.png","无关.png"])
    from backend.gallery_health import inspect_root
    import json
    missing=primary/"缺失.png"
    Image.new("RGB",(10,10)).save(missing)
    src.service().overview(force=True)
    missing.unlink()
    (primary/"损坏.png").write_bytes(b"bad")
    (primary/"新作").mkdir()
    (primary/"新作"/"metadata.json").write_text(json.dumps({"pages":[{"filename":"page.png"}]}))
    with db._conn:
        db._conn.execute("UPDATE wallpaper_index SET source='library' WHERE file_name='同名.png'")
    groups=inspect_root(db,primary)["groups"]
    assert all(groups[k]["count"] for k in ("损坏图片","作品缺页","路径丢失","索引失效","缺少元数据")),groups
    assert not inspect_root(db,offline)["groups"]
    print("PASS W18 all five health categories and offline suppression")
    svc=src.service()
    snapshot=db.wallpaper_index_rows(svc._root_key)
    with patch.object(svc,"_discover_metadata",side_effect=lambda *_:(svc.cancel_scan(),{"manifest":{},"folder_works":{}})[1]):
        rejects(lambda:svc.overview(force=True))
    assert db.wallpaper_index_rows(svc._root_key)==snapshot
    print("PASS W19 cancellation preserved previous index")
    primary=base/"标注恢复"
    primary.mkdir()
    Image.new("RGB",(60,50),"red").save(primary/"原始.png")
    save_settings(dict(DEFAULT_SETTINGS,library_root=str(primary)))
    key=svc.browse()["items"][0]["path"]
    svc.update_fields([key],favorite=True,note="扫描前",tags=["保留"])
    original_file=primary/key
    saved=original_file.read_bytes()
    original_file.write_bytes(b"bad")
    Image.new("RGB",(60,50),"green").save(primary/"新增.png")
    assert svc.overview(force=True)["unreadable"]==1
    assert svc.overview()["total_count"]==2
    from backend.wallpaper_service import WallpaperService
    fresh=WallpaperService(db)
    assert fresh.overview()["unreadable"]==1
    row=fresh.browse(favorite=True)["items"][0]
    assert row["note"]=="扫描前" and row["tags"]==["保留"]
    original_file.write_bytes(saved)
    assert svc.overview(force=True)["unreadable"]==0
    snapshot=db.wallpaper_index_rows(svc._root_key)
    (primary/"新增.png").rename(primary/"改名.png")
    with patch.object(db,"_set_cache",side_effect=OSError("test storage error")):
        rejects(lambda:svc.overview(force=True))
    assert snapshot==db.wallpaper_index_rows(svc._root_key)
    assert svc.overview(force=True)["total_count"]==2
    assert svc.browse(favorite=True)["items"][0]["note"]=="扫描前"
    print("PASS W27 retained notes, concurrent imports, reload warning, failure rollback and retry")
    import threading
    many=base/"多批次扫描"
    many.mkdir()
    save_settings(dict(DEFAULT_SETTINGS,library_root=str(many)))
    for name in reversed(range(265)):
        (many/f"{name:04}.png").write_bytes(saved)
    (many/".hidden").mkdir()
    (many/".hidden"/"ignore.png").write_bytes(saved)
    assert svc.overview(force=True)["total_count"]==265
    assert [i.file_name for i in svc._items]==[f"{i:04}.png" for i in range(265)]
    svc.update_fields(["./0001.png"],note="保留",favorite=True)
    with patch.object(svc,"_resolve_dimensions",wraps=svc._resolve_dimensions) as probes:
        svc.overview(force=True)
        assert probes.call_count==0
        Image.new("RGB",(78,85),"blue").save(many/"0001.png")
        svc.overview(force=True)
        assert probes.call_count==1
        assert svc.browse(favorite=True)["items"][0]["width"]==78
    snap=db.wallpaper_index_rows(svc._root_key)
    for name in range(265,430):
        (many/f"{name:04}.png").write_bytes(saved)
    started=threading.Event()
    release=threading.Event()
    original_probe=svc._resolve_dimensions
    def blocked(*args):
        started.set()
        assert release.wait(5)
        return original_probe(*args)
    from concurrent.futures import ThreadPoolExecutor
    with patch.object(svc,"_resolve_dimensions",side_effect=blocked),ThreadPoolExecutor(1) as executor:
        future=executor.submit(svc.overview,force=True)
        assert started.wait(4)
        assert svc.cancel_scan()["cancelled"]
        release.set()
        rejects(lambda:future.result(timeout=5))
    assert snap==db.wallpaper_index_rows(svc._root_key)
    assert svc.overview(force=True)["total_count"]==430
    assert svc.browse(favorite=True)["items"][0]["note"]=="保留"
    print("PASS W31 ordered multi-batch, 0/1 reprobes, mid-flight cancel, unchanged DB, restart")
    print("PASS W10 registration, overlaps, same names, pause, disconnect, annotations, remove and original bytes")
finally:
    db.close()
    sandbox.cleanup()
