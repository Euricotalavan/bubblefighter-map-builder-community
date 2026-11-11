"""Narrow opt-in for authored native team starting boundaries.

Do not globally remove the static-helper guard: arbitrary imported helpers still
remain omitted. This profile is the eight frame-free Byway team walls verified
against the local 710 WB/X, retaining exact source mesh names and surface flags.
"""
import re,xml.etree.ElementTree as ET,collections,math
import wb_codec as wb
SOURCE_WB_SHA256='56ccea47d4462a6c924eee694e09e020456bd5b2369ab471641a9569fd1c06b9'
COLLISION_V2='closed-outward-shell-v2'
INVISIBLE_HELPERS={'ani_teamready03','ani_teamready05'}

def validate_collision_v2(obj,asset):
    """Narrow derived geometry, not a blanket exemption for imported helpers."""
    policy=asset.get('authored_collision',{})
    if policy.get('policy')=='warehouse-portals-and-roof-v4':return _validate_portals(obj,asset)
    if policy.get('policy') not in (COLLISION_V2,'closed-outward-shell-v3-8u'):return False
    thin=policy.get('policy')=='closed-outward-shell-v3-8u'
    helper=asset['source']['mesh'] in INVISIBLE_HELPERS
    if policy.get('mode')!=('full-height-closed-shell' if helper else 'visual-only'):
        raise ValueError('重生牆v2的可見／實體分工不符')
    flags=wb.display(asset['parts'][0]['material']['property_hex'])
    if helper:
        if not all(x in flags for x in ('<ground/>','<ignoreRender/>','<cover/>')):
            raise ValueError('重生牆實體殼缺少原生碰撞／隱藏旗標')
        if asset['size']!=([184.,96.,236.] if thin else [192.,96.,244.]) or obj['size']!=asset['size'] or asset['source_center_offset']!=[0.,0.,0.]:
            raise ValueError('重生牆實體殼不得縮放；須維持12世界單位厚度')
        part=asset['parts'][0];vs=part['vertices'];faces=part['faces'];edges=collections.Counter();direction=collections.Counter();volume=0.
        for f in faces:
            if len(f)!=3:raise ValueError('重生牆須為三角形')
            a,b,c=[vs[i] for i in f]
            cr=[b[1]*c[2]-b[2]*c[1],b[2]*c[0]-b[0]*c[2],b[0]*c[1]-b[1]*c[0]]
            volume+=sum(a[i]*cr[i] for i in range(3))/6.
            for u,v in zip(f,(*f[1:],f[0])):
                x=tuple(round(q,6) for q in vs[u]);y=tuple(round(q,6) for q in vs[v]);edges[tuple(sorted((x,y)))]+=1;direction[(x,y)]+=1
        if len(faces)!=32 or any(n!=2 or direction[(x,y)]!=direction[(y,x)] for (x,y),n in edges.items()) or abs(volume-(620544. if thin else 949248.))>.01:
            raise ValueError('重生牆實體殼不是閉合、朝外且厚12的完整環殼')
    elif '<ground' in flags or '<ignoreCollision' in flags:
        raise ValueError('重生牆可見層不可再疊加第二層薄片碰撞')
    return True

def authored_boundary(obj,asset):
    if obj.get('runtime_role')!='native_team_start_boundary':return False
    source=asset.get('source',{})
    if source.get('map')!='rel_Village01_Byway' or not re.fullmatch(r'ani_teamready0[0-7]',source.get('mesh','')):
        raise ValueError('重生牆須使用已核對的原生 teamready00～07 來源')
    if source.get('wb_sha256')!=SOURCE_WB_SHA256:raise ValueError('重生牆來源WB不符已核對的版本')
    if source.get('default_frames'):
        raise ValueError('重生牆不能依賴未匯出的 X 動畫骨架')
    root=ET.fromstring(wb.display(asset.get('surface_property_hex','')))
    tags={node.tag for node in root}
    if tags!={'startingBoundary','alphaBias'} or len(asset.get('parts',[]))!=1:
        raise ValueError('重生牆來源標記或單一材質結構不符已驗證設定')
    derived=validate_collision_v2(obj,asset)
    for part in asset['parts']:
        prop=wb.display(part.get('material',{}).get('property_hex',''))
        if not derived and '<ground/>' not in prop:raise ValueError('重生牆缺少原生實體碰撞標記')
    return True

def validate_scene(scene,asset_lookup):
    names=[]
    for obj in scene.get('objects',[]):
        if obj.get('runtime_role')!='native_team_start_boundary':continue
        if obj.get('prefab')!='native':raise ValueError('開局重生牆必須是原生網格')
        asset=asset_lookup(obj['asset_id']);authored_boundary(obj,asset);names.append(asset['source']['mesh'])
        if asset.get('authored_collision',{}).get('policy')==COLLISION_V2 and scene.get('start_barrier_profile',{}).get('collision_policy')!=COLLISION_V2:
            raise ValueError('重生牆v2須明確宣告場景碰撞政策')
    if names and (len(names)!=8 or set(names)!={f'ani_teamready0{i}' for i in range(8)}):
        raise ValueError('原生重生牆須保留完整8件且不得重複；請用基地整組編輯')

# Map-only v3 opt-in: same eight native names, narrowed matched inner/outer shell.

def _validate_portals(obj,asset):
    p=asset['parts'][0];meta=asset['authored_collision'];flags=wb.display(p['material']['property_hex'])
    helper=asset['source']['mesh'] in INVISIBLE_HELPERS
    if not helper:
        if '<ground' in flags or '<ignoreCollision' in flags:raise ValueError('v4 visual layers must remain separate from gate collision')
        return True
    if not all(t in flags for t in ('<ground/>','<ignoreRender/>')):raise ValueError('v4 gates need native physical hidden material')
    boxes=meta.get('world_boxes',[])
    if len(boxes)!=7 or len(p['faces'])!=84:raise ValueError('v4 requires three lower exit boxes and four upper perimeter boxes')
    volume=0.
    for j,box in enumerate(boxes):
        faces=p['faces'][j*12:(j+1)*12];vs=p['vertices'];edges=collections.Counter();signed=0.
        for f in faces:
            a,b,c=[vs[i] for i in f];cr=[b[1]*c[2]-b[2]*c[1],b[2]*c[0]-b[0]*c[2],b[0]*c[1]-b[1]*c[0]];signed+=sum(a[k]*cr[k] for k in range(3))/6
            for u,w in zip(f,(*f[1:],f[0])):edges[tuple(sorted((tuple(round(q,6) for q in vs[u]),tuple(round(q,6) for q in vs[w]))))]+=1
        expected=math.prod(box['size'])
        if any(n!=2 for n in edges.values()) or abs(signed-expected)>.05:raise ValueError('v4 exit solid is not a closed outward box')
        volume+=signed
    if abs(volume-1149696.)>.1:raise ValueError('v4 exit collision volume changed')
    if asset['size']!=[364.,144.,348.] or obj['size']!=asset['size']:raise ValueError('v4 gate bounds changed')
    return True
