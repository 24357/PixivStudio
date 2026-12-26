import { pendingDownloads,type batchDownload } from "../api";
import { getErrorMessage } from "./format";

let running=false;
export const submitting=()=>running;
export async function submitSelection(ids:number[], send:typeof batchDownload, report:(text:string)=>void,resume=false) {
  const remaining=new Set(ids);
  const failed=new Map<number,string>();
  let submitted=0,skipped=0,stopped="";
  if(running) return {remaining,failed,submitted,skipped,stopped:"已有批次在提交，请稍后再试"};
  running=true;
  try {
    if(!resume) await pendingDownloads("stage",ids);
    for(let i=0;i<ids.length;i+=100){
      report("正在提交第 "+(i/100+1)+" / "+Math.ceil(ids.length/100)+" 批，可切换页面");
      const chunk=ids.slice(i,i+100);
      const result=await send(chunk);
      submitted+=result.submitted;
      skipped+=result.skipped;
      const byId=new Map(result.results.map(r=>[r.work_id,r]));
      for(const id of chunk){
        const item=byId.get(id);
        if(item?.ok) remaining.delete(id);
        else {
          const message=item?.error||"未确认提交结果";
          failed.set(id,message);
          if(/429|连接中断/.test(message))stopped=message;
        }
      }
      if(stopped) break;
    }
  } catch(error){stopped="提交中断，"+getErrorMessage(error);}
  finally {running=false;window.dispatchEvent(new Event("submission-end"));}
  return {remaining,failed,submitted,skipped,stopped};
}
