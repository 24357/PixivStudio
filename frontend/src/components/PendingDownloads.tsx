import { useEffect,useState } from "react";
import { pendingDownloads } from "../api";
import { useApp } from "../context/AppContext";
import { submitSelection,submitting } from "../lib/submission";
import { getErrorMessage } from "../lib/format";

export function PendingDownloads(){
  const {requestBatchDownload}=useApp();
  const [pending,setPending]=useState<number[]>([]);
  const [busy,setBusy]=useState(submitting);
  const [status,setStatus]=useState("");
  const [confirm,setConfirm]=useState(false);
  useEffect(()=>{
    let alive=true;
    const load=()=>pendingDownloads().then(r=>{
      if(alive){setPending(r.ids);setBusy(submitting());}
    }).catch(err=>{if(alive)setStatus(getErrorMessage(err));});
    void load();
    window.addEventListener("submission-end",load);
    const timer=setInterval(()=>{if(submitting())void load();},2500);
    return ()=>{alive=false;clearInterval(timer);window.removeEventListener("submission-end",load);};
  },[]);
  async function resume(){
    setBusy(true);
    const result=await submitSelection(pending,requestBatchDownload,setStatus,true);
    setStatus(result.stopped || (result.failed.size ? [...result.failed.values()][0] : "提交已结束"));
    setBusy(false);
  }
  async function discard(){
    try{const result=await pendingDownloads("discard",pending);setPending(result.ids);setStatus("");setConfirm(false);}
    catch(e){setStatus(getErrorMessage(e));}
  }
  if(!pending.length&&!status)return null;
  return <div className="layout-controls pending-downloads">
    <span role="status">{pending.length>0 && "待提交 "+pending.length+" 项 · "}{busy?"正在分批提交":status}</span>
    {pending.length>0&&!busy&&<>
      <button className="text-link" onClick={resume}>继续提交</button>
      <button className="text-link" onClick={()=>setConfirm(true)}>放弃待提交项</button>
      {confirm&&<><span>已下载文件不受影响。</span><button onClick={discard}>确认放弃</button><button onClick={()=>setConfirm(false)}>取消</button></>}
      <details><summary>查看作品 ID</summary>{pending.join("、")}</details>
    </>}
  </div>;
}
