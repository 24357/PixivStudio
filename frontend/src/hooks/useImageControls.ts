import { useEffect, useRef, useState, type PointerEvent, type WheelEvent } from "react";

const fit = { x:0, y:0, scale:1 };
export function useImageControls(path: string) {
  const image = useRef<HTMLImageElement>(null);
  const layer = useRef<HTMLDivElement>(null);
  const drag = useRef<{x:number;y:number}|null>(null);
  const [transform,setTransform] = useState(fit);
  const [info,setInfo] = useState(false);
  const [notice,setNotice] = useState("");
  useEffect(() => { setTransform(fit); setNotice(""); drag.current=null; },[path]);
  useEffect(() => {
    const timer = window.setTimeout(()=>setNotice(""),2500);
    return ()=>window.clearTimeout(timer);
  },[notice]);

  function actualSize(){
    const img=image.current;
    if (img?.naturalWidth && img.clientWidth)
      setTransform({...fit,scale:img.naturalWidth/img.clientWidth});
  }
  function wheel(event:WheelEvent) {
    const img=image.current;
    if (!img) return;
    const rect=img.getBoundingClientRect();
    const scale=Math.min(48,Math.max(.25,transform.scale*Math.exp(-event.deltaY*.0018)));
    const delta=1-scale/transform.scale;
    setTransform({scale,x:transform.x+(event.clientX-rect.left-rect.width/2)*delta,
      y:transform.y+(event.clientY-rect.top-rect.height/2)*delta});
  }
  async function fullscreen() {
    try {
      if(document.fullscreenElement) await document.exitFullscreen();
      else await layer.current?.requestFullscreen();
    } catch { setNotice("此窗口暂不支持全屏"); }
  }
  async function copy() {
    const img=image.current;
    if(!img?.naturalWidth) {setNotice("请等待图片载入");return;}
    try {
      if(img.naturalWidth*img.naturalHeight>40000000) throw Error();
      const canvas=document.createElement("canvas");
      canvas.width=img.naturalWidth;canvas.height=img.naturalHeight;
      canvas.getContext("2d")!.drawImage(img,0,0);
      const png=new Promise<Blob>((resolve,reject)=>canvas.toBlob(b=>b ? resolve(b) : reject(Error()),"image/png"));
      await navigator.clipboard.write([new ClipboardItem({"image/png":png})]);
      setNotice("已复制图片");
    } catch {setNotice("复制失败，图片过大或系统未授权剪贴板");}
  }
  const events = {
    onWheel:wheel,
    onDoubleClick:fullscreen,
    onPointerDown(e:PointerEvent<HTMLImageElement>){
      if(e.button!==0)return;
      e.currentTarget.setPointerCapture(e.pointerId);
      drag.current={x:e.clientX-transform.x,y:e.clientY-transform.y};
    },
    onPointerMove(e:PointerEvent<HTMLImageElement>){
      if(!drag.current)return;
      setTransform({...transform,x:e.clientX-drag.current.x,y:e.clientY-drag.current.y});
    },
    onPointerUp(){drag.current=null;},
    onLostPointerCapture(){drag.current=null;},
  };
  const style={transform:"translate("+transform.x+"px,"+transform.y+"px) scale("+transform.scale+")",cursor:"grab",touchAction:"none"};
  return {image,layer,events,style,actualSize,fullscreen,copy,info,notice,
    toggleInfo:()=>setInfo(v=>!v),reset:()=>setTransform(fit)};
}
