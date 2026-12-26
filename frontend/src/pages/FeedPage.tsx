import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bell,
  CheckCircle2,
  LogIn,
  RefreshCw,
} from "lucide-react";
import { AuthorRules } from "../components/AuthorRules";
import { getFeed,changeFeedState } from "../api";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { formatCount, formatDateTime, getErrorMessage } from "../lib/format";
import type { FeedItem, FeedResponse, WorkSummary } from "../types";
import { WorkCard } from "../components/WorkCard";
import { WorkDetailDrawer } from "../components/WorkDetailDrawer";
import { Button, EmptyState, Spinner, Toggle } from "../components/ui";

function isActiveStatus(status: string): boolean {
  return status === "queued" || status === "running" || status === "paused";
}

function toWorkSummary(item: FeedItem): WorkSummary {
  return {
    id: item.work_id,
    author_id: item.author_id,
    author_name: item.author_name,
    title: item.title,
    date_utc: item.date_utc,
    date_local: item.date_local,
    datetime_local: item.datetime_local,
    page_count: item.page_count,
    x_restrict: item.x_restrict,
    illust_type: item.illust_type,
    ai_type: item.ai_type,
    thumb_url: item.thumb_url,
    tags: item.tags,
    is_masked: false,
    width: 0,
    height: 0,
    index: item.index,
    is_downloaded: item.is_downloaded,
    library_folder: item.library_folder,
    active_job_id: item.active_job_id,
    active_job_status: item.active_job_status,
  };
}

export function FeedPage() {
  const {auth}=useApp();
  return <Inbox key={auth?.user?.id ?? "public"}/>;
}

function Inbox() {
  const {
    auth,
    settings,
    jobs,
    libraryRevision,
    requestDownload,
    openFolder,
    openLogin,
    refreshFeedUnread,
  } = useApp();
  const { toast } = useToast();
  const [data, setData] = useState<FeedResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editing,setEditing]=useState(0);
  const [tab,setTab]=useState("all");
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [detailWork, setDetailWork] = useState<WorkSummary | null>(null);
  const loggedIn = Boolean(auth?.logged_in);
  const r18Blur = Boolean(settings?.r18_blur);

  const load = useCallback(
    async (refresh: boolean, silent = false) => {
      if (!loggedIn) return;
      const setBusy = refresh ? setRefreshing : setLoading;
      if (!silent) setBusy(true);
      setError(null);
      try {
        const response = await getFeed(refresh);
        if (response.account_id !== Number(auth?.user?.id)) return;
        setData(response);
        void refreshFeedUnread();
      } catch (err) {
        if (!silent) {
          const message = getErrorMessage(err);
          setError(message);
          toast(message, "error");
        }
      } finally {
        if (!silent) setBusy(false);
      }
    },
    [loggedIn, auth?.user?.id, refreshFeedUnread, toast],
  );

  useEffect(() => {
    if (!loggedIn) {
      setData(null);
      setLoading(false);
      setError(null);
      return;
    }
    void load(false);
  }, [libraryRevision, load, loggedIn]);

  const activeJobsByWork = useMemo(() => {
    const map = new Map<number, typeof jobs[number]>();
    for (const job of jobs) {
      if (isActiveStatus(job.status) && !map.has(job.work_id)) {
        map.set(job.work_id, job);
      }
    }
    return map;
  }, [jobs]);

  const items = useMemo(() => {
    const source = (data?.items ?? []).filter(i=>tab==="ignore" ? i.ignored :
      !i.ignored && (tab==="all" || (tab==="read" ? i.is_read : !i.is_read)));
    return onlyMissing ? source.filter((item) => !item.is_downloaded) : source;
  }, [data?.items, onlyMissing,tab]);

  const newOnPage = useMemo(
    () => (data?.items ?? []).filter((item) => !item.is_read).length,
    [data?.items],
  );

  async function mark(item:FeedItem,state:string){
    if(!data)return;
    try{
      await changeFeedState(data.account_id,item.work_id,state);
      setData(old=>old && ({...old,items:old.items.map(i=>i.work_id===item.work_id ?
        {...i,ignored:state==="ignore",is_read:state!=="unread"} : i)}));
      void refreshFeedUnread();
    }catch(e){toast(getErrorMessage(e),"error");}
  }

  async function handleDownload(item: FeedItem) {
    try {
      const result = await requestDownload(item.work_id);
      if (result.already_downloaded && result.library?.folder) {
        await openFolder(result.library.folder);
      }
    } catch {
      // Shared store already showed the error.
    }
  }

  return (
    <div className="page-container feed-page">
      <div className="page-head">
        <div>
          <h1 className="page-title">关注动态</h1>
          <p className="page-subtitle">
            打开作品后标记为已读。忽略的动态可以在「已忽略」中恢复。
          </p>
        </div>
        <div className="page-head-actions">
          <Button variant="secondary" size="sm" loading={refreshing} onClick={() => void load(true)}>
            <RefreshCw size={14} /> 刷新
          </Button>
        </div>
      </div>

      {!loggedIn ? (
        <EmptyState
          icon={<Bell size={28} />}
          title="登录后查看关注动态"
          description="登录后可以看到你关注作者最近发布的作品，并直接下载。"
          action={
            <Button variant="primary" onClick={openLogin}>
              <LogIn size={15} /> 登录 Pixiv
            </Button>
          }
        />
      ) : (
        <>
          {loading && !data ? (
            <div className="library-loading">
              <Spinner /> 正在读取关注动态…
            </div>
          ) : error && !data ? (
            <EmptyState
              icon={<Bell size={26} />}
              title="没有读取到关注动态"
              description={error}
              action={
                <Button variant="primary" loading={refreshing} onClick={() => void load(true)}>
                  <RefreshCw size={15} /> 重试
                </Button>
              }
            />
          ) : data ? (
            <>
              {error && <div className="inline-error" role="alert">刷新失败，以下为本机记录。{error}</div>}
              <div className="layout-controls">
                {Object.entries({all:"收件箱",unread:"未读",read:"已读",ignore:"已忽略"}).map(([k,label])=>
                  <button className="btn btn-secondary btn-sm" key={k} aria-pressed={tab===k} onClick={()=>setTab(k)}>{label}</button>)}
                <span>上次检查 {data.fetched_at?formatDateTime(data.fetched_at):"暂无记录"}</span>
                {data.next_check && <span>预计下次 {formatDateTime(data.next_check)}</span>}
              </div>
              <div className="feed-summary-bar">
                <div className="feed-summary-copy">
                  <CheckCircle2 size={16} />
                  <span>
                    共 {formatCount(data.items.length)} 条动态
                    {newOnPage > 0 ? `，本次有 ${formatCount(newOnPage)} 条新作品` : "，没有未读新作品"}

                  </span>
                </div>
                <div className="feed-filters">
                  <Toggle
                    checked={onlyMissing}
                    onChange={setOnlyMissing}
                    ariaLabel="只看未下载"
                  />
                  <span>只看未下载</span>
                </div>
              </div>

              {items.length === 0 ? (
                <EmptyState
                  icon={<Bell size={28} />}
                  title={data.items.length === 0 ? "关注动态还是空的" : "当前筛选没有动态"}
                  description={
                    data.items.length === 0
                      ? "关注喜欢的作者后，他们发布的新作品会出现在这里。"
                      : "切换收件箱分类或关闭仅看未下载。"
                  }
                  action={
                    data.items.length === 0 ? (
                      <Button variant="primary" loading={refreshing} onClick={() => void load(true)}>
                        <RefreshCw size={15} /> 刷新
                      </Button>
                    ) : null
                  }
                />
              ) : (
                <div className="works-grid feed-grid">
                  {items.map((item) => (
                    <div key={item.work_id} className="inbox-entry"><WorkCard
                      work={toWorkSummary(item)}
                      activeJob={activeJobsByWork.get(item.work_id)}
                      blurR18={r18Blur}
                      onOpen={() => {if(!item.is_read)void mark(item,"read");setDetailWork(toWorkSummary(item));}}
                      onDownload={() => void handleDownload(item)}
                      onOpenFolder={() => {
                        if (item.library_folder) {
                          void openFolder(item.library_folder).catch(() => undefined);
                        }
                      }}
                      showAuthor
                      showIndex={false}
                      isNew={!item.is_read}
                    />
                    <div className="inbox-actions">
                      <button onClick={()=>setEditing(item.author_id)}>作者规则</button>
                      <button className="text-link" onClick={()=>void mark(item,item.is_read?"unread":"read")}>
                        {item.ignored?"恢复到未读":item.is_read?"标为未读":"标为已读"}</button>
                      {!item.ignored&&<button onClick={()=>void mark(item,"ignore")}>忽略</button>}
                    </div></div>
                  ))}
                </div>
              )}
            </>
          ) : null}
        </>
      )}

      {editing>0 && data && <AuthorRules account={data.account_id} author={editing} close={()=>setEditing(0)}/>}
      {detailWork ? (
        <WorkDetailDrawer
          workId={detailWork.id}
          initial={detailWork}
          onClose={() => setDetailWork(null)}
        />
      ) : null}
    </div>
  );
}
