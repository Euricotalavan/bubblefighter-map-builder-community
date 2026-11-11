"""One shared image/calibration dialog, opened from Basic objects or3D return."""
import tkinter as tk
from tkinter import ttk,messagebox
from PIL import Image,ImageTk,ImageDraw
import copy,math,base64,io
import map_presentation as mp,native_minimap as nm

class PresentationDialog:
 def __init__(self,editor,tab=0):
  self.ed=editor;self.root=tk.Toplevel(editor.root);self.root.title('地圖圖像｜原生座標校準與空中照片');self.root.geometry('850x650');self.images=[];self.icons=copy.deepcopy(mp.config(editor.scene).get('icons',[]));self.tabs=ttk.Notebook(self.root);self.tabs.pack(fill='both',expand=True);maps=ttk.Frame(self.tabs,padding=8);photo=ttk.Frame(self.tabs,padding=8);self.tabs.add(maps,text='大小地圖／圖示');self.tabs.add(photo,text='清單空中照片');self.tabs.select(tab)
  r=mp.resolve(editor.scene);ttk.Label(maps,text='大地圖PNG尺寸＝MapBound取樣尺寸；小地圖使用正方形世界範圍。\n不改可走邊界；圖示一律以世界X/Z定位。',wraplength=780).pack(anchor='w');ttk.Label(maps,text=f"大圖 {r['big_size']}  範圍 {r['big_bounds']}\n小圖 {r['mini_size']}  範圍 {r['mini_bounds']}").pack(anchor='w',pady=5)
  row=ttk.Frame(maps);row.pack(fill='x');self.kind=tk.StringVar(value='point');ttk.Combobox(row,textvariable=self.kind,values=['red','blue','point'],state='readonly',width=8).pack(side='left');self.label=tk.StringVar(value='點位');self.x=tk.StringVar(value='0');self.z=tk.StringVar(value='0')
  for label,var,width in [('名稱',self.label,12),('世界X',self.x,9),('世界Z',self.z,9)]:ttk.Label(row,text=label).pack(side='left');ttk.Entry(row,textvariable=var,width=width).pack(side='left')
  ttk.Button(row,text='預覽對位十字',command=self.preview).pack(side='left',padx=3);ttk.Button(row,text='新增圖示',command=self.add_icon).pack(side='left');self.list=tk.Listbox(maps,height=4);self.list.pack(fill='x',pady=4);ttk.Button(maps,text='移除此圖示（套用前可取消）',command=self.remove_icon).pack(anchor='w');self.map_image=ttk.Label(maps);self.map_image.pack(expand=True)
  self.photo_image=ttk.Label(photo);self.photo_image.pack(expand=True);cam=mp.config(editor.scene).get('camera',{});self.yaw=tk.StringVar(value=str(cam.get('yaw',-43)));self.elev=tk.StringVar(value=str(cam.get('elevation',50)));row=ttk.Frame(photo);row.pack(fill='x')
  for label,var in [('方位角',self.yaw),('俯角',self.elev)]:ttk.Label(row,text=label).pack(side='left');ttk.Entry(row,textvariable=var,width=10).pack(side='left')
  self.focus=tk.StringVar(value=cam.get('focus','CW1_p00'));ttk.Label(row,text='拍攝焦點').pack(side='left');ttk.Combobox(row,textvariable=self.focus,values=[o['id'] for o in editor.scene['objects'] if not o.get('runtime_role') and o.get('prefab')!='spawn'],width=23).pack(side='left')
  ttk.Button(row,text='由目前工程拍攝／重拍',command=self.capture).pack(side='left',padx=4);ttk.Label(photo,text='使用編輯器真實3D幾何空中機位，不是710截圖。儲存為工程內照片，匯出原生400×210／197×61／284×80三種清單圖。',wraplength=780).pack(anchor='w',pady=6)
  bottom=ttk.Frame(self.root,padding=6);bottom.pack(fill='x');self.status=tk.StringVar(value='圖示與照片都隨工程保存；可復原／重做。不會自動寫入遊戲。');ttk.Label(bottom,textvariable=self.status,wraplength=620).pack(side='left');ttk.Button(bottom,text='套用圖示／投影',command=self.apply).pack(side='right');ttk.Button(bottom,text='關閉',command=self.root.destroy).pack(side='right',padx=3);self.refresh_icons();self.preview();self.restore_photo()
 def restore_photo(self):
  photo=mp.config(self.ed.scene).get('photo')
  if not photo:return
  im=Image.open(io.BytesIO(base64.b64decode(photo['png'])));im.thumbnail((800,450));self._photo=ImageTk.PhotoImage(im);self.photo_image.configure(image=self._photo)
 def refresh_icons(self):
  self.list.delete(0,'end')
  for i in self.icons:self.list.insert('end',f"{i['kind']} {i.get('label','')} X={i['position'][0]} Z={i['position'][1]}")
 def point(self):
  x,z=float(self.x.get()),float(self.z.get())
  if not math.isfinite(x+z):raise ValueError('座標必須是有限數值')
  return x,z
 def preview(self):
  try:
   s=mp.setup(self.ed.scene);s['metadata']['map_presentation']['icons']=copy.deepcopy(self.icons);im=nm.tactical(s,tuple(mp.resolve(s)['big_size']),kind='big');x,z=self.point();u,v=mp.world_to_pixel(s,x,z);draw=ImageDraw.Draw(im);draw.line((u-7,v,u+7,v),fill='white',width=2);draw.line((u,v-7,u,v+7),fill='white',width=2);self._map=ImageTk.PhotoImage(im);self.map_image.configure(image=self._map)
  except Exception as ex:messagebox.showerror('無法預覽',str(ex),parent=self.root)
 def add_icon(self):
  try:self.icons.append(dict(kind=self.kind.get(),label=self.label.get()[:24],position=list(self.point())));self.refresh_icons();self.preview()
  except Exception as ex:messagebox.showerror('圖示無效',str(ex),parent=self.root)
 def remove_icon(self):
  rows=self.list.curselection()
  if rows:self.icons.pop(rows[0]);self.refresh_icons();self.preview()
 def apply(self):
  if self.ed.busy or not self.ed.resolve_pending():return False
  try:
   s=mp.setup(self.ed.scene);s['metadata']['map_presentation']['icons']=copy.deepcopy(self.icons);mp.validate(s);self.ed.native_panel.commit(s);self.status.set('共用投影／圖示已套用，尚未寫遊戲；可復原。');return True
  except Exception as ex:messagebox.showerror('未套用',str(ex),parent=self.root);return False
 def capture(self):
  if self.ed.busy or not self.ed.resolve_pending():return
  try:
   self.ed.busy=True;self.root.configure(cursor='watch');self.root.update_idletasks();s=mp.setup(self.ed.scene);s['metadata']['map_presentation']['icons']=copy.deepcopy(self.icons);s,im=mp.capture(s,float(self.yaw.get()),float(self.elev.get()),self.focus.get());self.ed.busy=False;self.ed.native_panel.commit(s);im.thumbnail((800,450));self._photo=ImageTk.PhotoImage(im);self.photo_image.configure(image=self._photo);self.status.set('空中照片已保存到工程；保存／重開／匯出均沿用此張。場景改動後會要求重拍。')
  except Exception as ex:messagebox.showerror('拍攝失敗，保留原工程',str(ex),parent=self.root)
  finally:self.ed.busy=False;self.root.configure(cursor='')
