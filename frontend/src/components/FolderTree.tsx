import {useEffect,useState} from "react";
import {indexFolders} from "../api";
type Branch={children: Map<string,Branch>;folder?:string};
function Nodes({node,selected,onChoose}:{node:Branch;selected:string;onChoose:(s:string)=>void}){
  const [limit,setLimit]=useState(50);
  return <>{Array.from(node.children).slice(0,limit).map(([name,child])=>{
    const control=child.folder && <button aria-pressed={selected===child.folder} title={child.folder}
      onClick={()=>onChoose(child.folder!)}>{name==="."?"根目录图片":name}</button>;
    return child.children.size?<details key={name}><summary>{name}</summary>
      {control}<Nodes node={child} selected={selected} onChoose={onChoose}/></details>:<div key={name}>{control}</div>
  })}{node.children.size>limit&&<button onClick={()=>setLimit(limit+50)}>显示更多文件夹</button>}</>
}
export function FolderTree({source,revision,selected,onChoose}:{source:string;revision:number;selected:string;onChoose:(s:string)=>void}){
  const [open,setOpen]=useState(false);
  const [tree,setTree]=useState<Branch>();
  const [error,setError]=useState(false);
  useEffect(()=>{
    if(!open)return;
    let active=true;
    setError(false);setTree(undefined);
    indexFolders(source).then(paths=>{
      if(!active)return;
      const root:Branch={children:new Map()};
      for(const path of paths){
        let at=root;
        for(const name of path.split("/")){
          if(!at.children.has(name))at.children.set(name,{children:new Map()});
          at=at.children.get(name)!;
        }
        at.folder=path;
      }
      setTree(root);
    }).catch(()=>{if(active)setError(true)});
    return ()=>{active=false};
  },[source,revision,open]);
  return <details className="folder-tree" onToggle={e=>setOpen(e.currentTarget.open)}>
    <summary>文件夹</summary>
    <button onClick={()=>onChoose("")}>全部文件夹</button>
    {open&&(error?"读取失败，重新展开重试":tree?<Nodes node={tree} selected={selected} onChoose={onChoose}/>:"读取中…")}
  </details>
}