"""Windows SDK IDesktopWallpaper. Resolve device paths on each operation."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager
from uuid import UUID


@contextmanager
def desktop():
    ole=c.OleDLL("ole32")
    ole.CoInitializeEx(None,2)
    ptr=c.c_void_p()
    try:
        clsid=UUID("C2CF3110-460E-4fc1-B9D0-8A1C0C9CC4BD").bytes_le
        iid=UUID("B92B56A9-8B55-4E14-9A89-0199BBB6F93B").bytes_le
        ole.CoCreateInstance(clsid,None,1|4,iid,c.byref(ptr))
        table=c.cast(ptr,c.POINTER(c.POINTER(c.c_void_p))).contents
        def invoke(slot,*types):
            fn=c.WINFUNCTYPE(c.HRESULT,c.c_void_p,*types)(table[slot])
            return lambda *args:fn(ptr,*args)
        def string(slot,typ,value):
            result=c.c_void_p()
            invoke(slot,typ,c.POINTER(c.c_void_p))(value,c.byref(result))
            if not result.value:return ""
            try:return c.wstring_at(result.value)
            finally:c.windll.ole32.CoTaskMemFree(result)
        class Screen:
            @staticmethod
            def devices():
                count=c.c_uint()
                invoke(6,c.POINTER(c.c_uint))(c.byref(count))
                devices=[]
                for n in range(count.value):
                    key=string(5,c.c_uint,n)
                    rect=w.RECT()
                    if not key: continue
                    try:
                        invoke(7,w.LPCWSTR,c.POINTER(w.RECT))(key,c.byref(rect))
                    except OSError:
                        continue
                    if rect.right>rect.left and rect.bottom>rect.top:
                        devices.append(dict(id=key,width=rect.right-rect.left,height=rect.bottom-rect.top))
                return devices
            @staticmethod
            def slideshow():
                state=c.c_uint()
                invoke(17,c.POINTER(c.c_uint))(c.byref(state))
                return bool(state.value & 2)
            @staticmethod
            def current(key):
                return string(4,w.LPCWSTR,key)
            @staticmethod
            def set(key,path):
                if not key or key not in {d["id"] for d in Screen.devices()}:
                    raise OSError("显示器已断开")
                invoke(3,w.LPCWSTR,w.LPCWSTR)(key,path)
        yield Screen()
    finally:
        if ptr.value:c.WINFUNCTYPE(c.c_ulong,c.c_void_p)(table[2])(ptr)
        c.windll.ole32.CoUninitialize()
