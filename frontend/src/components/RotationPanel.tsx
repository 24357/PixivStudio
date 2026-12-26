import {useEffect,useState} from "react";
import {rotation,localImageUrl,getSavedViews,type RotationStatus} from "../api";
import type {WallpaperSavedView,WallpaperDesktop} from "../types";
import {getErrorMessage} from "../lib/format";
import {Button} from "./ui";

export function RotationPanel({desktop}:{desktop:WallpaperDesktop}){
  const [views,setViews]=useState<WallpaperSavedView[]>([]);
  const [state,setState]=useState<RotationStatus|null>(null);
  const [view,setView]=useState(0);
  const [sources,setSources]=useState<Record<string,number>|null>(null);
  const [previews,setPreviews]=useState<Record<string,string>>({});
  const [guard,setGuard]=useState<boolean|null>(null);
  const overrides=sources??state?.sources??{};
  const [interval,setMinutes]=useState(15);
  const [styles,setStyles]=useState<Record<string,string>|null>(null);
  const [restoreExit,setRestoreExit]=useState<boolean|null>(null);
  const devices=state?.devices??[];
  const selections=styles??state?.styles??{};
  const modes=Object.fromEntries(devices.map(m=>[m.id,selections[m.id] ??
    (Object.keys(selections).length?"off":"fill")]));
  const chosen=devices.filter(m=>modes[m.id]!=="off");
  const restore=restoreExit??state?.restore_exit??true;
  const [randomize,setRandom]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [preview,setPreview]=useState("");
  const topology=JSON.stringify(devices.map(m=>[m.id,m.width,m.height]));
  useEffect(()=>{setPreview("");},[topology]);
  useEffect(()=>{
    let alive=true;
    const sync=()=>rotation().then(r=>{if(alive)setState(r);}).catch(e=>{if(alive)setError(getErrorMessage(e));});
    void sync();
    void getSavedViews().then(r=>{if(alive)setViews(r.views);}).catch(e=>setError(getErrorMessage(e)));
    const timer=setInterval(sync,10000);
    return ()=>{alive=false;clearInterval(timer);};
  },[]);
  async function act(action:string){
    setBusy(true);setError("");
    try{
      const next=await rotation(action,action==="preview" ? {view,interval,randomize,restore_exit:restore,
        session_guard:guard??state?.session_guard??true,
        sources:Object.fromEntries(chosen.filter(m=>overrides[m.id]!=null).map(m=>[m.id,overrides[m.id]])),
        styles:Object.fromEntries(chosen.map(m=>[m.id,modes[m.id]]))} : {});
      setState(prev=>({...next,devices:next.devices??prev?.devices}));setPreviews(next.previews??{});setPreview(next.preview??"");
    }catch(e){setError(getErrorMessage(e));void rotation().then(setState).catch(()=>undefined);}
    finally{setBusy(false);}
  }
  return <details className="card rotation-panel" open={!!state?.restore}>
    <summary>桌面壁纸轮换 {state?.restore ? state.paused?"· 已暂停":"· 轮换中" : ""}</summary>
    <p>仅使用下载目录中可见的非限制级图片。请先为所选屏幕设置可恢复的静态壁纸。使用幻灯片或无法确定原背景时不会启动。</p>
    {state?.restore && <div className="layout-controls">
      <Button variant="secondary" disabled={busy} onClick={()=>act(state.presenting?"end_present":"present")}>
        {state.presenting?"结束演示模式":"演示模式"}</Button>
      <span>演示或锁定时，轮换中的屏幕改用纯色背景。解除后需手动继续。</span>
    </div>}
    {!state?.restore && <>
      <fieldset disabled={busy} className="layout-controls" onChange={()=>setPreview("")}>
        <select className="select" aria-label="轮换范围" value={view} onChange={e=>setView(Number(e.target.value))}>
          <option value={0}>本地收藏</option>{views.map(v=><option key={v.id} value={v.id}>{v.name}</option>)}
        </select>
        <select className="select" aria-label="轮换顺序" value={randomize?"random":"ordered"} onChange={e=>setRandom(e.target.value==="random")}>
          <option value="ordered">顺序</option><option value="random">随机</option>
        </select>
        {devices.map((m,i)=><div key={m.id}>屏幕 {i+1} · {m.width}×{m.height}
          <select className="select" aria-label={"屏幕 "+(i+1)+" 适配"} value={modes[m.id]}
            onChange={e=>setStyles({...modes,[m.id]:e.target.value})}>
            <option value="fill">填充裁切</option><option value="fit">完整显示</option><option value="off">不轮换</option>
          </select>
          <select className="select" aria-label={"屏幕 "+(i+1)+" 来源"} disabled={modes[m.id]==="off"}
            value={overrides[m.id]??""} onChange={e=>{
              const next={...overrides};
              if(e.target.value==="")delete next[m.id];else next[m.id]=Number(e.target.value);
              setSources(next);
            }}>
            <option value="">跟随轮换范围</option><option value={0}>本地收藏</option>
            {views.map(v=><option key={v.id} value={v.id}>{v.name}</option>)}
            {!!overrides[m.id]&&!views.some(v=>v.id===overrides[m.id])&&<option value={overrides[m.id]}>合集不可用，请重选</option>}
          </select></div>)}
        {state?.session_ready?<label><input type="checkbox" checked={guard??state.session_guard??true}
          onChange={e=>setGuard(e.target.checked)}/>Windows 锁定时暂停并切换受管桌面为纯色，解锁后手动继续</label>
          :<span>Windows 锁定监听不可用，可手动进入演示模式。</span>}
        <label><input type="checkbox" checked={restore} onChange={e=>setRestoreExit(e.target.checked)}/>正常退出恢复原背景</label>
        <label>每 <input aria-label="轮换间隔" type="number" min={1} max={1440} value={interval}
          onChange={e=>setMinutes(Number(e.target.value))}/> 分钟</label>
        <Button variant="secondary" disabled={!chosen.length||interval<1||interval>1440||!Number.isInteger(interval)} onClick={()=>act("preview")}>预览轮换</Button>
      </fieldset>
      {preview&&<div className="rotation-preview">
        {chosen.map(m=><img key={m.id} alt="裁切预览" src={localImageUrl(previews[m.id]??preview,720)}
          style={{objectFit:modes[m.id]==="fit"?"contain":"cover",aspectRatio:(m.width||desktop.width)+"/"+(m.height||desktop.height)}}/>)}
        <span>{chosen.length===1?"共 "+state?.count+" 张":"已预览 "+chosen.length+" 块屏幕"}</span>
        <Button variant="primary" disabled={busy} onClick={()=>act("start")}>开始并更改桌面</Button>
      </div>}
    </>}
    {state?.restore && !state.protected && <div className="layout-controls">
      {!!state.count&&<><Button variant="secondary" disabled={busy} onClick={()=>act(state.paused?"start":"pause")}>{state.paused?"继续轮换":"暂停轮换"}</Button>
      {!state.paused&&<button onClick={()=>act("next")} disabled={busy}>立即下一张</button>}</>}
      <Button variant="secondary" disabled={busy} onClick={()=>act("restore")}>停止并恢复原背景</Button>
    </div>}
    {error?<p role="alert">{error}</p>:<p role="status">{state?.message}</p>}
    {!!state?.history.length&&<details><summary>最近轮换记录</summary>{state.history.map(p=><p key={p}>{p}</p>)}</details>}
  </details>;
}
