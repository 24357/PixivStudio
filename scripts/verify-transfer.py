"""Exercise the actual stream, validation, index, annotation and image delivery using loopback."""
import io,os,sys,tempfile,threading
from unittest.mock import patch
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import requests
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
data=io.BytesIO()
Image.new("RGB",(280,180),"#346").save(data,"PNG")
payload=data.getvalue()
class Origin(BaseHTTPRequestHandler):
    calls=0
    def do_GET(self):
        Origin.calls+=1
        self.send_response(429 if Origin.calls==1 else 200)
        self.send_header("Retry-After","0")
        self.send_header("Content-Type","image/png")
        self.end_headers()
        if Origin.calls>1:self.wfile.write(payload)
    def log_message(self,*args):pass

with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1",0),Origin) as server, requests.Session() as session:
    os.environ["PIXIVSTUDIO_DATA_DIR"]=str(Path(tmp)/"配置")
    from backend.config import save_settings
    from backend.downloader import _download_image
    from backend.runtime import db,wallpapers
    library=Path(tmp)/"隔离 下载"
    library.mkdir()
    save_settings(dict(library_root=str(library)))
    session.trust_env=False
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        url=f"http://127.0.0.1:{server.server_port}/art.png"
        out=library/"样本.png"
        with patch("backend.downloader._image_session",return_value=session):
            assert _download_image(url,out,url,2)==(True,len(payload),"")
            assert _download_image(url,out,url,1)==(True,0,"")
        assert Origin.calls==2 and out.read_bytes()==payload and not list(library.glob("*.part"))
        rows=wallpapers.browse(force=True)["items"]
        assert len(rows)==1 and Path(rows[0]["path"])==Path(out.name)
        key=rows[0]["path"]
        wallpapers.update_fields([key],favorite=True,note="测试备注")
        assert wallpapers.browse(favorite=True)["items"][0]["note"]=="测试备注"
        assert wallpapers.serve_image(key)[0].read_bytes()==payload
        with Image.open(wallpapers.serve_image(key,100)[0]) as thumb:assert max(thumb.size)<280
        print("PASS W22 HTTP 429 retry, real stream, no duplicate GET, Chinese path, index, favorite, note, thumbnail and full image")
    finally:
        server.shutdown()
        db.close()
