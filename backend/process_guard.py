"""Read-only installation guard scoped to the selected game directory.

Never stop or modify a game process. Unknown identities fail closed. The same
guard is used by prepare_install and commit_job (including rollback).
"""
from pathlib import Path
import os

GAME='bubblefighter.exe'

def canonical_folder(value):
    value=os.fspath(value)
    if value.startswith('\\\\?\\UNC\\'):value='\\\\'+value[8:]
    elif value.startswith('\\\\?\\'):value=value[4:]
    return os.path.normcase(str(Path(value).expanduser().resolve()))

def game_processes():
    if os.name!='nt':raise ValueError('無法確認 Windows 遊戲程序，未安裝／還原')
    import ctypes
    from ctypes import wintypes as w
    class Entry(ctypes.Structure):
        _fields_=[('dwSize',w.DWORD),('cntUsage',w.DWORD),('th32ProcessID',w.DWORD),('th32DefaultHeapID',ctypes.c_size_t),('th32ModuleID',w.DWORD),('cntThreads',w.DWORD),('th32ParentProcessID',w.DWORD),('pcPriClassBase',w.LONG),('dwFlags',w.DWORD),('szExeFile',w.WCHAR*260)]
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD];k.CreateToolhelp32Snapshot.restype=w.HANDLE
    k.Process32FirstW.argtypes=[w.HANDLE,ctypes.POINTER(Entry)];k.Process32FirstW.restype=w.BOOL
    k.Process32NextW.argtypes=[w.HANDLE,ctypes.POINTER(Entry)];k.Process32NextW.restype=w.BOOL
    k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
    k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,ctypes.POINTER(w.DWORD)];k.QueryFullProcessImageNameW.restype=w.BOOL
    k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
    snapshot=k.CreateToolhelp32Snapshot(2,0)
    if snapshot==ctypes.c_void_p(-1).value:raise ValueError('無法列出遊戲程序（Windows '+str(ctypes.get_last_error())+'），未安裝／還原')
    result=[]
    try:
        entry=Entry();entry.dwSize=ctypes.sizeof(Entry);okay=k.Process32FirstW(snapshot,ctypes.byref(entry))
        while okay:
            if entry.szExeFile.casefold()==GAME:
                pid=int(entry.th32ProcessID);handle=k.OpenProcess(0x1000,False,pid)
                if not handle:
                    error=ctypes.get_last_error()
                    if error!=87:result.append(dict(pid=pid,path=None,error=error))
                else:
                    try:
                        size=w.DWORD(32768);buffer=ctypes.create_unicode_buffer(size.value)
                        if k.QueryFullProcessImageNameW(handle,0,buffer,ctypes.byref(size)):result.append(dict(pid=pid,path=buffer.value,error=0))
                        else:result.append(dict(pid=pid,path=None,error=ctypes.get_last_error()))
                    finally:k.CloseHandle(handle)
            okay=k.Process32NextW(snapshot,ctypes.byref(entry))
        error=ctypes.get_last_error()
        if error!=18:raise ValueError('遊戲程序列舉未完整完成（Windows '+str(error)+'），未安裝／還原')
    finally:k.CloseHandle(snapshot)
    return result

def ensure_target_stopped(root,records=None):
    target=canonical_folder(root)
    rows=game_processes() if records is None else records
    unknown=[r for r in rows if not r.get('path')]
    if unknown:
        raise ValueError('無法讀取 BubbleFighter.exe 的執行路徑（PID '+', '.join(str(r['pid']) for r in unknown)+'）；為避免修改執行中的單機版，請關閉該程序或以相同權限開啟編輯器')
    blocked=[]
    for row in rows:
        try:
            if canonical_folder(Path(row['path']).parent)==target:blocked.append(row)
        except (OSError,ValueError) as error:raise ValueError('無法核對遊戲程序路徑，未安裝／還原：'+str(error)) from error
    if blocked:
        raise ValueError('請先關閉要安裝的單機版 BubbleFighter（PID '+', '.join(str(r['pid']) for r in blocked)+'）；其他資料夾的線上版不需關閉')
    return rows
