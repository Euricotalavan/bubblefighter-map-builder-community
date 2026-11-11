"""Drag original prefabs/textures onto the existing 2-D editor, not the live game."""
import tkinter as tk
import engine as core
from tkinter import ttk,messagebox
from PIL import ImageTk,Image
import native_library as lib

class LibraryPanel:
 def __init__(self,editor,parent):
  self.editor=editor;self.notebook=ttk.Notebook(parent);self.notebook.pack(fill='x');self.basic=ttk.Frame(self.notebook);self.native=ttk.Frame(self.notebook);self.textures=ttk.Frame(self.notebook)
  for page,title in [(self.basic,'基本物件'),(self.native,'原生物件'),(self.textures,'貼圖')]:self.notebook.add(page,text=title)
  ttk.Button(self.basic,text='重生牆／隊伍圖標等 F8',command=lambda:editor.native_panel.show()).pack(fill='x',pady=3)
  self.state={};self.photos={}
  for page,mode in [(self.native,'assets'),(self.textures,'textures')]:
   family=tk.StringVar(value='全部系列');combo=ttk.Combobox(page,textvariable=family,values=['全部系列']+lib.manifest()['families'],state='readonly',width=21);combo.pack(fill='x',pady=3)
   category=tk.StringVar(value='全部類型')
   if mode=='assets':ttk.Combobox(page,textvariable=category,values=['全部類型']+list(lib.manifest()['categories'].values()),state='readonly').pack(fill='x')
   search=tk.StringVar();ttk.Entry(page,textvariable=search).pack(fill='x',pady=3)
   frame=ttk.Frame(page);frame.pack(fill='both',expand=True);tree=ttk.Treeview(frame,show='tree',height=7,selectmode='browse');tree.column('#0',width=230,stretch=True);scroll=ttk.Scrollbar(frame,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');tree.pack(side='left',fill='both',expand=True)
   preview=ttk.Label(page,anchor='center');preview.pack(fill='x');info=ttk.Label(page,wraplength=260,justify='left');info.pack(fill='x',pady=3)
   self.state[mode]=dict(family=family,category=category,search=search,tree=tree,preview=preview,info=info)
   for v in [family,category,search]:v.trace_add('write',lambda *_,m=mode:self.populate(m))
   tree.bind('<<TreeviewSelect>>',lambda event,m=mode:self.select(m));tree.bind('<ButtonPress-1>',lambda event,m=mode:self.down(event,m));tree.bind('<ButtonRelease-1>',lambda event,m=mode:self.up(event,m));tree.bind('<Double-Button-1>',lambda event,m=mode:self.insert(m))
   ttk.Button(page,text='加入中心' if mode=='assets' else '套用到選取積木',command=lambda m=mode:self.insert(m)).pack(fill='x');self.populate(mode)
 def populate(self,mode):
  s=self.state[mode];tree=s['tree'];tree.delete(*tree.get_children());query=s['search'].get().lower();reverse={v:k for k,v in lib.manifest()['categories'].items()}
  for r in lib.manifest()[mode]:
   if s['family'].get()!='全部系列' and r['family']!=s['family'].get():continue
   if mode=='assets' and s['category'].get()!='全部類型' and r['category']!=reverse[s['category'].get()]:continue
   label=r.get('label',r.get('name',''))
   if query and query not in (label+r['family']+str(r.get('source',''))).lower():continue
   tree.insert('','end',iid=r['id'],text=r['family']+'｜'+label)
 def selected(self,mode):
  ids=self.state[mode]['tree'].selection();return ids[0] if ids else None
 def select(self,mode):
  ident=self.selected(mode)
  if not ident:return
  s=self.state[mode]
  if mode=='assets':
   a=lib.asset(ident);tid=a['parts'][0]['texture_id'];text='原始尺寸 X/Y/Z：'+' × '.join(f'{v:.2f}' for v in a['size'])+'\n'+a['source']['map']+' / '+a['source']['mesh']+'\n可調尺寸；預設保持比例。\n'+a.get('source_note','碰撞保留來源；預覽非實測。')
  else:
   a=lib.texture_info(ident);tid=ident;text=a['name']+' · '+str(a['size'])+'\n拖到積木上套用；不改碰撞。'
  shape=lib.ROOT/(ident+'.preview.png')
  image=Image.open(shape).convert('RGBA') if mode=='assets' and shape.exists() else lib.image(tid).copy();image.thumbnail((250,115));self.photos[mode]=ImageTk.PhotoImage(image);s['preview'].configure(image=self.photos[mode]);s['info'].configure(text=text)
 def down(self,event,mode):
  ident=self.state[mode]['tree'].identify_row(event.y);self.drag=(mode,ident,event.x_root,event.y_root)
 def up(self,event,mode):
  if not hasattr(self,'drag'):return
  m,ident,x,y=self.drag;del self.drag
  if not ident or abs(event.x_root-x)+abs(event.y_root-y)<5:return
  e=self.editor;cx=event.x_root-e.canvas.winfo_rootx();cy=event.y_root-e.canvas.winfo_rooty()
  if not (0<=cx<e.canvas.winfo_width() and 0<=cy<e.canvas.winfo_height()):return
  if m=='assets':self.add(ident,*e.world(cx,cy))
  else:
   for item in reversed(e.canvas.find_overlapping(cx-2,cy-2,cx+2,cy+2)):
    tag=next((t[4:] for t in e.canvas.gettags(item) if t.startswith('obj:')),None)
    if tag:e.selected=tag;self.apply_texture(ident);break
 def insert(self,mode):
  ident=self.selected(mode)
  if not ident:return
  if mode=='assets':self.add(ident,*self.editor.center)
  else:self.apply_texture(ident)
 def add(self,aid,x,z):
  e=self.editor
  if e.busy:return
  floor=next(o for o in e.scene['objects'] if o['id']=='floor');top=core.placement_top(e.scene,e.snap_value(x),e.snap_value(z));o=lib.object_for(aid,e.unique('native'),e.snap_value(x),e.snap_value(z),top)
  e.snapshot();e.scene['objects'].append(o);e.selected=o['id'];e.refresh();e.status.set('已加入原生物件（初始1:1／原UV）；右側可改尺寸／保持比例。裝飾不保證可站立。')
 def apply_texture(self,tid):
  e=self.editor;o=e.selected_object()
  if not o or e.busy:return
  if o['prefab'] in ('spawn','reference','native'):e.status.set('貼圖只套用基礎積木；原生多材質物件保留原來UV與貼圖。');return
  e.snapshot();o['texture_id']=tid;e.refresh();e.status.set('已套用原生貼圖；積木碰撞不變。基礎積木以30遊戲單位重複貼圖，非原生整面UV。')
