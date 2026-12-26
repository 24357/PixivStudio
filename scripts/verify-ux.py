"""Offline Windows UI regression. Run after npm --prefix frontend run build."""
from pathlib import Path
import os
import sys
import tempfile
from urllib.parse import urlparse
from unittest.mock import Mock

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
out = ROOT / "build" / "ux-verification"
out.mkdir(parents=True, exist_ok=True)
data = tempfile.TemporaryDirectory(dir=out)
os.environ["PIXIVSTUDIO_DATA_DIR"] = data.name
from backend.config import DEFAULT_SETTINGS, APP_VERSION
from backend.pixiv_service import PixivService

client = Mock()
client.illust_detail.return_value = {"userId": "888"}
auth = Mock()
auth.client.return_value = client
resolver = PixivService(Mock(), auth)
assert resolver.resolve_author_input("https://www.pixiv.net/artworks/909") == {
    "author_id": 888, "input_type": "artwork", "work_id": 909
}
assert resolver.resolve_author_input("888")["author_id"] == 888
assert resolver.resolve_author_input("https://www.pixiv.net/users/888")["author_id"] == 888
client.close.assert_called_once()
settings = dict(DEFAULT_SETTINGS, library_root=r"D:\Test\Gallery", max_parallel_jobs=3,
                auto_check_updates=False, privacy_pin_set=False, close_behavior="exit")
works = [dict(id=i, author_id=888, author_name="示例作者", title="模拟作品 "+str(i),
              date_utc="2026-12-20", date_local="2026-12-20", datetime_local="2026-12-20",
              page_count=1, x_restrict=0, illust_type=2 if i == 102 else 0,
              ai_type=2 if i == 1 else 1, tags=["示例"], thumb_url="", index=i, width=800,
              height=1000, is_downloaded=False, is_masked=False) for i in range(1,103)]
batches = []
errors = []
dashboard = dict(viewed="",recent=[],failed=0,online=True,works=0,images=0,measured=0,bytes=0,active=0)
requests = []
opened = []
sources = []
views = []
picture = dict(path="测试/1.png",file_name="1.png",title="示例",author_name="示例作者",
               folder="测试",width=600,height=800,tags=[],note="",suitability=dict(label="示例"),
               favorite=False,seen=False,hidden=False,x_restrict=0,thumb_url="",url="")
pictures = [picture] + [dict(picture,path=f"测试/{i}.png",file_name=f"{i}.png",title=f"示例 {i}") for i in range(2,6)]
for i, pic in enumerate(pictures):
    pic["url"]=f"/api/v1/fixture/{i}"
    pic["work_id"]=888
    pic["collection_key"]="测试"
overview = dict(desktop=dict(width=1920,height=1080),total_count=1,collections_count=1,authors_count=1)

from backend.routers import media
from unittest.mock import patch
from pathlib import Path
from backend.runtime import db
import atexit
atexit.register(db.close)
gallery = Path(data.name) / '模拟目录'
gallery.mkdir()
with patch.object(media.wallpapers, "root", return_value=gallery), patch.object(media.wallpapers, "_scan", side_effect=AssertionError):
    assert media.dashboard(media.DashboardRequest())==dashboard
    with db._conn:
        db._conn.executemany("INSERT INTO wallpaper_index(root,path,work_id,bytes) VALUES(?,?,?,?)",
            [(os.path.normcase(str(gallery)),str(i),1+i//3,1024 if i else 0) for i in range(5)] + [('other','a',99,999)])
        db._conn.execute("INSERT INTO jobs(id,work_id,status) VALUES ('test',1,'paused')")
    gallery.rmdir()
    partial = media.dashboard(media.DashboardRequest())
    assert partial==dict(viewed="",recent=[],failed=0,online=False,works=2,images=5,measured=4,bytes=4096,active=1),partial
media.save_layout(media.GalleryLayout(size=240,images=True,masonry=True))
assert db.get_cache("gallery.layout")["size"]==240
from backend.errors import AppError
service = media.wallpapers
service._root_key = os.path.normcase(str(gallery))
service._items = [service._decorate(row) for row in db.wallpaper_index_rows(service._root_key)]
with patch.object(service,"_ensure_ready"):
    service.update_fields(["0"],tags=["原标签"])
    def batch(field="",value=False,token=""):
        return media.batch_media(media.BatchEdit(paths=["0","1"],root=str(gallery),field=field,value=value,token=token))
    change=batch("tags","新增")
    assert sorted(len(a["tags"]) for a in change["items"])==[1,2]
    restored=batch(token=change["undo"])
    assert {a["path"]:a["tags"] for a in restored["items"]}=={"0":["原标签"],"1":[]}
    changed=batch("favorite",True)
    assert all(a["favorite"] for a in changed["items"])
    service.update_fields(["0"],favorite=False)
    try:
        batch(token=changed["undo"])
        raise AssertionError("overwrote newer changes")
    except AppError as exc:
        assert exc.code=="conflict"
    try:
        db.apply_gallery_changes(service._root_key,{"0":{"favorite":True},"missing":{"favorite":True}})
        raise AssertionError("missing row")
    except ValueError:
        assert not next(r for r in db.wallpaper_index_rows(service._root_key) if r["path"]=="0")["favorite"]
    from dataclasses import replace
    service._items = [replace(service._items[0],path=str(i),file_name=f"888_p{i}.png",work_id=888,hidden=i==4)
                      for i in [10,2,4,0]]
    assert [i['path'] for i in service.reading_pages("2")]==["0","2","10"]
    print("PASS transactional edits, rollback, tag undo and edit conflict")
from backend.downloader import JobControl
control=JobControl()
with patch("backend.downloader.time.monotonic",return_value=10) as clock:
    control.received(5120)
    assert control.metrics(0,0)["eta_seconds"] is None
    clock.return_value=15
    assert control.metrics(1,3)=={"bytes_per_second":1024,"eta_seconds":10}
    control.pause()
    assert not control.metrics(1,3)
    control.resume()
    assert control.metrics(1,3)["eta_seconds"] is None
db.close()
atexit.unregister(db.close)
job_list=[]
pending=[]
signed_in=False
retries=[]
rotation_actions=[]
def serve(route):
    req = route.request
    url = urlparse(req.url)
    if url.hostname != "127.0.0.1":
        route.abort()
        return
    path = url.path
    if not path.startswith("/api/"):
        root = ROOT / "frontend" / "dist"
        file = root / path.lstrip("/")
        route.fulfill(path=file if file.is_file() else root / "index.html")
        return
    key = path.removeprefix("/api/v1/")
    requests.append(key)
    if key=="wallpaper/rotation" and req.method=="POST":rotation_actions.append(req.post_data_json["action"])
    if key.startswith("fixture/"):
        if key.endswith("/1"):
            return route.fulfill(status=404)
        return route.fulfill(content_type="image/svg+xml",body='<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1600"><rect width="100%" height="100%" fill="#435fff"/></svg>')
    if key == "media/dashboard" and dashboard.get("fail"):
        return route.fulfill(status=503,json={"detail":"模拟失败"})
    if key=="media/batch":
        payload=req.post_data_json
        return route.fulfill(json=dict(updated=2,items=pictures[:2],undo="" if payload.get("token") else "mock"))
    if key.endswith("/retry"):
        retries.append(key)
    if key=="media/views" and req.method=="POST":
        views.append(dict(id=1,**req.post_data_json))
        return route.fulfill(json=dict(view=views[0]))
    if key=="media/sources" and req.method=="POST":
        action=req.post_data_json["action"]
        if action=="add":sources.append(dict(id="test",path="外接图库",online=True,paused=False))
        elif action=="remove":sources.clear()
        else:sources[0]["paused"]=action=="pause"
        return route.fulfill(json=dict(sources=sources,added="test" if action=="add" else ""))
    if key=="media/layout":
        overview["layout"] = req.post_data_json
    if key == "system/open-folder":
        opened.append(req.post_data_json["path"])
    if key == "media/update":
        fields = req.post_data_json.copy()
        fields.pop("paths")
        picture.update(fields)
    result = {
        "media/duplicates":dict(token="test",total=3,offset=3,errors=0,pairs=[dict(a=picture,b=pictures[1],exact=True),dict(a=picture,b=pictures[2],exact=False)]),
        "media/health":dict(results=[dict(root="测试目录",state="离线",groups={})],cache=dict(files=2,bytes=2048)),
        "system/cache":dict(files=2,bytes=2048),
        "media/backup/export":dict(path="模拟备份.json"),
        "media/backup/restore":dict(roots=["old"],targets={"old":"new"},destinations=["new"],changes=2,missing=1,conflicts=3,jobs=2,views=1,rules=1,skipped=0),
        "wallpaper/rotation":dict(devices=[dict(id="A",width=1920,height=1080),dict(id="B",width=1200,height=1920)],paused=True,restore=False,history=[],message="",count=3,remaining=0,preview="示例.png"),
        "media/pages":dict(items=pictures),
        "media/sources":dict(sources=[]),
        "media/views":dict(views=views),
        "media/update":dict(updated=1,items=[picture]),
        "wallpaper/overview":overview,
        "wallpaper/candidates":dict(**overview,items=pictures[:1] if "q=single" in url.query else pictures,page=1,has_more=False,filtered_count=1,
            facets=dict(authors=[],dates=[],collections=[])),
        "search/global":dict(query="",authors=[],works=[],media=[]),
        "media/dashboard":dashboard,
        "settings": {"settings": settings, "meta": dict(defaults=settings, tokens=["date","id","title"],
                     app_version=APP_VERSION, max_image_concurrency=12, max_parallel_jobs=4,
                     library_root_exists=True, data_dir=r"D:\Test\Data")},
        "feed/rule":dict(rule=None,matches=[1],sample=1,enabled=False),
        "feed": dict(items=[dict(works[0],work_id=1,is_read=False,ignored=False)],account_id=999,unread=1,
            fetched_at="2026-12-26T12:00:00Z",next_check="2026-12-26T13:00:00Z"),
        "feed/unread":dict(unread=1,account_id=999),
        "auth/status": dict(user=dict(id=999,name="模拟") if signed_in else None,logged_in=signed_in,login={"state":"idle"}),
        "downloads/pending/list":dict(ids=pending),
        "downloads": dict(jobs=job_list,queue_paused=False),
        "network/status": dict(mode="direct",reachable=True,pixiv_reachable=True),
        "authors/888": dict(author=dict(id=888,name="示例作者",description="",works_count=102,
                      avatar_url="",total_pages=102,r18_count=0,fetched_at="2026-12-20",auth_level=0),
                      works=works,logged_in=False,discovered_work_count=102),
        "works/909":dict(works[0],id=909,title="指定作品",urls={}),
        "works/909/pages":dict(pages=[]),
        "rankings":dict(kind="illustration",page=1,rank_total=102,items=[
            dict(item,rank=item["id"],work_kind="illust",bookmark_count=1,view_count=1) for item in works]),
    }.get(key,{})
    if key == "authors/resolve":
        result=resolver.resolve_author_input(req.post_data_json["input"])
    if key == "downloads/batch":
        ids=req.post_data_json["work_ids"]
        pending[:]=[i for i in pending if i not in ids]
        batches.append(ids)
        failed={3} if len(batches)==1 else set()
        result=dict(submitted=len(ids)-len(failed),failed=len(failed),skipped=0,
            results=[dict(work_id=i,ok=i not in failed,job=None,already_downloaded=False,
                          error="模拟限流" if i in failed else None) for i in ids])
    route.fulfill(json=result)

with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={"width":1320,"height":840})
    page.set_default_timeout(4200)
    page.on("pageerror",lambda err:errors.append(str(err)))
    page.route("**/*",serve)
    try:
        page.goto("http://127.0.0.1:8765/")
        expect(page.locator(".storage-path")).to_have_text(settings["library_root"])
        expect(page.locator(".dashboard")).to_contain_text("本地图库")
        expect(page.locator(".landing h1")).to_contain_text("P 站图片下载与整理")
        expect(page.locator(".landing h1")).to_contain_text("快捷浏览画师新作")
        expect(page.locator(".landing-feature h3")).to_have_text(["逛 P 站榜单","管理下载任务","整理已下载的图片"])
        expect(page.locator(".landing-actions").get_by_text("登录 Pixiv")).to_be_visible()
        page.evaluate("document.fonts.ready")
        page.set_viewport_size({"width":960,"height":600})
        page.screenshot(path=out/"home-narrow.png",animations="disabled",full_page=True)
        page.set_viewport_size({"width":1320,"height":840})
        page.screenshot(path=out/"home.png",animations="disabled")
        dashboard.update(partial)
        page.get_by_text("刷新统计").click()
        expect(page.locator(".dashboard-stats b")).to_have_text(["2","5","4.00 KB","1"])
        expect(page.locator(".dashboard")).to_contain_text("目录离线")
        expect(page.locator(".dashboard")).to_contain_text("部分")
        dashboard["fail"]=True
        page.get_by_text("刷新统计").click()
        dashboard_wait = page.get_by_text("重试统计")
        expect(dashboard_wait).to_be_visible()
        dashboard.update(fail=False,online=True,recent=["离线示例"],viewed="测试 图.png",failed=2)
        dashboard_wait.click()
        expect(page.locator(".dashboard-stats")).to_be_visible()
        desk = page.locator(".desk-links")
        expect(desk).to_contain_text("离线示例")
        expect(desk).to_contain_text("登录后")
        expect(desk).to_contain_text("2 项失败")
        assert [a.get_attribute("href").split("?")[0] for a in desk.locator("a").all()]==["/library","/library/images","/feed","/downloads"]
        assert not any(k.startswith("wallpaper/") for k in requests),requests
        print("PASS W01 empty, grouped index, offline, unknown sizes, retry, no scan")

        expect(page.locator(".landing")).to_be_hidden()
        dashboard.update(images=0,active=0,failed=0,recent=[],viewed="")
        page.get_by_text("刷新统计").click()
        page.locator(".landing-actions").get_by_text("登录 Pixiv").click()
        expect(page.locator('[role="dialog"]')).to_be_visible()
        for _ in range(9):
            page.keyboard.press("Tab")
            assert page.evaluate("!!document.activeElement.closest('.modal')")
        page.keyboard.press("Escape")
        expect(page.locator(".landing-actions").get_by_text("登录 Pixiv")).to_be_focused()
        page.locator(".landing-storage a").click()
        expect(page.locator("#library-root")).to_be_visible()
        page.fill("#library-root",r"D:\Test\New")
        expect(page.locator(".root-change")).to_be_visible()
        page.get_by_text("撤销目录更改").click()
        expect(page.locator("#library-root")).to_have_value(settings["library_root"])
        page.go_back()
        page.locator(".landing-actions .btn-primary").click()
        page.locator(".command-search input").fill("https://www.pixiv.net/artworks/909")
        page.keyboard.press("Enter")
        expect(page.locator(".drawer-header-title")).to_have_text("指定作品")
        assert page.url.endswith("/author/888?work=909")
        page.get_by_label("关闭详情").click()
        page.wait_for_url("**/author/888")
        expect(page.locator(".work-card")).to_have_count(102)
        page.locator(".ai-filter").select_option("ai")
        expect(page.locator(".work-card")).to_have_count(1)
        expect(page.locator(".sidebar-nav a")).to_have_count(6)
        page.locator(".sidebar-nav a[href='/downloads']").click()
        page.go_back()
        expect(page.locator(".ai-filter")).to_have_value("ai")
        page.locator(".ai-filter").select_option("all")
        page.locator(".page-scroll").evaluate("el=>el.scrollTop=600")
        page.wait_for_function("document.querySelector('.page-scroll').scrollTop>550")
        page.wait_for_timeout(100)
        page.locator(".sidebar-nav a[href='/downloads']").click()
        page.go_back()
        expect(page.locator(".work-card")).to_have_count(102)
        page.wait_for_function("document.querySelector('.page-scroll').scrollTop>550")
        print("PASS W03 navigation, filters and position")
        page.get_by_text("批量选择",exact=True).click()
        page.get_by_text("全选筛选结果").click()
        expect(page.locator(".batch-summary strong")).to_have_text("已选 101 项")
        page.locator(".ai-filter").select_option("exclude")
        expect(page.locator(".batch-summary")).to_contain_text("筛选隐藏的 1 项")
        page.get_by_text("只保留可见项").click()
        expect(page.locator(".batch-summary strong")).to_have_text("已选 100 项")
        page.locator(".ai-filter").select_option("all")
        page.get_by_text("全选筛选结果").click()
        page.locator(".selection-bar .btn-primary").click()
        expect(page.locator(".batch-summary strong")).to_have_text("已选 1 项")
        assert list(map(len,batches))==[100,1] and sorted(sum(batches,[]))==list(range(1,102))
        page.locator(".batch-summary summary").click()
        expect(page.locator(".batch-summary li")).to_contain_text("模拟限流")
        page.locator(".selection-bar .btn-primary").click()
        expect(page.locator(".selection-bar")).to_have_count(0)
        assert batches[-1]==[3]
        page.goto("http://127.0.0.1:8765/")
        page.locator('.landing-feature[href="/rankings"]').click()
        page.get_by_text("批量选择",exact=True).click()
        page.get_by_text("全选本页",exact=True).click()
        expect(page.locator(".batch-summary strong")).to_have_text("已选 101 项")
        page.locator(".selection-bar .btn-primary").click()
        expect(page.locator(".selection-bar")).to_have_count(0)
        assert list(map(len,batches[-2:]))==[100,1]
        page.goto("http://127.0.0.1:8765/")
        page.locator('.landing-feature[href="/downloads"]').click()
        expect(page.locator("body")).to_contain_text("最多同时运行 3 个任务")
        page.get_by_text("下载设置",exact=True).click()
        expect(page.locator("#library-root")).to_be_visible()
        page.set_viewport_size({"width":960,"height":560})
        page.screenshot(path=out/"small.png")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.goto("http://127.0.0.1:8765/")
        page.locator('.landing-feature[href="/library/images"]').click()
        page.wait_for_url("**/library/images")
        page.get_by_text("图片",exact=True).first.click()
        thumb = page.locator(".wallpaper-card__thumb").first
        thumb.click(button="right")
        menu = page.get_by_role("menu",name="图片操作")
        expect(menu).to_be_visible()
        page.keyboard.press("Escape")
        expect(thumb).to_be_focused()
        thumb.press("Shift+F10")
        page.keyboard.press("Enter")
        expect(page.get_by_label("取消收藏",exact=True)).to_be_visible()
        page.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>window.copied=t}})")
        thumb.click(button="right")
        page.get_by_role("menuitem",name="复制路径").click()
        assert page.evaluate("window.copied")==settings["library_root"]+r"\测试\1.png"
        with page.expect_request("**/system/open-folder"):
            thumb.press("Shift+F10")
            page.keyboard.press("End")
            page.keyboard.press("Enter")
        page.wait_for_timeout(100)
        assert opened==[settings["library_root"]+"\\测试\\"],opened
        page.get_by_label("搜索本地图片、作者、合集或文件名").press("Control+k")
        expect(page.locator(".command-search")).to_have_count(0)
        thumb.evaluate("el=>el.dispatchEvent(new KeyboardEvent('keydown',{key:'F10',shiftKey:true,isComposing:true,bubbles:true}))")
        expect(menu).to_have_count(0)
        print("PASS W04 menu keys, Escape focus, favorite, copy and folder payloads, IME")
        expect(page.locator(".gallery-detail")).to_contain_text("测试/1.png")
        expect(page.locator(".gallery-facets")).to_contain_text("标签")
        page.get_by_text("详情栏",exact=True).click()
        expect(page.locator(".gallery-detail")).to_have_count(0)
        page.get_by_text("详情栏",exact=True).click()
        page.get_by_text("瀑布流",exact=True).click()
        with page.expect_response("**/media/layout"):
            page.get_by_label("缩略图宽度").press("ArrowRight")
        page.wait_for_timeout(150)
        page.reload()
        expect(page.locator(".wallpaper-grid.masonry")).to_be_visible()
        expect(page.get_by_label("缩略图宽度")).to_have_value("240")
        assert page.locator(".page-scroll").evaluate("el=>el.scrollWidth<=el.clientWidth")
        page.set_viewport_size({"width":1500,"height":900})
        assert page.locator(".gallery-facets").bounding_box()["x"] < thumb.bounding_box()["x"] < page.locator(".gallery-detail").bounding_box()["x"]
        print("PASS W05 layout, persisted size, narrow window, gallery panels")
        thumbs=page.locator(".wallpaper-card__thumb")
        thumbs.first.click(modifiers=["Control"])
        thumbs.nth(2).click(modifiers=["Shift"])
        count=page.locator(".media-selection-bar strong")
        expect(count).to_have_text("3")
        thumbs.nth(1).click(modifiers=["Control"])
        expect(count).to_have_text("2")
        search=page.get_by_label("搜索本地图片、作者、合集或文件名")
        search.fill("single")
        expect(page.locator(".media-selection-bar")).to_contain_text("含 1 张未显示")
        page.get_by_text("只保留可见",exact=True).click()
        expect(count).to_have_text("1")
        page.get_by_label("追加标签").fill("新标签")
        page.get_by_text("添加标签",exact=True).click()
        page.get_by_text("撤销上次批量操作").click()
        expect(page.locator(".media-selection-bar")).to_have_count(0)
        search.fill("")
        expect(thumbs).to_have_count(5)
        thumbs.first.scroll_into_view_if_needed()
        rect=thumbs.first.bounding_box()
        page.mouse.move(rect["x"]-3,rect["y"]+5)
        page.mouse.down()
        page.mouse.move(rect["x"]+35,rect["y"]+75,steps=6)
        page.mouse.up()
        expect(count).to_have_text("1")
        print("PASS W06 Ctrl, Shift, hidden selection, tag action, undo, drag box")
        page.get_by_text("退出批量",exact=True).last.click()
        page.evaluate("Object.defineProperty(navigator,'clipboard',{configurable:true,value:{write:async x=>window.copySize=(await x[0].getType('image/png')).size}})")
        thumb.press("Space")
        image=page.locator(".reader-image.is-loaded")
        expect(image).to_be_visible()
        page.keyboard.press("i")
        expect(page.locator(".viewer-info")).to_contain_text("1.png")
        page.keyboard.press("i")
        page.keyboard.press("1")
        assert image.bounding_box()["width"]>1195
        page.keyboard.press("0")
        image.hover()
        before=image.bounding_box()["width"]
        page.mouse.wheel(0,-150)
        page.wait_for_function("w=>document.querySelector('.reader-image').getBoundingClientRect().width>w",arg=before)
        x0=image.bounding_box()["x"]
        page.mouse.down()
        page.mouse.move(820,480,steps=4)
        page.mouse.up()
        assert abs(image.bounding_box()["x"]-x0)>2
        page.keyboard.press("Control+c")
        page.wait_for_function("window.copySize>0")
        page.keyboard.press("f")
        expect(page.locator(".wallpaper-viewer-footer")).to_contain_text("收藏 F")
        image.dblclick()
        page.wait_for_function("!!document.fullscreenElement")
        image.dblclick()
        page.wait_for_function("!document.fullscreenElement")
        page.keyboard.press("ArrowRight")
        expect(page.locator(".reader-loading")).to_contain_text("加载失败")
        page.keyboard.press("ArrowRight")
        expect(image).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator(".reader-layer")).to_have_count(0)
        print("PASS W07 fullscreen, zoom, drag, PNG payload, info, favorite, skip, Escape")
        thumb.press("Space")
        page.get_by_text("连续阅读",exact=True).click()
        expect(page.locator(".continuous-reader")).to_be_visible()
        page.keyboard.press("ArrowRight")
        expect(page.get_by_text("重试此页",exact=True)).to_be_visible()
        with page.expect_request("**/fixture/1?retry=1"):
            page.get_by_text("重试此页",exact=True).click()
        page.keyboard.press("ArrowRight")
        expect(page.locator(".wallpaper-viewer-count")).to_contain_text("3 / 5")
        assert page.locator(".reader-sheet img").count()<=3
        page.get_by_text("单页阅读",exact=True).click()
        expect(image).to_have_attribute("src","/api/v1/fixture/2")
        page.keyboard.press("Escape")
        expect(thumbs.nth(2)).to_be_focused()
        thumb.press("Space")
        page.get_by_text("连续阅读",exact=True).click()
        expect(page.locator(".wallpaper-viewer-count")).to_contain_text("3 / 5")
        page.locator(".continuous-reader").evaluate("el=>el.scrollTop=el.children[3].offsetTop")
        expect(page.locator(".wallpaper-viewer-count")).to_contain_text("4 / 5")
        page.keyboard.press("Escape")
        print("PASS W08 page order, retry, bounded images, single mode, resume and scroll")
        page.get_by_text("添加只读目录",exact=True).click()
        page.get_by_text("暂停来源",exact=True).click()
        expect(page.locator(".page-container")).to_contain_text("索引与标注已保留")
        page.get_by_text("恢复来源",exact=True).click()
        page.get_by_text("移除来源",exact=True).click()
        page.get_by_text("确认移除",exact=True).click()
        expect(page.get_by_label("图库来源",exact=True)).to_have_value("")
        print("PASS W10 source controls")
        page.get_by_text("更多筛选",exact=True).click()
        page.get_by_label("最小宽度",exact=True).fill("1200")
        page.get_by_label("AI 标记",exact=True).select_option("unknown")
        page.get_by_label("精确标签",exact=True).fill("蓝天")
        page.get_by_text("智能合集",exact=True).click()
        page.get_by_label("新视图名称").fill("我的组合")
        page.get_by_text("保存当前筛选",exact=True).click()
        expect(page.get_by_text("我的组合",exact=True)).to_be_visible()
        assert views[0]["filters"]["tag"]=="蓝天" and views[0]["filters"]["ai"]=="unknown" and views[0]["filters"]["min_width"]==1200
        print("PASS W11 save combined rules")
        page.keyboard.press("Escape")
        page.get_by_text("查找重复图",exact=True).click()
        page.get_by_text("开始检查",exact=True).click()
        expect(page.locator(".duplicate-pair")).to_contain_text("2.png")
        page.get_by_text("相似候选 · 1",exact=True).click()
        expect(page.locator(".duplicate-pair")).to_contain_text("3.png")
        page.get_by_text("忽略此组",exact=True).click()
        expect(page.locator(".duplicate-pair")).to_have_count(0)
        print("PASS W12 compare and ignore")
        for i,(kind,status) in enumerate([("illust","running"),("ugoira","failed"),("illust","failed"),("ugoira","running")]):
            job_list.append(dict(id=str(i),title=f"任务{i}",work_id=i,author_id=80,kind=kind,status=status,
                total_pages=0 if i==3 else 3,done_pages=1,bytes_per_second=1024,eta_seconds=10,
                error="模拟中断" if status=="failed" else "",created_at="2026-12-22",folder=""))
        page.goto("http://127.0.0.1:8765/downloads")
        expect(page.locator(".job-card")).to_have_count(4)
        expect(page.locator("body")).to_contain_text("预计剩余 10 秒")
        expect(page.locator("body")).to_contain_text("总量未知")
        expect(page.locator("body")).to_contain_text("1.00 KB/s")
        page.get_by_label("任务类型").select_option("ugoira")
        expect(page.locator(".job-card")).to_have_count(2)
        page.get_by_label("任务状态").select_option("failed")
        expect(page.locator(".job-card")).to_have_count(1)
        page.get_by_text("重试筛选内失败项",exact=False).click()
        expect(page.locator("body")).to_contain_text("重新入队 1 项")
        assert retries==["downloads/1/retry"]
        print("PASS W13 rates, ETA, unknown total, kind/status filters, retry scope")
        pending.extend(range(1,202))
        page.reload()
        page.get_by_text("继续提交",exact=True).click()
        page.locator(".sidebar-nav a[href='/']").click()
        expect(page.locator(".dashboard")).to_be_visible()
        page.wait_for_timeout(300)
        assert not pending and list(map(len,batches[-3:]))==[100,100,1]
        print("PASS W14 leave downloads, 201 staged IDs drain 100+100+1")
        signed_in=True
        page.goto("http://127.0.0.1:8765/feed")
        expect(page.get_by_text("标为已读",exact=True)).to_be_visible()
        assert "feed/read" not in requests
        page.get_by_text("忽略",exact=True).click()
        page.get_by_text("已忽略",exact=True).click()
        page.get_by_text("恢复到未读",exact=True).click()
        page.get_by_text("未读",exact=True).click()
        page.get_by_text("标为已读",exact=True).click()
        page.get_by_text("已读",exact=True).click()
        expect(page.get_by_text("标为未读",exact=True)).to_be_visible()
        print("PASS W15 inbox actions")
        page.get_by_text("作者规则",exact=True).click()
        page.get_by_label("忽略标签",exact=True).fill("花，云")
        save=page.get_by_text("保存作者规则",exact=True)
        expect(save).to_be_disabled()
        page.get_by_text("预览命中",exact=True).click()
        expect(save).to_be_enabled()
        page.get_by_label("忽略标签",exact=True).fill("山")
        expect(save).to_be_disabled()
        page.get_by_text("预览命中",exact=True).click()
        save.click()
        expect(save).to_have_count(0)
        print("PASS W16 preview/edit/save gate")
        signed_in=False
        page.goto("http://127.0.0.1:8765/settings?category=system")
        page.get_by_text("导出备份",exact=True).click()
        expect(page.locator("body")).to_contain_text("模拟备份.json")
        page.get_by_label("选择备份",exact=True).set_input_files(dict(name="backup.json",mimeType="application/json",buffer=b"{}"))
        expect(page.locator(".restore-summary")).to_contain_text("标注冲突 3 张")
        page.get_by_text("确认恢复",exact=True).click()
        expect(page.get_by_text("重新载入界面",exact=True)).to_be_visible()
        print("PASS W17 backup UI and preview")
        page.get_by_text("开始检查图库",exact=True).click()
        expect(page.locator("body")).to_contain_text("测试目录 · 离线")
        page.get_by_text("清理缓存",exact=True).click()
        expect(page.get_by_text("确认清理缓存",exact=True)).to_be_visible()
        assert "system/cache/clear" not in requests
        print("PASS W18 health UI, cache preview read only")
        overview["layout"]=dict(size=240,masonry=False,images=True,left=True,right=True)
        pictures[:]=[dict(picture,path=f"{i}.png",thumb_url="/api/v1/fixture/0?max_size=420") for i in range(160)]
        page.goto("http://127.0.0.1:8765/library/images")
        expect(page.locator(".windowed")).to_be_visible()
        assert 0<page.locator(".wallpaper-card").count()<100
        expect(page.locator(".wallpaper-card img").first).to_have_attribute("src","/api/v1/fixture/0?max_size=480")
        page.locator(".page-scroll").evaluate("el=>el.scrollTop=el.scrollHeight")
        expect(page.locator('[data-image-path="159.png"]')).to_be_visible()
        print("PASS W19 grid virtualization and thumbnail tiers")
        page.goto("http://127.0.0.1:8765/wallpaper")
        page.locator(".rotation-panel>summary").click()
        page.get_by_label("轮换间隔").fill("8")
        page.get_by_label("轮换顺序").select_option("random")
        with page.expect_request(lambda r:r.url.endswith("/wallpaper/rotation") and r.method=="POST") as call:
            page.get_by_text("预览轮换",exact=True).click()
        assert call.value.post_data_json["interval"]==8 and call.value.post_data_json["randomize"]
        expect(page.get_by_text("开始并更改桌面",exact=True)).to_be_visible()
        page.get_by_label("屏幕 1 适配").select_option("fit")
        expect(page.get_by_text("开始并更改桌面",exact=True)).to_have_count(0)
        page.get_by_label("屏幕 2 适配").select_option("off")
        page.get_by_text("正常退出恢复原背景").click()
        with page.expect_request(lambda r:r.url.endswith("/wallpaper/rotation") and r.method=="POST") as call:
            page.get_by_text("预览轮换",exact=True).click()
        assert call.value.post_data_json["styles"]=={"A":"fit"} and not call.value.post_data_json["restore_exit"]
        expect(page.locator(".rotation-preview img")).to_have_count(1)
        print("PASS W20 preview only, changed settings invalidate confirmation")
        settings.update(privacy_pin_set=False,privacy_lock=False,library_root=r"D:\隔离目录\图片 空间")
        for scale,theme,size,width in [(1,"light","standard",1280),(1.25,"dark","large",1100),
                                       (1.5,"light","large",960),(2,"dark","large",960)]:
            settings.update(theme=theme,font_size=size)
            test=browser.new_page(viewport=dict(width=width,height=620),device_scale_factor=scale)
            test.on("pageerror",lambda err:errors.append(str(err)))
            test.set_default_timeout(4000)
            test.route("**/*",serve)
            test.goto("http://127.0.0.1:8765/")
            expect(test.locator("html")).to_have_attribute("data-theme",theme)
            expect(test.locator("html")).to_have_attribute("data-font-size",size)
            expect(test.locator(".storage-path")).to_have_text(settings["library_root"])
            assert test.evaluate("devicePixelRatio")==scale
            assert test.evaluate("document.documentElement.scrollWidth<=innerWidth")
            test.keyboard.press("Tab")
            assert test.evaluate("document.activeElement!==document.body")
            test.keyboard.press("Control+k")
            expect(test.locator(".command-search input")).to_be_focused()
            test.keyboard.press("Escape")
            expect(test.locator(".command-search")).to_have_count(0)
            test.goto("http://127.0.0.1:8765/wallpaper")
            test.locator(".rotation-panel>summary").click()
            expect(test.get_by_label("屏幕 2 适配")).to_be_visible()
            assert test.evaluate("document.documentElement.scrollWidth<=innerWidth")
            test.close()
            print("PASS W22 Edge",scale,theme,size,width)
        settings.update(privacy_pin_set=True,privacy_lock=True)
        page.goto("http://127.0.0.1:8765/")
        expect(page.locator(".privacy-locked-frame")).to_be_visible()
        expect(page.locator(".dashboard")).to_have_count(0)
        page.wait_for_timeout(120)
        assert rotation_actions[-1]=="lock"
        print("PASS W21 per-screen settings, exit preference and lock request")
        print("PASS W02 signed out, queue, shortcuts, privacy lock")
        assert not errors,errors
        print("PASS: direct links, login focus, path undo, filtering, 101 items, 1 retry, concurrency and small layout")
    except Exception:
        print(errors, page.url, page.locator("body").inner_text()[:500])
        page.screenshot(path=out/"failure.png")
        raise
    finally:
        browser.close()
