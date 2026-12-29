"""Native Windows file selection, no external GUI dependency."""

import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import sys


def choose(title, pattern):
    class OpenFileName(c.Structure):
        _fields_ = [
            ("lStructSize", w.DWORD),
            ("hwndOwner", w.HWND),
            ("hInstance", w.HINSTANCE),
            ("lpstrFilter", w.LPCWSTR),
            ("lpstrCustomFilter", w.LPWSTR),
            ("nMaxCustFilter", w.DWORD),
            ("nFilterIndex", w.DWORD),
            ("lpstrFile", w.LPWSTR),
            ("nMaxFile", w.DWORD),
            ("lpstrFileTitle", w.LPWSTR),
            ("nMaxFileTitle", w.DWORD),
            ("lpstrInitialDir", w.LPCWSTR),
            ("lpstrTitle", w.LPCWSTR),
            ("Flags", w.DWORD),
            ("nFileOffset", w.WORD),
            ("nFileExtension", w.WORD),
            ("lpstrDefExt", w.LPCWSTR),
            ("lCustData", w.LPARAM),
            ("lpfnHook", c.c_void_p),
            ("lpTemplateName", w.LPCWSTR),
            ("pvReserved", c.c_void_p),
            ("dwReserved", w.DWORD),
            ("FlagsEx", w.DWORD),
        ]

    api = c.WinDLL("comdlg32", use_last_error=True)
    buf = c.create_unicode_buffer(32768)
    ofn = OpenFileName()
    ofn.lStructSize = c.sizeof(ofn)
    ofn.lpstrFilter = pattern + "\0" + pattern + "\0\0"
    ofn.lpstrFile = c.cast(buf, w.LPWSTR)
    ofn.nMaxFile = len(buf)
    ofn.lpstrTitle = title
    ofn.Flags = 0x1000 | 0x0800 | 0x0008 | 0x80000
    api.GetOpenFileNameW.argtypes = [c.POINTER(OpenFileName)]
    api.GetOpenFileNameW.restype = w.BOOL
    if api.GetOpenFileNameW(c.byref(ofn)):
        return Path(buf.value)
    err = api.CommDlgExtendedError()
    if err:
        raise OSError("文件选择器错误 " + str(err))
    sys.exit(0)
