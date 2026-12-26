import {useEffect,useState} from "react";
import {patrol,type PatrolState,checkLibrary,type HealthReport} from "../api";
import {formatBytes,getErrorMessage} from "../lib/format";
import {Button} from "./ui";

export function GalleryHealth(){
  const [report,setReport]=useState<HealthReport|null>(null);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [state,setState]=useState<PatrolState>();
  const [saving,setSaving]=useState(false);
  const [days,setDays]=useState(0);
  const [threshold,setThreshold]=useState(2048);
  const [notice,setNotice]=useState("");
  useEffect(()=>{
    let alive=true;
    let first=true;
    async function load(){
      try{
        const r=await patrol();
        if(!alive||typeof r.days!=="number")return;
        setState(r);
        if(first){first=false;setDays(r.days);setThreshold(r.threshold);setError("");}
        if(r.report)setReport(r.report);
      }catch{if(alive)setError("无法读取巡检计划");}
    }
    void load();
    const timer=setInterval(()=>void load(),5000);
    return ()=>{alive=false;clearInterval(timer)};
  },[]);
  async function save(){
    setSaving(true);
    try{
      const r=await patrol({days,threshold});setState(r);setError("");
      setNotice(days?"已保存，应用运行时按计划只读检查":"已停止自动巡检");
    }catch(e){setError(getErrorMessage(e))}
    finally{setSaving(false)}
  }
  async function inspect(){
    setBusy(true);setError("");setReport(null);
    try{setReport(await checkLibrary());}
    catch(e){setError(getErrorMessage(e));}
    finally{setBusy(false);}
  }
  return <section className="card settings-card" data-settings-category="system">
    <div className="card-head">
      <div><h2>图库健康检查</h2><p>只读核对文件、作品清单与本机索引。大目录可能需要几分钟。每类最多列出 12 个示例。</p></div>
      <Button size="sm" variant="secondary" loading={busy||state?.busy} onClick={inspect}>开始检查图库</Button>
    </div>
    <fieldset className="layout-controls" style={{border:0,padding:0,minWidth:0}} disabled={!state||saving}>
      <label>自动巡检 <select className="select" aria-label="巡检周期" value={days} onChange={e=>{setDays(Number(e.target.value));setNotice("")}}>
        <option value={0}>关闭</option><option value={1}>每天</option><option value={7}>每周</option><option value={30}>每 30 天</option>
      </select></label>
      <label>缓存告警 <input className="input" style={{width:105}} aria-label="缓存告警阈值" type="number" min={1} max={1048576} value={threshold||""}
        onChange={e=>{setThreshold(Number(e.target.value));setNotice("")}}/> MiB</label>
      <Button size="sm" variant="secondary" disabled={!Number.isInteger(threshold)||threshold<1||threshold>1048576} onClick={save}>保存巡检计划</Button>
    </fieldset>
    <p role="status">{!state&&!error?"正在读取巡检计划…":notice} {state?.last?"上次完成 "+new Date(state.last*1000).toLocaleString():""}
      {state?.last&&state.days?" · 下次 "+new Date((state.last+state.days*86400)*1000).toLocaleString():""}</p>
    {state?.error&&<p role="alert">{state.error}</p>}
    {report&&state&&report.cache.bytes>=state.threshold*1048576&&<p role="alert">缓存超过 {state.threshold} MiB，请在缓存管理预览后决定是否清理。不会自动删除。</p>}
    {(busy||state?.busy)&&<p role="status">正在核对文件，未改动原图或索引…</p>}
    {error&&<p role="alert">{error}</p>}
    {report&&<div className="restore-summary">
      <p>缓存 {report.cache.files} 个文件 · {formatBytes(report.cache.bytes)}</p>
      {report.results.map(item=><div key={item.root}><strong>{item.root} · {item.state}</strong>
        {Object.entries(item.groups).map(([label,g])=>
          <details key={label}><summary>{label} · {g.count}</summary>{g.examples.map(path=><div key={path}>{path}</div>)}</details>)}
      </div>)}
    </div>}
  </section>;
}
