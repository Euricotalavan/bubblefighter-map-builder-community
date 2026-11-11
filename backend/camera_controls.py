"""Session-only orthographic view-centre navigation; no project/game changes."""
import math
class Navigation:
 KEYS={'w','a','s','d','q','e','shift_l','shift_r'}
 def __init__(self):self.offset=[0.,0.,0.];self.keys=set()
 def reset(self):self.offset=[0.,0.,0.];self.keys.clear()
 def advance(self,yaw,dt,speed=300.,elevation=None):
  if not math.isfinite(dt) or not math.isfinite(speed) or speed<=0:return False
  dt=max(0.,min(.1,dt));x=int('d' in self.keys)-int('a' in self.keys);z=int('w' in self.keys)-int('s' in self.keys);y=int('e' in self.keys)-int('q' in self.keys)
  length=math.sqrt(x*x+y*y+z*z)
  if not length or not dt:return False
  step=speed*dt/length*(4 if {'shift_l','shift_r'} & self.keys else 1)
  c,s=math.cos(yaw),math.sin(yaw);ce=1 if elevation is None else math.cos(elevation);se=0 if elevation is None else math.sin(elevation);delta=[c*x-s*z*ce,y-z*se,-s*x-c*z*ce]
  self.offset=[a+b*step for a,b in zip(self.offset,delta)];return True

# Windows physical movement keys only. No hook, no background capture, no text logging.
VK_KEYS={87:'w',65:'a',83:'s',68:'d',81:'q',69:'e',16:'shift_l',160:'shift_l',161:'shift_r'}
def event_key(event):
 key=str(getattr(event,'keysym','')).lower()
 if key in Navigation.KEYS:return key
 return VK_KEYS.get(getattr(event,'keycode',None))

class PhysicalKeyboard:
 def __init__(self):
  self.api=None;self.ime=None;self.ime_saved=None
  try:
   import sys,ctypes as c
   if sys.platform!='win32':return
   self.c=c;self.api=c.WinDLL('user32',use_last_error=True)
   self.api.GetAsyncKeyState.argtypes=[c.c_int];self.api.GetAsyncKeyState.restype=c.c_short
   self.api.GetFocus.argtypes=[];self.api.GetFocus.restype=c.c_void_p
   self.ime=c.WinDLL('imm32',use_last_error=True);self.ime.ImmAssociateContext.argtypes=[c.c_void_p,c.c_void_p];self.ime.ImmAssociateContext.restype=c.c_void_p
   self.api.GetForegroundWindow.argtypes=[];self.api.GetForegroundWindow.restype=c.c_void_p
   self.api.GetWindowThreadProcessId.argtypes=[c.c_void_p,c.POINTER(c.c_ulong)];self.api.GetWindowThreadProcessId.restype=c.c_ulong
  except (OSError,AttributeError):self.api=None
 def snapshot(self):
  if self.api is None:return None
  import os
  pid=self.c.c_ulong();window=self.api.GetForegroundWindow();self.api.GetWindowThreadProcessId(window,self.c.byref(pid))
  if pid.value!=os.getpid():return set()
  down=lambda key:bool(self.api.GetAsyncKeyState(key)&0x8000)
  if down(17) or down(18):return set() # CTRL/ALT shortcuts must not move the view
  return {name for vk,name in VK_KEYS.items() if down(vk)}

 def suspend_ime(self,canvas_hwnd):
  if self.api is None or self.ime is None or self.ime_saved is not None:return
  import os
  hwnd=self.api.GetFocus() or canvas_hwnd;pid=self.c.c_ulong();self.api.GetWindowThreadProcessId(hwnd,self.c.byref(pid))
  if pid.value!=os.getpid():return
  previous=self.ime.ImmAssociateContext(hwnd,None);self.ime_saved=(hwnd,previous)
 def restore_ime(self):
  if self.ime_saved is None:return
  hwnd,context=self.ime_saved;self.ime_saved=None;self.ime.ImmAssociateContext(hwnd,context)
