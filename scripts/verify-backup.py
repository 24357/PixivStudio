"""Round-trip disposable data with a write failure and conflicting metadata."""
from pathlib import Path
from unittest.mock import patch
import os,tempfile,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sandbox=tempfile.TemporaryDirectory()
root=Path(sandbox.name)
os.environ["PIXIVSTUDIO_DATA_DIR"]=str(root)
from backend.database import Database
from backend.config import load_settings,save_settings
from backend.user_backup import restore,export,decode
from backend.errors import AppError

a=Database(root/"old.db")
b=Database(root/"new.db")
try:
    save_settings(dict(theme="dark",proxy_url="DONT_EXPORT_PROXY",privacy_pin_hash="DONT_EXPORT_PIN"))
    with a._conn,b._conn:
        for path in ["one","two","three"]:
            a._conn.execute("INSERT INTO wallpaper_index(root,path,note,favorite,tags_json) VALUES (?,?,?,1,?)",
                            ("old",path,"备注",'["星空"]'))
        dest=os.path.normcase(str(root))
        for path in ["one","two"]:
            b._conn.execute("INSERT INTO wallpaper_index(root,path,note) VALUES (?,?,?)",
                            (dest,path,"本机" if path=="two" else ""))
        a._conn.execute("INSERT INTO jobs(id,work_id,status,error) VALUES ('job',5,'running','DONT_EXPORT_COOKIE')")
    a.create_saved_view("星空","{}")
    a.set_cache("feed.rules.12",{"22":{"enabled":False}})
    data=export(a)
    assert "DONT_EXPORT" not in data
    save_settings(dict(theme="light",privacy_pin_hash="KEEP"))
    try: decode(data.replace("星空","日出"));raise AssertionError("corrupt backup")
    except AppError:pass
    summary=restore(b,data,[dest],{"old":dest})
    assert summary["changes"]==summary["missing"]==summary["conflicts"]==1
    with patch("backend.user_backup.save_settings",side_effect=OSError("test")):
        try: restore(b,data,[dest],{"old":dest},True);raise AssertionError("simulated failure")
        except OSError:pass
    assert not b.list_jobs() and not b.list_saved_views()
    assert not b.get_cache("feed.rules.12")
    assert not any(i["favorite"] for i in b.wallpaper_index_rows(dest))
    restore(b,data,[dest],{"old":dest},True)
    assert b.get_cache("feed.rules.12")["22"]["enabled"] is False
    assert b.list_jobs()[0]["status"]=="cancelled" and len(b.list_saved_views())==1
    settings=load_settings()
    assert settings["privacy_pin_hash"]=="KEEP" and settings["theme"]=="dark"
    rows={i["path"]:i for i in b.wallpaper_index_rows(dest)}
    assert rows["one"]["favorite"] and rows["one"]["note"]=="备注" and rows["one"]["tags_json"]=='["星空"]'
    assert rows["two"]["note"]=="本机"
    print("PASS W17 credential exclusion, corruption, preview, mapping, conflict, write rollback and restore")
finally:
    a.close();b.close();sandbox.cleanup()
