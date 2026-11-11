"""Fourth library tab. I/O/parsing stays off the Tk thread; source game read-only."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from concurrent.futures import ThreadPoolExecutor
from queue import Queue,Empty
from pathlib import Path
import math,copy,uuid,json
from PIL import ImageTk
import engine as e,native_library as lib,viewport
from map_objects import MapLibrary,seed
class MapPanel:
 def __init__(self,editor,parent,data):
  self.ed=editor;self.data=Path(data);self.backend=None;self.index=seed();self.jobs=ThreadPoolExecutor(max_workers=1,thread_name_prefix='map-source');self.results=Queue();self.rows={};self.layer_rows=[];self.library_root=None;self.ready={};self.fit=tk.BooleanVar(value=True);self.desired_root=editor.path.get();self.last_report=None
  self.source_path=tk.StringVar(value=editor.settings.get('reader_source_root',editor.path.get()))
  ttk.Button(parent,text='線上／單機整圖讀取器…',command=self.reader_dialog).pack(fill='x',pady=3)
  ttk.Label(parent,text='原版地圖→選物件→拖入工程（可縮放）').pack(anchor='w');ttk.Button(parent,text='讀取／刷新素材來源地圖',command=self.refresh_index).pack(fill='x',pady=3)
  ttk.Label(parent,text='地圖：可輸入名稱／key篩選').pack(anchor='w');self.map=tk.StringVar();self.combo=ttk.Combobox(parent,textvariable=self.map,state='normal',width=28);self.combo.pack(fill='x');self.combo.bind('<<ComboboxSelected>>',lambda event:self.map_changed());self.combo.bind('<KeyRelease>',lambda event:self.filter_maps());self.combo.bind('<Return>',lambda event:self.choose_first());self.layer=tk.StringVar();self.layer_combo=ttk.Combobox(parent,textvariable=self.layer,state='readonly');self.layer_combo.pack(fill='x',pady=3);self.layer_combo.bind('<<ComboboxSelected>>',lambda event:self.load_layer())
  ttk.Label(parent,text='物件搜尋：名稱／旗標').pack(anchor='w');self.search=tk.StringVar();ttk.Entry(parent,textvariable=self.search).pack(fill='x');self.search.trace_add('write',lambda *_:self.populate())
  frame=ttk.Frame(parent);frame.pack(fill='both',expand=True);self.tree=ttk.Treeview(frame,show='tree',height=6,selectmode='browse');self.tree.column('#0',width=250);scroll=ttk.Scrollbar(frame,orient='vertical',command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True);self.tree.bind('<<TreeviewSelect>>',lambda event:self.select());self.tree.bind('<ButtonPress-1>',self.down);self.tree.bind('<ButtonRelease-1>',self.up);self.tree.bind('<Double-Button-1>',lambda event:self.insert())
  self.picture=ttk.Label(parent);self.picture.pack();self.info=ttk.Label(parent,wraplength=265,justify='left',text='先確認上方710單機路徑。\n物件名稱／隱藏碰撞網格均列出；\n控制點不是模型。選取可預覽。');self.info.pack(fill='x',pady=3);ttk.Checkbutton(parent,text='超大件等比縮小到主地板內',variable=self.fit).pack(anchor='w');ttk.Button(parent,text='加入中心（或拖到俯視畫面）',command=self.insert).pack(fill='x');self.fill_maps();editor.root.after(80,self.poll)
 def fill_maps(self):
  keys=sorted({r['path'].split('/')[1] for r in self.index['files'] if r['path'].lower().endswith('.wb') and r['path'].count('/')>=2});self.labels={self.index['names'].get(k,k)+' | '+k:k for k in keys};self.combo['values']=list(self.labels)
 def reader_dialog(self):
  win=tk.Toplevel(self.ed.root);win.title('本機線上版／單機版地圖讀取器（來源只讀）');win.geometry('780x510');win.minsize(620,430)
  frame=ttk.Frame(win,padding=16);frame.pack(fill='both',expand=True)
  ttk.Label(frame,text='素材來源：線上／單機客戶端或Packs；不會更動上方的單機安裝目標。',wraplength=700).pack(anchor='w')
  ttk.Entry(frame,textvariable=self.source_path).pack(fill='x',pady=7)
  row=ttk.Frame(frame);row.pack(fill='x');ttk.Button(row,text='選擇資料夾…',command=self.choose_source).pack(side='left');ttk.Button(row,text='掃描實際地圖包',command=self.refresh_index).pack(side='left',padx=8)
  ttk.Label(frame,text='地圖（選項來自實際掃描，不使用單機白名單）：').pack(anchor='w',pady=(16,4))
  maps=ttk.Combobox(frame,textvariable=self.map,state='readonly');maps.pack(fill='x');maps.bind('<<ComboboxSelected>>',lambda event:self.map_changed())
  ttk.Label(frame,text='優先來源圖層／版本（其餘可讀層也會一併開啟）：').pack(anchor='w',pady=(12,4))
  layers=ttk.Combobox(frame,textvariable=self.layer,state='readonly');layers.pack(fill='x')
  ttk.Button(frame,text='整張讀取成獨立新工程（先備份目前工程）',command=self.open_whole_map).pack(fill='x',pady=(20,8))
  ttk.Button(frame,text='查看讀取報告／跳過項目',command=self.show_report).pack(fill='x')
  allow=tk.BooleanVar(value=self.ed.scene.get('allow_placeholder_export',False))
  ttk.Checkbutton(frame,text='我接受報告中的占位貼圖，允許測試匯出',variable=allow,command=lambda:self.ed.scene.__setitem__('allow_placeholder_export',allow.get())).pack(anchor='w',pady=6)
  info=ttk.Label(frame,wraplength=700,text='只讀取本機已下載素材；動畫、傳送、機關及伺服器玩法不會自動轉成可用功能。');info.pack(fill='x',pady=12)
  def sync():
   if not win.winfo_exists():return
   ready=self.backend is not None and self.library_root==self.source_path.get().strip()
   maps['values']=list(self.labels) if ready else [];layers['values']=self.layer_combo['values'] if ready else []
   if not ready:self.map.set('');self.layer.set('')
   allow.set(self.ed.scene.get('allow_placeholder_export',False));info.configure(text=self.info.cget('text') if ready else '請選來源資料夾並掃描實際地圖包。');win.after(150,sync)
  sync()
 def choose_source(self):
  path=filedialog.askdirectory(title='選線上／單機客戶端資料夾，或Packs（只讀）',initialdir=self.source_path.get() or None)
  if not path:return
  try:
   from online_maps import source_root
   root=str(source_root(path));self.source_path.set(root);self.ed.settings['reader_source_root']=root;e.save_json(self.data/'settings.json',self.ed.settings);self.backend=None;self.refresh_index()
  except Exception as error:messagebox.showerror('來源無法讀取',str(error))
 def open_whole_map(self):
  if self.ed.busy:return
  key=self.labels.get(self.map.get())
  if not key:self.info.configure(text='請先選來源及地圖。');return
  label=self.map.get().split(' | ',1)[0];layer=self.layer.get();old=self.ed.scene;job=self.data/'reader-jobs'/uuid.uuid4().hex;job.mkdir(parents=True)
  e.save_json(job/'before-open.bfmap.json',old);self.ed.busy=True;self.info.configure(text='整張唯讀載入中…原工程已備份，不修改來源包。')
  def work():
   from online_maps import whole_map
   scene,report=whole_map(self.ensure(),key,label,layer);e.save_json(job/'imported-map.bfmap.json',scene);e.save_json(job/'IMPORT-REPORT.json',report);return scene,report,str(job)
  self.submit('whole',work,old)
 def show_report(self):
  if self.last_report is None:messagebox.showinfo('讀取報告','尚未整張讀取地圖。');return
  win=tk.Toplevel(self.ed.root);win.title('整圖讀取報告｜靜態場景，不含原版機關／玩法腳本');text=tk.Text(win,wrap='word',width=100,height=30);text.pack(fill='both',expand=True);text.insert('1.0',json.dumps(self.last_report,ensure_ascii=False,indent=2));text.configure(state='disabled')
 def filter_maps(self):
  q=self.map.get().lower();self.combo['values']=[name for name in self.labels if q in name.lower()]
 def choose_first(self):
  values=self.combo['values']
  if self.map.get() not in self.labels and values:self.map.set(values[0])
  self.map_changed()
 def ensure(self):
  root=getattr(self,'_job_root',self.desired_root).strip()
  if not root:raise ValueError('請先在上方選擇710單機版路徑')
  if self.backend is None or self.library_root!=root:self.backend=MapLibrary(root,self.data/'map-cache');self.library_root=root
  return self.backend
 def submit(self,kind,fn,tag=None):
  source_root=self.source_path.get()
  def work():
   self._job_root=source_root
   try:self.results.put((kind,tag,fn(),None))
   except Exception as error:self.results.put((kind,tag,None,str(error)))
  self.jobs.submit(work)
 def close(self):self.jobs.shutdown(wait=False,cancel_futures=True)
 def refresh_index(self):
  self.info.configure(text='唯讀掃描資源目錄中…不改遊戲包。');self.submit('index',lambda:self.ensure().refresh_index())
 def map_changed(self):
  self.ready.clear();key=self.labels.get(self.map.get());self.rows={};self.populate()
  if key:self.submit('layers',lambda:self.ensure().layers(key),key)
 def load_layer(self):
  key=self.labels.get(self.map.get());layer=self.layer.get();self.ready.clear();self.info.configure(text='讀取此圖層的全部網格物件…')
  if key and layer:self.submit('objects',lambda:self.ensure().list_objects(key,layer),(key,layer))
 def populate(self):
  self.tree.delete(*self.tree.get_children());q=self.search.get().lower()
  for i,(name,r) in enumerate(self.rows.items()):
   if not q or q in (name+' '.join(r['flags'])).lower():self.tree.insert('','end',iid=name,text=name+(' [隱藏/碰撞用]' if 'ignoreRender' in r['flags'] else '')+(' [缺模型]' if not r['has_model'] else ''))
 def select(self):
  ids=self.tree.selection()
  if not ids:return
  name=ids[0];key=self.labels.get(self.map.get());layer=self.layer.get();self.info.configure(text=name+'\n旗標：'+','.join(self.rows[name]['flags'])+'\n讀取原尺寸／預覽中；碰撞待遊戲確認。')
  tag=(key,layer,name)
  if tag in self.ready:self.show(self.ready[tag]);return
  self.submit('preview',lambda:self.preview_bundle(key,layer,name),tag)
 def preview_bundle(self,key,layer,name):
  bundle=self.ensure().import_object(key,layer,name);scene=e.default_scene();scene['map_assets']={bundle['aid']:bundle['asset']};scene['map_textures']=bundle['textures'];lib.register_scene_assets(scene);o=lib.object_for(bundle['aid'],'map_preview',0,0,0);scene['objects']=[z for z in scene['objects'] if z['id']=='floor' or z['prefab']=='spawn']+[o];im,frame=viewport.render(scene,260,140,mode='selected',selected=o['id'],show_floor=False);return bundle,im
 def show(self,value):
  bundle,im=value;self.photo=ImageTk.PhotoImage(im);self.picture.configure(image=self.photo);self.info.configure(text=bundle['summary']['name']+'\n原始XYZ '+' × '.join(f'{v:.2f}' for v in bundle['summary']['size'])+'\n可改尺寸／保持比例；UV及來源旗標保留。\n動畫只讀靜態姿勢，碰撞仍待實測。')
 def down(self,event):self.drag=(self.tree.identify_row(event.y),event.x_root,event.y_root)
 def up(self,event):
  if not hasattr(self,'drag'):return
  name,x,y=self.drag;del self.drag
  if not name or abs(event.x_root-x)+abs(event.y_root-y)<5:return
  ed=self.ed;cx=event.x_root-ed.canvas.winfo_rootx();cy=event.y_root-ed.canvas.winfo_rooty()
  if 0<=cx<ed.canvas.winfo_width() and 0<=cy<ed.canvas.winfo_height():self.place(name,*ed.world(cx,cy))
 def insert(self):
  ids=self.tree.selection()
  if ids:self.place(ids[0],*self.ed.center)
 def place(self,name,x,z):
  if self.ed.busy:return
  key=self.labels.get(self.map.get());layer=self.layer.get();tag=(key,layer,name)
  if tag in self.ready:self.add(self.ready[tag][0],x,z)
  else:self.info.configure(text='擷取此物件中；完成後放到指定位置…');self.submit('place',lambda:self.ensure().import_object(key,layer,name),(self.ed.scene,x,z))
 def add(self,bundle,x,z):
  ed=self.ed
  if ed.busy:return
  ed.snapshot();ed.scene.setdefault('map_assets',{})[bundle['aid']]=bundle['asset'];ed.scene.setdefault('map_textures',{}).update(bundle['textures']);lib.register_scene_assets(ed.scene)
  floor=next(o for o in ed.scene['objects'] if o['id']=='floor');top=e.placement_top(ed.scene,ed.snap_value(x),ed.snap_value(z));o=lib.object_for(bundle['aid'],ed.unique('map'),ed.snap_value(x),ed.snap_value(z),top);o['from_map_library']=True;factor=1.
  if self.fit.get():
   factor=min(1.,floor['size'][0]*.85/max(.01,o['size'][0]),floor['size'][2]*.85/max(.01,o['size'][2]));o['size']=[v*factor for v in o['size']];o['position'][1]=top+o['size'][1]/2
   for axis in (0,2):o['position'][axis]=max(floor['position'][axis]-(floor['size'][axis]-o['size'][axis])/2,min(floor['position'][axis]+(floor['size'][axis]-o['size'][axis])/2,o['position'][axis]))
  ed.scene['objects'].append(o);ed.selected=o['id'];ed.refresh();ed.status.set('地圖物件已加入，素材隨工程保存；原生旗標保留。'+(f' 超大件等比縮放{factor:.1%}。' if factor<1 else ''))
 def poll(self):
  try:
   while True:
    kind,tag,value,error=self.results.get_nowait()
    if error:
     if kind=='whole':self.ed.busy=False
     self.info.configure(text='此項未匯入：'+error);self.ed.status.set('地圖物件：'+error);continue
    if kind=='index':self.index=value;self.fill_maps();self.info.configure(text=f'已唯讀更新：{len(self.labels)}張地圖。選地圖及圖層。')
    elif kind=='layers' and tag==self.labels.get(self.map.get()):
     self.layer_rows=value;self.layer_combo['values']=[r['name'] for r in value];self.layer.set(value[0]['name'] if value else '');self.load_layer()
    elif kind=='objects' and tag==(self.labels.get(self.map.get()),self.layer.get()):self.rows={r['name']:r for r in value};self.populate();self.info.configure(text=f'此圖層 {len(value)} 個網格，含隱藏／碰撞網格。\n搜尋物件名稱或旗標；選取預覽、拖入。')
    elif kind=='preview':
     self.ready[tag]=value
     if len(self.ready)>16:self.ready.pop(next(iter(self.ready)))
     if self.tree.selection() and tag==(self.labels.get(self.map.get()),self.layer.get(),self.tree.selection()[0]):self.show(value)
    elif kind=='place':
     project,x,z=tag
     if self.ed.scene is project:self.add(value,x,z)
     else:self.info.configure(text='工程已切換，已取消先前尚未完成的放置。')
    elif kind=='whole':
     self.ed.busy=False;scene,report,job=value
     if self.ed.scene is not tag:self.info.configure(text='工程已切換，未覆蓋目前工程；讀取結果保留於 '+job);continue
     self.ed.snapshot();self.ed.scene=scene;self.ed.filename=None;self.ed.selected='floor';self.ed.reset_visibility();self.ed.refresh();self.ed.fit();self.last_report=report
     self.info.configure(text=f"整圖已開成獨立工程：{report['mesh_objects']}個網格；{report['skipped_count']}項未讀取；{report.get('unresolved_texture_count',0)}項貼圖需確認。請查看報告；出生點及遊戲玩法需另行確認。");self.ed.status.set('來源包未修改；原工程備份／詳細報告：'+job)
  except Empty:pass
  if self.ed.root.winfo_exists():self.ed.root.after(80,self.poll)
