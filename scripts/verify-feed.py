import os,sys,tempfile
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sandbox=tempfile.TemporaryDirectory()
os.environ["PIXIVSTUDIO_DATA_DIR"]=sandbox.name
from backend.runtime import db
from backend.feed_service import FeedService
from backend.errors import NotAuthenticatedError

auth=Mock()
def login(n):
    auth.status.return_value={"logged_in":bool(n),"user":{"id":n}}
service=FeedService(db,auth)
one=dict(id=1,title="初始作品",author_id=7,tags=["花"],ai_type=1)
two=dict(id=2,title="新增作品",author_id=7,tags=["山"],ai_type=2)
try:
    login(0)
    try: service.get_feed(); raise AssertionError("no login")
    except NotAuthenticatedError: pass
    login(11)
    with patch.object(service,"_fetch_latest",return_value=[one]):
        assert service.get_feed()["unread"]==0
    with patch.object(service,"_fetch_latest",return_value=[one,two]):
        data=service.get_feed(refresh=True)
        assert data["unread"]==1 and data["fetched_at"] and data["next_check"]
        assert service.get_feed()["unread"]==1
        service.change_state(11,2,"ignore")
        assert not service.get_feed()["unread"]
        login(22)
        assert not any(i["ignored"] for i in service.get_feed()["items"])
        try: service.change_state(11,1,"unread"); raise AssertionError("account")
        except NotAuthenticatedError: pass
        login(11)
        assert any(i["ignored"] for i in service.get_feed()["items"])
        assert service.change_state(11,2,"unread")["unread"]==1
        assert service.change_state(11,2,"read")["unread"]==0
    with patch.object(service,"_fetch_latest",side_effect=ConnectionError):
        try: service.get_feed(refresh=True); raise AssertionError("network")
        except ConnectionError: pass
        assert service.get_feed()["fetched_at"]==data["fetched_at"]
    from threading import Event
    sent=[]
    event=Event()
    def enqueue(items):
        sent.extend(i["id"] for i in items)
        event.set()
    service.set_auto_download_handler(enqueue)
    rule=dict(enabled=True,ignore=["山"],skip_ai=True,ugoira=False)
    settings=dict(auto_download_enabled=True,auto_download_scope="selected",auto_download_authors=[7])
    with patch("backend.feed_service.load_settings",return_value=settings):
        assert service.author_rule(11,7,"preview",rule)["matches"]==[1]
        assert not service.author_rule(11,7,"read",{})["rule"]
        service.author_rule(11,7,"save",rule)
        assert not sent
        group=[one,two,dict(one,id=3),dict(one,id=4,tags=["山"]),dict(one,id=5,illust_type=2),dict(one,id=6,ai_type=2),dict(one,id=7,author_id=9)]
        with patch.object(service,"_fetch_latest",return_value=group):
            service.sync()
            assert event.wait(2) and sent==[3],sent
            assert service.sync()["new"]==0
            assert sent==[3]
        login(22)
        assert not service.author_rule(22,7,"read",{})["rule"]
        print("PASS W16 preview excludes AI, tags, animated, scope, no historical or repeat downloads")
    print("PASS W15 seeding, no implicit read, ignore, restore, account isolation, failure and timestamps")
finally:
    db.close()
    sandbox.cleanup()
