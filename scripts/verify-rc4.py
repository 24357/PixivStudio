"""Native Windows acceptance. All inputs and the WebView2 profile are disposable."""
import argparse,importlib,sys,time,json,os,sqlite3,hashlib,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from contextlib import closing
N=importlib.import_module("verify-native")
ROOT=N.ROOT
parser=argparse.ArgumentParser()
parser.add_argument("cases",nargs="+")
binaries=parser.add_mutually_exclusive_group()
binaries.add_argument("--rc4",action="store_true")
binaries.add_argument("--daily",action="store_true")
binaries.add_argument("--baseline",action="store_true")
binaries.add_argument("--dist",action="store_true")
args=parser.parse_args()
if args.baseline and args.cases!=["w33"]:parser.error("RC3 supports only W33 comparison")
exe=ROOT/("release/1.0.0-rc3/PixivStudio.exe" if args.baseline else "release/1.0.0-rc4/PixivStudio.exe" if args.rc4 else "dist/PixivStudio.exe" if args.dist else "desktop.py")
if args.daily:
    exe=ROOT.parents[1]/"Pixiv Studio/PixivStudio.exe"
    expected=ROOT/"release/1.0.0-rc4/PixivStudio.exe"
    if hashlib.sha256(exe.read_bytes()).digest()!=hashlib.sha256(expected.read_bytes()).digest():
        parser.error("Daily executable differs from RC4")
def go(page,path):
    page.goto(origin+path)
def get(api):
    r=client.get(origin+"api/v1/"+api,timeout=90)
    r.raise_for_status()
    return r.json()
def post(api,**kw):
    r=client.post(origin+"api/v1/"+api,json=kw,headers={"Origin":origin.rstrip("/")},timeout=60)
    r.raise_for_status()
    return r.json()
def library():
    page.locator(".landing-feature[href='/library/images']").first.click()
    page.get_by_text("图片",exact=True).first.click(timeout=150000)
    page.locator(".wallpaper-card__thumb").first.wait_for(timeout=90000)
    page.wait_for_function("Array.from(document.querySelectorAll('.wallpaper-card img')).some(i=>i.naturalWidth>0)",timeout=60000)
def w33():
    start=time.perf_counter()
    library()
    record["first_ms"]=round(1000*(time.perf_counter()-start))
    assert get("wallpaper/overview")["total_count"]==100000
    key=get("wallpaper/candidates")["items"][0]["path"]
    post("media/update",paths=[key],favorite=True,note="标注保留")
    page.wait_for_timeout(1100)
    record["before"]=N.memory(proc)
    page.locator(".sidebar-nav a[href='/']").first.click()
    expect(page.locator(".dashboard")).to_be_visible()
    page.wait_for_timeout(15000)
    log=(profile/"logs/app.log").read_text("utf8")
    modes=[line.split("Gallery memory mode ")[-1] for line in log.splitlines() if "Gallery memory mode " in line]
    print("modes",modes)
    record["after"]=N.memory(proc)
    record["modes"]=modes
    if not args.baseline:
        assert "Low released 100000" in modes and "Normal released 0" in modes
    start=time.perf_counter()
    library()
    record["return_ms"]=round(1000*(time.perf_counter()-start))
    assert get("wallpaper/candidates?favorite=true")["items"][0]["note"]=="标注保留"
    assert not get("wallpaper/rotation")["restore"]
    print("Gallery return",record)
def seed_db(fn):
    os.environ["PIXIVSTUDIO_DATA_DIR"]=str(profile)
    sys.path.insert(0,str(ROOT))
    from backend.database import Database
    db=Database(dbpath)
    try:fn(db)
    finally:db.close()
def seed_w34():
    alt=tmp/"只读相册"
    N.generate(alt,3)
    seed_db(lambda db:db.set_cache("gallery.sources",[dict(path=str(alt.resolve()),id="album",paused=False)]))
def w34():
    get("wallpaper/overview")
    get("wallpaper/overview?gallery=album")
    page.keyboard.press("Control+k")
    page.locator(".command-search input").fill("000001.png")
    hits=page.locator(".command-item:has(.command-item-icon--media)")
    expect(hits).to_have_count(2)
    hits.filter(has_text="只读相册").click()
    expect(page.get_by_label("图库来源",exact=True)).to_have_value("album")
    expect(page.locator(".wallpaper-card")).to_have_count(1)
    assert "gallery=album" in page.locator(".wallpaper-card img").first.get_attribute("src")
    page.get_by_text("暂停来源",exact=True).click()
    expect(page.get_by_text("恢复来源",exact=True)).to_be_visible()
    assert len(get("search/global?q=000001.png")["media"])==1
    post("media/update",paths=["图组 0000/图片 000001.png"],hidden=True)
    assert not get("search/global?q=000001.png")["media"]
def w35():
    expect(page.locator(".landing")).to_be_visible()
    library()
    page.locator(".wallpaper-card__thumb").first.press("Space")
    expect(page.locator(".reader-image.is-loaded").first).to_be_visible()
    page.keyboard.press("Escape")
    page.locator(".sidebar-nav a[href='/']").first.click()
    expect(page.locator(".desk-links")).to_be_visible()
    expect(page.locator(".landing")).to_be_hidden()
    expect(page.locator(".dashboard-stats b").nth(1)).to_have_text("20")
    expect(page.locator(".desk-strip img")).to_have_count(6)
    page.wait_for_function("Array.from(document.querySelectorAll('.desk-strip img')).some(i=>i.naturalWidth)")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
def seed_w36():
    def init(db):
        db.set_cache("downloads.paused",True)
        with db._conn:
            for i,error in enumerate(["HTTP 429","请求过于频繁","磁盘空间不足","connection timeout","未登录"]):
                db._conn.execute("INSERT INTO jobs(id,work_id,title,status,error) VALUES(?,?,?,'failed',?)",(str(i),101+i,"测试任务"+str(i),error))
    seed_db(init)
def w36():
    page.locator(".sidebar-nav a[href='/downloads']").first.click()
    page.get_by_label("失败原因").select_option("请求限流")
    expect(page.get_by_text("当前显示 2 项")).to_be_visible()
    page.get_by_text("重试筛选内失败项",exact=False).click()
    expect(page.get_by_text("重新入队 2 项",exact=False)).to_be_visible()
    with closing(sqlite3.connect(dbpath)) as c:
        assert [i[0] for i in c.execute("SELECT status FROM jobs ORDER BY id")]==["queued"]*2+["failed"]*3
    page.get_by_label("失败原因").select_option("磁盘或权限")
    expect(page.get_by_text("检查可用空间",exact=False)).to_be_visible()
def w37():
    library()
    if not page.locator(".folder-tree").count():page.get_by_text("分类栏",exact=True).click()
    page.locator(".folder-tree>summary").click()
    page.locator(".folder-tree").get_by_text("图组 0000",exact=True).click()
    s=page.get_by_label("缩略图宽度")
    expect(s).to_be_visible()
    before=int(s.input_value())
    s.press("ArrowRight")
    assert int(s.input_value())==before+20
    thumbs=page.locator(".wallpaper-card__thumb")
    thumbs.first.click(modifiers=["Control"])
    thumbs.nth(1).click(modifiers=["Control"])
    thumbs.first.click(button="right")
    page.get_by_role("menuitem",name="收藏选中 2 张").click()
    undo=page.get_by_text("撤销上次批量操作")
    expect(undo).to_be_visible()
    assert get("wallpaper/candidates?favorite=true")["filtered_count"]==2
    undo.click()
    expect(undo).to_have_count(0)
    assert get("wallpaper/candidates?favorite=true")["filtered_count"]==0
def seed_w38():
    def init(db):
        with db._conn:
            for i,days in enumerate([3,12]):
                folder=gallery/f"图组 {i:04d}"
                if i:N.generate(folder,1);(folder/"图组 0000/图片 000000.png").rename(folder/"旧图.png")
                db._conn.execute("INSERT INTO library(work_id,folder,title,completed_at) VALUES(?,?,?,datetime('now',?))",
                    (101+i,str(folder),"作品"+str(i),f"-{days} days"))
    seed_db(init)
def w38():
    library()
    page.get_by_text("更多筛选",exact=True).click()
    page.get_by_label("下载时间",exact=True).select_option("7")
    expect(page.locator(".wallpaper-card")).to_have_count(20)
    assert get("wallpaper/candidates?download_days=30")["filtered_count"]==21
    assert get("wallpaper/candidates?download_days=1")["filtered_count"]==0
    page.get_by_text("智能合集",exact=True).click()
    page.get_by_label("新视图名称").fill("每周精选")
    page.get_by_text("保存当前筛选",exact=True).click()
    expect(page.get_by_text("每周精选",exact=True)).to_be_visible()
    assert get("media/views")["views"][0]["filters"]["download_days"]==7
    with closing(sqlite3.connect(dbpath)) as c:
        c.execute("UPDATE library SET completed_at=datetime('now','-8 days') WHERE work_id=101")
        c.commit()
    assert get("wallpaper/candidates?download_days=7")["filtered_count"]==0
def seed_w39():
    png=next(gallery.rglob("*.png"))
    (gallery/"完全重复.png").write_bytes(png.read_bytes())
    (gallery/"测试坏图.png").write_bytes(b"bad")
    dest=profile/"cache/images"
    dest.mkdir(exist_ok=True,parents=True)
    (dest/"synthetic.cache").write_bytes(bytes(1100000))
def w39():
    def slow(route):
        response=route.fetch()
        time.sleep(1)
        route.fulfill(response=response)
    page.route("**/api/v1/media/patrol",slow,times=1)
    go(page,"settings?category=system")
    expect(page.get_by_label("巡检周期")).to_be_disabled(timeout=1500)
    page.get_by_label("巡检周期").select_option("1")
    page.get_by_label("缓存告警阈值").fill("1")
    page.get_by_text("保存巡检计划").click()
    expect(page.get_by_text("缓存超过 1 MiB",exact=False)).to_be_visible(timeout=12000)
    state=get("media/patrol")
    groups=state["report"]["results"][0]["groups"]
    assert groups["损坏图片"]["count"]==1 and groups["重复文件"]["count"]==1
    assert state["last"] and state["days"]==1
    page.get_by_label("巡检周期").select_option("0")
    page.get_by_text("保存巡检计划").click()
    expect(page.get_by_text("已停止自动巡检",exact=False)).to_be_visible()
    assert len(list(gallery.rglob("*.png")))==22 and (profile/"cache/images/synthetic.cache").is_file()
def seed_w40():
    seed_db(lambda db:db.create_saved_view("屏幕专属",'{"q":"000005.png"}'))
def w40():
    library()
    first=get("wallpaper/candidates")["items"]
    key=next(i["path"] for i in first if i["path"].endswith("000001.png"))
    post("media/update",paths=[key],favorite=True)
    go(page,"wallpaper")
    page.locator(".rotation-panel>summary").click()
    state=get("wallpaper/rotation")
    assert state["session_ready"] and state["devices"],state
    record["screen_count"]=len(state["devices"])
    for i in range(2,1+len(state["devices"])):
        page.get_by_label(f"屏幕 {i} 适配").select_option("off")
    expect(page.get_by_label("Windows 锁定时",exact=False)).to_be_checked()
    page.get_by_text("预览轮换",exact=True).click()
    img=page.locator(".rotation-preview img")
    expect(img).to_have_attribute("src",__import__("re").compile("000001.png"))
    page.get_by_label("屏幕 1 来源").select_option(label="屏幕专属")
    expect(img).to_have_count(0)
    page.get_by_text("预览轮换",exact=True).click()
    expect(img).to_have_attribute("src",__import__("re").compile("000005.png"))
    page.wait_for_function("document.querySelector('.rotation-preview img')?.naturalWidth>0")
    assert not get("wallpaper/rotation")["restore"]
    assert "Session lock listener ready" in (profile/"logs/app.log").read_text("utf8")

# CASES
with sync_playwright() as pw:
    for case in args.cases:
        assert case in [f"w{i}" for i in range(33,41)]
        with tempfile.TemporaryDirectory(dir=ROOT/"build",ignore_cleanup_errors=True) as testdir:
            tmp=Path(testdir)
            profile=N.prepare(tmp,100000 if case=="w33" else 20)
            gallery=tmp/"测试 库"
            dbpath=profile/"pixivstudio.db"
            record=dict(case=case,build=exe.name,sha256=hashlib.sha256(exe.read_bytes()).hexdigest())
            if "seed_"+case in globals():globals()["seed_"+case]()
            with N.app(pw,exe,profile,record) as (page,origin,client,proc):
                errors=[]
                page.on("pageerror",lambda exc:errors.append(str(exc)))
                try:
                    globals()[case]()
                    assert not errors,errors
                except Exception:
                    print("Test page",page.url,page.locator("body").inner_text()[:520],errors)
                    raise
            assert record["errors"]==0
            out=ROOT/"build"/("rc4-"+case+("-daily" if args.daily else "-rc3-baseline" if args.baseline else "-package" if args.rc4 else "-dist" if args.dist else "-source")+".json")
            out.write_text(json.dumps(record,ensure_ascii=False,indent=2),"utf8")
            print("PASS",case)
