import {useLayoutEffect,useRef,useState} from "react";

// Fixed row pitch in the large grid keeps the scrollbar stable as thumbnails load.
export function useGalleryWindow(count:number,width:number,active:boolean,sides:string){
  const grid=useRef<HTMLDivElement>(null);
  const [range,setRange]=useState({start:0,end:60,top:0,bottom:0});
  useLayoutEffect(()=>{
    const el=grid.current;
    const scroll=el?.closest(".page-scroll");
    if(!active || !el || !scroll)return;
    let frame=0;
    function measure(){
      const cols=Math.max(1,Math.floor((el!.clientWidth-8+16)/(width+16)));
      const pitch=356;
      const top=scroll!.getBoundingClientRect().top-el!.getBoundingClientRect().top;
      const rows=Math.ceil(count/cols);
      const from=Math.min(Math.max(0,rows-1),Math.max(0,Math.floor(top/pitch)-3));
      const to=Math.min(rows,Math.max(from+5,Math.ceil((top+scroll!.clientHeight)/pitch)+3));
      const start=from*cols,end=Math.min(count,to*cols);
      setRange(r=>r.start===start && r.end===end && r.bottom===(rows-to)*pitch && r.top===from*pitch ? r :
        {start,end,top:from*pitch,bottom:(rows-to)*pitch});
    }
    const update=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(measure);};
    const observer=new ResizeObserver(update);
    observer.observe(el);observer.observe(scroll);
    scroll.addEventListener("scroll",update);
    measure();
    return ()=>{cancelAnimationFrame(frame);observer.disconnect();scroll.removeEventListener("scroll",update);};
  },[count,width,active,sides]);
  return {grid,...(active?range:{start:0,end:count,top:0,bottom:0})};
}
