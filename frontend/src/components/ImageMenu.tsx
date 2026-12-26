import { useLayoutEffect, useRef } from "react";
import { createPortal } from "react-dom";
import type { WallpaperImage } from "../types";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { Copy, FolderOpen, Star } from "lucide-react";

export type MenuTarget = { item: WallpaperImage; x: number; y: number; trigger: HTMLElement };
export function ImageMenu({ target, close, favorite, root, batch }: {
  batch?:{count:number; apply:(key:"favorite"|"seen")=>void};
  root?:string; target: MenuTarget; close: () => void; favorite: () => void;
}) {
  const menu = useRef<HTMLDivElement>(null);
  const { settings, openFolder } = useApp();
  const { toast } = useToast();
  const dismiss = useRef(close);
  dismiss.current = close;
  const path = (root ?? settings?.library_root ?? "").replace(/[\\/]+$/, "") + "\\" + target.item.path.replaceAll("/", "\\");
  useLayoutEffect(() => {
    const el = menu.current!;
    el.style.left = Math.max(6, Math.min(target.x, innerWidth - el.offsetWidth - 8))+"px";
    el.style.top = Math.max(6, Math.min(target.y, innerHeight - el.offsetHeight - 8))+"px";
    el.querySelector("button")?.focus({preventScroll:true});
    const outside = (e: Event) => {
      if (!el.contains(e.target as Node)) dismiss.current();
    };
    const blur = () => dismiss.current();
    document.addEventListener("pointerdown", outside, true);
    window.addEventListener("blur", blur);
    window.addEventListener("resize", blur);
    return () => {
      document.removeEventListener("pointerdown", outside, true);
      window.removeEventListener("blur", blur);
      window.removeEventListener("resize", blur);
      if (target.trigger.isConnected) target.trigger.focus({preventScroll:true});
    };
  }, [target]);

  return createPortal(<div className="image-menu" ref={menu} role="menu" aria-label="图片操作"
    onKeyDown={e => {
      if (e.nativeEvent.isComposing) return;
      if (["Escape","Tab"].includes(e.key)) {
        e.preventDefault(); e.stopPropagation(); close();
      } else if (["ArrowDown","ArrowUp","Home","End"].includes(e.key)) {
        e.preventDefault();
        const buttons = Array.from(e.currentTarget.querySelectorAll("button"));
        const index = buttons.indexOf(document.activeElement as HTMLButtonElement);
        buttons[e.key === "Home" ? 0 : e.key === "End" ? buttons.length - 1 :
          (index + (e.key === "ArrowDown" ? 1 : -1) + buttons.length) % buttons.length].focus();
      }
    }}>
    {batch && <>
      <button role="menuitem" onClick={()=>{close();batch.apply("favorite")}}>收藏选中 {batch.count} 张</button>
      <button role="menuitem" onClick={()=>{close();batch.apply("seen")}}>选中 {batch.count} 张标为已看</button>
    </>}
    <button role="menuitem" onClick={() => { close(); favorite(); }}><Star size={15}/>{target.item.favorite ? "取消收藏" : "收藏"}</button>
    <button role="menuitem" onClick={async () => {
      close();
      try { await navigator.clipboard.writeText(path); toast("图片路径已复制","success"); }
      catch { toast("无法写入剪贴板，请检查系统权限","error"); }
    }}><Copy size={15}/>复制路径</button>
    <button role="menuitem" onClick={() => {
      close();
      void openFolder(path.slice(0, path.lastIndexOf("\\")+1)).catch(() => undefined);
    }}><FolderOpen size={15}/>打开所在目录</button>
  </div>, document.body);
}
