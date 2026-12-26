import { useRef, useState, type PointerEvent } from "react";

export function useBoxSelect(active: boolean, onSelect: (paths: string[], extend:boolean) => void) {
  const origin = useRef<{x:number;y:number}|null>(null);
  const [box,setBox] = useState<DOMRect | null>(null);
  function rect(e:PointerEvent) {
    const {x,y}=origin.current!;
    return new DOMRect(Math.min(x,e.clientX),Math.min(y,e.clientY),Math.abs(x-e.clientX),Math.abs(y-e.clientY));
  }
  function cancel(){origin.current=null;setBox(null);}
  const handlers = {
    onPointerDown(e:PointerEvent<HTMLDivElement>) {
      if (!active || e.button!==0 || (e.target as HTMLElement).closest("button,input,a")) return;
      e.preventDefault();
      origin.current={x:e.clientX,y:e.clientY};
      e.currentTarget.setPointerCapture(e.pointerId);
    },
    onPointerMove(e:PointerEvent<HTMLDivElement>) {
      if (origin.current) setBox(rect(e));
    },
    onPointerUp(e:PointerEvent<HTMLDivElement>) {
      if (!origin.current) return;
      const area = rect(e);
      cancel();
      if (area.width<4 || area.height<4) return;
      const hits = Array.from(e.currentTarget.querySelectorAll<HTMLElement>("[data-image-path]")).filter(el=>{
        const r=el.getBoundingClientRect();
        return r.left<area.right && r.right>area.left && r.top<area.bottom && r.bottom>area.top;
      });
      onSelect(hits.map(el=>el.dataset.imagePath!),e.ctrlKey);
    },
    onPointerCancel:cancel,
    onLostPointerCapture:cancel,
  };
  return {handlers,box};
}
