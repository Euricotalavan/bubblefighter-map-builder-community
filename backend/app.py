import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import json,copy,math,os,threading,queue,uuid,datetime,sys,hashlib,shutil
import time
from camera_controls import Navigation,PhysicalKeyboard,event_key
import engine as e
import viewport
import native_library as lib
from library_ui import LibraryPanel
from basic_panel import BasicPanel
import advanced_prefabs as adv
from map_panel import MapPanel
from PIL import ImageTk
LABELS={'platform':'地板／平台','box':'箱型掩體','wall':'矮牆','ramp':'斜坡','stairs':'階梯','spawn':'出生點','reference':'拉比妹妹（僅參照）','native':'原生物件'}
COLORS={'platform':'#617761','box':'#d0ab66','wall':'#a78c71','ramp':'#68a9b1','stairs':'#b29acb','spawn':'#f07171','reference':'#e5a2c5','native':'#8ba9bc'}
LABELS.update(adv.LABELS)
COLORS.update({k:('#67aab5' if k=='curved_ramp' else '#b69a78') for k in adv.KINDS})
DATA=Path(os.environ.get('BFMAP_EDITOR_DATA',str(Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'BFMapBuilder-alpha12')));DATA.mkdir(parents=True,exist_ok=True)
class Editor:
 def __init__(self,root):
  self.root=root;root.title('泡泡戰士地圖建置工具 v1.0.0-alpha12｜原生功能物件／安全保存');root.geometry('1280x740');root.minsize(1100,650)
  self.navigation=Navigation();self.physical_keyboard=PhysicalKeyboard();self.navigation_time=time.perf_counter();self.hidden_objects=set();self.solo_id=None;self.known_object_ids=set();self.scene=e.new_scene();self.filename=None;self.undo=[];self.redo=[];self.selected='floor';self.loading=False;self.busy=False;self.messages=queue.Queue();self.zoom=1;self.center=[1525,1300];self.orbit=[-.75,.62];self.drag=None;self.settings={}
  self.fly_eye=None;self.fly_pan_scale=1.;self.projection=tk.StringVar(value='perspective');self.preview_zoom=1.;self.preview_pan=[0.,0.];self.preview_mode='content';self.preview_fast=False;self.preview_serial=0;self.preview_frame=None;self.preview_results=queue.Queue();self.preview_requests=queue.Queue(maxsize=1);self.preview_timer=None;self.preview_settle=None;self.show_floor=tk.BooleanVar(value=True);self.keep_ratio=tk.BooleanVar(value=True)
  threading.Thread(target=self.preview_worker,daemon=True).start()
  try:self.settings=json.loads((DATA/'settings.json').read_text('utf-8'))
  except (OSError,ValueError):pass
  self.path=tk.StringVar(value=self.settings.get('game_root',''));self.title=tk.StringVar(value=self.scene['title']);self.snap=tk.StringVar(value='10');self.status=tk.StringVar(value='拖放積木 → 調整尺寸 → 檢查 → 一鍵安裝。單位為遊戲單位，非公尺。')
  style=ttk.Style();style.theme_use('clam');style.configure('TButton',padding=(8,5));style.configure('Accent.TButton',foreground='white',background='#24698a',font=('Microsoft JhengHei UI',10,'bold'))
  top=ttk.Frame(root,padding=10);top.pack(fill='x');ttk.Label(top,text='泡泡戰士  MAP BUILDER',font=('Microsoft JhengHei UI',15,'bold')).pack(side='left');ttk.Label(top,text='  v1.0.0-alpha12 · 隱藏／隔離 · WASD 機位移動').pack(side='left')
  bar=ttk.Frame(root,padding=(10,0));bar.pack(fill='x')
  for text,cmd in [('新工程',self.new),('開啟',self.open),('儲存',self.save),('復原',self.un_do),('重做',self.re_do),('複製',self.duplicate),('刪除',self.delete),('適合視窗',self.fit),('檢查工程',self.check),('匯出模型',self.export)]:ttk.Button(bar,text=text,command=cmd).pack(side='left',padx=2)
  ttk.Button(bar,text='基本物件 F8',command=lambda:self.native_panel.show()).pack(side='left',padx=2)
  ttk.Button(bar,text='森林系列 F9',command=self.open_assembly_workshop).pack(side='left',padx=2)
  ttk.Button(top,text='舊積木套用小尺寸',command=self.compact_existing).pack(side='right')
  target=ttk.Frame(root,padding=(10,7));target.pack(fill='x');ttk.Label(target,text='單機版路徑').pack(side='left');ttk.Entry(target,textvariable=self.path).pack(side='left',fill='x',expand=True,padx=7);ttk.Button(target,text='選擇／確認',command=self.choose_game).pack(side='left');self.install_button=ttk.Button(target,text='新增／更新地圖到單機版',style='Accent.TButton',command=self.install);self.install_button.pack(side='left',padx=7);ttk.Button(target,text='撤銷上次安裝',command=self.rollback).pack(side='left')
  body=ttk.Panedwindow(root,orient='horizontal');body.pack(fill='both',expand=True,padx=10,pady=3)
  left=ttk.Frame(body,width=285,padding=7);body.add(left,weight=0);ttk.Label(left,text='物件庫｜拖到俯視畫面').pack(anchor='w');self.library_panel=LibraryPanel(self,left)
  self.basic_panel=BasicPanel(self,self.library_panel.basic,LABELS)
  map_page=ttk.Frame(self.library_panel.notebook);self.library_panel.notebook.add(map_page,text='地圖物件');self.map_panel=MapPanel(self,map_page,DATA)
  ttk.Label(left,text='可見性（只影響編輯，不影響匯出）').pack(anchor='w',pady=(7,2));vis=ttk.Frame(left);vis.pack(fill='x')
  for i,(label,cmd) in enumerate([('隱藏選取 H',self.hide_selected),('顯示選取',self.show_selected),('只看選取',self.isolate_selected),('全部顯示 ⇧H',self.show_all)]):ttk.Button(vis,text=label,command=cmd,padding=(3,3)).grid(row=i//2,column=i%2,sticky='ew',padx=1,pady=1)
  vis.columnconfigure(0,weight=1);vis.columnconfigure(1,weight=1);self.visibility_status=tk.StringVar(value='全部顯示');ttk.Label(left,textvariable=self.visibility_status,wraplength=270).pack(anchor='w')
  ttk.Label(left,text='物件清單（雙擊聚焦；[隱藏]可選回）').pack(anchor='w',pady=(6,3));self.list=tk.Listbox(left,exportselection=False,width=22,font=('Microsoft JhengHei UI',10));self.list.pack(fill='both',expand=True);self.list.bind('<<ListboxSelect>>',self.list_select);self.list.bind('<Double-Button-1>',lambda event:self.focus_selected())
  middle=ttk.Frame(body);body.add(middle,weight=1);self.tabs=ttk.Notebook(middle);self.tabs.pack(fill='both',expand=True)
  self.canvas=tk.Canvas(self.tabs,bg='#14212a',highlightthickness=0);self.preview_page=ttk.Frame(self.tabs);self.preview=tk.Canvas(self.preview_page,bg='#192934',highlightthickness=0);self.help=tk.Text(self.tabs,wrap='word',font=('Microsoft JhengHei UI',11),padx=18,pady=15)
  toolbar=ttk.Frame(self.preview_page,padding=3);toolbar.pack(fill='x')
  for label,cmd in [('積木全貌',lambda:self.frame_preview('content')),('全圖',lambda:self.frame_preview('all')),('聚焦選取',self.focus_selected),('等角',lambda:self.preset(-.75,.65)),('俯視',lambda:self.preset(0,math.pi/2)),('正視',lambda:self.preset(0,.12)),('側視',lambda:self.preset(math.pi/2,.12))]:ttk.Button(toolbar,text=label,command=cmd,padding=(4,3)).pack(side='left',padx=1)
  ttk.Checkbutton(toolbar,text='地板',variable=self.show_floor,command=self.draw3d).pack(side='left',padx=4)
  modes=ttk.Frame(self.preview_page,padding=3);modes.pack(fill='x')
  for text,value in [('透視飛行（會靠近物件）','perspective'),('正交編輯','orthographic')]:ttk.Radiobutton(modes,text=text,value=value,variable=self.projection,command=self.projection_changed).pack(side='left')
  nav=ttk.Frame(self.preview_page,padding=3);nav.pack(fill='x');ttk.Label(nav,text='WASD飛行 · QE升降 · 左拖看向 · Shift加速').pack(side='left');ttk.Label(nav,text=' 移速').pack(side='left');self.navigation_speed=tk.StringVar(value='300');ttk.Spinbox(nav,from_=20,to=3000,increment=50,textvariable=self.navigation_speed,width=5).pack(side='left');ttk.Button(nav,text='啟用 WASD',command=self.activate_navigation,padding=(4,3)).pack(side='left');ttk.Button(nav,text='重設機位',command=self.reset_camera,padding=(4,3)).pack(side='left');self.navigation_label=tk.StringVar(value='機位中心：—');ttk.Label(self.preview_page,textvariable=self.navigation_label).pack(anchor='w',padx=6);self.preview.pack(fill='both',expand=True)
  self.preview.bind('<KeyPress>',self.navigation_down);self.preview.bind('<KeyRelease>',self.navigation_up);self.preview.bind('<FocusIn>',lambda event:self.navigation_focus(True));self.preview.bind('<FocusOut>',lambda event:self.navigation_focus(False))
  self.tabs.add(self.canvas,text='俯視編輯');self.tabs.add(self.preview_page,text='3D 預覽 · 左鍵旋轉／右鍵平移');self.tabs.add(self.help,text='已知限制／待完成');self.help.insert('1.0',(e.ASSETS/'KNOWN_ISSUES.txt').read_text('utf-8'));self.help.configure(state='disabled');self.tabs.bind('<<NotebookTabChanged>>',self.view_tab_changed)
  for c in [self.canvas,self.preview]:c.bind('<Configure>',lambda event:self.draw());c.bind('<MouseWheel>',self.wheel)
  self.canvas.bind('<ButtonPress-1>',self.down);self.canvas.bind('<B1-Motion>',self.motion);self.canvas.bind('<ButtonRelease-1>',self.up);self.canvas.bind('<ButtonPress-3>',self.pan_down);self.canvas.bind('<B3-Motion>',self.pan_move);self.preview.bind('<ButtonPress-1>',self.orbit_down);self.preview.bind('<B1-Motion>',self.orbit_move);self.preview.bind('<ButtonRelease-1>',self.preview_up);self.preview.bind('<Double-Button-1>',lambda event:self.focus_selected());self.preview.bind('<ButtonPress-3>',self.preview_pan_down);self.preview.bind('<B3-Motion>',self.preview_pan_move);self.preview.bind('<ButtonRelease-3>',lambda event:self.preview_settled())
  right=ttk.Frame(body,width=235,padding=9);body.add(right,weight=0);ttk.Label(right,text='地圖名稱').pack(anchor='w');ttk.Entry(right,textvariable=self.title,width=26).pack(fill='x',pady=(3,10));self.title.trace_add('write',lambda *_:self.name_changed())
  self.selection_label=ttk.Label(right,text='選取物件',font=('Microsoft JhengHei UI',11,'bold'));self.selection_label.pack(anchor='w',pady=5);self.vars={};self.entries={}
  for key,label in [('x','X 位置'),('y','Y 高度'),('z','Z 位置'),('w','寬度 X'),('h','高度 Y'),('d','長度 Z'),('rotation','旋轉 Y（度）'),('steps','階數／曲面細分'),('thickness','牆厚'),('arc','弧形牆角度')]:
   row=ttk.Frame(right);row.pack(fill='x',pady=3);ttk.Label(row,text=label,width=13).pack(side='left');v=tk.StringVar();self.vars[key]=v;entry=ttk.Entry(row,textvariable=v,width=10);entry.pack(side='right',fill='x',expand=True);entry.bind('<Return>',lambda event:self.apply());self.entries[key]=entry
  ttk.Checkbutton(right,text='原生／地圖物件保持比例',variable=self.keep_ratio).pack(anchor='w',pady=3)
  ttk.Button(right,text='回復選取物件的原始尺寸',command=self.restore_size).pack(fill='x')
  ttk.Button(right,text='套用物件屬性',command=self.apply).pack(fill='x',pady=5);ttk.Label(right,text='物件可逐件改尺寸。零厚度平面\n不能靠縮放變實體；原生碰撞\n旗標保留，站立性仍需測試。',justify='left').pack(anchor='w',pady=5)
  row=ttk.Frame(right);row.pack(fill='x',pady=8);ttk.Label(row,text='拖動吸附').pack(side='left');ttk.Combobox(row,textvariable=self.snap,values=['1','5','10','20','50'],width=6,state='readonly').pack(side='right')
  ttk.Label(right,text='貼圖可拖到基本積木；原生物件\n保留各面材質與UV。天空／霧仍\n沿用競技場；預覽非物理模擬。\n安裝前須關閉遊戲。',foreground='#646b71',justify='left').pack(anchor='w',pady=12)
  bottom=ttk.Frame(root,padding=(10,4));bottom.pack(fill='x');ttk.Label(bottom,textvariable=self.status,wraplength=1250).pack(anchor='w');self.log=tk.Text(bottom,height=4,wrap='word',font=('Consolas',9),state='disabled');self.log.pack(fill='x',pady=4)
  root.bind('<Control-z>',lambda event:self.un_do());root.bind('<Control-y>',lambda event:self.re_do());root.bind('<Control-s>',lambda event:self.save());root.bind('<Delete>',lambda event:self.delete() if root.focus_get() in [self.canvas,self.list,self.preview] else None);root.protocol('WM_DELETE_WINDOW',self.close)
  root.bind('<KeyPress-h>',lambda event:self.visibility_key(event,False));root.bind('<KeyPress-H>',lambda event:self.visibility_key(event,True))
  self.preview.bind('<f>',lambda event:self.focus_selected());self.preview.bind('<Home>',lambda event:self.frame_preview('content'))
  try:
   recovered=json.loads((DATA/'autosave.bfmap.json').read_text('utf-8'));e.validate(recovered,placement=False);self.scene=recovered;self.title.set(recovered['title']);self.status.set('已恢復上次自動儲存的工程；安裝前請檢查出生點及範圍。')
  except (OSError,ValueError,KeyError,TypeError):pass
  from native_panel import NativePanel
  self.native_panel=NativePanel(self)
  from workshop_panel import WorkshopPanel
  self.workshop_panel=WorkshopPanel(self,DATA);self.saved_signature=self.scene_signature();self.refresh();root.after(150,self.fit);root.after(100,self.poll);root.after(16,self.navigation_tick)
 def open_assembly_workshop(self):self.workshop_panel.show()
 def scene_signature(self):return hashlib.sha256(json.dumps(self.scene,sort_keys=True,allow_nan=False).encode()).hexdigest()
 def mark_saved(self):self.saved_signature=self.scene_signature()
 def resolve_pending(self):
  if hasattr(self,'native_panel') and not self.native_panel.resolve_pending():return False
  if hasattr(self,'workshop_panel') and not self.workshop_panel.resolve_pending():return False
  return True
 def confirm_discard(self,action):
  if self.busy:return False
  if not self.resolve_pending():return False
  if self.scene_signature()==getattr(self,'saved_signature',''):return True
  answer=messagebox.askyesnocancel('未保存的工程',action+'前要先儲存目前工程嗎？\n是：儲存；否：保留復原／自動恢復副本並繼續；取消：不離開。',parent=self.root)
  if answer is None:return False
  if answer:return bool(self.save())
  recovery=DATA/'Recovery'/('unsaved-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]+'.bfmap.json');e.save_json(recovery,self.scene);return True
 def name_changed(self):
  if not self.loading:self.scene['title']=self.title.get()
 def hidden_effective(self):
  ids={o['id'] for o in self.scene['objects']};self.hidden_objects.intersection_update(ids)
  if self.solo_id not in ids:self.solo_id=None
  return self.hidden_objects | (ids-{self.solo_id} if self.solo_id is not None else set()) | (self.native_panel.phase_hidden() if hasattr(self,'native_panel') else set())
 def reset_visibility(self):self.hidden_objects.clear();self.solo_id=None;self.preview_frame=None;self.preview_serial+=1
 def visibility_changed(self):
  self.preview_frame=None;self.preview_serial+=1;self.refresh();hidden=self.hidden_effective();self.status.set(f'暫時隱藏 {len(hidden)} 個物件；只影響俯視／3D與點選，匯出仍保留全部物件。Shift+H 全部顯示。')
 def hide_selected(self):
  if self.busy or not self.selected_object():return
  self.hidden_objects.add(self.selected);self.solo_id=None;self.visibility_changed()
 def show_selected(self):
  if self.busy or not self.selected_object():return
  self.hidden_objects.discard(self.selected)
  if self.solo_id!=self.selected:self.solo_id=None
  self.visibility_changed()
 def isolate_selected(self):
  if self.busy or not self.selected_object():return
  self.hidden_objects.discard(self.selected);self.solo_id=self.selected;self.visibility_changed()
 def show_all(self):
  if self.busy:return
  self.hidden_objects.clear();self.solo_id=None;self.visibility_changed()
 def visibility_key(self,event,all_objects):
  if event.widget not in (self.canvas,self.list,self.preview) or event.state & 12:return
  self.show_all() if all_objects else self.hide_selected();return 'break'
 def selected_object(self):return next((o for o in self.scene['objects'] if o['id']==self.selected),None)
 def ui_selection(self):return dict(object=self.selected,native=self.native_panel.selected if hasattr(self,'native_panel') else '',assembly=list(self.workshop_panel.selected_ids) if hasattr(self,'workshop_panel') else [],forest_group=self.workshop_panel.forest_edit_group if hasattr(self,'workshop_panel') else None)
 def restore_ui_selection(self,state):
  self.selected=state.get('object','floor')
  if hasattr(self,'native_panel'):self.native_panel.selected=state.get('native','')
  if hasattr(self,'workshop_panel'):self.workshop_panel.selected_ids=list(state.get('assembly',[]));self.workshop_panel.forest_edit_group=state.get('forest_group');self.workshop_panel.forest_baseline=None
 def snapshot(self):
  if not hasattr(self,'undo_ui'):self.undo_ui=[];self.redo_ui=[]
  self.undo.append(copy.deepcopy(self.scene));self.undo=self.undo[-70:];self.redo.clear();self.undo_ui.append(self.ui_selection());self.undo_ui=self.undo_ui[-70:];self.redo_ui.clear()
 def refresh(self):
  lib.register_scene_assets(self.scene)
  ids={o['id'] for o in self.scene['objects']}
  if self.solo_id is not None and self.selected in ids-self.known_object_ids:self.solo_id=None
  self.known_object_ids=ids
  hidden=self.hidden_effective();self.visibility_status.set(('隔離中 · ' if self.solo_id else '')+f'隱藏 {len(hidden)} / {len(self.scene["objects"])} 個；選清單可顯示回來')
  self.loading=True;self.list.delete(0,'end')
  for i,o in enumerate(self.scene['objects']):
   self.list.insert('end',('[隱藏] ' if o['id'] in hidden else '')+('地圖物件' if o.get('from_map_library') else LABELS[o['prefab']])+' · '+o.get('source_label',o['id']))
   if o['id'] in hidden:self.list.itemconfigure(i,foreground='#85898c')
   if o['id']==self.selected:self.list.selection_set(i);self.list.see(i)
  self.title.set(self.scene['title']);self.load_props();self.loading=False;self.draw()
  if hasattr(self,'native_panel'):self.native_panel.refresh()
  if hasattr(self,'workshop_panel'):self.workshop_panel.refresh()
  try:e.save_json(DATA/'autosave.bfmap.json',self.scene)
  except OSError:pass
 def load_props(self):
  o=self.selected_object()
  if not o:return
  self.selection_label.configure(text=('編輯範圍（不匯出）' if o.get('bounds_only') else LABELS[o['prefab']])+'  '+o['id']);values=dict(zip(['x','y','z','w','h','d'],o['position']+o['size']));values.update(rotation=o.get('rotation',0),steps=o.get('steps',16 if o['prefab'] in adv.CURVES else 4),thickness=adv.thickness(o),arc=o.get('arc',90))
  for key,value in values.items():
   axis={'w':0,'h':1,'d':2}.get(key);flat_native=o['prefab']=='native' and axis is not None and lib.asset(o['asset_id'])['size'][axis]<=1e-6
   disabled=(o['prefab']=='reference' and key in ('w','h','d')) or flat_native or (key=='steps' and o['prefab'] not in ('stairs',)+adv.CURVES) or (key=='thickness' and o['prefab'] not in ('l_wall','u_wall','curved_wall','arch_wall')) or (key=='arc' and o['prefab']!='curved_wall')
   self.vars[key].set(f'{value:.12g}');self.entries[key].configure(state='disabled' if disabled else 'normal')
 def list_select(self,event):
  if self.loading:return
  indices=self.list.curselection()
  if indices:self.selected=self.scene['objects'][indices[0]]['id'];self.load_props();self.draw()
 def apply(self):
  o=self.selected_object()
  if not o or self.busy:return
  import native_features
  if native_features.owner(self.scene,o['id']):self.native_panel.show();self.native_panel.selected=native_features.owner(self.scene,o['id']);self.native_panel.refresh();self.status.set('此子件由原生功能控制，請在原生面板整組修改以保持相位／動畫／碰撞對齊。');return
  try:
   values={k:float(v.get()) for k,v in self.vars.items()}
   if any(not math.isfinite(v) for v in values.values()) or (o['prefab']!='native' and min(values[k] for k in ['w','h','d'])<=0):raise ValueError('尺寸須大於0，且所有數值須有限')
   if o['id']=='floor' and values['rotation']%360:raise ValueError('此版主地板不可旋轉')
   if o['prefab']=='stairs' and (values['steps']!=int(values['steps']) or not 1<=values['steps']<=24):raise ValueError('階梯須為1～24階')
   new=copy.deepcopy(o);new['position']=[values[k] for k in ['x','y','z']]
   if o['prefab']!='reference':new['size']=[values[k] for k in ['w','h','d']]
   if o['prefab']=='native':
    changed=[i for i in range(3) if abs(new['size'][i]-o['size'][i])>1e-4]
    if changed and self.keep_ratio.get():
     ratios=[new['size'][i]/o['size'][i] for i in changed if o['size'][i]>1e-6]
     if ratios and any(abs(r-ratios[0])>1e-4 for r in ratios):raise ValueError('保持比例時請只改一個尺寸，或取消保持比例')
     if ratios:new['size']=[v*ratios[0] if v>1e-6 else v for v in o['size']]
    lib.scale_factors(new)
    if abs(new['position'][1]-o['position'][1])<1e-4:new['position'][1]=o['position'][1]-o['size'][1]/2+new['size'][1]/2
   new['rotation']=values['rotation']
   if o['prefab']=='stairs':new['steps']=int(values['steps'])
   if o['prefab'] in adv.CURVES:
    if values['steps']!=int(values['steps']):raise ValueError('曲面細分須為整數')
    new['steps']=int(values['steps'])
   if o['prefab'] in ('l_wall','u_wall','curved_wall','arch_wall'):new['thickness']=values['thickness']
   if o['prefab']=='curved_wall':new['arc']=values['arc']
   if o['prefab'] in adv.KINDS:adv.validate(new)
   self.snapshot();o.clear();o.update(new)
   self.refresh();self.status.set('已套用屬性；安裝前會再檢查出生點與實體。')
  except (ValueError,TypeError) as error:messagebox.showerror('屬性無效',str(error))
 def restore_size(self):
  o=self.selected_object()
  if not o or o['prefab']!='native' or self.busy:return
  self.snapshot();base=o['position'][1]-o['size'][1]/2;o['size']=list(lib.asset(o['asset_id'])['size']);o['position'][1]=base+o['size'][1]/2;self.refresh()
 def un_do(self):
  if not self.resolve_pending():return
  if self.undo and not self.busy:
   if not hasattr(self,'undo_ui'):self.undo_ui=[];self.redo_ui=[]
   self.redo_ui.append(self.ui_selection());self.restore_ui_selection(self.undo_ui.pop() if self.undo_ui else {});self.redo.append(copy.deepcopy(self.scene));self.scene=self.undo.pop();self.refresh()
 def re_do(self):
  if not self.resolve_pending():return
  if self.redo and not self.busy:
   if not hasattr(self,'undo_ui'):self.undo_ui=[];self.redo_ui=[]
   self.undo_ui.append(self.ui_selection());self.restore_ui_selection(self.redo_ui.pop() if self.redo_ui else {});self.undo.append(copy.deepcopy(self.scene));self.scene=self.redo.pop();self.refresh()
 def compact_existing(self):
  if self.busy:return
  if not messagebox.askyesno('套用原生參考的小尺寸','只在工程內調整積木尺寸，腳底高度不變。主地板、出生點及角色參照不動。\n堆疊物件可能需要重排；可按復原。繼續？'):return
  self.snapshot();self.scene,count=e.compact_scene(self.scene);self.refresh();self.status.set(f'已調整 {count} 個積木；未修改已安裝地圖，可復原。')
 def new(self):
  if self.busy:return
  if not self.confirm_discard('新建'):return
  if messagebox.askyesno('新工程','目前工程已自動儲存於本機。以小河原圖建立新工程？（保留座標與比例，動畫為靜態）'):self.snapshot();self.reset_visibility();self.scene=e.new_scene();self.filename=None;self.selected='floor';self.refresh();self.fit();self.tabs.select(self.preview_page);self.status.set('已建立小河靜態起始工程，可逐件移動／縮放。未安裝、未改原圖；原生動畫與機關不在此模板內。')
 def open(self):
  if not self.confirm_discard('開啟另一工程'):return
  path=filedialog.askopenfilename(filetypes=[('地圖工程','*.bfmap.json'),('JSON','*.json')])
  if not path:return
  try:
   if Path(path).stat().st_size>128_000_000:raise ValueError('工程檔超過128MB上限')
   scene=json.loads(Path(path).read_text('utf-8'));e.validate(scene,placement=False);self.snapshot();self.reset_visibility();self.scene=scene;self.filename=path;self.selected='floor';self.mark_saved();self.refresh();self.fit()
  except Exception as error:messagebox.showerror('開啟失敗',str(error))
 def save(self):
  if not self.resolve_pending():return False
  path=str(self.filename) if self.filename else filedialog.asksaveasfilename(defaultextension='.bfmap.json',filetypes=[('地圖工程','*.bfmap.json')])
  if path:
   try:
    if Path(path).exists() and hashlib.sha256(Path(path).read_bytes()).hexdigest()!=hashlib.sha256(json.dumps(self.scene,ensure_ascii=False,indent=2,allow_nan=False).encode('utf-8')).hexdigest():
     backup=DATA/'BeforeSave'/(Path(path).name+'.'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]);backup.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,backup)
    e.save_json(path,self.scene);self.filename=path;self.mark_saved();self.status.set('工程已原子儲存：'+path+'；覆寫前版本保留於 BeforeSave。');return True
   except Exception as error:messagebox.showerror('儲存失敗，舊檔未由本次提交取代',str(error));return False
  return False
 def delete(self):
  o=self.selected_object()
  if o and not self.busy:
   import native_features
   if native_features.owner(self.scene,o['id']):self.native_panel.show();self.native_panel.selected=native_features.owner(self.scene,o['id']);self.native_panel.refresh();self.status.set('原生子件不可單獨刪；請刪除整個功能物件，可復原。');return
   if o['id']=='floor':self.status.set('主地板不可刪除；可調整尺寸。');return
   self.snapshot();self.scene['objects'].remove(o);self.selected='floor';self.refresh()
 def unique(self,prefix):
  used={o['id'] for o in self.scene['objects']};i=1
  while f'{prefix}_{i:03d}' in used:i+=1
  return f'{prefix}_{i:03d}'
 def duplicate(self):
  o=self.selected_object()
  if o:
   import native_features
   if native_features.owner(self.scene,o['id']):self.native_panel.show();self.status.set('受控原生子件不可單獨複製；請從原生物件庫新增完整組。');return
  if o and o['id']!='floor' and not self.busy:self.snapshot();new=copy.deepcopy(o);new['id']=self.unique(o['prefab']);new['position'][0]+=40;self.scene['objects'].append(new);self.selected=new['id'];self.refresh()
 def palette_down(self,event,kind,team):self.palette=(kind,team)
 def palette_up(self,event):
  if self.busy or not hasattr(self,'palette'):return
  kind,team=self.palette;del self.palette;cx=event.x_root-self.canvas.winfo_rootx();cy=event.y_root-self.canvas.winfo_rooty()
  if 0<=cx<self.canvas.winfo_width() and 0<=cy<self.canvas.winfo_height():x,z=self.world(cx,cy)
  else:x,z=self.center
  floor=next(o for o in self.scene['objects'] if o['id']=='floor');top=e.placement_top(self.scene,self.snap_value(x),self.snap_value(z));s=e.prefab_size(kind);self.snapshot();o=dict(id=self.unique(kind),prefab=kind,position=[self.snap_value(x),top+90 if kind=='spawn' else top+s[1]/2,self.snap_value(z)],size=s,rotation=0)
  if kind=='spawn':o.update(team=team,rotation=90 if team=='red' else -90)
  if kind=='stairs':o['steps']=4
  if kind in adv.CURVES:o['steps']=16
  if kind in ('l_wall','u_wall','curved_wall','arch_wall'):o['thickness']=adv.thickness(o)
  if kind=='curved_wall':o['arc']=90
  self.scene['objects'].append(o);self.selected=o['id'];self.refresh()
 def snap_value(self,n):step=float(self.snap.get());return round(n/step)*step
 def fit(self):
  self.frame_preview('content',switch=False)
  floor=next(o for o in self.scene['objects'] if o['id']=='floor');self.center=[floor['position'][0],floor['position'][2]];self.zoom=1;self.draw()
 def scale(self):
  floor=next(o for o in self.scene['objects'] if o['id']=='floor');return min(max(1,self.canvas.winfo_width())/(floor['size'][0]*1.2),max(1,self.canvas.winfo_height())/(floor['size'][2]*1.2))*self.zoom
 def screen(self,x,z):s=self.scale();return self.canvas.winfo_width()/2+(x-self.center[0])*s,self.canvas.winfo_height()/2-(z-self.center[1])*s
 def world(self,x,y):s=self.scale();return self.center[0]+(x-self.canvas.winfo_width()/2)/s,self.center[1]-(y-self.canvas.winfo_height()/2)/s
 def wheel(self,event):
  if event.widget==self.preview:
   if self.projection.get()=='perspective':self.fly_dolly((1 if event.delta>0 else -1)*max(20,min(500,self.fly_pan_scale*45)))
   else:self.preview_zoom=max(.1,min(20,self.preview_zoom*(1.13 if event.delta>0 else 1/1.13)))
   self.preview_interactive()
  else:self.zoom=max(.15,min(8,self.zoom*(1.13 if event.delta>0 else 1/1.13)));self.draw()
 def down(self,event):
  if self.busy:return
  self.canvas.focus_set()
  ids=self.canvas.find_overlapping(event.x-3,event.y-3,event.x+3,event.y+3);selected=None
  for item in reversed(ids):
   for tag in self.canvas.gettags(item):
    if tag.startswith('nf:'):self.native_panel.show();self.native_panel.selected=tag[3:];self.native_panel.refresh();return
  for item in reversed(ids):
   for tag in self.canvas.gettags(item):
    if tag.startswith('obj:'):selected=tag[4:];break
   if selected:break
  if selected:self.selected=selected;self.load_props();self.drag=(event.x,event.y,copy.deepcopy(self.selected_object()['position']),False);self.refresh()
  if selected:
   import native_features
   feature=native_features.owner(self.scene,selected)
   if feature:self.drag=None;self.native_panel.show();self.native_panel.selected=feature;self.native_panel.refresh()
 def motion(self,event):
  o=self.selected_object()
  if not self.drag or not o or o['id']=='floor':return
  x,y,p,started=self.drag
  if not started:
   if abs(event.x-x)+abs(event.y-y)<3:return
   self.snapshot();self.drag=(x,y,p,True)
  s=self.scale();o['position'][0]=self.snap_value(p[0]+(event.x-x)/s);o['position'][2]=self.snap_value(p[2]-(event.y-y)/s);self.load_props();self.draw()
 def up(self,event):self.drag=None;self.refresh()
 def pan_down(self,event):self.pan=(event.x,event.y,self.center.copy())
 def pan_move(self,event):
  if hasattr(self,'pan'):x,y,c=self.pan;s=self.scale();self.center=[c[0]-(event.x-x)/s,c[1]+(event.y-y)/s];self.draw()
 def navigation_focus(self,active):
  if active:getattr(self.physical_keyboard,'suspend_ime',lambda hwnd:None)(self.preview.winfo_id())
  else:self.navigation.keys.clear();getattr(self.physical_keyboard,'restore_ime',lambda:None)()
  self.navigation_label.set(self.navigation_label.get().split('｜')[0]+('｜鍵盤已啟用' if active else '｜點預覽啟用鍵盤'))
 def view_tab_changed(self,event=None):
  if self.tabs.select()==str(self.preview_page):self.preview.focus_set()
  else:self.navigation.keys.clear()
  self.draw3d()
 def activate_navigation(self):
  self.tabs.select(self.preview_page);self.preview.focus_set();self.navigation_focus(True);self.status.set('WASD 已啟用：透視模式沿鏡頭飛行、QE世界升降、Shift加速。點文字欄位或離開視窗即停止。')
 def projection_changed(self):
  self.navigation.reset();self.fly_eye=None;self.preview_pan=[0.,0.];self.preview_zoom=1.;self.preview.focus_set();self.draw3d()
 def fly_dolly(self,amount):
  ca,sa=math.cos(self.orbit[0]),math.sin(self.orbit[0]);ce,se=math.cos(self.orbit[1]),math.sin(self.orbit[1]);forward=[-sa*ce,-se,-ca*ce];self.navigation.offset=[p+amount*f for p,f in zip(self.navigation.offset,forward)]
 def navigation_step_speed(self):
  try:return max(20,min(3000,float(self.navigation_speed.get())))
  except ValueError:return 300
 def navigation_down(self,event):
  key=event_key(event)
  if key not in Navigation.KEYS or event.state & 12:return
  first=key not in self.navigation.keys;self.navigation.keys.add(key)
  # A tap may press+release between two 16ms ticks. Always acknowledge its
  # first keydown immediately instead of dropping the whole gesture.
  if first and key not in ('shift_l','shift_r') and self.navigation.advance(self.orbit[0],1/60,self.navigation_step_speed(),self.orbit[1] if self.projection.get()=='perspective' else None):self.preview_interactive()
  return 'break'
 def navigation_up(self,event):
  key=event_key(event)
  if key in Navigation.KEYS:self.navigation.keys.discard(key);return 'break'
 def reset_camera(self):
  self.navigation.reset();self.fly_eye=None;self.preview_pan=[0.,0.];self.draw3d()
 def navigation_tick(self):
  now=time.perf_counter();dt=now-self.navigation_time;self.navigation_time=now
  if self.root.focus_get()!=self.preview or not self.preview.winfo_ismapped() or self.busy:self.navigation.keys.clear()
  else:
   physical=self.physical_keyboard.snapshot()
   if physical is not None:self.navigation.keys=physical
   if self.navigation.advance(self.orbit[0],dt,self.navigation_step_speed(),self.orbit[1] if self.projection.get()=='perspective' else None):self.preview_interactive()
  self.root.after(16,self.navigation_tick)
 def orbit_down(self,event):self.preview.focus_set();self.orbit_start=(event.x,event.y,self.orbit.copy())
 def orbit_move(self,event):
  if hasattr(self,'orbit_start'):
   x,y,o=self.orbit_start
   if self.projection.get()=='perspective':self.orbit=[o[0]-(event.x-x)*.005,max(-1.52,min(1.52,o[1]+(event.y-y)*.005))]
   else:self.orbit=[o[0]+(event.x-x)*.008,max(.1,min(math.pi/2,o[1]+(event.y-y)*.006))]
   self.preview_interactive()
 def draw(self):
  if not hasattr(self,'canvas'):return
  c=self.canvas;c.delete('all');w=c.winfo_width();h=c.winfo_height();step=max(50,round(100/self.zoom/50)*50);x1,z1=self.world(0,h);x2,z2=self.world(w,0)
  for x in range(math.floor(x1/step)*step,math.ceil(x2/step)*step+1,step):a,b=self.screen(x,z1);d,f=self.screen(x,z2);c.create_line(a,b,d,f,fill='#263b46')
  for z in range(math.floor(z1/step)*step,math.ceil(z2/step)*step+1,step):a,b=self.screen(x1,z);d,f=self.screen(x2,z);c.create_line(a,b,d,f,fill='#263b46')
  hidden=self.hidden_effective()
  for o in sorted(self.scene['objects'],key=lambda o:o['id']!='floor'):
   x,y,z=o['position'];tags=('obj:'+o['id'],);selected=o['id']==self.selected
   if o.get('template_background') or o['id'] in hidden:continue
   if o['prefab']=='spawn':
    a,b=self.screen(x,z);col='#f47777' if o['team']=='red' else '#64b3ee';c.create_oval(a-5,b-5,a+5,b+5,fill=col,outline='white' if selected else col,width=2,tags=tags)
   else:
    sw,sh,sd=o['size'];angle=math.radians(o.get('rotation',0));points=[]
    for dx,dz in [(-sw/2,-sd/2),(sw/2,-sd/2),(sw/2,sd/2),(-sw/2,sd/2)]:points+=self.screen(x+dx*math.cos(angle)+dz*math.sin(angle),z-dx*math.sin(angle)+dz*math.cos(angle))
    c.create_polygon(points,fill=COLORS[o['prefab']],outline='#ffe68b' if selected else '#253c45',width=3 if selected else 1,tags=tags);a,b=self.screen(x,z)
    if o['id']!='floor' and (len(self.scene['objects'])<100 or selected):c.create_text(a,b,text=('拉比 · 僅參照' if o['prefab']=='reference' else LABELS[o['prefab']]),fill='#10212a',font=('Microsoft JhengHei UI',9),tags=tags)
    if o['prefab']=='ramp':d,f=self.screen(x+math.sin(angle)*sd*.4,z+math.cos(angle)*sd*.4);c.create_line(a,b,d,f,arrow='last',width=2,fill='white',tags=tags)
  if hasattr(self,'native_panel'):self.native_panel.overlay(c)
  c.create_text(10,12,anchor='nw',text='+Z ↑   X →    拖放積木；滾輪縮放；F8 原生功能物件',fill='#d7e5eb',font=('Microsoft JhengHei UI',10));self.draw3d()
 def frame_preview(self,mode='content',switch=True):
  self.navigation.reset();self.fly_eye=None
  self.preview_mode=mode;self.preview_zoom=1.;self.preview_pan=[0.,0.]
  if switch:self.tabs.select(self.preview_page)
  self.draw3d()
 def focus_selected(self):self.frame_preview('selected')
 def preset(self,yaw,elevation):self.projection.set('orthographic');self.navigation.reset();self.fly_eye=None;self.orbit=[yaw,elevation];self.preview_pan=[0.,0.];self.preview_zoom=1.;self.draw3d()
 def preview_pan_down(self,event):self.preview.focus_set();self.preview_drag=(event.x,event.y,(self.navigation.offset if self.projection.get()=='perspective' else self.preview_pan).copy())
 def preview_pan_move(self,event):
  if hasattr(self,'preview_drag'):
   x,y,p=self.preview_drag
   if self.projection.get()=='perspective':
    ca,sa=math.cos(self.orbit[0]),math.sin(self.orbit[0]);ce,se=math.cos(self.orbit[1]),math.sin(self.orbit[1]);right=[ca,0,-sa];up=[-sa*se,ce,-ca*se];dx=(event.x-x)*self.fly_pan_scale;dy=(event.y-y)*self.fly_pan_scale;self.navigation.offset=[p[i]-right[i]*dx+up[i]*dy for i in range(3)]
   else:self.preview_pan=[p[0]+event.x-x,p[1]+event.y-y]
   self.preview_interactive()
 def preview_up(self,event):
  if hasattr(self,'orbit_start'):
   x,y,_=self.orbit_start
   if abs(event.x-x)+abs(event.y-y)<4 and self.preview_frame:
    frame=self.preview_frame;w,h=frame['image_size'];xx=int(event.x*w/max(1,self.preview.winfo_width()));yy=int(event.y*h/max(1,self.preview.winfo_height()))
    if 0<=xx<w and 0<=yy<h:
     owner=frame['owners'][yy*w+xx]
     if owner:self.selected=frame['ids'][owner];self.refresh()
  self.preview_settled()
 def preview_interactive(self):
  self.preview_fast=True;self.draw3d()
  if self.preview_settle:self.root.after_cancel(self.preview_settle)
  self.preview_settle=self.root.after(180,self.preview_settled)
 def preview_settled(self):
  if self.preview_settle:self.root.after_cancel(self.preview_settle)
  self.preview_settle=None;self.preview_fast=False;self.draw3d()
 def preview_worker(self):
  while True:
   serial,scene,w,h,options=self.preview_requests.get()
   try:
    image,frame=viewport.render(scene,w,h,**options);frame['image_size']=(w,h);self.preview_results.put((serial,image,frame,None))
   except Exception as error:self.preview_results.put((serial,None,None,str(error)))
 def draw3d(self):
  if not hasattr(self,'preview') or not self.preview.winfo_ismapped():return
  # Throttle, not debounce: continuous mouse input must not postpone every frame.
  if self.preview_timer is None:self.preview_timer=self.root.after(16 if self.preview_fast else 1,self.request_preview)
 def request_preview(self):
  self.preview_timer=None;w=max(32,self.preview.winfo_width());h=max(32,self.preview.winfo_height());factor=min(1,900/w,650/h)*(.65 if self.preview_fast else 1);self.preview_serial+=1
  if self.projection.get()=='perspective' and self.fly_eye is None:
   import perspective
   cam=perspective.camera(self.scene,w,h,self.orbit[0],self.orbit[1],self.preview_mode,self.selected,tuple(sorted(self.hidden_effective())))
   self.fly_eye=cam['eye'];self.fly_pan_scale=max(.05,cam['fit_distance']/cam['focal'])
  options=dict(projection=self.projection.get(),eye=self.fly_eye,yaw=self.orbit[0],elevation=self.orbit[1],zoom=self.preview_zoom,mode=self.preview_mode,selected=self.selected,pan=tuple(p*factor for p in self.preview_pan),show_floor=self.show_floor.get(),hidden_ids=tuple(sorted(self.hidden_effective())),world_offset=tuple(self.navigation.offset))
  request=(self.preview_serial,copy.deepcopy(self.scene),max(32,round(w*factor)),max(32,round(h*factor)),options)
  try:self.preview_requests.get_nowait()
  except queue.Empty:pass
  self.preview_requests.put_nowait(request)
 def poll_preview(self):
  latest=None
  try:
   while True:latest=self.preview_results.get_nowait()
  except queue.Empty:pass
  if not latest:return
  serial,image,frame,error=latest
  if error:self.status.set('3D預覽失敗：'+error);return
  if set(frame.get('hidden_ids',()))!=self.hidden_effective():return # discard frames rendered before a visibility change
  origin=frame['camera']['origin'];self.navigation_label.set((('相機位置 X %.1f  Y %.1f  Z %.1f' if frame['camera'].get('projection')=='perspective' else '機位中心 X %.1f  Y %.1f  Z %.1f')%tuple(origin))+('｜鍵盤已啟用' if self.root.focus_get()==self.preview else '｜點預覽啟用鍵盤'))
  # Present completed frames while dragging; only exact-current frames may be used for picking.
  self.preview_frame=frame if serial==self.preview_serial else None;w=self.preview.winfo_width();h=self.preview.winfo_height()
  if image.size!=(w,h):image=image.resize((max(1,w),max(1,h)),resample=__import__('PIL.Image',fromlist=['Resampling']).Resampling.BILINEAR)
  self.preview_image=ImageTk.PhotoImage(image);c=self.preview;c.delete('all');c.create_image(0,0,image=self.preview_image,anchor='nw');c.create_text(10,10,anchor='nw',fill='#eef3f8',text=f"{frame.get('renderer','preview')} · {frame.get('render_ms',0):.1f} ms｜雙擊聚焦 · Home 積木全貌",font=('Microsoft JhengHei UI',10))
 def check(self):
  try:
   stats=e.validate(self.scene);messagebox.showinfo('工程檢查通過',f"{stats['objects']} 個物件／{stats['meshes']} 個網格／{stats['triangles']} 個三角面\n基本積木封閉／朝外、原生尺寸與索引、出生點地面檢查通過。\n原生開放網格保留來源旗標；不代表遊戲碰撞已驗證。")
  except Exception as error:messagebox.showerror('請先修正工程',str(error))
 def choose_game(self):
  p=filedialog.askdirectory(title='選擇含 BubbleFighter.exe 與 Packs 的單機版資料夾')
  if not p:return
  try:root=e.check_game(p);self.path.set(str(root));self.settings['game_root']=str(root);e.save_json(DATA/'settings.json',self.settings);self.status.set('路徑已確認：710單機版。')
  except Exception as error:messagebox.showerror('路徑不適用',str(error))
 def export(self):
  if self.busy:return
  try:e.validate(self.scene)
  except Exception as error:messagebox.showerror('工程無效',str(error));return
  folder=filedialog.askdirectory(title='選擇匯出父資料夾（將新建子資料夾）')
  if folder:
   out=Path(folder)/('BFMapExport-'+uuid.uuid4().hex[:8]);scene=copy.deepcopy(self.scene);self.busy=True;self.install_button.configure(state='disabled');self.status.set('隔離導出中；完成前禁止替換工程，不改遊戲包。')
   def work():
    try:e.export_scene(scene,out);self.messages.put(('exported',str(out)))
    except Exception as error:self.messages.put(('error',str(error)))
   threading.Thread(target=work,daemon=True).start()
 def install(self):
  if self.busy:return
  try:e.validate(self.scene);root=e.check_game(self.path.get(),stopped=True)
  except Exception as error:messagebox.showerror('暫不能安裝',str(error));return
  if not messagebox.askyesno('安裝到已確認的單機版',str(root)+'\n\n將新增獨立地圖；此工程先前安裝過時會更新該地圖。\n只備份並修改3個資源包，不注入程序、不修改線上服。\n原生物件以靜態方式匯出，已支援已驗證來源的重生牆、出生光圈與水面層／動畫；遊戲階段和水下人物可見性仍需實機驗收。繼續？'):return
  self.settings['game_root']=str(root);scene=copy.deepcopy(self.scene);job=DATA/'Jobs'/(datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]);self.busy=True;self.install_button.configure(state='disabled')
  def work():
   try:r=e.install(scene,root,job,lambda s:self.messages.put(('log',s)));self.messages.put(('installed',(r,str(job))))
   except Exception as error:self.messages.put(('error',str(error)))
  threading.Thread(target=work,daemon=True).start()
 def rollback(self):
  if self.busy:return
  job=self.settings.get('last_job')
  if not job:messagebox.showinfo('尚無安裝紀錄','目前沒有可撤銷的編輯器安裝。');return
  if not messagebox.askyesno('撤銷上次安裝','須先關閉遊戲。將恢復上次安裝前的3個資源包；其後若有其他修改，會拒絕覆蓋。繼續？'):return
  self.busy=True;self.install_button.configure(state='disabled')
  def work():
   try:e.commit_job(job,restore=True);self.messages.put(('rolled',job))
   except Exception as error:self.messages.put(('error',str(error)))
  threading.Thread(target=work,daemon=True).start()
 def poll(self):
  self.poll_preview()
  try:
   while True:
    kind,data=self.messages.get_nowait()
    if kind=='log':self.status.set(data);self.log.configure(state='normal');self.log.insert('end',data+'\n');self.log.see('end');self.log.configure(state='disabled')
    else:
     self.busy=False;self.install_button.configure(state='normal')
     if kind=='error':messagebox.showerror('作業停止',data);self.status.set('未宣稱完成；請查看錯誤與工作紀錄。')
     elif kind=='installed':
      result,job=data;self.scene['installation']=result['project']['installation'];self.settings['last_job']=job;e.save_json(DATA/'settings.json',self.settings);self.refresh();self.status.set(f"已安裝 ID {result['map_id']}：{result['title']}。請重開啟動器與遊戲；未代做遊戲驗證。");messagebox.showinfo('資源安裝完成',self.status.get()+'\n\n備份及可還原記錄：'+job)
     elif kind=='rolled':self.settings.pop('last_job',None);e.save_json(DATA/'settings.json',self.settings);self.status.set('已恢復上次安裝前的三個資源包。')
     elif kind=='exported':self.status.set('已導出：'+data);messagebox.showinfo('隔離導出完成','這是原生資源輸出，不是已安裝或已實機驗證。\n'+data)
  except queue.Empty:pass
  self.root.after(16,self.poll)
 def close(self):
  if self.busy:messagebox.showwarning('作業進行中','請等封包／替換完成，不要強制結束。');return
  if not self.confirm_discard('關閉'):return
  getattr(self.physical_keyboard,'restore_ime',lambda:None)();e.save_json(DATA/'autosave.bfmap.json',self.scene);self.map_panel.close();self.root.destroy()
def main():
 if len(sys.argv)==4 and sys.argv[1] in ('--render-preview','--render-perspective'):
  scene=json.loads(Path(sys.argv[2]).read_text('utf-8'));e.validate(scene);image,frame=viewport.render(scene,800,500,projection='perspective' if sys.argv[1]=='--render-perspective' else 'orthographic');image.save(sys.argv[3]);e.save_json(str(sys.argv[3])+'.json',dict(version=e.VERSION,size=list(image.size),triangles=frame['triangles'],mode='content',depth_buffer=True,renderer=frame.get('renderer'),render_ms=frame.get('render_ms')));return
 if len(sys.argv)>2 and sys.argv[1]=='--rollback-job':e.commit_job(sys.argv[2],restore=True);return
 root=tk.Tk();Editor(root);root.mainloop()
if __name__=='__main__':main()
