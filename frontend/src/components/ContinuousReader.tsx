import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { WallpaperImage } from "../types";

// Session only. Store a path, not an array index that may change after a rescan.
const positions = new Map<string,string>();
function workKey(root:string, page:WallpaperImage) {
  return JSON.stringify([root,page.folder,page.work_id]);
}
export function resumePage(root:string, pages:WallpaperImage[], anchor:WallpaperImage) {
  const last=positions.get(workKey(root,anchor));
  const index=pages.findIndex(p=>p.path===last);
  return index>=0 ? index : Math.max(0,pages.findIndex(p=>p.path===anchor.path));
}
export function savePage(root:string, page:WallpaperImage) {
  const key=workKey(root,page);
  positions.delete(key);positions.set(key,page.path);
  if (positions.size>80) positions.delete(positions.keys().next().value!);
}

function Sheet({page,number}:{page:WallpaperImage;number:number}) {
  const [failed,setFailed]=useState(false);
  const [attempt,setAttempt]=useState(0);
  if(failed) return <div className="missing-sheet">第 {number} 页加载失败
    <button className="btn btn-secondary" onClick={()=>{setFailed(false);setAttempt(n=>n+1);}}>重试此页</button>
  </div>;
  return <img src={page.url+(attempt ? (page.url.includes("?")?"&":"?")+"retry="+attempt : "")}
    alt={"第 "+number+" 页"} onError={()=>setFailed(true)} draggable={false}/>;
}

export function ContinuousReader({pages,index,change}:{
  pages:WallpaperImage[];index:number;change:(i:number)=>void;
}) {
  const root = useRef<HTMLDivElement>(null);
  const fromScroll=useRef(-1);
  useLayoutEffect(()=>{
    if (index !== fromScroll.current) {
      const el=root.current!;
      const child=el.children[index] as HTMLElement;
      if(child) el.scrollTop=child.offsetTop;
    }
    fromScroll.current=index;
  },[index]);
  useEffect(()=>{
    const el=root.current!;
    const observer=new ResizeObserver(()=>{
      const child=el.children[fromScroll.current] as HTMLElement;
      if(child) el.scrollTop=child.offsetTop;
    });
    observer.observe(el);
    return ()=>observer.disconnect();
  },[]);
  return <div className="continuous-reader" ref={root} tabIndex={0} aria-label="纵向阅读"
    onScroll={e=>{
      const el=e.currentTarget;
      const center=el.scrollTop+el.clientHeight*.42;
      let lo=0,hi=pages.length-1;
      while(lo<hi) {
        const mid=Math.ceil((lo+hi)/2);
        if((el.children[mid] as HTMLElement).offsetTop<=center) lo=mid;
        else hi=mid-1;
      }
      if(lo!==fromScroll.current){fromScroll.current=lo;change(lo);}
    }}>
    {pages.map((page,i)=><div key={page.path} className="reader-sheet"
      style={{aspectRatio:page.width && page.height ? page.width+"/"+page.height : "3/4"}}>
      {Math.abs(i-index)<=1 && <Sheet page={page} number={i+1}/>}
    </div>)}
  </div>;
}
