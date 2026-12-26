"""Drive only the WebView2 started by our own disposable Windows test instance."""
import argparse,io,os,sys,json,subprocess,time,tempfile,hashlib,socket,re,statistics
from pathlib import Path
from contextlib import contextmanager
import psutil,requests,win32gui,win32process,win32con
from PIL import Image
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
clock=time.perf_counter

def sample(n):
    data=io.BytesIO()
    Image.new("RGB",(256,160),(n%255,n//255%255,75)).save(data,"PNG")
    return data.getvalue()

def generate(gallery,n):
    gallery.mkdir()
    pics=[sample(i) for i in range(min(100,n))]
    for i in range(n):
        if i%50==0:
            folder=gallery/f"图组 {i//50:04d}"
            folder.mkdir()
        (folder/f"图片 {i:06d}.png").write_bytes(pics[i%len(pics)])

def prepare(tmp,n):
    profile=tmp/'本机测试 配置'
    gallery=tmp/'测试 库'
    profile.mkdir()
    generate(gallery,n)
    (profile/'settings.json').write_text(json.dumps(dict(library_root=str(gallery),close_behavior="exit",
                  auto_check_updates=False,proxy_mode="direct",font_size="large",theme="dark")),"utf8")
    return profile

def processes(proc):
    return [p for p in [proc,*proc.children(recursive=True)] if p.is_running()]

def memory(proc):
    rows=[]
    for p in processes(proc):
        try:
            m=p.memory_info()
            rows.append([p.name(),m.rss,m.private,p.memory_full_info().uss])
        except psutil.NoSuchProcess:pass
    return dict(count=len(rows),uss_mib=round(sum(r[3] for r in rows)/1048576,1),rss_mib=round(sum(r[1] for r in rows)/1048576,1),
                private_mib=round(sum(r[2] for r in rows)/1048576,1),
                python_rss_mib=round(sum(r[1] for r in rows if r[0] in ('PixivStudio.exe','python.exe'))/1048576,1))

def windows(proc):
    pids={p.pid for p in processes(proc) if p.pid==proc.pid or p.name()=='PixivStudio.exe'}
    result=[]
    def record(hwnd,_):
        if win32process.GetWindowThreadProcessId(hwnd)[1] in pids and win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd)=="Pixiv Studio":
            result.append(hwnd)
    win32gui.EnumWindows(record,None)
    return result

@contextmanager
def app(pw,exe,profile,record):
    assert profile.resolve().is_relative_to((ROOT/'build').resolve())
    assert not any(p.info["name"]=="PixivStudio.exe" for p in psutil.process_iter(["name"]))
    log=profile/'logs/app.log'
    if log.exists():log.rename(log.with_name(f"app-{time.time_ns()}.log"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    env=dict(os.environ,PIXIVSTUDIO_DATA_DIR=str(profile),
             WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f"--remote-debugging-port={port} --remote-debugging-address=127.0.0.1")
    start=clock()
    cmd=[sys.executable,'-X','utf8',str(exe)] if exe.suffix=='.py' else [str(exe)]
    proc=psutil.Popen(cmd,env=env,cwd=exe.parent,creationflags=subprocess.CREATE_NO_WINDOW)
    client=requests.Session()
    client.trust_env=False
    try:
        def elapsed():return round((clock()-start)*1000)
        target=f"http://127.0.0.1:{port}"
        while elapsed()<25000:
            assert proc.poll() is None,"EXE closed"
            if log.exists():
                match=re.search(r"Local UI is available at (http://127.0.0.1:\d+/)",log.read_text("utf8",errors="replace"))
                if match:
                    record.setdefault("server_ms",elapsed())
                    url=match[1]
                    try:
                        if any(item["url"].startswith(url) for item in client.get(target+"/json/list",timeout=.25).json()):break
                    except requests.RequestException:pass
            time.sleep(.05)
        else:raise AssertionError("WebView2 unavailable")
        browser=pw.chromium.connect_over_cdp(target,timeout=5000)
        ctx=browser.contexts[0]
        page=ctx.pages[0] if ctx.pages else ctx.wait_for_event("page",timeout=5000)
        page.wait_for_url(url+"**",timeout=6000,wait_until="commit")
        page.set_default_timeout(9000)
        if record.get("locked"):
            page.locator(".privacy-locked-frame").wait_for()
        else:
            page.locator(".landing-feature[href='/library/images']").wait_for()
        page.wait_for_function("!!window.pywebview?.api")
        record["home_ms"]=elapsed()
        record["webview"]=browser.version
        record["screen"]=page.evaluate("[screen.width,screen.height,devicePixelRatio,innerWidth,innerHeight]")
        assert client.get(url+"api/v1/system/health",timeout=3).json()["version"]=="1.0.0"
        assert windows(proc)
        print("EXE ready",record,flush=True)
        yield page,url,client,proc
    finally:
        client.close()
        if proc.poll() is None:
            for hwnd in windows(proc):win32gui.PostMessage(hwnd,win32con.WM_CLOSE,0,0)
            if record.get("case")=="w36" and "page" in locals():
                try:page.get_by_text("仍然退出",exact=True).click(timeout=3500)
                except Exception:
                    if not page.is_closed():print("Waiting for test close")
            try:proc.wait(15)
            except psutil.TimeoutExpired:
                for p in reversed(processes(proc)):p.terminate()
                proc.wait(6)
                raise AssertionError("Test window did not close")
        if log.exists():
            errors=[line.split("ERROR")[-1][:95] for line in log.read_text("utf8",errors="replace").splitlines() if "ERROR" in line or "Traceback" in line]
            record["errors"]=len(errors)
            if errors:print("LOG",errors[:3])

def baseline(page,url,client,proc,record):
    expect(page.locator("html")).to_have_attribute("data-font-size","large")
    expect(page.locator("html")).to_have_attribute("data-theme","dark")
    page.keyboard.press("Control+k")
    expect(page.locator(".command-search input")).to_be_focused()
    page.keyboard.press("Escape")
    page.locator(".landing-feature[href='/library/images']").click()
    page.get_by_text("图片",exact=True).first.click()
    page.locator(".wallpaper-card__thumb").first.wait_for(timeout=2000)
    page.wait_for_function("Array.from(document.querySelectorAll('.wallpaper-card img')).some(i=>i.naturalWidth>0)")
    record["thumbs"]=page.locator(".wallpaper-card").count()
    print("Gallery",record["thumbs"])
    thumb=page.locator(".wallpaper-card__thumb").first
    thumb.press("Shift+F10")
    page.keyboard.press("Enter")
    expect(page.get_by_label("取消收藏",exact=True).first).to_be_visible()
    thumb.press("Space")
    expect(page.locator(".reader-image.is-loaded").first).to_be_visible()
    page.keyboard.press("i")
    expect(page.locator(".viewer-info")).to_contain_text(".png")
    page.keyboard.press("i")
    page.keyboard.press("Escape")
    page.locator(".sidebar-nav a[href='/wallpaper']").click()
    page.locator(".rotation-panel>summary").click()
    expect(page.get_by_label("屏幕 1 适配")).to_be_visible()
    state=client.get(url+"api/v1/wallpaper/rotation",timeout=4).json()
    assert state["paused"] and not state["restore"]
    record["screens"]=[[m["width"],m["height"]] for m in state["devices"]]
    with page.expect_response(lambda r:r.url.endswith("wallpaper/rotation") and r.request.method=="POST") as req:
        page.get_by_text("预览轮换",exact=True).click()
    assert req.value.ok,req.value.status
    expect(page.locator(".rotation-preview img").first).to_be_visible()
    record["memory"]=memory(proc)

def recovery(page,url,client,proc,record,profile):
    import win32file
    api=url+"api/v1/"
    gallery=profile.parent/"测试 库"
    def get_items():
        return client.get(api+"wallpaper/candidates",timeout=10).json()["items"]
    def reload():
        return client.get(api+"wallpaper/overview?refresh=true",timeout=10)
    items=get_items()
    key=items[0]["path"]
    marked=client.post(api+"media/update",json=dict(paths=[key],favorite=True,tags=["保留"],note="测试标注"),timeout=8)
    marked.raise_for_status()
    file=gallery/key
    assert file.resolve().is_relative_to(gallery)
    raw=file.read_bytes()
    def match():
        return any(i["path"]==key and i["favorite"] and i["tags"]==["保留"] and i["note"]=="测试标注" for i in get_items())
    assert match()
    file.write_bytes(raw+b" ")
    handle=win32file.CreateFile(str(file),win32file.GENERIC_READ,0,None,win32file.OPEN_EXISTING,0,None)
    try:
        response=reload()
        record["busy"]=[response.status_code,response.json().get("total_count"),match()]
    finally:handle.Close()
    file.write_bytes(raw)
    assert reload().ok
    record["recovered"]=match()
    print("Exclusive lock and retry",record)
    assert record["recovered"] and record["busy"][2] and response.json().get("unreadable")==1 and record["busy"][1]==20
    page.locator(".landing-feature[href='/library/images']").click()
    page.get_by_text("图片",exact=True).first.click()
    page.locator(".wallpaper-card__thumb").first.wait_for()
    file.write_bytes(b"broken")
    page.get_by_text("刷新索引",exact=True).click()
    expect(page.locator(".inline-error").first).to_contain_text("保留")
    assert match()
    file.write_bytes(raw)
    with page.expect_response(lambda r:"wallpaper/overview" in r.url) as rep:
        page.locator(".inline-error").get_by_role("button",name="重试",exact=True).click()
    assert rep.value.json()["unreadable"]==0
    expect(page.locator(".inline-error")).to_have_count(0)
    assert match() and file.read_bytes()==raw
    record["damaged_retry"]=True

def bench(page,url,client,proc,record,n):
    start=clock()
    page.locator(".landing-feature[href='/library/images']").click()
    page.get_by_text("图片",exact=True).first.click(timeout=220000)
    page.locator(".wallpaper-card__thumb").first.wait_for(timeout=220000)
    page.wait_for_function("Array.from(document.querySelectorAll('.wallpaper-card img')).some(i=>i.naturalWidth>0)",timeout=60000)
    record["gallery_ms"]=round((clock()-start)*1000)
    api=url+'api/v1/wallpaper/'
    info=client.get(api+"overview",timeout=60).json()
    record["indexed"]=info["total_count"]
    print("gallery_ms, count",record["gallery_ms"],record["indexed"],memory(proc))
    assert record["indexed"]==n
    for kind in ["page","search"]:
        values=[]
        for i in range(12):
            args=dict(page=i+1,page_size=60) if kind=="page" else dict(q=f"图片 {i+10:03d}")
            tick=clock()
            response=client.get(api+"candidates",params=args,timeout=20)
            values.append(round((clock()-tick)*1000,1))
            response.raise_for_status()
            assert len(response.json()["items"])==60
        record[kind]=dict(p50=round(statistics.median(values),2),p95=max(values),ms=values)
    record["frames"]=page.evaluate("""async()=>{
        const node=document.querySelector('.page-scroll'), times=[];
        const start=node.scrollTop;
        let prev=0;
        for(let i=0;i<100;i++){
            const now=await new Promise(r=>requestAnimationFrame(r));
            if(prev) times.push(now-prev);
            prev=now;
            node.scrollTop+=48;
        }
        return [Math.round(node.scrollTop-start),Math.round(times.sort((a,b)=>a-b)[94]),times.filter(v=>v>50).length];
    }""")
    page.wait_for_timeout(10000)
    record["memory"]=memory(proc)
    if page.get_by_text("合集",exact=True).count():
        page.get_by_text("合集",exact=True).first.click()
        select=page.get_by_label("跳到合集页")
        if select.count() or "rc2" in str(record.get("candidate","")):
            select.wait_for()
            select.select_option("34")
            expect(page.locator(".wallpaper-collection-card")).to_have_count(20)
            select.select_option("1")
            expect(page.locator(".wallpaper-collection-card")).to_have_count(60)
            record["collection_pages"]=34
    print("Metrics",record["page"]["p50"],record["search"]["p50"],record["frames"],record["memory"])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("label")
    src=parser.add_mutually_exclusive_group()
    src.add_argument("--dist",action="store_true")
    src.add_argument("--rc2",action="store_true")
    src.add_argument("--rc4",action="store_true")
    src.add_argument("--rc3",action="store_true")
    parser.add_argument("--bench",action="store_true")
    parser.add_argument("--rescan",action="store_true")
    parser.add_argument("--cancel-check",action="store_true")
    parser.add_argument("--recovery",action="store_true")
    parser.add_argument("--restart",action="store_true")
    parser.add_argument("--repeat",type=int,default=3)
    args=parser.parse_args()
    assert re.fullmatch("[A-Za-z0-9-]+",args.label)
    exe=ROOT/("dist" if args.dist else "release/1.0.0-rc4" if args.rc4 else "release/1.0.0-rc3" if args.rc3 else "release/1.0.0-rc2" if args.rc2 else "release/1.0.0")/"PixivStudio.exe"
    report=dict(sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),runs=[])
    out=ROOT/"build"/("native-"+args.label+".json")
    with tempfile.TemporaryDirectory(dir=ROOT/"build",ignore_cleanup_errors=True) as folder,sync_playwright() as pw:
        n=100000 if args.bench else 20
        profile=prepare(Path(folder),n)
        if args.restart:
            import secrets
            pin=str(secrets.randbelow(900000)+100000)
            with app(pw,exe,profile,{}) as (page,url,client,proc):
                response=client.post(url+"api/v1/privacy/pin",json={"pin":pin},timeout=6)
                assert response.ok and response.json()["pin_set"]
            prefs=profile/"settings.json"
            prefs.write_text(json.dumps({**json.loads(prefs.read_text("utf-8-sig")),"privacy_lock":True}),"utf8")
            (profile/"window_state.json").write_text(json.dumps(dict(x=40000,y=-9000,width=960,height=560,maximized=False)),"utf8")
        for i in range(args.repeat if args.bench else 1):
            record={"candidate":args.label,"locked":args.restart}
            report["runs"].append(record)
            try:
                with app(pw,exe,profile,record) as (page,url,client,proc):
                    if args.restart:
                        assert page.locator(".dashboard").count()==0
                        page.wait_for_timeout(300)
                        rect=win32gui.GetWindowRect(windows(proc)[0])
                        record["rect"]=rect
                        assert 0<=rect[0]<rect[2]<=record["screen"][0] and 0<=rect[1]<rect[3]<=record["screen"][1]
                        assert client.get(url+"api/v1/wallpaper/rotation",timeout=3).json()["protected"]
                        field=page.locator(".privacy-locked-frame input")
                        field.fill("000000")
                        field.press("Enter")
                        expect(page.get_by_text("隐私 PIN 不正确",exact=False)).to_be_visible()
                        assert page.locator(".dashboard").count()==0
                        field.fill(pin)
                        field.press("Enter")
                        expect(page.locator(".dashboard")).to_be_visible()
                        state=client.get(url+"api/v1/wallpaper/rotation",timeout=3).json()
                        assert not state["protected"] and state["paused"]
                        record["unlocked_paused"]=True
                        print("PASS locked restart, wrong PIN, unlock, paused, small window",rect)
                    elif args.bench:
                        bench(page,url,client,proc,record,n)
                        if args.rescan and i==args.repeat-1:
                            tick=clock()
                            response=client.get(url+"api/v1/wallpaper/overview?refresh=true",timeout=180)
                            record["rescan_ms"]=round((clock()-tick)*1000)
                            assert response.json()["total_count"]==n and not response.json().get("unreadable")
                            print("rescan_ms",record["rescan_ms"])
                            if args.cancel_check:
                                from concurrent.futures import ThreadPoolExecutor
                                api=url+"api/v1/wallpaper/"
                                with requests.Session() as other,ThreadPoolExecutor(1) as executor:
                                    other.trust_env=False
                                    future=executor.submit(other.get,api+"overview?refresh=true",timeout=60)
                                    for _ in range(35):
                                        time.sleep(.02)
                                        if client.post(api+"cancel",timeout=3).json()["cancelled"]:break
                                    else:raise AssertionError("No active scan")
                                    cancelled=future.result()
                                    assert cancelled.status_code==400 and "取消" in cancelled.text
                                assert client.get(api+"overview",timeout=10).json()["total_count"]==n
                                record["cancelled"]=True
                                print("PASS native cancel kept",n)
                    elif args.recovery:recovery(page,url,client,proc,record,profile)
                    else:baseline(page,url,client,proc,record)
                assert record["errors"]==0
                print("PASS",i+1)
            finally:out.write_text(json.dumps(report,indent=2),"utf8")
if __name__=="__main__":main()
