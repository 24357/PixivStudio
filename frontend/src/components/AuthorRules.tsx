import {useState,useEffect} from "react";
import {authorRule,type AuthorRule} from "../api";
import {useApp} from "../context/AppContext";
import {useToast} from "../context/ToastContext";
import {getErrorMessage} from "../lib/format";
import {Modal} from "./Modal";

export function AuthorRules({account,author,close}:{account:number;author:number;close:()=>void}){
  const {settings}=useApp();
  const {toast}=useToast();
  const [rule,setRule]=useState<AuthorRule|null>(null);
  const [tags,setTags]=useState("");
  const [preview,setPreview]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  useEffect(()=>{
    authorRule(account,author,"read").then(r=>{
      setRule(r.rule??{enabled:true,ignore:[],skip_ai:!!settings?.auto_download_skip_ai,ugoira:!!settings?.auto_download_include_ugoira});
      setTags(r.rule?.ignore.join("，")??"");
    }).catch(e=>setError(getErrorMessage(e)));
  },[account,author,settings?.auto_download_skip_ai,settings?.auto_download_include_ugoira]);
  async function apply(action:string){
    if(!rule)return;
    setBusy(true);setError("");
    try{
      const res=await authorRule(account,author,action,{...rule,ignore:tags.split(/[,，]/).map(t=>t.trim()).filter(Boolean)});
      if(action==="preview"){
        setPreview("最近动态中该作者 "+res.sample+" 条，符合 "+res.matches.length+" 条。"+
          (res.matches.length?"作品 ID "+res.matches.slice(0,8).join("、"):"")+
          (res.enabled?"":" 自动下载总开关已关闭。"));
      }else{toast(action==="save"?"已保存，仅用于之后的新动态":"已恢复全局规则","success");close();}
    }catch(e){setError(getErrorMessage(e));}
    finally{setBusy(false);}
  }
  return <Modal open onClose={close} ariaLabel="作者下载规则" className="saved-views-modal">
    <div className="modal-head"><h2>作者规则 · {author}</h2><button onClick={close}>关闭</button></div>
    <div className="duplicate-body">
      <p>全局总开关、作者范围与分级仍然有效。仅处理后续新增动态，不补历史作品。</p>
      {rule&&<fieldset disabled={busy} style={{border:"none",padding:0}}>
        <div className="layout-controls">
          {(["enabled","skip_ai","ugoira"] as const).map((key,i)=>
            <label className="check-chip" key={key}><input type="checkbox" checked={rule[key]}
              onChange={()=>{setRule({...rule,[key]:!rule[key]});setPreview("");}}/>
              {["允许下载","跳过 AI","包含动图"][i]}</label>)}
        </div>
        <label>忽略标签，按完整名称匹配，多个用逗号分隔
          <input className="input" aria-label="忽略标签" value={tags} onChange={e=>{setTags(e.target.value);setPreview("");}}/>
        </label>
        <p role="status">{preview}</p>
        <div className="layout-controls"><button className="btn btn-secondary" onClick={()=>apply("preview")}>预览命中</button>
          <button className="btn btn-primary" disabled={!preview} onClick={()=>apply("save")}>保存作者规则</button>
          <button onClick={()=>apply("delete")}>恢复全局规则</button></div>
      </fieldset>}
      {error&&<p role="alert">{error}</p>}
    </div>
  </Modal>;
}
