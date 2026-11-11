import math,json,hashlib,xml.etree.ElementTree as ET
from pathlib import Path
CANONICAL = {s.casefold():s for s in ['ground','cover','climb','ignoreCamera','ignoreRender','ignoreCollision','ignoreBullet','groundAttributeWater','road']}

ORDER = ['準備階段物件','NPC重生標記','造景','水面','道路','場外造景','空氣牆','環境裝飾','裝飾','掩體/可翻','掩體/不可翻','地形','未分類','屬性待確認']

def tags(raw):
    if not raw or not raw.strip():
        return dict(raw_tags=[], flags=[], case_aliases=[], parse_error=None)
    try:
        tree = ET.fromstring(raw)
        found = sorted({n.tag for n in tree.iter() if n is not tree and isinstance(n.tag,str)})
        flags = sorted({CANONICAL[t.casefold()] for t in found if t.casefold() in CANONICAL})
        aliases = [dict(raw=t,canonical=CANONICAL[t.casefold()]) for t in found if t.casefold() in CANONICAL and t != CANONICAL[t.casefold()]]
        return dict(raw_tags=found, flags=flags, case_aliases=aliases, parse_error=None)
    except ET.ParseError as e:
        return dict(raw_tags=[], flags=[], case_aliases=[], parse_error=str(e))

def matched_rules(flags):
    f=set(flags); g='ground' in f
    hits=[]
    if 'groundAttributeWater' in f:hits.append('水面')
    if 'road' in f:hits.append('道路')
    if g and 'ignoreRender' in f:hits.append('空氣牆')
    if 'ignoreCollision' in f:
        hits.append('環境裝飾' if 'ignoreBullet' in f else '裝飾')
    if g and 'climb' in f:hits.append('掩體/可翻')
    if g and 'cover' in f and 'climb' not in f:hits.append('掩體/不可翻')
    if g and not f.intersection({'cover','climb','ignoreRender','ignoreCollision','groundAttributeWater','road'}):hits.append('地形')
    return hits

def classify(material_groups, root_hex=''):
    # Never union independent materials: ground in A and climb in B do not
    # satisfy the same-scope ground+climb rule. Raw native bytes stay untouched.
    root_raw=bytes.fromhex(root_hex).decode('utf-8') if root_hex else ''
    root=tags(root_raw)
    scopes=[]
    for index,raw in enumerate(material_groups or ['']):
        parsed=tags(raw);hits=matched_rules(parsed['flags']) if not parsed['parse_error'] else []
        scopes.append(dict(scope='material-property-group',index=index,**parsed,
            property_sha256=hashlib.sha256(raw.encode('utf-8')).hexdigest(),matched_rules=hits,
            selected_category='屬性待確認' if parsed['parse_error'] else hits[0] if hits else '未分類'))
    # Root flags are evaluated separately, without assuming unverified flag
    # inheritance. Current indexed roots have no eight-rule flags (asserted).
    if root['flags'] or root['parse_error']:
        hits=matched_rules(root['flags']) if not root['parse_error'] else []
        scopes.append(dict(scope='object-root',index=None,**root,
            property_sha256=hashlib.sha256(root_raw.encode('utf-8')).hexdigest(),matched_rules=hits,
            selected_category='屬性待確認' if root['parse_error'] else hits[0] if hits else '未分類'))
    # Every satisfied user predicate remains a classification label. Priority
    # orders the display only; e.g. invisible climb helpers are BOTH air walls
    # and climbable-cover candidates, not silently excluded from the latter.
    labels=sorted({label for x in scopes for label in (x['matched_rules'] or [x['selected_category']])},key=ORDER.index)
    category=labels[0] if len(labels)==1 else '複合('+ '＋'.join(labels) +')'
    return dict(category=category,category_labels=labels,property_groups=scopes,
                root_relevant_flags=root['flags'],root_parse_error=root['parse_error'])

_previous_classify = classify

def classify(material_groups, root_hex=''):
    result = _previous_classify(material_groups, root_hex)
    scopes = result['property_groups']
    flags = {flag for scope in scopes for flag in scope['flags']}
    valid = not result['root_parse_error'] and not any(scope['parse_error'] for scope in scopes)
    match = valid and 'ignoreCamera' in flags and 'ground' not in flags
    if match:
        labels = (set(result['category_labels']) - {'未分類'}) | {'場外造景'}
        result['category_labels'] = sorted(labels,key=ORDER.index)
        result['category'] = result['category_labels'][0] if len(labels)==1 else '複合('+'＋'.join(result['category_labels'])+')'
    result['object_rule_matches'] = ['場外造景'] if match else []
    return result

_camera_classify = classify

def classify(material_groups, root_hex=''):
    result = _camera_classify(material_groups, root_hex)
    root = tags(bytes.fromhex(root_hex).decode('utf-8') if root_hex else '')
    scopes = result['property_groups']
    all_tags = {t.casefold() for t in root['raw_tags']}
    all_tags.update(t.casefold() for scope in scopes for t in scope['raw_tags'])
    functional = []
    if any('ready' in tag for tag in all_tags): functional.append('準備階段物件')
    if any('spawnmarker' in tag for tag in all_tags): functional.append('NPC重生標記')
    valid = not root['parse_error'] and not any(scope['parse_error'] for scope in scopes)
    scenery = valid and 'twosided' in all_tags and 'ground' not in all_tags
    previous = list(result['category_labels'])
    if functional:
        labels = functional
    elif scenery:
        labels = ['造景']
    else:
        labels = previous
    result['secondary_category_labels'] = [x for x in previous if x not in labels] if functional or scenery else []
    result['category_labels'] = sorted(labels,key=ORDER.index)
    result['category'] = labels[0] if len(labels)==1 else '複合('+'＋'.join(result['category_labels'])+')'
    result['object_rule_matches'] += functional + (['造景'] if scenery else [])
    return result

_functional_classify = classify

def classify(material_groups, root_hex=''):
    result = _functional_classify(material_groups, root_hex)
    root = tags(bytes.fromhex(root_hex).decode('utf-8') if root_hex else '')
    scopes = result['property_groups']
    no_properties = not root['parse_error'] and not root['raw_tags'] and all(not x['parse_error'] and not x['raw_tags'] for x in scopes)
    if no_properties:
        result['secondary_category_labels'] = list(result['category_labels'])
        result['category_labels'] = ['造景']
        result['category'] = '造景'
        result['object_rule_matches'].append('造景:使用者確認無屬性4808筆')
    return result

def size_value(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0:
        raise ValueError('invalid source dimension')
    return f'{x:.2f}'.rstrip('0').rstrip('.') or '0'

def name_for(series, cat, xyz):
    if not isinstance(xyz, list) or len(xyz) != 3:
        raise ValueError('size_xyz must have three values')
    x, y, z = [size_value(v) for v in xyz]
    return series + '\\' + cat + '\\' + f'長{z}×寬{x}×高{y}'

def series_for(map_key):
    import engine
    p=engine.ASSETS/'map_series.json'
    mapping=json.loads(p.read_bytes()) if p.is_file() else {}
    return mapping.get(map_key,'其他系列')

ZERO_VOLUME_CATEGORY = '地面/牆面貼片'

def is_zero_volume_size(size):
    # Use the same two-decimal formatter as the displayed object name. Native
    # float residuals such as 0.000244140625 must not leave a "width0" cover.
    # This is metadata classification only; retain full-precision geometry/size.
    return (isinstance(size,(list,tuple)) and len(size)==3
        and all(not isinstance(v,bool) and isinstance(v,(int,float))
                and math.isfinite(v) and v>=0 for v in size)
        and any(size_value(v)=='0' for v in size))

SURFACE_PATCH_VOLUME_LIMIT = 15.0

def is_surface_patch_size(size):
    if (not isinstance(size,(list,tuple)) or len(size)!=3
        or any(isinstance(v,bool) or not isinstance(v,(int,float))
               or not math.isfinite(v) or v<0 for v in size)):
        return False
    # Additive user rule: raw native bounding-box volume, strictly less than15.
    # Retain the previously approved displayed-zero-dimension extraction.
    return is_zero_volume_size(size) or math.prod(size)<SURFACE_PATCH_VOLUME_LIMIT

def describe(material_groups,root_hex,size,map_key='',family=None):
    info=classify(material_groups,root_hex)
    if is_surface_patch_size(size):
        previous=info.get('secondary_category_labels',[])+info['category_labels']
        info['secondary_category_labels']=list(dict.fromkeys(previous))
        info['category']=ZERO_VOLUME_CATEGORY
        info['category_labels']=[ZERO_VOLUME_CATEGORY]
    family=family or series_for(map_key)
    return dict(name=name_for(family,info['category'].replace('/','\\'),list(size)),
        family=family,category=info['category'],category_labels=info['category_labels'],
        secondary_category_labels=info.get('secondary_category_labels',[]),classification_policy='native-flags-volume-lt15-patches-v7')

def apply_asset_labels(asset,map_key=''):
    material=[bytes.fromhex(p.get('material',{}).get('property_hex','')).decode('utf-8','replace') for p in asset.get('parts',[])]
    result=describe(material,asset.get('surface_property_hex',''),asset['size'],map_key or asset.get('source',{}).get('map',''))
    asset.setdefault('original_label',asset.get('label',''))
    asset['label']=result['name']
    for key in ['family','category','category_labels','secondary_category_labels','classification_policy']:asset[key]=result[key]
    return result
