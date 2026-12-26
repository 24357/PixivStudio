"""Read-only, user-initiated comparison within one registered gallery."""
from collections import defaultdict
from hashlib import file_digest
from threading import RLock
from uuid import uuid4
from PIL import Image, ImageOps
from .errors import AppError

_lock = RLock()
_sessions = {}


def signature(path):
    with Image.open(path) as src:
        src.draft("RGB",(72,72))
        image=ImageOps.exif_transpose(src).convert("RGB")
        sample=image.resize((9,8),Image.Resampling.LANCZOS)
        values=list(sample.convert("L").getdata())
        bits=sum(int(values[y*9+x] > values[y*9+x+1]) << (8*y+x) for y in range(8) for x in range(8))
        color=sample.resize((1,1)).getpixel((0,0))
        return bits,color


class Comparison:
    def __init__(self,service):
        self.root=service.root()
        with service._lock:
            items,_=service._ensure_ready()
            self.rows=[{k:i[k] for k in ("path","width","height","bytes")}
                       for i in items if not i["hidden"] and not i["x_restrict"]]
        self.exact={}
        self.parts=defaultdict(list)
        self.offset=0
        self.errors=0
        self.token=uuid4().hex
        self.lock=RLock()

    def step(self,service):
        if service.root()!=self.root:
            raise AppError("来源已变更，请重新检查",code="source_changed")
        pairs=[]
        for row in self.rows[self.offset:self.offset+24]:
            self.offset+=1
            try:
                _,path,_=service.resolve_path(row["path"])
                with path.open("rb") as stream:
                    digest=file_digest(stream,"sha256").hexdigest()
                if digest in self.exact:
                    pairs.append(dict(exact=True,a=self.exact[digest],b=row))
                    continue
                self.exact[digest]=row
                bits,color=signature(path)
                ratio=row["width"]/max(1,row["height"])
                keys=[(n,(bits>>(8*n))&255) for n in range(8)]
                found=False
                for key in keys:
                    for other,colors,r,prior in reversed(self.parts[key][-64:]):
                        if abs(r-ratio)>.025*max(ratio,r) or (bits^other).bit_count()>6:
                            continue
                        if max(abs(a-b) for a,b in zip(color,colors))>16:
                            continue
                        pairs.append(dict(exact=False,a=prior,b=row))
                        found=True
                        break
                    if found: break
                for key in keys:
                    self.parts[key].append((bits,color,ratio,row))
            except (AppError,OSError,ValueError,Image.DecompressionBombError):
                self.errors+=1
        for pair in pairs:
            for key in ("a","b"):
                item=pair[key]
                pair[key]=dict(item,thumb_url=service._url(item["path"],420))
        return dict(token=self.token,offset=self.offset,total=len(self.rows),errors=self.errors,pairs=pairs)


def compare(service,token,cancel=False):
    with _lock:
        if not token:
            scan=Comparison(service)
            if len(_sessions)>=3:
                _sessions.pop(next(iter(_sessions)))
            _sessions[scan.token]=scan
        elif token in _sessions:
            scan=_sessions[token]
        else:
            raise AppError("检查会话已过期，请重新开始",code="expired")
        if cancel:
            _sessions.pop(scan.token,None)
            return {"cancelled":True}
    with scan.lock:
        result=scan.step(service)
    if result["offset"]>=result["total"]:
        with _lock:
            _sessions.pop(scan.token,None)
    return result
