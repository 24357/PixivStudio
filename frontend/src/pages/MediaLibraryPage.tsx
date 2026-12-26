import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CircleAlert, RefreshCw } from "lucide-react";
import { cancelGalleryScan,getWallpaperOverview,gallerySources,type GallerySource } from "../api";
import { DuplicateCheck } from "../components/DuplicateCheck";
import { WallpaperBrowser } from "../components/WallpaperBrowser";
import { Button, Spinner } from "../components/ui";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { formatCount, getErrorMessage } from "../lib/format";
import type { WallpaperOverview } from "../types";

export function MediaLibraryPage() {
  const {toast}=useToast();
  const {openCommand}=useApp();
  const [sources,setSources]=useState<GallerySource[]>([]);
  const [params,setParams]=useSearchParams();
  const active=params.get("source")??"";
  const setActive=(id:string)=>setParams(id?{source:id}:{});

  const [busy,setBusy]=useState(false);
  const [removing,setRemoving]=useState("");
  const source=sources.find(s=>s.id===active);
  const refreshSources=useCallback(async (action="",id="")=>{
    setBusy(true);
    try {
      const next=await gallerySources(action,id);
      setSources(next.sources);
      if(action==="remove")setActive("");
      if(action==="add" && next.added)setActive(next.added);
      setRemoving("");
    }catch(error){toast(getErrorMessage(error),"error");}
    finally{setBusy(false);}
  },[toast]);
  useEffect(()=>{void refreshSources();},[refreshSources]);
  return <div className="page-container">
    <div className="layout-controls gallery-sources">
      <button className="text-link" onClick={openCommand}>搜索全部图库 · Ctrl K</button>
      <label>图库来源
        <select className="select" aria-label="图库来源" value={active} disabled={busy}
          onChange={e=>{setActive(e.target.value);setRemoving("");}}>
          <option value="">下载目录 · 可写</option>
          {sources.map(s=><option key={s.id} value={s.id}>{s.path} · {s.paused ? "已暂停":s.online?"只读":"离线"}</option>)}
        </select>
      </label>
      <Button variant="secondary" size="sm" disabled={busy} onClick={()=>void refreshSources("add")}>添加只读目录</Button>
      {source && <>
        <button className="text-link" disabled={busy} onClick={()=>void refreshSources(source.paused?"resume":"pause",active)}>{source.paused?"恢复来源":"暂停来源"}</button>
        <button className="text-link" disabled={busy} onClick={()=>setRemoving(active)}>移除来源</button>
        <button className="text-link" disabled={busy} onClick={()=>void refreshSources()}>检查连接</button>
      </>}
      {removing && <span>仅移除入口，保留图片与标注。
        <button className="text-link" disabled={busy} onClick={()=>void refreshSources("remove",removing)}>确认移除</button>
        <button onClick={()=>setRemoving("")}>取消</button></span>}
    </div>
    {active && !source ? <p role="status">{busy?"正在定位图库…":"此图库来源已移除或不可用，请选择其他目录。"}</p> :
    source && (!source.online || source.paused) ?
      <p role="status">{source.paused?"来源已暂停":"目录离线，请重连后检查连接"}，索引与标注已保留。</p> :
      <GalleryContent source={source} key={active}/>}
  </div>;
}

function GalleryContent({source}:{source?:GallerySource}) {
  const [searchParams] = useSearchParams();
  const q = searchParams.get("q") ?? "";
  const { toast } = useToast();
  const [overview, setOverview] = useState<WallpaperOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const requestSeq = useRef(0);

  const loadOverview = useCallback(async (refresh = false) => {
    const sequence = ++requestSeq.current;
    setLoading(true);
    try {
      const result = await getWallpaperOverview(refresh,undefined,source?.id);
      if (sequence !== requestSeq.current) return;
      setOverview(result);
      setError(result.unreadable ? "有 "+result.unreadable+" 张图片暂时无法读取，已保留已有索引和标注。请关闭占用文件的程序或修复图片后重试。" : "");
    } catch (failure) {
      if (sequence !== requestSeq.current) return;
      const message = getErrorMessage(failure);
      setError(message);
      toast(message, "error");
    } finally {
      if (sequence === requestSeq.current) setLoading(false);
    }
  }, [toast,source?.id]);

  useEffect(() => {
    void loadOverview(false);
  }, [loadOverview]);

  async function refresh() {
    await loadOverview(true);
    setRefreshKey((value) => value + 1);
  }

  return (
    <div>
      <div className="page-head">
        <div>
          <h1 className="page-title">图片库</h1>
          <p className="page-subtitle">
            按作者、日期和合集整理当前目录中的静态图片；可以收藏、标记已看、隐藏、打标签、写备注和批量选择。
          </p>
        </div>
        <div className="page-head-actions">
          {loading && <button className="text-link" onClick={()=>void cancelGalleryScan(source?.id).then(
            r=>toast(r.cancelled?"正在取消扫描":"当前没有可取消的扫描","info")).catch(e=>toast(getErrorMessage(e),"error"))}>取消扫描</button>}
          <DuplicateCheck gallery={source?.id??""}/>
          <Button
            variant="secondary"
            size="sm"
            loading={loading}
            onClick={() => void refresh()}
          >
            <RefreshCw size={14} /> 刷新索引
          </Button>
        </div>
      </div>

      {error ? (
        <div className="inline-error inline-error-large">
          <CircleAlert size={16} />
          <span>{error}</span>
          <Button variant="secondary" size="sm" onClick={() => void refresh()}>
            重试
          </Button>
        </div>
      ) : null}

      {!overview && loading ? (
        <div className="loading-row">
          <Spinner /> 正在读取图片索引…
        </div>
      ) : null}

      {overview ? (
        <div className="wallpaper-scan-note">
          已索引 {formatCount(overview.total_count)} 张图片，{formatCount(overview.collections_count)}{" "}
          个合集，{formatCount(overview.authors_count)} 位作者。收藏、已看和隐藏状态会实时更新，只读扫描，不导入本地作品库。
        </div>
      ) : null}

      {overview ? (
        <WallpaperBrowser
          key={q || "all"}
          mode="library" source={source}
          initialLayout={overview.layout}
          desktop={overview.desktop}
          refreshKey={refreshKey}
          initialFilters={q ? { q, view: "images",collection:searchParams.get("folder")||undefined } : undefined}
        />
      ) : loading ? (
        <div className="loading-row">
          <Spinner /> 正在准备图片库…
        </div>
      ) : null}
    </div>
  );
}
