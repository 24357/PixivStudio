import { useEffect, useRef, useState } from "react";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { submitSelection } from "../lib/submission";
import { Button } from "./ui";

const BATCH_LIMIT = 100;

type Props = {
  ids: Set<number>;
  visible: { id: number }[];
  busy: boolean;
  setBusy: (value: boolean) => void;
  setSelection: (ids: Set<number>) => void;
  close: () => void;
};

export function BatchDownloadBar({ ids, visible, busy, setBusy, setSelection, close }: Props) {
  const { requestBatchDownload } = useApp();
  const { toast } = useToast();
  const [progress, setProgress] = useState("");
  const [failures, setFailures] = useState<Map<number, string>>(new Map());
  const [notice, setNotice] = useState("");
  const active = useRef(false);
  const running = useRef(false);
  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);

  const hidden = ids.size - visible.filter(item => ids.has(item.id)).length;
  const batches = Math.ceil(ids.size / BATCH_LIMIT);
  const errors = [...failures].filter(([id]) => ids.has(id));

  async function submit() {
    if (!ids.size || busy || running.current) return;
    running.current = true;
    setBusy(true);
    setFailures(new Map());
    setNotice("");
    const queue = [...ids];
    const {remaining,failed,submitted,skipped,stopped}=await submitSelection(queue,requestBatchDownload,
      text=>{if(active.current)setProgress(text);});
    running.current=false;
    if(active.current)setBusy(false);
    const summary = "已加入 " + submitted + " 项，跳过 " + skipped + " 项";
    if (!active.current) {
      toast(summary + (remaining.size ? "，尚有 " + remaining.size + " 项未确认，请查看队列" : ""), "info");
      return;
    }
    if (!remaining.size) {
      toast(summary, "success");
      close();
      return;
    }
    setSelection(remaining);
    setFailures(failed);
    setNotice(summary + "。已保留未成功的作品。" + stopped);
  }

  return (
    <div className="selection-bar batch-download">
      <div className="batch-summary" role="status">
        <strong>已选 {ids.size} 项</strong>
        {hidden > 0 && <span> · 含筛选隐藏的 {hidden} 项</span>}
        {batches > 1 && !busy && <span> · 每批最多 100 项</span>}
        {busy && <span> · {progress}</span>}
        {!busy && notice && <div className="batch-notice">{notice}</div>}
        {!busy && errors.length > 0 && (
          <details>
            <summary>查看 {errors.length} 项失败原因</summary>
            <ul>{errors.map(([id, reason]) => <li key={id}>作品 {id} · {reason}</li>)}</ul>
          </details>
        )}
      </div>
      <div className="selection-bar-actions">
        {hidden > 0 && <Button variant="ghost" size="sm" disabled={busy}
          onClick={() => setSelection(new Set(visible.filter(item => ids.has(item.id)).map(item => item.id)))}>
          只保留可见项
        </Button>}
        <Button variant="ghost" size="sm" disabled={busy} onClick={close}>取消</Button>
        <Button variant="primary" size="sm" loading={busy} disabled={!ids.size || busy} onClick={submit}>
          {batches > 1 ? "分 " + batches + " 批加入队列" : notice ? "重试选中项" : "下载选中"}
        </Button>
      </div>
    </div>
  );
}
