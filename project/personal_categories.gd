extends RefCounted
const MAX_CATEGORIES=64
const MAX_MEMBERS=4096
const MAX_TOTAL=20000
var groups=[]
func valid_key(v):return v is String and v.length()<=200 and ((v.begins_with("UL") and v.length()==9) or v.begins_with("template:") or v.begins_with("forest:") or v=="exit:per_exit")
func load_data(value,old_favorites=[]):
    groups=[]
    if value is Array:
        for row in value:
            if not row is Dictionary or not row.get("id",null) is String or not row.get("name",null) is String:continue
            var name=row.name.strip_edges().left(60);var id=row.id.left(100)
            if name=="" or id=="" or id in ["all","recent","unfiled"] or find_name(name)!="" or by_id(id)!=null:continue
            var members=[]
            if row.get("members",[]) is Array:
                for key in row.members:
                    if valid_key(key) and not members.has(key) and members.size()<MAX_MEMBERS:members.append(key)
            groups.append({"id":id,"name":name,"members":members})
            if groups.size()>=MAX_CATEGORIES:break
    if value==null and old_favorites is Array and not old_favorites.is_empty():
        var id=create("原收藏")
        for key in old_favorites:set_member(id,key,true)
func by_id(id):
    for row in groups:
        if row.id==id:return row
    return null
func find_name(name):
    for row in groups:
        if row.name==name:return row.id
    return ""
func create(raw):
    var name=str(raw).strip_edges()
    if name=="" or name.length()>60 or groups.size()>=MAX_CATEGORIES or find_name(name)!="":return ""
    var id="cat_"+str(Time.get_ticks_usec())+"_"+str(groups.size());groups.append({"id":id,"name":name,"members":[]});return id
func rename(id,raw):
    var row=by_id(id);var name=str(raw).strip_edges()
    if row==null or name=="" or name.length()>60 or (find_name(name)!="" and find_name(name)!=id):return false
    row.name=name;return true
func remove(id):
    var row=by_id(id)
    if row==null:return false
    groups.erase(row);return true
func set_member(id,key,on):
    var row=by_id(id)
    if row==null or not valid_key(key):return false
    if on and not row.members.has(key):
        if row.members.size()>=MAX_MEMBERS or (not contains(key) and all_members().size()>=MAX_TOTAL):return false
        row.members.append(key)
    elif not on:row.members.erase(key)
    return true
func all_members():
    var ids={}
    for row in groups:
        for key in row.members:
            if ids.size()<MAX_TOTAL:ids[key]=true
    return ids.keys()
func contains(key):
    for row in groups:
        if row.members.has(key):return true
    return false
