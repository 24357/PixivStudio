"""Session-only wallpaper rotation. A persisted restore point survives an abnormal exit."""
from pathlib import Path
from threading import Event, RLock, Thread
from random import shuffle
import json
import hashlib
import time
from PIL import Image, ImageOps
from .config import DATA_DIR
from .desktop_background import desktop
from .errors import AppError


class Rotation:
    def __init__(self,service,db):
        self.service=service
        self.db=db
        self.lock=RLock()
        self.stop=Event()
        self.thread=None
        self.paused=True
        self.interval=15
        self.sequence=[]
        self.plans={}
        self.session_locked=Event()
        self.session_ready=False
        self.deadline=0
        self.message=""
        self.original=db.get_cache("rotation.restore") or {}
        if "id" in self.original and "path" in self.original:
            self.original={self.original["id"]:self.original["path"]}
        self.options=db.get_cache("rotation.settings") or {}
        self.restore_exit=self.options.get("restore_exit",True)
        self.styles=self.options.get("styles",{})
        self.sources=self.options.get("sources",{})
        self.session_guard=self.options.get("session_guard",True)
        self.private=Event()
        self.presenting=False
        self.unprotected=set()
        self.touched=False
        self.frame=0
        self.history=db.get_cache("rotation.history") or []

    def status(self):
        protected=self.private.is_set() or self.presenting or self.session_locked.is_set()
        return dict(paused=self.paused,restore=bool(self.original),history=[] if protected else self.history,
                    protected=protected,presenting=self.presenting,styles=self.styles,restore_exit=self.restore_exit,
                    pending=list(self.original),sources=self.sources,session_guard=self.session_guard,
                    session_ready=self.session_ready,
                    count=len(self.sequence),message=self.message,
                    remaining=max(0,int(self.deadline-time.monotonic())) if not self.paused else 0)

    def candidates(self,view):
        args={"favorite":True}
        if view:
            saved=next((v for v in self.db.list_saved_views() if v["id"]==view),None)
            if not saved: raise AppError("智能合集已被移除",code="missing_view")
            filters=json.loads(saved["filters_json"])
            args={k:v for k,v in filters.items() if k in
                ("q","ai","tag","download_days","author","date","collection","recommended","orientation","min_width","min_height",
                 "favorite","seen","sort","seed")}
            if filters.get("fitResolution"):
                size=self.service.overview()["desktop"]
                for k in ("width","height"):
                    args["min_"+k]=max(args.get("min_"+k) or 0,size[k])
        page=1
        result=[]
        while True:
            batch=self.service.browse(**args,page=page,page_size=200)
            result.extend(i["path"] for i in batch["items"]
                          if not i["hidden"] and not i["x_restrict"])
            if not batch["has_more"]:return result
            page+=1

    def monitors(self):
        with desktop() as screen:
            return screen.devices()

    def guard(self):
        if self.stop.is_set() or self.private.is_set() or self.presenting or self.session_locked.is_set():
            raise AppError("隐私保护生效中，轮换已停止",code="protected")

    def propose(self,view,randomize,interval,style,styles=None,restore_exit=True,sources=None,session_guard=True):
        with self.lock:
            self.guard()
            if not self.paused or self.original:
                raise AppError("请先停止并恢复原背景",code="active")
            devices=self.monitors()
            keys={m["id"] for m in devices}
            chosen={key:style for key in keys} if styles is None else dict(styles)
            if not chosen or not set(chosen)<=keys:
                raise AppError("请重新选择已连接的显示器",code="missing_screen")
            self.sequence=[]
            self.plans={}
            self.sources={k:v for k,v in (sources or {}).items() if k in chosen}
            self.styles=chosen
            self.restore_exit=restore_exit
            self.session_guard=session_guard
            self.interval=interval
            self.view=view
            self.root=self.service.root()
            plans={}
            previews={}
            for key in chosen:
                source=self.sources.get(key,view)
                if source not in plans:
                    paths=self.candidates(source)
                    if randomize:shuffle(paths)
                    for i,path in enumerate(paths):
                        try:
                            _,file,_=self.service.resolve_path(path)
                            with Image.open(file) as image:image.verify()
                        except (AppError,OSError,ValueError,Image.DecompressionBombError,SyntaxError):
                            continue
                        plans[source]=(paths,i)
                        break
                    else:
                        number=next(i for i,m in enumerate(devices,1) if m["id"]==key)
                        raise AppError(f"屏幕 {number} 所选范围没有可用的非隐藏、非限制级图片",code="empty")
                paths,i=plans[source]
                previews[key]=paths[i]
            self.guard()
            self.plans=plans
            self.sequence=next(iter(plans.values()))[0]
            self.message="预览不会更改桌面"
            return {**self.status(),"preview":next(iter(previews.values())),"previews":previews}

    def generate(self,path,screen):
        _,file,_=self.service.resolve_path(path)
        folder=DATA_DIR/"rotation"
        folder.mkdir(exist_ok=True)
        name=hashlib.sha256(screen["id"].encode()).hexdigest()[:16]
        target=folder/f"background-{name}-{self.frame%2}.png"
        tmp=target.with_suffix(".tmp")
        size=(screen["width"],screen["height"])
        with Image.open(file) as image:
            image.draft("RGB",size)
            rgb=ImageOps.exif_transpose(image).convert("RGB")
            if self.styles[screen["id"]]=="fit":
                result=ImageOps.pad(rgb,size,color="#161820")
            else:
                result=ImageOps.fit(rgb,size)
            result.save(tmp,format="PNG")
        tmp.replace(target)
        return str(target)

    def remember(self, originals):
        self.db.set_cache("rotation.restore",originals)
        self.original=originals

    @staticmethod
    def static_only(screen):
        if screen.slideshow():
            raise AppError("Windows 正在播放幻灯片，请先切换到静态图片背景",code="slideshow")

    def advance(self):
        self.guard()
        if self.service.root()!=self.root:
            raise AppError("下载目录已更改，请恢复原背景后重新预览",code="changed")
        with desktop() as screen:
            self.static_only(screen)
            devices={m["id"]:m for m in screen.devices()}
            if not self.styles.keys()<=devices.keys():
                raise AppError("所选显示器已断开，轮换暂停。重新连接后可继续。",code="screen_changed")
            previous=self.original.copy()
            for key in self.styles:
                old=previous.get(key) if key in previous else screen.current(key)
                if not old or not Path(old).is_file():
                    raise AppError("无法恢复原背景，请先为所选屏幕设置静态图片，或找回原文件",code="missing_original")
                previous[key]=old
            self.frame+=1
            output={}
            updates={}
            recent=[]
            for source,(paths,cursor) in self.plans.items():
                permitted=set(self.candidates(source))
                keys=[k for k in self.styles if self.sources.get(k,self.view)==source]
                for _ in range(len(paths)):
                    path=paths[cursor]
                    cursor=(cursor+1)%len(paths)
                    if path not in permitted:continue
                    self.guard()
                    try:
                        output.update({k:self.generate(path,devices[k]) for k in keys})
                    except (AppError,OSError,ValueError,SyntaxError,Image.DecompressionBombError):
                        continue
                    updates[source]=(paths,cursor)
                    recent.append(path)
                    break
                else:
                    raise AppError("原图不可用或不再符合规则，轮换暂停",code="missing")
            self.guard()
            if not self.original:
                self.db.set_cache("rotation.settings",dict(styles=self.styles,sources=self.sources,
                    restore_exit=self.restore_exit,session_guard=self.session_guard))
                self.remember(previous)
            self.touched=True
            for key,target in output.items():
                self.guard()
                screen.set(key,target)
            self.plans=updates
            self.history=list(dict.fromkeys(recent+self.history))[:12]
            self.db.set_cache("rotation.history",self.history)
            self.deadline=time.monotonic()+self.interval*60
            self.message="已切换壁纸"

    def restore(self):
        self.paused=True
        self.sequence=[]
        self.plans={}
        if self.original:
            with desktop() as screen:
                self.static_only(screen)
                live={m["id"] for m in screen.devices()}
                for key,path in list(self.original.items()):
                    if key not in live or not path or not Path(path).is_file():continue
                    try:screen.set(key,path)
                    except OSError:continue
                    self.remember({k:v for k,v in self.original.items() if k!=key})
            if self.original:
                raise AppError("部分显示器离线或原背景不可用，已保留恢复点，请重连或找回文件后重试",code="restore_pending")
        self.touched=False
        self.message="已恢复原背景"

    def ensure_worker(self):
        if self.thread is None:
            self.thread=Thread(target=self.loop,daemon=True,name="wallpaper-rotation")
            self.thread.start()

    def shield(self):
        self.paused=True
        if self.original:
            folder=DATA_DIR/"rotation"
            folder.mkdir(exist_ok=True)
            neutral=folder/"neutral.png"
            Image.new("RGB",(32,32),"#161820").save(neutral)
            with desktop() as screen:
                self.static_only(screen)
                live={m["id"] for m in screen.devices()}
                for key in list(self.unprotected):
                    if key not in live:continue
                    try:screen.set(key,str(neutral))
                    except OSError:continue
                    self.unprotected.discard(key)
            if self.unprotected:
                raise AppError("部分显示器未能切换安全背景，请检查连接",code="shield_pending")
        self.message="轮换已暂停，已保护受管桌面"

    def execute(self,action):
        # Signal before waiting on an in-flight render. The renderer checks again before each write.
        if action=="session_lock":
            if not self.session_guard or not (self.original or self.sequence):return
            self.session_locked.set()
        if action=="session_unlock" and not self.session_locked.is_set():return
        if action=="lock":self.private.set()
        with self.lock:
            if self.stop.is_set():
                raise AppError("程序正在退出",code="stopping")
            self.paused=True
            if action in ("lock","present","session_lock"):
                if action=="present":self.presenting=True
                self.unprotected=set(self.original)
                if self.unprotected:self.ensure_worker()
                self.shield()
            elif action in ("unlock","end_present","session_unlock"):
                if action=="unlock":self.private.clear()
                elif action=="session_unlock":self.session_locked.clear()
                else:self.presenting=False
                if not (self.private.is_set() or self.presenting or self.session_locked.is_set()):self.unprotected.clear()
                self.message="轮换保持暂停，请手动继续" if self.original else ""
            elif action=="pause":
                self.message="轮换已暂停"
            elif action=="restore":
                self.guard()
                self.restore()
            elif action in ("start","next"):
                self.guard()
                if not self.sequence:raise AppError("请先预览",code="preview")
                self.advance()
                self.paused=False
                self.ensure_worker()
            return self.status()

    def loop(self):
        while not self.stop.wait(1):
            with self.lock:
                if self.unprotected and (self.private.is_set() or self.presenting or self.session_locked.is_set()):
                    try:self.shield()
                    except Exception:self.message="部分显示器未受保护，正在重试，请检查连接和静态背景"
                    continue
                if self.paused or time.monotonic()<self.deadline:continue
                try:self.advance()
                except Exception as error:
                    self.paused=True
                    self.message=str(error) if isinstance(error,AppError) else "轮换暂停，请检查来源和显示器"

    def shutdown(self):
        self.stop.set()
        with self.lock:
            self.paused=True
            if self.touched and self.original and self.restore_exit:
                self.restore()
