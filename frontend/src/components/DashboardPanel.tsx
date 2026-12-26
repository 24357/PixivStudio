import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { RefreshCw, Clock3, Bell, Download, ListChecks } from "lucide-react";
import { SmartImage } from "./ui";
import { localImageUrl, getDashboard, type Dashboard } from "../api";
import { formatBytes, formatCount } from "../lib/format";
import { useApp } from "../context/AppContext";

export function DashboardPanel() {
  const { settings, jobs, auth, feedUnread, queuePaused } = useApp();
  const [data, setData] = useState<Dashboard | null>(null);
  const [failed, setFailed] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const running=jobs.find(j=>j.status==="running");
  const root = settings?.library_root;
  const updated = jobs.map(j => j.id + j.status).join(",");
  useEffect(() => { setData(null); }, [root]);
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    getDashboard(root, controller.signal).then(result => {
      if (!controller.signal.aborted) setData(result);
    }).catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [root, refresh, updated,auth?.user?.id,feedUnread]);

  if (failed) return <div className="inline-error" role="alert">
    无法读取本地统计。仍可使用下方入口。
    <button className="text-link" onClick={() => setRefresh(x => x+1)}>重试统计</button>
  </div>;
  if (!data) return <div className="loading-row" role="status">正在读取本地统计…</div>;
  const empty = !data.images && !data.active && !data.failed && !data.recent.length && !feedUnread && data.online;
  const cards=(paths:string[]=[])=>data.online && paths.length>0 && <div className="desk-strip">
    {paths.map(p=><SmartImage key={p} src={localImageUrl(p,240)} alt={p.split("/").pop()??""}/>)}</div>;
  return <section className="dashboard" aria-label="本机概览">
    <div className="dashboard-head">
      <strong>{empty ? "本地图库" : "下载与图库概览"}</strong>
      <span>{!data.online ? "目录离线或尚未创建，显示上次索引" :
        empty ? "已有图片？在图片库刷新索引后即可整理。" : "按当前目录索引统计，作品按已识别 ID 去重"}</span>
      <button className="text-link" onClick={() => setRefresh(x=>x+1)}><RefreshCw size={13}/> 刷新统计</button>
    </div>
    {!empty && <div className="dashboard-stats">
      <Link to="/library/images">已识别作品<b>{formatCount(data.works)}</b></Link>
      <Link to="/library/images">静态图片<b>{formatCount(data.images)}</b></Link>
      <Link to="/library/images">已知体积{data.measured < data.images && "（部分）"}
        <b>{!data.measured && data.images ? "未知" : formatBytes(data.bytes)}</b></Link>
      <Link to="/downloads">未完成任务<b>{formatCount(data.active)}</b></Link>
    </div>}
    {!empty && <nav className="desk-links" aria-label="个人工作台">
      <Link to={data.indexed?.length?"/library/images":"/library"}><Download size={17}/><strong>{data.indexed?.length?"最近索引":"最近下载"}</strong>
        <span>{data.recent.filter(Boolean).join(" · ") || (data.indexed?.length?"查看图库":"暂无公开可显示的下载")}</span>{cards(data.downloads?.length?data.downloads:data.indexed)}</Link>
      <Link to={data.viewed ? "/library/images?q="+encodeURIComponent(data.viewed) : "/library/images"}>
        <Clock3 size={17}/><strong>最近浏览</strong><span>{data.viewed || "本次还没有可显示的浏览记录"}</span>{cards(data.viewed_paths)}</Link>
      <Link to="/feed"><Bell size={17}/><strong>关注更新</strong>
        <span>{auth?.logged_in ? formatCount(feedUnread)+" 条未读" : "登录后查看关注动态"}</span>
        {auth?.logged_in && !!data.feed_cards?.length && <div className="desk-strip">
          {data.feed_cards.map((i,j)=><SmartImage key={j} src={i.url} alt={i.title}/>)}</div>}</Link>
      <Link to="/downloads"><ListChecks size={17}/><strong>下载队列</strong>
        <span>{queuePaused ? "已暂停 · " : ""}{data.active} 项未完成 · {data.failed} 项失败</span>
        {running && <div className="desk-progress"><span>正在下载 · {running.done_pages} / {running.total_pages||"?"} 页</span>
          <progress aria-label="当前下载进度" max={running.total_pages||1} value={running.total_pages?running.done_pages:undefined}/></div>}</Link>
    </nav>}
  </section>;
}
