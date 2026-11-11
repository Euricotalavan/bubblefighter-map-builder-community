"""Native feature object UI inside the official editor, not a JSON injection tool."""
import tkinter as tk
from tkinter import ttk,messagebox
from PIL import ImageTk
import copy,json
import native_features as nf,native_minimap

CHOICES=[('重生牆控制組','start_barrier','red'),('紅隊出生光圈','spawn_aura','red'),('藍隊出生光圈','spawn_aura','blue'),('環境音點','sound_emitter','red'),('紅隊識別標記','team_marker','red'),('藍隊識別標記','team_marker','blue'),('戰術大小地圖','minimap','red'),('原生動畫水面','water_surface','red')]
class NativePanel:
 def __init__(self,editor):
  self.ed=editor;self.selected='';self.loading=False;self.window=None;self.page=ttk.Frame(editor.tabs);editor.tabs.add(self.page,text='基本物件');canvas=tk.Canvas(self.page,highlightthickness=0);scroll=ttk.Scrollbar(self.page,orient='vertical',command=canvas.yview);canvas.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True);self.frame=ttk.Frame(canvas,padding=8);item=canvas.create_window(0,0,window=self.frame,anchor='nw');self.frame.bind('<Configure>',lambda event:canvas.configure(scrollregion=canvas.bbox('all')));canvas.bind('<Configure>',lambda event:canvas.itemconfigure(item,width=event.width));self.vars={};self.widgets={};self._image=None;self._form_baseline=None;self.phase=tk.StringVar(value='等待');self.target=tk.StringVar(value='整組位移');self.last_target='整組位移'
  ttk.Label(self.frame,text='基本物件｜重生牆／出生光圈／隊伍圖標／水面／音點／大小地圖',font=('Microsoft JhengHei UI',11,'bold')).pack(anchor='w')
  ttk.Label(self.frame,text='710 相位與水下人物仍待實機；編輯器預覽不是遊戲通過證據。',foreground='#8a4a19').pack(anchor='w')
  source=ttk.Frame(self.frame);source.pack(fill='x',pady=3);ttk.Label(source,text='水站來源重建：').pack(side='left')
  ttk.Button(source,text='雙隊完整重生牆',command=lambda:self.ed.workshop_panel.add_basic_source('barriers')).pack(side='left',padx=3)
  ttk.Button(source,text='雙隊光圈與圖標',command=lambda:self.ed.workshop_panel.add_basic_source('auras')).pack(side='left',padx=3)
  assembly=ttk.Frame(self.frame);assembly.pack(fill='x');self.assembly_choice=ttk.Combobox(assembly,state='readonly',width=22);self.assembly_choice.pack(side='left')
  ttk.Button(assembly,text='保存選取為基本組件',command=lambda:self.ed.workshop_panel.capture_basic()).pack(side='left',padx=3)
  ttk.Button(assembly,text='放置基本組件 X+40',command=lambda:self.ed.workshop_panel.stamp_basic()).pack(side='left',padx=3)
  row=ttk.Frame(self.frame);row.pack(fill='x',pady=5);self.choice=ttk.Combobox(row,state='readonly',values=[x[0] for x in CHOICES],width=21);self.choice.current(0);self.choice.pack(side='left');ttk.Button(row,text='新增功能物件',command=self.add).pack(side='left',padx=4);ttk.Button(row,text='來源／階段',command=self.source).pack(side='left');ttk.Button(row,text='大小地圖預覽',command=self.preview).pack(side='left',padx=4)
  phase_row=ttk.Frame(self.frame);phase_row.pack(fill='x');ttk.Label(phase_row,text='牆顯示模擬（不等於實機）').pack(side='left');phase=ttk.Combobox(phase_row,textvariable=self.phase,state='readonly',values=['等待','開戰','回合結束'],width=12);phase.pack(side='left');phase.bind('<<ComboboxSelected>>',lambda event:self.ed.draw())
  ttk.Label(phase_row,text='  牆的位置欄位：').pack(side='left');self.target_widget=ttk.Combobox(phase_row,textvariable=self.target,state='readonly',values=['整組位移','紅隊基地位移','藍隊基地位移'],width=15);self.target_widget.pack(side='left');self.target_widget.bind('<<ComboboxSelected>>',self.target_changed)
  body=ttk.Panedwindow(self.frame,orient='horizontal');body.pack(fill='both',expand=True);left=ttk.Frame(body);right=ttk.Frame(body);body.add(left,weight=1);body.add(right,weight=2)
  self.list=tk.Listbox(left,exportselection=False,width=24,height=13);self.list.pack(fill='both',expand=True);self.list.bind('<<ListboxSelect>>',self.choose)
  actions=ttk.Frame(left);actions.pack(fill='x');ttk.Button(actions,text='刪除物件',command=self.delete).pack(side='left');ttk.Button(actions,text='復原',command=editor.un_do).pack(side='left');ttk.Button(actions,text='重做',command=editor.re_do).pack(side='left')
  self.kind=tk.StringVar();ttk.Label(right,textvariable=self.kind,font=('Microsoft JhengHei UI',10,'bold')).grid(row=0,column=0,columnspan=2,sticky='w')
  fields=[('label','名稱'),('x','位置 X'),('y','位置 Y'),('z','位置 Z'),('rotation','旋轉 °'),('scale','比例'),('sound_key','原生音源識別'),('xmin','圖範圍 X 最小'),('zmin','圖範圍 Z 最小'),('xmax','圖範圍 X 最大'),('zmax','圖範圍 Z 最大')]
  for n,(key,label) in enumerate(fields,1):
   ttk.Label(right,text=label).grid(row=n,column=0,sticky='w',padx=3,pady=2);v=tk.StringVar();self.vars[key]=v
   if key=='sound_key':w=ttk.Combobox(right,textvariable=v,values=sorted(nf.sounds()['sounds']),width=28)
   else:w=ttk.Entry(right,textvariable=v,width=28)
   w.grid(row=n,column=1,sticky='ew',padx=4,pady=2);w.bind('<Return>',lambda event:self.apply());w.bind('<Escape>',lambda event:self.cancel());self.widgets[key]=w
  self.enabled=tk.BooleanVar(value=True);self.follow=tk.BooleanVar(value=True);ttk.Checkbutton(right,text='啟用導出（不是編輯器隱藏）',variable=self.enabled).grid(row=12,column=0,columnspan=2,sticky='w');self.follow_widget=ttk.Checkbutton(right,text='投影跟隨主地板範圍（不改可走邊界）',variable=self.follow);self.follow_widget.grid(row=13,column=0,columnspan=2,sticky='w')
  row=ttk.Frame(right);row.grid(row=14,column=0,columnspan=2,sticky='ew',pady=5);ttk.Button(row,text='套用屬性',command=self.apply).pack(side='left');ttk.Button(row,text='取消欄位修改',command=self.cancel).pack(side='left',padx=4);ttk.Button(row,text='清除過期烘焙',command=self.clear_bake).pack(side='left')
  right.columnconfigure(1,weight=1);self.status=tk.StringVar(value='按原生功能／F8，將舊版功能升級為可編輯物件（只改記憶體副本）。');ttk.Label(self.frame,textvariable=self.status,wraplength=680).pack(fill='x',pady=4)
  images=ttk.LabelFrame(self.frame,text='地圖圖像（與3D共用目前工程）',padding=5);images.pack(fill='x',pady=5)
  ttk.Button(images,text='大小地圖圖示／座標校準',command=lambda:self.open_presentation(0)).pack(side='left',padx=3)
  ttk.Button(images,text='地圖清單空中照片',command=lambda:self.open_presentation(1)).pack(side='left',padx=3)
  editor.root.bind('<F8>',lambda event:self.show());self.refresh()
 def open_presentation(self,tab=0):
  if self.ed.busy or not self.ed.resolve_pending():return
  from map_presentation_ui import PresentationDialog
  self.presentation_dialog=PresentationDialog(self.ed,tab)
 def current(self):return next((x for x in self.ed.scene.get('native_features',[]) if x['id']==self.selected),None)
 def target_changed(self,event=None):
  new=self.target.get();self.target.set(self.last_target)
  if not self.resolve_pending():return
  self.target.set(new);self.last_target=new;self.form()
 def show(self):
  if 'native_feature_schema' not in self.ed.scene:
   self.ed.snapshot();self.ed.scene=nf.migrate(self.ed.scene);self.ed.refresh();self.status.set('已在記憶體升級；未覆寫原工程。來源、相位和未知欄位均保留，請另存新版。')
  self.ed.tabs.select(self.page)
  if not self.has_pending_edits():self.refresh()
 def refresh(self):
  self.loading=True;fs=self.ed.scene.get('native_features',[]);self.list.delete(0,'end')
  for f in fs:self.list.insert('end',('✓ ' if f.get('enabled') else '○ ')+f.get('label',nf.KINDS[f['kind']])+' · '+f.get('team',''))
  if self.selected not in {f['id'] for f in fs}:self.selected=fs[0]['id'] if fs else ''
  for i,f in enumerate(fs):
   if f['id']==self.selected:self.list.selection_set(i);self.list.see(i)
  self.loading=False;self.form()
 def choose(self,event=None):
  if self.loading:return
  values=self.list.curselection();fs=self.ed.scene.get('native_features',[])
  if values and values[0]<len(fs):
   new=fs[values[0]]['id']
   if new!=self.selected and not self.resolve_pending():
    self.list.selection_clear(0,'end')
    for i,f in enumerate(fs):
     if f['id']==self.selected:self.list.selection_set(i)
    return
   self.selected=new;self.form()
 def form_state(self):return dict(values={k:v.get() for k,v in self.vars.items()},enabled=self.enabled.get(),follow=self.follow.get())
 def has_pending_edits(self):return bool(self.current() and self._form_baseline is not None and self.form_state()!=self._form_baseline)
 def resolve_pending(self):
  if not self.has_pending_edits():return True
  answer=messagebox.askyesnocancel('尚有未套用欄位','先套用欄位再繼續？\n是：套用；否：捨棄欄位；取消：留在目前欄位。',parent=self.ed.root)
  if answer is None:return False
  if answer:return bool(self.apply())
  self.cancel();return True
 def form(self):
  f=self.current();self.loading=True
  for key,v in self.vars.items():v.set('')
  if not f:self.kind.set('未選取功能物件');self.loading=False;self._form_baseline=None;return
  self.kind.set(nf.KINDS[f['kind']]+'｜隊伍 '+f.get('team','')+'｜'+f['id']);bounds=native_minimap.bounds(self.ed.scene) if f['kind']=='minimap' else (nf.floor_bounds(self.ed.scene) if f.get('follow_floor') else f.get('bounds',[0,0,0,0]));values=dict(label=f['label'],x=f['position'][0],y=f['position'][1],z=f['position'][2],rotation=f.get('rotation',0),scale=f.get('scale',1),sound_key=f.get('sound_key',''),xmin=bounds[0],zmin=bounds[1],xmax=bounds[2],zmax=bounds[3])
  self.target_widget.configure(state='readonly' if f['kind']=='start_barrier' else 'disabled')
  if f['kind']=='start_barrier' and self.target.get()!='整組位移':
   pos=f.get('red_offset' if self.target.get()=='紅隊基地位移' else 'blue_offset',[0,0,0]);values.update(x=pos[0],y=pos[1],z=pos[2])
  for key,v in values.items():self.vars[key].set(format(v,'.12g') if isinstance(v,(int,float)) else str(v))
  for key,w in self.widgets.items():
   enabled=(key=='sound_key' and f['kind']=='sound_emitter') or (key in ('xmin','zmin','xmax','zmax') and f['kind']=='minimap') or key in ('label','x','y','z','rotation','scale')
   if key=='scale' and f['kind']=='start_barrier':enabled=False
   if f['kind']=='minimap' and key in ('x','y','z','rotation','scale'):enabled=False
   if f['kind']=='minimap' and key in ('xmin','zmin','xmax','zmax') and self.ed.scene.get('metadata',{}).get('map_presentation',{}).get('enabled'):enabled=False
   if f['kind']=='sound_emitter' and key in ('rotation','scale'):enabled=False
   if f['kind']=='start_barrier' and self.target.get()!='整組位移' and key=='rotation':enabled=False
   w.configure(state='normal' if enabled else 'disabled')
  self.enabled.set(f['enabled']);self.follow.set(f.get('follow_floor',True));self.follow_widget.configure(state='normal' if f['kind']=='minimap' and not self.ed.scene.get('metadata',{}).get('map_presentation',{}).get('enabled') else 'disabled');self.loading=False
  self._form_baseline=self.form_state()
  self.status.set(nf.PHASES[f['kind']]+'；位置／旋轉可修改。原生來源和階段綁定不可任意改旗標。')
 def commit(self,s,selection=None):
  if self.ed.busy:return
  self.ed.snapshot();self.ed.scene=s
  if selection:self.selected=selection
  if not self.ed.selected_object():self.ed.selected='floor'
  self.ed.refresh();self.refresh();self.ed.status.set('原生功能已變更；可復原／重做，尚未寫入遊戲。')
 def add(self):
  if self.ed.busy:return
  if not self.resolve_pending():return
  _,kind,team=CHOICES[max(0,self.choice.current())]
  try:s,i=nf.add(self.ed.scene,kind,team);self.commit(s,i)
  except Exception as ex:messagebox.showerror('無法新增原生物件',str(ex),parent=self.ed.root)
 def apply(self):
  f=self.current()
  if not f or self.ed.busy:return False
  try:
   values=dict(label=self.vars['label'].get(),position=[float(self.vars[x].get()) for x in ('x','y','z')],rotation=float(self.vars['rotation'].get()),scale=float(self.vars['scale'].get()),enabled=self.enabled.get())
   if f['kind']=='start_barrier' and self.target.get()!='整組位移':values['red_offset' if self.target.get()=='紅隊基地位移' else 'blue_offset']=values.pop('position')
   if f['kind']=='sound_emitter':values['sound_key']=self.vars['sound_key'].get()
   if f['kind']=='minimap':values.update(follow_floor=self.follow.get(),bounds=[float(self.vars[k].get()) for k in ('xmin','zmin','xmax','zmax')])
   s=nf.update(self.ed.scene,f['id'],values)
   if s!=self.ed.scene:self.commit(s,f['id'])
   self.status.set('已套用；原生材質、控制名稱與動畫來源保持綁定。710行為未自動標成通過。')
   self.form();return True
  except Exception as ex:messagebox.showerror('屬性無效；工程未變',str(ex),parent=self.ed.root);return False
 def cancel(self):self.form();self.status.set('已取消未套用欄位；場景模型沒有改變。')
 def delete(self):
  f=self.current()
  if not f or self.ed.busy:return
  if not self.resolve_pending():return
  if not messagebox.askyesno('刪除原生功能物件','只從目前測試／編輯工程刪除「'+f['label']+'」及其受控子件；不刪檔案，可復原。繼續？',parent=self.ed.root):return
  try:self.commit(nf.delete(self.ed.scene,f['id']))
  except Exception as ex:messagebox.showerror('未刪除',str(ex),parent=self.ed.root)
 def source(self):
  f=self.current()
  if not f:return
  try:source=nf.verify_sources()
  except Exception as ex:messagebox.showerror('來源驗證失敗',str(ex),parent=self.ed.root);return
  w=tk.Toplevel(self.ed.root);w.title('原生來源與驗收限制');w.geometry('800x520');text=tk.Text(w,wrap='word');text.pack(fill='both',expand=True);text.insert('end',json.dumps(dict(object=f,phase=nf.PHASES[f['kind']],source=source,offline_only=True,water_in_game_not_verified=True),ensure_ascii=False,indent=2));text.configure(state='disabled');ttk.Button(w,text='返回編輯',command=w.destroy).pack()
 def preview(self):
  try:s=nf.compiled(self.ed.scene);im=native_minimap.tactical(s,(512,512))
  except Exception as ex:messagebox.showerror('尚不能預覽',str(ex),parent=self.ed.root);return
  w=tk.Toplevel(self.ed.root);w.title('戰術圖預覽｜與導出同一投影');w.geometry('540x580');self._image=ImageTk.PhotoImage(im);ttk.Label(w,image=self._image).pack();ttk.Label(w,text='X向右、Z向上；紅藍點為出生點。不是實機驗收。').pack();ttk.Button(w,text='返回編輯',command=w.destroy).pack()
 def clear_bake(self):
  if not messagebox.askyesno('清除場景烘焙','只清除此工程副本內的烘焙UV1／光照綁定，保留模型、原材質及來源；可復原。繼續？',parent=self.ed.root):return
  self.commit(nf.clear_lightmaps(self.ed.scene))
 def overlay(self,canvas):
  for f in self.ed.scene.get('native_features',[]):
   x,y=self.ed.screen(f['position'][0],f['position'][2]);color='#f46c63' if f.get('team')=='red' else '#66bdf4';tags=('nf:'+f['id'],);canvas.create_oval(x-7,y-7,x+7,y+7,outline=color,width=2,dash=() if f['enabled'] else (2,2),tags=tags);canvas.create_text(x+10,y,text=nf.KINDS[f['kind']],fill=color,anchor='w',tags=tags)
 def phase_hidden(self):return {i for f in self.ed.scene.get('native_features',[]) if f['kind']=='start_barrier' and self.phase.get()=='開戰' for i in f.get('bindings',[])}
