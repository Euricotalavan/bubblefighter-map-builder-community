"""Normal UI assembly authoring and source-backed water-station reconstruction."""
import copy,gzip,json,time,uuid
from tkinter import ttk,messagebox
import tkinter as tk
import assembly_workshop as aw
import engine as e

class WorkshopPanel:
 def __init__(self,editor,data):
  self.editor=editor;self.data=data;self.kit=None;self.selected_ids=[];self.rows=[];self.start=None;self.operations=0;self.forest_edit_group=None;self.forest_baseline=None
  self.series=ttk.Frame(editor.tabs);editor.tabs.add(self.series,text='森林系列')
  self.sections=ttk.Notebook(self.series);self.sections.pack(fill='both',expand=True)
  self.forest_host,self.forest_page=self.scroll_page('地形／院落／橋坡／掩體')
  self.page_host,self.page=self.scroll_page('水站組件／我的組件');editor.root.bind('<F9>',lambda event:self.show())
  self.build_forest_page()
  ttk.Label(self.page,text='水站重建＋可重用組件',font=('Microsoft JhengHei UI',14,'bold')).pack(anchor='w')
  ttk.Label(self.page,text='保留原生各面材質／UV／碰撞／動畫綁定。水中人物、710行為與人類兩小時重建尚未驗證。',wraplength=650).pack(anchor='w')
  row=ttk.Frame(self.page);row.pack(fill='x',pady=5)
  for label,cmd in [('新建水站底圖',self.new_source),('逐項比對來源',self.compare),('完成：套用原生設定',self.finish)]:ttk.Button(row,text=label,command=cmd).pack(side='left',padx=2)
  self.progress=tk.StringVar(value='F9 載入已核對的水站組件；只修改工程，不安裝遊戲。');ttk.Label(self.page,textvariable=self.progress,wraplength=650).pack(anchor='w')
  split=ttk.Panedwindow(self.page,orient='horizontal');split.pack(fill='both',expand=True,pady=5)
  left=ttk.Frame(split);right=ttk.Frame(split);split.add(left,weight=1);split.add(right,weight=1)
  ttk.Label(left,text='來源水站模組（每件獨立加入，不是一次載入整圖）').pack(anchor='w');self.modules=tk.Listbox(left,exportselection=False,height=10);self.modules.pack(fill='both',expand=True);self.modules.bind('<<ListboxSelect>>',self.module_info)
  self.modules.bind('<Return>',lambda event:self.add_source())
  self.info=tk.StringVar(value='');ttk.Label(left,textvariable=self.info,wraplength=310).pack(anchor='w',pady=3);ttk.Button(left,text='加入選取模組（來源座標）',command=self.add_source).pack(fill='x')
  self.artwork=tk.StringVar(value='原圖圖面：完成來源重建後可保留；幾何改動會阻擋過期圖面匯出。');ttk.Label(left,textvariable=self.artwork,wraplength=310).pack(anchor='w',pady=4);ttk.Button(left,text='切換：原圖圖面／自動戰術圖',command=self.toggle_artwork).pack(fill='x')
  ttk.Label(right,text='目前工程：Shift／Ctrl 多選，關聯子件自動補齊').pack(anchor='w');fr=ttk.Frame(right);fr.pack(fill='x');self.filter=tk.StringVar();ttk.Entry(fr,textvariable=self.filter).pack(side='left',fill='x',expand=True);ttk.Button(fr,text='篩選',command=self.refresh_objects).pack(side='left')
  self.objects=tk.Listbox(right,selectmode='extended',exportselection=False,height=9);self.objects.pack(fill='both',expand=True);self.objects.bind('<<ListboxSelect>>',self.pick)
  fr=ttk.Frame(right);fr.pack(fill='x');self.label=tk.StringVar(value='我的水站組件');ttk.Entry(fr,textvariable=self.label).pack(side='left',fill='x',expand=True);ttk.Button(fr,text='保存為組件',command=self.capture).pack(side='left')
  ttk.Label(right,text='我的組件庫（本機工程資料，不碰遊戲）').pack(anchor='w');self.library=tk.Listbox(right,exportselection=False,height=4);self.library.pack(fill='x');self.files=[]
  self.delta=[];row=ttk.Frame(self.page);row.pack(fill='x',pady=3)
  for name in ('位移 X','位移 Y','位移 Z','旋轉 °'):
   ttk.Label(row,text=name).pack(side='left');v=tk.StringVar(value='0');ttk.Entry(row,textvariable=v,width=6).pack(side='left',padx=2);self.delta.append(v)
  row=ttk.Frame(self.page);row.pack(fill='x')
  ttk.Button(row,text='放置我的組件',command=self.stamp).pack(side='left',padx=2);ttk.Button(row,text='整組移動／旋轉所選',command=self.move).pack(side='left',padx=2);ttk.Button(row,text='隔離所選組件',command=self.isolate).pack(side='left',padx=2);ttk.Button(row,text='全部顯示',command=editor.show_all).pack(side='left',padx=2)
  ttk.Button(row,text='取消位移輸入',command=lambda:[v.set('0') for v in self.delta]).pack(side='left',padx=2)
  ttk.Label(self.page,text='位移相對於來源／目前組件；旋轉以第一件為錨點。移動烘焙物件後須在 F8 清除或重烘焙；不會偷偷沿用過期光照。未按套用的欄位不會修改工程。',wraplength=650).pack(anchor='w',pady=4)
  self.refresh_library()
 def show(self):
  try:
   if self.kit is None:
    self.kit=aw.load_kit();self.forest_modules=[m for m in self.kit['modules'] if m.get('family','forest')=='forest'];self.modules.delete(0,'end');[self.modules.insert('end',m['label']+' · '+str(len(m['object_ids']))+'件') for m in self.forest_modules]
   self.editor.tabs.select(self.series);self.sections.select(self.page_host);self.refresh()
  except Exception as ex:messagebox.showerror('工作坊無法載入',str(ex),parent=self.editor.root)
 def commit(self,s,ids=None):
  if self.editor.busy:raise ValueError('其他工作尚在進行')
  if self.editor.native_panel.has_pending_edits():raise ValueError('原生欄位已變動；請先套用／取消欄位再重新操作，拒絕用舊場景覆蓋新修改。')
  if s==self.editor.scene:self.editor.status.set('沒有實際變更；未新增復原交易。');return True
  self.editor.snapshot();self.editor.scene=s
  if ids:self.selected_ids=list(ids);self.editor.selected=self.selected_ids[0]
  self.operations+=1;self.editor.refresh();return True
 def run(self,fn):
  if self.editor.busy:return False
  try:
   if not self.editor.native_panel.resolve_pending():return False
   return fn()
  except Exception as ex:messagebox.showerror('組件操作未提交',str(ex),parent=self.editor.root);return False
 def new_source(self):
  self.show()
  if self.kit is None or not self.editor.confirm_discard('建立水站重建工程'):return
  def action():
   s=aw.start_reconstruction(self.kit)
   if self.commit(s,['floor']):self.editor.filename=None;self.editor.reset_visibility();self.start=time.perf_counter();self.operations=0;self.editor.fit();self.refresh()
  self.run(action)
 def module_info(self,event=None):
  v=self.modules.curselection()
  if v and self.kit:
   m=self.forest_modules[v[0]];self.info.set(m['description']);ids=set(m['object_ids']);self.selected_ids=[o['id'] for o in self.editor.scene['objects'] if o['id'] in ids];self.refresh_objects()
 def add_source(self):
  def action():
   v=self.modules.curselection()
   if not v:raise ValueError('請先選取來源模組')
   m=self.forest_modules[v[0]];self.commit(aw.add_source_module(self.editor.scene,self.kit,m['id']),m['object_ids'])
  self.run(action)
 def add_basic_source(self,key):
  def action():
   if self.kit is None:self.kit=aw.load_kit();self.forest_modules=[m for m in self.kit['modules'] if m.get('family','forest')=='forest'];self.modules.delete(0,'end');[self.modules.insert('end',m['label']+' · '+str(len(m['object_ids']))+'件') for m in self.forest_modules]
   m=next(m for m in self.kit['modules'] if m['id']==key and m['family']=='basic');self.commit(aw.add_source_module(self.editor.scene,self.kit,key),m['object_ids'])
  self.run(action)
 def compare(self):
  self.show()
  if not self.kit:return
  d=aw.source_diff(self.editor.scene,self.kit);messagebox.showinfo('來源逐項比對（不是710實測）',json.dumps(d,ensure_ascii=False,indent=2),parent=self.editor.root)
 def finish(self):
  def action():
   if self.kit is None:raise ValueError('請先按 F9 載入組件')
   s=aw.finalize(self.editor.scene,self.kit)
   if self.commit(s):self.editor.status.set('來源幾何／材質／物件位置一致；原生設定已明確套用。未安裝；水中人物與710效果仍未驗證。')
  self.run(action)
 def toggle_artwork(self):
  def action():
   s=copy.deepcopy(self.editor.scene);a=s.get('native_minimap_artwork')
   if not a:raise ValueError('本工程沒有經雜湊核對的原圖圖面；一般工程仍用自動戰術圖')
   a['enabled']=not a.get('enabled',False);self.commit(s)
  self.run(action)
 def refresh_objects(self):
  chosen=set(self.selected_ids);q=self.filter.get().casefold();self.rows=[o['id'] for o in self.editor.scene['objects'] if q in (o['id']+' '+o.get('source_label','')).casefold()];self.objects.delete(0,'end')
  for i,k in enumerate(self.rows):
   self.objects.insert('end',k)
   if k in chosen:self.objects.selection_set(i)
 def pick(self,event=None):
  self.selected_ids=[self.rows[i] for i in self.objects.curselection()]
  if self.selected_ids:self.editor.selected=self.selected_ids[0];self.editor.load_props();self.editor.draw()
 def refresh_library(self):
  path=self.data/'Assemblies';path.mkdir(parents=True,exist_ok=True);self.files=[];self.basic_files=[];basic_labels=[];self.library.delete(0,'end')
  for p in sorted(path.glob('*.bfassembly.json.gz')):
   try:
    f=json.loads(gzip.decompress(p.read_bytes()));label=f['label']+' · '+str(len(f['objects']))+'件'
    if f.get('family')=='basic':self.basic_files.append(p);basic_labels.append(label)
    else:self.files.append(p);self.library.insert('end',label)
   except Exception:continue
  if hasattr(self.editor.native_panel,'assembly_choice'):
   self.editor.native_panel.assembly_choice['values']=basic_labels
   if basic_labels:self.editor.native_panel.assembly_choice.current(0)
 def capture(self):
  def action():
   f=aw.capture(self.editor.scene,self.selected_ids,self.label.get());p=self.data/'Assemblies'/('assembly-'+uuid.uuid4().hex[:12]+'.bfassembly.json.gz');p.write_bytes(gzip.compress(aw.canonical(f).encode(),mtime=0));aw.verify_fragment(json.loads(gzip.decompress(p.read_bytes())));self.refresh_library();self.editor.status.set('已保存完整組件 '+str(len(f['objects']))+'件（關聯子件自動補齊）：'+str(p))
  self.run(action)
 def values(self):v=[float(x.get()) for x in self.delta];return v[:3],v[3]
 def capture_basic(self):
  def action():
   feature=self.editor.native_panel.current()
   if not feature or not feature.get('bindings'):raise ValueError('請選有幾何子件的基本物件；音點／大小地圖使用各自新增功能')
   f=aw.capture(self.editor.scene,feature['bindings'],feature.get('label','基本組件'));p=self.data/'Assemblies'/('assembly-'+uuid.uuid4().hex[:12]+'.bfassembly.json.gz');p.write_bytes(gzip.compress(aw.canonical(f).encode(),mtime=0));aw.verify_fragment(json.loads(gzip.decompress(p.read_bytes())));self.refresh_library();self.editor.status.set('已保存至基本物件組件庫；不是森林分類。')
  self.run(action)
 def stamp_basic(self):
  def action():
   n=self.editor.native_panel.assembly_choice.current()
   if n<0 or n>=len(self.basic_files):raise ValueError('請先選取基本物件組件')
   f=json.loads(gzip.decompress(self.basic_files[n].read_bytes()));s,i=aw.stamp(self.editor.scene,f,[40,0,0],0);self.commit(s,i['object_ids'])
  self.run(action)
 def stamp(self):
  def action():
   ix=self.library.curselection()
   if not ix:raise ValueError('請先選擇我的組件')
   f=json.loads(gzip.decompress(self.files[ix[0]].read_bytes()));d,y=self.values();s,i=aw.stamp(self.editor.scene,f,d,y);self.commit(s,i['object_ids'])
  self.run(action)
 def move(self):
  def action():
   d,y=self.values();ids=aw.closure(self.editor.scene,self.selected_ids);self.commit(aw.transform(self.editor.scene,ids,d,y),ids)
  self.run(action)
 def isolate(self):
  def action():
   chosen=aw.closure(self.editor.scene,self.selected_ids);self.editor.solo_id=None;self.editor.hidden_objects={o['id'] for o in self.editor.scene['objects'] if o['id'] not in chosen};self.editor.visibility_changed()
  self.run(action)
 def refresh(self):
  self.refresh_objects();s=self.editor.scene;ws=s.get('assembly_workshop',{});total=len(self.kit['modules']) if self.kit else 0;n=len(ws.get('completed',[]));elapsed=f'；本次UI工作計時 {time.perf_counter()-self.start:.0f}秒／{self.operations}次提交' if self.start is not None else ''
  self.progress.set(f'物件 {len(s["objects"])}；水站模組 {n}/{total}（18森林＋2基本物件 F8）；原生設定'+('已套用' if ws.get('finalized') else '尚未套用')+elapsed+'。計時不是人類測試。')
  a=s.get('native_minimap_artwork');self.artwork.set('大小地圖：'+('原圖圖面（過期會拒絕匯出）' if a and a.get('enabled') else '自動幾何投影'))
  if self.forest_edit_group and not self.forest_pending():
   g=aw.groups(s).get(self.forest_edit_group)
   if g:self.load_forest_record(g)
   else:self.forest_edit_group=None;self.forest_baseline=None;self.forest_target_info.set('新建模式；尚未綁定整組。')
  elif self.forest_edit_group is None:self.forest_target_info.set('新建模式；尚未綁定整組。')
 def build_forest_page(self):
  import forest_kit
  self.forest_catalog=forest_kit.catalog()['presets'];self.forest_fields={};self.forest_pos=[]
  ttk.Label(self.forest_page,text='森林系列｜參數構件與水站組件共用一個入口',font=('Microsoft JhengHei UI',12,'bold')).pack(anchor='w')
  ttk.Label(self.forest_page,text='沿用既有52件配方；尺寸修改重新建立幾何／UV，不硬拉貼圖。水站與自訂組件在右側子頁。',wraplength=650).pack(anchor='w')
  self.forest_choice=ttk.Combobox(self.forest_page,state='readonly',values=[p['family']+'｜'+p['label'] for p in self.forest_catalog]);self.forest_choice.pack(fill='x',pady=5);self.forest_choice.current(0);self.forest_choice.bind('<<ComboboxSelected>>',lambda event:self.forest_select())
  self.forest_description=tk.StringVar();ttk.Label(self.forest_page,textvariable=self.forest_description,wraplength=650).pack(anchor='w')
  self.forest_target_info=tk.StringVar(value='新建模式；修改既有整組前請先「讀取選取整組參數」。');ttk.Label(self.forest_page,textvariable=self.forest_target_info,wraplength=650).pack(anchor='w')
  self.forest_grid=ttk.Frame(self.forest_page);self.forest_grid.pack(fill='x',pady=8)
  row=ttk.Frame(self.forest_page);row.pack(fill='x')
  for label in ('腳底 X','腳底 Y','腳底 Z','旋轉 °'):
   ttk.Label(row,text=label).pack(side='left');v=tk.StringVar(value='0');ttk.Entry(row,textvariable=v,width=7).pack(side='left',padx=3);self.forest_pos.append(v)
  row=ttk.Frame(self.forest_page);row.pack(fill='x',pady=8)
  ttk.Button(row,text='新增森林整組',command=lambda:self.forest_commit(False)).pack(side='left',padx=2);ttk.Button(row,text='讀取選取整組參數',command=self.forest_load).pack(side='left',padx=2);ttk.Button(row,text='更新選取森林整組',command=lambda:self.forest_commit(True)).pack(side='left',padx=2)
  ttk.Button(row,text='取消參數修改',command=self.cancel_forest).pack(side='left',padx=2)
  ttk.Label(self.forest_page,text='完整端口接邊、即時剖視及世界放置仍在既有3D森林工坊；這裡直接調參與保存，不另造一份構件來源。碰撞／跳躍／好玩仍需710實測。',wraplength=650).pack(anchor='w');self.forest_select()
 def forest_select(self,params=None):
  for child in self.forest_grid.winfo_children():child.destroy()
  self.forest_fields={};p=self.forest_catalog[self.forest_choice.current()];self.forest_description.set(p['description'])
  for j,f in enumerate(p['parameters']):
   row=j//2;col=(j%2)*2;ttk.Label(self.forest_grid,text=f['label']).grid(row=row,column=col,sticky='w',padx=3,pady=3);value=(params or {}).get(f['key'],f.get('default',p['defaults'].get(f['key'])))
   if f['type']=='boolean':v=tk.BooleanVar(value=value);widget=ttk.Checkbutton(self.forest_grid,variable=v)
   else:v=tk.StringVar(value=str(value));widget=ttk.Entry(self.forest_grid,textvariable=v,width=10)
   widget.grid(row=row,column=col+1,sticky='ew',padx=3);self.forest_fields[f['key']]=(f,v)
 def forest_load(self):
  def action():
   o=self.editor.selected_object();gid=o.get('forest_group_id') if o else None;g=aw.groups(self.editor.scene).get(gid)
   if not g:raise ValueError('請先在工程物件清單選擇森林整組的一件')
   if not self.resolve_pending():return False
   self.load_forest_record(g)
  self.run(action)
 def forest_state(self):return dict(preset=self.forest_choice.current(),params={k:v.get() for k,(f,v) in self.forest_fields.items()},position=[v.get() for v in self.forest_pos])
 def forest_pending(self):return self.forest_edit_group is not None and self.forest_baseline is not None and self.forest_state()!=self.forest_baseline
 def load_forest_record(self,g):
  import forest_kit
  self.forest_choice.current(next(j for j,p in enumerate(self.forest_catalog) if p['id']==g['preset']));self.forest_select(g['params']);foot,angle=forest_kit.frame(self.editor.scene,g)
  for v,x in zip(self.forest_pos,foot+[angle]):v.set(str(x))
  self.forest_edit_group=g['group_id'];self.forest_baseline=self.forest_state()
  self.forest_target_info.set('參數表單綁定整組：'+g['group_id']+'；更新只作用於此組，不隨其他清單選取偷換對象。')
 def cancel_forest(self):
  g=aw.groups(self.editor.scene).get(self.forest_edit_group)
  if g:self.load_forest_record(g)
  else:self.forest_select();self.forest_baseline=None;self.forest_edit_group=None;self.forest_target_info.set('新建模式；尚未綁定整組。')
 def resolve_pending(self):
  if not self.forest_pending():return True
  answer=messagebox.askyesnocancel('森林整組參數尚未套用','先套用參數再繼續？\n是：更新目前整組；否：捨棄欄位；取消：留在原處，不保存／切換。',parent=self.editor.root)
  if answer is None:return False
  if answer:return bool(self.forest_commit(True))
  self.cancel_forest();return True
 def scroll_page(self,label):
  host=ttk.Frame(self.sections);self.sections.add(host,text=label);canvas=tk.Canvas(host,highlightthickness=0);scroll=ttk.Scrollbar(host,orient='vertical',command=canvas.yview);scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True);canvas.configure(yscrollcommand=scroll.set);content=ttk.Frame(canvas,padding=10);item=canvas.create_window(0,0,anchor='nw',window=content);content.bind('<Configure>',lambda event:canvas.configure(scrollregion=canvas.bbox('all')));canvas.bind('<Configure>',lambda event:canvas.itemconfigure(item,width=event.width));return host,content
 def forest_commit(self,update):
  def action():
   import forest_kit
   p=self.forest_catalog[self.forest_choice.current()];params={k:v.get() if f['type']=='boolean' else float(v.get()) for k,(f,v) in self.forest_fields.items()};pos=[float(v.get()) for v in self.forest_pos];s=self.editor.scene
   if update:
    gid=self.forest_edit_group
    if not gid or gid not in aw.groups(s):raise ValueError('請先「讀取選取整組參數」綁定要更新的組件')
    s,record=forest_kit.update(s,gid,params,pos[:3],pos[3],p['id'])
   else:s,record=forest_kit.create(s,p['id'],params,pos[:3],pos[3])
   e.validate(s,placement=False)
   if self.commit(s,record['object_ids']):self.load_forest_record(record);return True
   return False
  return self.run(action)
