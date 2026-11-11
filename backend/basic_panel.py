"""Categorized editable primitives plus explicit links to native source examples."""
from tkinter import ttk
from types import SimpleNamespace
import engine as e,advanced_prefabs as adv,native_library as lib
class BasicPanel:
 def __init__(self,editor,parent,labels):
  self.editor=editor;self.labels=labels;self.group=__import__('tkinter').StringVar(value='特殊牆／凳型')
  ttk.Label(parent,text='參數積木可改尺寸／貼圖；非原圖複製').pack(anchor='w')
  c=ttk.Combobox(parent,textvariable=self.group,values=['全部積木']+list(adv.GROUPS)+['原生對照（可縮放）'],state='readonly');c.pack(fill='x',pady=4);c.bind('<<ComboboxSelected>>',lambda event:self.populate())
  frame=ttk.Frame(parent);frame.pack(fill='both',expand=True);self.tree=ttk.Treeview(frame,show='tree',height=8,selectmode='browse');self.tree.column('#0',width=250);scroll=ttk.Scrollbar(frame,orient='vertical',command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True)
  self.info=ttk.Label(parent,wraplength=260,justify='left',text='拖到俯視畫面，或選取後加入中心。\n原生對照另外保留1:1尺寸與UV。');self.info.pack(fill='x',pady=6)
  ttk.Button(parent,text='加入中心／雙擊加入',command=self.insert).pack(fill='x');self.tree.bind('<<TreeviewSelect>>',lambda event:self.describe());self.tree.bind('<ButtonPress-1>',self.down);self.tree.bind('<ButtonRelease-1>',self.up);self.tree.bind('<Double-Button-1>',lambda event:self.insert());self.populate()
 def populate(self):
  self.tree.delete(*self.tree.get_children());group=self.group.get()
  if group=='原生對照（可縮放）':
   for aid in lib.manifest().get('featured_examples',[]):self.tree.insert('','end',iid='native:'+aid,text=lib.asset(aid)['label'])
  else:
   kinds=[k for xs in adv.GROUPS.values() for k in xs] if group=='全部積木' else adv.GROUPS[group]
   for key in dict.fromkeys(kinds):self.tree.insert('','end',iid=key,text={'spawn:red':'紅隊出生點','spawn:blue':'藍隊出生點'}.get(key,self.labels.get(key,key)))
 def describe(self):
  ids=self.tree.selection()
  if not ids:return
  key=ids[0]
  if key.startswith('native:'):
   a=lib.asset(key.split(':',1)[1]);self.info.configure(text='原生對照：初始原尺寸／原UV，可縮放\n'+a['source']['map']+'\nXYZ '+' × '.join(f'{v:.2f}' for v in a['size'])+'\n保留來源碰撞旗標；可站立性待實測。')
  else:
   kind=key.split(':')[0];s=e.prefab_size(kind);extra='可調細分段數。' if kind in adv.CURVES else ''
   if kind=='curved_wall':extra+=' 可調90～180°與牆厚。'
   if kind=='bench_wall':extra='座面／靠背／四腳為封閉實體；不是原生長凳一比一複製。'
   self.info.configure(text='可編輯參數積木\n預設XYZ '+' × '.join(f'{v:g}' for v in s)+'\n'+extra+'\n可改尺寸／旋轉／貼圖；遊戲內試走仍需確認。')
 def down(self,event):self.drag=(self.tree.identify_row(event.y),event.x_root,event.y_root)
 def up(self,event):
  if not hasattr(self,'drag'):return
  key,x,y=self.drag;del self.drag
  if not key or abs(event.x_root-x)+abs(event.y_root-y)<5:return
  ed=self.editor;cx=event.x_root-ed.canvas.winfo_rootx();cy=event.y_root-ed.canvas.winfo_rooty()
  if 0<=cx<ed.canvas.winfo_width() and 0<=cy<ed.canvas.winfo_height():self.add(key,event)
 def insert(self):
  ids=self.tree.selection()
  if ids:self.add(ids[0])
 def add(self,key,event=None):
  ed=self.editor
  if key.startswith('native:'):
   x,z=ed.world(event.x_root-ed.canvas.winfo_rootx(),event.y_root-ed.canvas.winfo_rooty()) if event else ed.center;ed.library_panel.add(key.split(':',1)[1],x,z);return
  kind,_,team=key.partition(':');ed.palette=(kind,team or None);ed.palette_up(event or SimpleNamespace(x_root=-10000,y_root=-10000))
