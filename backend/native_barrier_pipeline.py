"""Map201 authored barrier repair, without mutating the released backend.

apply(scene) edits only the six visible band assets on a caller-owned scene copy.
export_postprocess(scene, export_result) restores the six omitted static phase
entries. It does not pretend that offline phase pairing proves native hiding.
The two 12u closed collision shells and all eight native names are retained.
"""
from pathlib import Path
import copy,json,gzip,base64,hashlib,math

VISIBLE={'ani_teamready00','ani_teamready01','ani_teamready02','ani_teamready04','ani_teamready06','ani_teamready07'}
ALL={f'ani_teamready0{i}' for i in range(8)}
POLICY='native-eight-paired-names-nonoverlap-bands-v1'

def _store(scene,asset):
    asset=copy.deepcopy(asset);asset.pop('id',None)
    ident='U'+hashlib.sha256(json.dumps(asset,sort_keys=True).encode()).hexdigest()[:20]
    asset['id']=ident
    scene['map_assets'][ident]=base64.b64encode(gzip.compress(json.dumps(asset,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)).decode()
    return ident

def apply(scene):
    """Caller owns scene; return an inspectable delta, not a gameplay receipt."""
    import native_library as lib
    lib.asset.cache_clear();lib.register_scene_assets(scene)
    objects={lib.asset(o['asset_id'])['source']['mesh']:o for o in scene['objects'] if o.get('runtime_role')=='native_team_start_boundary'}
    if set(objects)!=ALL:raise ValueError('The native Byway eight boundary names must be intact')
    changes=[]
    for name in sorted(VISIBLE):
        o=objects[name];asset=copy.deepcopy(lib.asset(o['asset_id']));part=asset['parts'][0]
        # The old authored 0.55u closed transparent boxes had front/back caps and
        # coplanar overlap between READY and the full-height lower green band.
        # Native Byway uses sheets. Keep twoSided for this four-sided pen and
        # split the lower green sheet around the READY strip: no overlapping area.
        hx=o['size'][0]/2;hz=o['size'][2]/2
        y0=o['position'][1]-o['size'][1]/2;y1=o['position'][1]+o['size'][1]/2
        is_lower=name.endswith(('04','07'))
        if is_lower:
            ready=objects['ani_teamready00' if name.endswith('07') else 'ani_teamready06']
            r0=ready['position'][1]-ready['size'][1]/2;r1=ready['position'][1]+ready['size'][1]/2
            sections=[(y0,r0),(r1,y1)];umin=umax=-.740324;vlow=.88452;vhigh=.079453
        else:
            sections=[(y0,y1)];umin,umax=-1.,3.
            vlow,vhigh=((.865033,.059967) if name.endswith(('00','06')) else (1.,0.))
        vs=[];fs=[];uv=[];norm=[]
        corners=[(-hx,-hz),(hx,-hz),(hx,hz),(-hx,hz)]
        for lo,hi in sections:
            if hi<=lo:raise ValueError('Invalid band partition')
            vlo=vlow+(vhigh-vlow)*(lo-y0)/(y1-y0);vhi=vlow+(vhigh-vlow)*(hi-y0)/(y1-y0)
            for j,(ax,az) in enumerate(corners):
                bx,bz=corners[(j+1)%4];start=len(vs)
                vs.extend([[ax,lo-o['position'][1],az],[bx,lo-o['position'][1],bz],[bx,hi-o['position'][1],bz],[ax,hi-o['position'][1],az]])
                fs.extend([[start,start+2,start+1],[start,start+3,start+2]])
                uv.extend([[umin,vlo],[umax,vlo],[umax,vhi],[umin,vhi]])
                dx,dz=bx-ax,bz-az;length=math.hypot(dx,dz);normal=[dz/length,0,-dx/length];norm.extend([normal]*4)
        before=o['asset_id'];part.update(vertices=vs,faces=fs,uv=uv,normals=norm)
        asset['source_center_offset']=[0.,0.,0.]
        asset['source']['visible_geometry_repair']='twoSided four-sided single sheets; lower green band partitioned around READY strip, no coplanar overlap'
        asset['authored_render_repair']=dict(policy=POLICY,sections_world_y=[list(x) for x in sections],native_uv_reference='Byway track_ani.x',collision_shell_unchanged=True,native_visibility_after_start_unverified=True)
        o['asset_id']=_store(scene,asset)
        changes.append(dict(object=o['id'],native_name=name,before_asset=before,after_asset=o['asset_id'],sections_world_y=sections,triangles=len(fs)))
    scene['start_barrier_profile']['phase_pairing_policy']=POLICY
    scene['start_barrier_profile']['native_game_tested']=False
    scene.setdefault('metadata',{})['barrier_feedback_repair']=dict(policy=POLICY,static_native_name_pairing_restored=True,visible_overlap_removed=True,native_gameplay_verified=False)
    lib.asset.cache_clear();lib.register_scene_assets(scene)
    return dict(changed_visual_assets=changes,unchanged_collision_names=['ani_teamready03','ani_teamready05'],native_gameplay_verified=False)

def export_postprocess(scene,result):
    """Restore omitted track entries using the backend's own serializer.

    Original Byway has all eight names in track and track_ani; the released v2
    exporter omitted the six visual-only static entries. Those entries carry
    startingBoundary phase metadata even though v2 delegates physical blocking
    to two thick shells. Ground is intentionally absent on the six visual-only
    entries, per existing v2 validator. All other source material state/animation
    is retained. Native phase-link behavior remains a testable hypothesis.
    """
    import engine as e,native_library as lib,wb_codec as wb,x_native
    if scene.get('start_barrier_profile',{}).get('phase_pairing_policy')!=POLICY:return result
    key=result['key'];paths=result['paths'];xp=Path(paths[f'Maps/{key}/track.x']);wp=Path(paths[f'Maps/{key}/track.wb'])
    data=wb.decode(wp.read_bytes());present={wb.display(r['name_hex']) for r in data['records'] if r['kind']==0}&ALL
    if present==ALL:return result
    if present!={'ani_teamready03','ani_teamready05'}:raise ValueError('Unexpected partial native boundary track; refuse guessed patch')
    doc=x_native.Document(xp.read_bytes());lib.asset.cache_clear();lib.register_scene_assets(scene)
    chunks=[];records=[]
    for o in scene['objects']:
        if o.get('runtime_role')!='native_team_start_boundary':continue
        asset=lib.asset(o['asset_id']);label=asset['source']['mesh']
        if label not in VISIBLE:continue
        if label in doc.meshes:raise ValueError('Duplicate static boundary mesh')
        part,vertices,normals=lib.parts(o)[0];mat=copy.deepcopy(part['material'])
        # Generated track already contains declarations for all eight parts,
        # because material emission happened before the old visual-only skip.
        material=wb.display(mat['name_hex'])
        if material not in doc.materials:raise ValueError('Missing native material declaration '+material)
        chunks.append(e.binary_mesh(label,vertices,part['faces'],material,part['uv'],normals))
        angle=math.radians(o.get('rotation',0));scale=lib.scale_factors(o);offset=lib.rotate([v*scale[i] for i,v in enumerate(asset['source_center_offset'])],angle);center=[o['position'][i]+offset[i] for i in range(3)]
        records.append(dict(name_hex=wb.text(label),kind=0,surface_property_hex=asset['surface_property_hex'],center_bits=list(map(e.bits,center)),material_indices=[0],materials=[mat]))
    if {wb.display(r['name_hex']) for r in records}!=VISIBLE:raise ValueError('Incomplete repair')
    # Keep native mesh records before point records, as in the ordinary export.
    cut=next((i for i,r in enumerate(data['records']) if r['kind']!=0),len(data['records']))
    data['records'][cut:cut]=records
    xp.write_bytes(xp.read_bytes()+b''.join(chunks));raw=wb.encode(data);assert wb.encode(wb.decode(raw))==raw;wp.write_bytes(raw)
    check=x_native.Document(xp.read_bytes());assert set(check.meshes)&ALL==ALL and not check.duplicates
    result.setdefault('postprocess',{})['barriers']=dict(policy=POLICY,restored_static_names=sorted(VISIBLE),ground_intentionally_absent_on_visual_only=True,native_gameplay_verified=False)
    return result

def install_export_wrapper(engine):
    original=engine.export_scene
    def wrapped(scene,*args,**kwargs):return export_postprocess(scene,original(scene,*args,**kwargs))
    engine.export_scene=wrapped
    return original
