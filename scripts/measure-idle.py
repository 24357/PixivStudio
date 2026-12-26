"""Normal startup without CDP. No user storage or real user content."""
import sys,tempfile,psutil,subprocess,json,os,time,win32gui,win32con,hashlib,requests,re
from pathlib import Path
from importlib import import_module

label=sys.argv[1] if len(sys.argv)>1 else ""
assert not label or re.fullmatch("[a-zA-Z0-9-]+",label)
native=import_module("verify-native")
ROOT=native.ROOT
exe=ROOT/'dist/PixivStudio.exe'
assert not any(p.info['name']=='PixivStudio.exe' for p in psutil.process_iter(['name']))
with tempfile.TemporaryDirectory(dir=ROOT/'build',ignore_cleanup_errors=True) as tmp:
    profile=native.prepare(Path(tmp),0)
    proc=psutil.Popen([str(exe)],env=dict(os.environ,PIXIVSTUDIO_DATA_DIR=str(profile)),cwd=exe.parent,creationflags=subprocess.CREATE_NO_WINDOW)
    result=dict(sha256=hashlib.sha256(exe.read_bytes()).hexdigest())
    try:
        log=profile/'logs/app.log'
        for _ in range(200):
            if native.windows(proc) and log.exists():
                match=re.search(r'Local UI is available at (http://127.0.0.1:\d+/)',log.read_text('utf-8'))
                if match:break
            time.sleep(.1)
        else:raise TimeoutError("no window")
        client=requests.Session()
        client.trust_env=False
        assert client.get(match[1]+"api/v1/system/health",timeout=4).json()['version']=='1.0.0'
        for delay,key in [(10,'10s'),(20,'30s')]:
            time.sleep(delay)
            info=native.memory(proc)
            info['uss_mib']=round(sum(p.memory_full_info().uss for p in native.processes(proc))/1048576,1)
            result[key]=info
            print(key,info,flush=True)
        (ROOT/"build"/("native-idle"+("-"+label if label else "")+".json")).write_text(json.dumps(result,indent=2),'utf8')
    finally:
        for hwnd in native.windows(proc):win32gui.PostMessage(hwnd,win32con.WM_CLOSE,0,0)
        proc.wait(15)
