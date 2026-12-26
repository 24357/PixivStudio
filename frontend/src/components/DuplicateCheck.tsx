import { useState,useRef,useEffect } from "react";
import { compareGallery,type Pair } from "../api";
import { formatBytes,getErrorMessage } from "../lib/format";
import { Modal } from "./Modal";
import { Button } from "./ui";

export function DuplicateCheck({gallery}:{gallery:string}) {
  const [open,setOpen]=useState(false);
  const [busy,setBusy]=useState(false);
  const [pairs,setPairs]=useState<Pair[]>([]);
  const [status,setStatus]=useState("");
  const [similar,setSimilar]=useState(false);
  const [index,setIndex]=useState(0);
  const sequence=useRef(0);
  useEffect(()=>()=>{sequence.current++;},[]);
  const group=pairs.filter(p=>p.exact!==similar);
  const current=group[index];
  function stop(){
    sequence.current++;
    setBusy(false);
    setStatus("已停止，保留当前结果");
  }
  async function scan(){
    const id=++sequence.current;
    setBusy(true);setPairs([]);setIndex(0);setStatus("准备读取当前索引…");
    let token="";
    try {
      while(id===sequence.current){
        const result=await compareGallery(gallery,token);
        token=result.token;
        const done=result.offset>=result.total;
        if(id!==sequence.current){
          if(!done) void compareGallery(gallery,token,true).catch(()=>undefined);
          return;
        }
        setPairs(prev=>prev.concat(result.pairs));
        setStatus((done?"检查完成":"正在检查")+" · "+result.offset+" / "+result.total+" · 无法读取 "+result.errors);
        if(done) break;
      }
    }catch(e){if(sequence.current===id)setStatus(getErrorMessage(e));}
    finally{if(sequence.current===id)setBusy(false);}
  }
  function close(){if(busy)stop();setOpen(false);}
  return <>
    <Button variant="secondary" size="sm" onClick={()=>setOpen(true)}>查找重复图</Button>
    <Modal open={open} onClose={close} className="duplicate-dialog" ariaLabel="重复图对比">
      <div className="modal-head"><h2>重复图对比</h2><button onClick={close}>关闭</button></div>
      <div className="duplicate-body">
        <p>只读取此来源已索引的非隐藏、非限制级图片。相似结果需人工确认，忽略仅对本轮生效。不会移动或删除文件。</p>
        <div className="layout-controls">
          <Button variant="primary" size="sm" onClick={busy?stop:scan}>{busy?"停止检查":"开始检查"}</Button>
          <span role="status">{status}</span>
        </div>
        <div className="layout-controls">{[false,true].map(s=>
          <button className="btn btn-secondary btn-sm" key={String(s)} aria-pressed={similar===s}
            onClick={()=>{setSimilar(s);setIndex(0);}}>{s?"相似候选":"文件相同"} · {pairs.filter(p=>p.exact!==s).length}</button>)}</div>
        {current ? <>
          <div className="duplicate-pair">{[current.a,current.b].map(item=>
            <div key={item.path}><img src={item.thumb_url} alt={item.path}/>
              <strong>{item.width} × {item.height} · {formatBytes(item.bytes)}</strong><p>{item.path}</p></div>)}</div>
          <div className="layout-controls">
            <button disabled={!index} onClick={()=>setIndex(index-1)}>上一组</button>
            <span>{index+1} / {group.length}</span>
            <button disabled={index>=group.length-1} onClick={()=>setIndex(index+1)}>下一组</button>
            <button className="text-link" onClick={()=>{setPairs(prev=>prev.filter(p=>p!==current));setIndex(Math.max(0,index-1));}}>忽略此组</button>
          </div>
        </> : <p>当前分组暂无结果</p>}
      </div>
    </Modal>
  </>;
}
