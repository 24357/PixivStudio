"""All desktop writes are intercepted, all files live under a disposable profile."""
from pathlib import Path
from contextlib import contextmanager
from unittest.mock import patch
import os,sys,tempfile,time
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sandbox=tempfile.TemporaryDirectory()
root=Path(sandbox.name)
os.environ["PIXIVSTUDIO_DATA_DIR"]=str(root/"data")
from backend.config import save_settings
from backend.runtime import db,rotation,wallpapers
from backend.rotation import Rotation
from backend.errors import AppError
library=root/"gallery"
library.mkdir()
save_settings({"library_root":str(library)})
original=root/"old.png"
Image.new("RGB",(10,10),"red").save(original)
for i in range(5):
    Image.new("RGB",(64,80),"blue").save(library/f"{i}.png")
writes=[]
monitors=[dict(id="A",width=120,height=70)]
class TestDesktop:
    def slideshow(self):return False
    def devices(self):return monitors.copy()
    def current(self,key):return str(original)
    def set(self,key,path):writes.append((key,path))

@contextmanager
def fake():
    yield TestDesktop()

try:
    with patch("backend.rotation.desktop",fake):
        data=wallpapers.browse(force=True,sort="oldest")["items"]
        paths=[i["path"] for i in data]
        wallpapers.update_fields(paths,favorite=True)
        wallpapers.update_fields([paths[4]],hidden=True)
        view=db.create_saved_view("顺序测试",'{"sort":"oldest","favorite":true}')
        (library/"0.png").unlink()
        result=rotation.propose(view["id"],False,1,"fill")
        assert not writes and result["preview"]==paths[1]
        state=rotation.execute("start")
        assert writes[0][0]=="A" and state["history"][0]==paths[1]
        with Image.open(writes[0][1]) as image:assert image.size==(120,70)
        assert 57<state["remaining"]<=60
        rotation.execute("pause")
        assert rotation.paused
        assert rotation.execute("start")["history"][0]==paths[2]
        rotation.deadline=time.monotonic()-1
        time.sleep(1.2)
        assert rotation.history[0]==paths[3]
        rotation.execute("restore")
        assert writes[-1]==("A",str(original)) and not db.get_cache("rotation.restore")
        with patch("backend.rotation.shuffle",side_effect=lambda x:x.reverse()) as random:
            rotation.propose(0,True,2,"fit")
            random.assert_called_once()
        rotation.execute("start")
        recover=Rotation(wallpapers,db)
        assert recover.paused and recover.status()["restore"]
        recover.execute("restore")
        rotation.shutdown()
        assert writes[-1]==("A",str(original))
        print("PASS W20 preview, invalid skip, ordered and random, fit, timer, pause, history, restore and shutdown")
        def check_error(fn,code):
            try:fn()
            except AppError as e:assert e.code==code,e
            else:raise AssertionError(code)
        monitors.append(dict(id="B",width=70,height=120))
        multi=Rotation(wallpapers,db)
        multi.propose(0,False,1,"fill",{"A":"fit","B":"fill"},False)
        before=len(writes)
        with patch.object(TestDesktop,"slideshow",return_value=True):
            check_error(lambda:multi.execute("start"),"slideshow")
        for value in ["",str(root/"missing.png")]:
            with patch.object(TestDesktop,"current",return_value=value):
                check_error(lambda:multi.execute("start"),"missing_original")
        assert len(writes)==before
        multi.execute("start")
        assert [k for k,p in writes[-2:]]==["A","B"]
        for (_,p),size in zip(writes[-2:],[(120,70),(70,120)]):
            with Image.open(p) as image:assert image.size==size
        second=monitors.pop()
        before=len(writes)
        check_error(lambda:multi.execute("next"),"screen_changed")
        assert len(writes)==before
        check_error(lambda:multi.execute("lock"),"shield_pending")
        assert multi.unprotected=={"B"}
        monitors.append(second)
        for _ in range(35):
            if not multi.unprotected:break
            time.sleep(.1)
        assert not multi.unprotected and writes[-1][0]=="B" and writes[-1][1].endswith("neutral.png")
        multi.execute("unlock")
        assert multi.execute("present")["protected"] and writes[-1][1].endswith("neutral.png")
        assert not multi.execute("lock")["history"]
        assert multi.execute("unlock")["protected"]
        check_error(lambda:multi.execute("start"),"protected")
        assert multi.execute("end_present")["paused"]
        multi.execute("start")
        multi.execute("lock")
        assert multi.execute("unlock")["paused"]
        before=len(writes)
        multi.shutdown()
        assert len(writes)==before
        recovered=Rotation(wallpapers,db)
        monitors.pop()
        check_error(lambda:recovered.execute("restore"),"restore_pending")
        assert recovered.original=={"B":str(original)}
        monitors.append(second)
        recovered.execute("restore")
        assert writes[-1]==("B",str(original))
        separate=Rotation(wallpapers,db)
        one=db.create_saved_view("左屏",'{"q":"2.png"}')["id"]
        two=db.create_saved_view("右屏",'{"q":"3.png"}')["id"]
        plan=separate.propose(one,False,1,"fit",{"A":"fit","B":"fill"},sources={"B":two})
        assert plan["previews"]=={"A":paths[2],"B":paths[3]},plan
        before=len(writes)
        wallpapers.update_fields([paths[3]],hidden=True)
        check_error(lambda:separate.execute("start"),"missing")
        assert len(writes)==before
        wallpapers.update_fields([paths[3]],hidden=False)
        separate.execute("start")
        assert separate.history[:2]==[paths[2],paths[3]]
        separate.execute("session_lock")
        assert all(p.endswith("neutral.png") for k,p in writes[-2:])
        separate.execute("lock")
        assert separate.execute("session_unlock")["protected"]
        assert separate.execute("unlock")["paused"]
        separate.execute("restore")
        separate.shutdown()
        print("PASS W40 two sources, hidden recheck before any writes, session lock + PIN overlap")
        single=Rotation(wallpapers,db)
        single.propose(0,False,2,"fit",{"B":"fit"})
        single.execute("start")
        from threading import Thread,Event
        started=Event()
        def delay(*args):
            started.set()
            assert single.private.wait(3)
            return "interrupted.png"
        before=len(writes)
        with patch.object(single,"generate",side_effect=delay):
            worker=Thread(target=lambda:(started.wait(3),single.execute("lock")))
            worker.start()
            check_error(lambda:single.execute("next"),"protected")
            worker.join(4)
        assert not worker.is_alive() and len(writes)==before+1 and writes[-1][1].endswith("neutral.png")
        single.execute("unlock")
        single.shutdown()
        assert [k for k,p in writes[-2:]]==["B","B"]
        print("PASS W21 two screens, ID isolation, static checks, privacy, presenter, exit policy and partial recovery")
finally:
    rotation.stop.set()
    db.close()
    sandbox.cleanup()
