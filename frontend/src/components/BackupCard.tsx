import {useRef,useState} from "react";
import {saveBackup,restoreBackup,type RestoreSummary} from "../api";
import {getErrorMessage} from "../lib/format";
import {Button} from "./ui";

export function BackupCard(){
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState("");
  const [summary,setSummary]=useState<RestoreSummary|null>(null);
  const [done,setDone]=useState(false);
  const text=useRef("");
  async function run(fn:()=>Promise<void>){
    setBusy(true);setMessage("");
    try{await fn();}catch(e){setMessage(getErrorMessage(e));}finally{setBusy(false);}
  }
  async function read(file:File){
    setSummary(null);
    if(file.size>64*1024*1024)throw Error("备份超过 64 MB，无法载入");
    text.current=await file.text();
    setSummary(await restoreBackup(text.current,{}));
  }
  return <section className="card settings-card" data-settings-category="system">
    <div className="card-head"><div><h2>本机备份与恢复</h2>
      <p>包含标注、视图、规则、任务记录和常用偏好。原图请单独备份。不包含登录凭据、代理地址或 PIN。</p>
    </div></div>
    <div className="form-row"><div className="form-label"><label>元数据备份</label>
      <span>文件含路径和个人偏好，请妥善保存。只导入可信的本机备份。</span></div>
      <div className="form-control">
        <Button variant="secondary" disabled={busy} onClick={()=>run(async()=>{
          const r=await saveBackup();setMessage(r.path?"已保存到 "+r.path:"已取消");
        })}>导出备份</Button>
        <label>选择备份进行预览 <input type="file" accept=".json" aria-label="选择备份" disabled={busy||done}
          onChange={e=>{const file=e.target.files?.[0];e.target.value="";if(file)void run(()=>read(file));}}/></label>
        <p role="status" style={{overflowWrap:"anywhere"}}>{message}</p>
        {done && <button className="text-link" onClick={()=>location.reload()}>重新载入界面</button>}
      </div></div>
    {summary&&<div className="restore-summary">
      <h3>恢复预览</h3><p>请先对目标图库刷新索引。只补齐空白标注，保留本机冲突记录，常用偏好会被备份值替换。任务仅作为历史记录。</p>
      {summary.roots.map(root=><label key={root}>{root} →
        <select className="select" value={summary.targets[root]} disabled={busy} onChange={e=>{
          const next={...summary.targets,[root]:e.target.value};
          void run(async()=>setSummary(await restoreBackup(text.current,next)));
        }}><option value="">跳过</option>{summary.destinations.map(d=><option key={d}>{d}</option>)}</select>
      </label>)}
      <p>可恢复 {summary.changes} 张 · 标注冲突 {summary.conflicts} 张 · 无映射或未索引 {summary.missing} 张</p>
      <p>新增视图 {summary.views} 个 · 任务 {summary.jobs} 项 · 规则或布局 {summary.rules} 组 · 其他重复记录 {summary.skipped} 项</p>
      <div className="layout-controls"><Button variant="primary" disabled={busy} onClick={()=>run(async()=>{
        await restoreBackup(text.current,summary.targets,true);
        setSummary(null);text.current="";setDone(true);setMessage("恢复完成，请重新载入界面。");
      })}>确认恢复</Button>
      <button disabled={busy} onClick={()=>{text.current="";setSummary(null);}}>取消</button></div>
    </div>}
  </section>;
}
