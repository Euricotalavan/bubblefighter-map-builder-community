"""Official native readyMarker and water animation compiler; no branch-path dependency."""
from pathlib import Path
import json,copy,math,struct,base64,io,numpy as np
from PIL import Image,ImageDraw,ImageFont
import engine as e,native_library as lib,wb_codec as wb,x_native
import native_barrier_pipeline as barrier_fix,native_environment_pipeline
E=e.ASSETS/'native_features/sources'
def load(scene):lib.asset.cache_clear();lib.register_scene_assets(scene)

def asset(scene,obj):load(scene);return copy.deepcopy(lib.asset(obj['asset_id']))

def numbers(doc,b):return doc.prefix(b)[0]

def direct_blocks(doc,b):
 inside=[c for c in doc.blocks if b['brace']<c['start']<b['end']]
 return [c for c in inside if not any(p['brace']<c['start']<p['end'] for p in inside if p is not c)]

def raw_mesh(doc,name):
 b=doc.meshes[name];nums=numbers(doc,b);nv=int(nums[0]);vs=[list(map(float,nums[1+3*i:4+3*i])) for i in range(nv)];q=1+3*nv;nf=int(nums[q]);q+=1;polys=[]
 for _ in range(nf):n=int(nums[q]);polys.append(list(map(int,nums[q+1:q+1+n])));q+=n+1
 m=doc.read(name);nb=doc.child(b,'MeshNormals');nn=numbers(doc,nb);count=int(nn[0]);ns=[list(map(float,nn[1+3*i:4+3*i])) for i in range(count)];q=1+3*count;assert int(nn[q])==nf;q+=1;np_=[]
 for _ in range(nf):n=int(nn[q]);np_.append(list(map(int,nn[q+1:q+1+n])));q+=n+1
 out=[];norm=[];uv=[];fs=[]
 for fi,p in enumerate(polys):
  for j in range(1,len(p)-1):
   off=len(out)
   for corner in (0,j,j+1):idx=p[corner];out.append(vs[idx]);uv.append(m['uv'][idx]);norm.append(ns[np_[fi][corner]])
   fs.append([off,off+1,off+2])
 return out,fs,norm,uv,m['material_values'][0]

def animation_blocks(doc):
 tx=doc.tx;out=[]
 for i,(typ,value) in enumerate(tx):
  if typ!=1 or value!='Animation':continue
  j=i+1;label=None
  if tx[j][0] in (1,2):label=tx[j][1];j+=1
  if tx[j][0]!=10:continue
  end=doc.pairs[j];refs=[tx[q+1][1] for q in range(j+1,end-1) if tx[q][0]==10 and tx[q+1][0] in (1,2) and tx[q+2][0]==11];keys=[]
  for q in range(j+1,end):
   if tx[q]!=(1,'AnimationKey'):continue
   brace=q+1
   if tx[brace][0] in (1,2):brace+=1
   assert tx[brace][0]==10;n=[]
   for k in range(brace+1,doc.pairs[brace]):
    if tx[k][0] in (3,6,7,8):n.extend(tx[k][1])
   kt,nk=map(int,n[:2]);z=2;rows=[]
   for _ in range(nk):time,nv=map(int,n[z:z+2]);rows.append(dict(time=time,values=list(map(float,n[z+2:z+2+nv]))));z+=2+nv
   assert z==len(n);keys.append(dict(type=kt,keys=rows))
  out.append(dict(name=label,refs=refs,channels=keys))
 return out

def emit_animations(items):
 chunks=[]
 for item in items:
  body=b''.join(struct.pack('<H',10)+e.name(ref)+struct.pack('<H',11) for ref in item['refs'])
  for channel in item['channels']:
   payload=e.ints([channel['type'],len(channel['keys'])])
   for row in channel['keys']:payload+=e.ints([row['time'],len(row['values'])])+e.floats(row['values'])
   body+=e.block('AnimationKey',payload)
  chunks.append(e.block('Animation',body,item['name']))
 return e.block('AnimationSet',b''.join(chunks),'NSW_NativeSpawnAnimation') if chunks else b''

def emit_frame(doc,b,materials):
 body=b''
 for child in direct_blocks(doc,b):
  if child['kind']=='FrameTransformMatrix':body+=e.block('FrameTransformMatrix',e.floats(numbers(doc,child)))
  elif child['kind']=='Frame':body+=emit_frame(doc,child,materials)
  elif child['kind']=='Mesh':
   vs,fs,ns,uv,_=raw_mesh(doc,child['name']);body+=e.binary_mesh(child['name'],vs,fs,materials[child['name']],uv,ns)
  else:raise ValueError('Unexpected native aura Frame child '+child['kind'])
 return e.block('Frame',body,b['name'])

def placement(obj,info,scene):
 a=asset(scene,obj);scale=lib.scale_factors(obj);angle=math.radians(obj.get('rotation',0));c=math.cos(angle);s=math.sin(angle)
 # lib.rotate uses X'=X*cos+Z*sin; row-vector matrix below must match it exactly.
 def trans(v):m=np.eye(4);m[3,:3]=v;return m
 anchor=np.array(info['source_anchor']);centre=np.array(info['preview_asset_center']);rot=np.array([[c,0,-s,0],[0,1,0,0],[s,0,c,0],[0,0,0,1]],float)
 return trans(-anchor)@np.diag([info['uniform_scale']]*3+[1.])@trans(-centre)@np.diag([*scale,1.])@rot@trans(obj['position'])

def transform(v,m):return (np.array([*v,1.])@m)[:3].tolist()

def insert_declarations(raw,definitions):
 """Native loader-safe global Material declarations before any model block."""
 assert raw[8:12]==b'bin ';p=16;depth=0;previous=None
 while p<len(raw):
  start=p;typ=struct.unpack_from('<H',raw,p)[0];p+=2;value=None
  if typ in (1,2):n=struct.unpack_from('<I',raw,p)[0];p+=4;value=raw[p:p+n].decode('ascii');p+=n
  elif typ==3:p+=4
  elif typ==5:p+=16
  elif typ in (6,7):n=struct.unpack_from('<I',raw,p)[0];p+=4+n*4
  elif typ==10:depth+=1
  elif typ==11:depth-=1
  if typ==1 and value in ('Mesh','Frame') and depth==0 and previous!=31:return raw[:start]+b''.join(definitions)+raw[start:]
  previous=typ
 raise ValueError('No model boundary for native material declarations')

def insert_mesh_record(doc,rec):
 cut=next((i for i,r in enumerate(doc['records']) if r['kind']!=0),len(doc['records']));doc['records'].insert(cut,rec)

def append_world_children(raw,children):
 """Keep one native Frame_World root, not D3DX's synthetic multi-root wrapper.

 710 map201 A/B: identical mesh/material/animation bytes fail loading with five
 roots and enter the map with these four new groups parented to identity World.
 Preserve all existing bytes and insert only before World's closing token.
 """
 if raw[8:16]!=b'bin 0032':raise ValueError('Native animation assembly requires binary32 X')
 doc=x_native.Document(raw);frames=[f for f in doc.blocks if f['kind']=='Frame']
 roots=[f for f in frames if not any(g['start']<f['start']<g['end'] for g in frames)]
 if len(roots)!=1 or roots[0]['name']!='Frame_World':raise ValueError('動畫層必須只有一個 Frame_World 根節點')
 world=roots[0];matrix=doc.child(world,'FrameTransformMatrix')
 if not matrix or numbers(doc,matrix)!=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]:raise ValueError('Frame_World 非單位矩陣，拒絕猜測世界座標')
 p=16;index=0
 while p<len(raw):
  start=p;typ=struct.unpack_from('<H',raw,p)[0];p+=2
  if index==world['end']:
   if typ!=11:raise ValueError('Frame_World closing token mismatch')
   return raw[:start]+children+raw[start:]
  if typ in (1,2):n=struct.unpack_from('<I',raw,p)[0];p+=4+n
  elif typ==3:p+=4
  elif typ==5:p+=16
  elif typ in (6,7):n=struct.unpack_from('<I',raw,p)[0];p+=4+n*4
  index+=1
 raise ValueError('Frame_World closing boundary missing')

def ensure_animation_layer(out,result):
 folder=Path(out)/'Maps'/result['key'];xp=folder/'track_ani.x';wp=folder/'track_ani.wb'
 if not xp.exists():
  matrix=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];xp.write_bytes((e.ASSETS/'x-template-prefix.bin').read_bytes()+e.block('Frame',e.block('FrameTransformMatrix',e.floats(matrix)),'Frame_World'))
 if not wp.exists():
  doc=wb.decode((folder/'track.wb').read_bytes());doc['records']=[];wp.write_bytes(wb.encode(doc))
 result['paths'][f"Maps/{result['key']}/track_ani.x"]=xp;result['paths'][f"Maps/{result['key']}/track_ani.wb"]=wp

def wrap(previous):
 def export(scene,out,map_id=186,key=None):
  cfg=scene.get('metadata',{}).get('native_spawn_water_fix')
  if not cfg or not (cfg.get('spawn_auras') or cfg.get('water_bindings')):
   result=previous(scene,out,map_id,key);ensure_animation_layer(out,result);return result
  load(scene);objects={o['id']:o for o in scene['objects']};pool={f'M{map_id}_'+v['object_id']+'_'+p['name']:(v,objects[v['object_id']],p) for v in cfg['water_bindings'] for p in lib.asset(objects[v['object_id']]['asset_id'])['parts']};old=e.binary_mesh
  def alias(label,*args,**kwargs):return old(pool[label][0]['native_output_name'] if label in pool else label,*args,**kwargs)
  e.binary_mesh=alias
  try:result=previous(scene,out,map_id,key)
  finally:e.binary_mesh=old
  ensure_animation_layer(out,result)
  root=Path(out);key=result['key'];folder=root/'Maps'/key;track_path=folder/'track.x';ani_path=folder/'track_ani.x';track=wb.decode((folder/'track.wb').read_bytes());ani=wb.decode((folder/'track_ani.wb').read_bytes());track_doc=x_native.Document(track_path.read_bytes());ani_defined=set(x_native.Document(ani_path.read_bytes()).materials);defs_static=[];defs_ani=[];static_meshes=[];ani_frames=[];new_animations=[];receipts=[]
  # Pool: same existing geometry, correct native ani_ identity and native WB animation/material in BOTH layers.
  for old_label,(binding,o,part) in pool.items():
   rec=next(r for r in track['records'] if r['kind']==0 and wb.display(r['name_hex'])==old_label);label=binding['native_output_name'];generated=copy.deepcopy(rec['materials'][0]);native_mat=copy.deepcopy(part['material']);native_mat.update(name_hex=generated['name_hex'],texture_hex=generated['texture_hex'],texture_field=0,has_lightmap=0);native_mat.pop('lightmap_hex',None);rec.update(name_hex=wb.text(label),surface_property_hex=lib.asset(o['asset_id'])['surface_property_hex'],materials=[native_mat]);ani_rec=copy.deepcopy(rec)
   p,vs,ns=lib.parts(o)[0];centre=[(min(v[k] for v in vs)+max(v[k] for v in vs))/2 for k in range(3)];local=[[v[k]-centre[k] for k in range(3)] for v in vs];matrix=[1,0,0,0,0,1,0,0,0,0,1,0,*centre,1];name=wb.display(generated['name_hex'])
   if name not in ani_defined:defs_ani.append(e.native_material(name,p['material_values'],wb.display(generated['texture_hex'])));ani_defined.add(name)
   ani_frames.append(e.block('Frame',e.block('FrameTransformMatrix',e.floats(matrix))+old(label,local,p['faces'],name,p['uv'],ns),'Frame_'+label));ani['records'].append(ani_rec);result['native_labels']=[label if x==old_label else x for x in result['native_labels']];receipts.append(dict(kind='water',name=label,source='rel_Forest03_Waterfall/ani_Object200',uv_animation_counts=[x['count'] for x in native_mat['animation']['channels']],geometry_unchanged=True,static_and_animated=True))
  src_doc=x_native.Document((E/'rel_Village01_Byway/track_ani.x').read_bytes());world=next(b for b in src_doc.blocks if b['kind']=='Frame' and b['name']=='Frame_World');world_matrix=next(b for b in direct_blocks(src_doc,world) if b['kind']=='FrameTransformMatrix');assert np.allclose(numbers(src_doc,world_matrix),np.eye(4).flatten()),'Unexpected native World transform';src_static=wb.decode((E/'rel_Village01_Byway/track.wb').read_bytes());src_ani=wb.decode((E/'rel_Village01_Byway/track_ani.wb').read_bytes());sr={wb.display(r['name_hex']):r for r in src_static['records'] if r['kind']==0};ar={wb.display(r['name_hex']):r for r in src_ani['records'] if r['kind']==0};animations=animation_blocks(src_doc)
  for info in cfg['spawn_auras']:
   obj=objects[info['object_id']];load(scene);parts={p['name']:(p,vs,ns) for p,vs,ns in lib.parts(obj)};M=placement(obj,info,scene);materials={};frame_names=set();frame_nodes=[]
   for label in info['native_names']:
    p,vs,ns=parts[label];matname='NSW_'+label;materials[label]=matname;filename='NSW_common_'+info['team'].capitalize()+'_spawn02.dds';payload=(E/filename.removeprefix('NSW_')).read_bytes()
    for prefix in ['Maps','Dds/Maps']:
     internal=f'{prefix}/{key}/{filename}';q=root/internal;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(payload);result['paths'][internal]=q
    vals=src_doc.read(label)['material_values'][0];defs_static.append(e.native_material(matname,vals,filename));defs_ani.append(e.native_material(matname,vals,filename));static_meshes.append(old(label,vs,p['faces'],matname,p['uv'],ns))
    for target,source in [(track,sr),(ani,ar)]:
     rec=copy.deepcopy(source[label]);rec.pop('source_offset',None);rec.pop('source_end',None);rec['material_indices']=[0];mat=rec['materials'][0];mat.update(name_hex=wb.text(matname),texture_hex=wb.text(filename),texture_field=0);source_c=[struct.unpack('<f',struct.pack('<I',u))[0] for u in rec['center_bits']];rec['center_bits']=list(map(e.bits,transform(source_c,M)));insert_mesh_record(target,rec)
    mesh_b=src_doc.meshes[label];anc=[b for b in src_doc.blocks if b['kind']=='Frame' and b['brace']<mesh_b['start']<b['end'] and b['name']!='Frame_World'];top=max(anc,key=lambda b:b['end']-b['start']);frame_nodes.append(top);frame_names.update(b['name'] for b in anc)
    result['native_labels'].append(label)
   unique={b['start']:b for b in frame_nodes};children=b''.join(emit_frame(src_doc,b,materials) for b in unique.values());ani_frames.append(e.block('Frame',e.block('FrameTransformMatrix',e.floats(M.flatten().tolist()))+children,'NSW_Placement_'+info['team']));chosen=[a for a in animations if set(a['refs']) & frame_names];new_animations+=chosen
   receipts.append(dict(kind='spawn_aura',team=info['team'],native_names=info['native_names'],lifecycle_tag='readyMarker',native_x_animations=[dict(name=a['name'],refs=a['refs'],channels=[dict(type=c['type'],keys=len(c['keys'])) for c in a['channels']]) for a in chosen],placement_matrix=M.tolist(),uniform_scale=info['uniform_scale'],source_material_and_uv_animation_preserved=True,phase_behavior_runtime_pending=True))
  # Declarations precede EVERY mesh/Frame, not just the new ones. Existing model blocks stay byte-exact.
  track_path.write_bytes(insert_declarations(track_path.read_bytes(),defs_static)+b''.join(static_meshes));ani_path.write_bytes(append_world_children(insert_declarations(ani_path.read_bytes(),defs_ani),b''.join(ani_frames))+emit_animations(new_animations))
  for layer,data in [('track',track),('track_ani',ani)]:
   raw=wb.encode(data);assert wb.encode(wb.decode(raw))==raw;(folder/(layer+'.wb')).write_bytes(raw);d=x_native.Document((folder/(layer+'.x')).read_bytes());assert not d.duplicates;assert set(d.meshes)=={wb.display(r['name_hex']) for r in data['records'] if r['kind']==0}
  record=dict(profile='native-spawn-water-v1',effects=receipts,existing_finish_pass_preserved=True,native_gameplay_verified=False,water_fix_not_claimed_until_gameplay=True);(root/'native-spawn-water.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),'utf-8');result.setdefault('postprocess',{})['native_spawn_water']=record;return result
 export.native_spawn_water=True;return export
