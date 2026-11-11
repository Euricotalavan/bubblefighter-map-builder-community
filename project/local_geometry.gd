extends RefCounted

# Same closed-solid recipe as backend engine.py / advanced_prefabs.py.
# Inspector edits use this in-process; export remains authoritative in Python.
const KINDS=["box","platform","wall","ramp","stairs","bench_wall","step_wall","l_wall","u_wall","curved_wall","curved_ramp","cylinder","arch_wall"]

static func sub(a,b):return [a[0]-b[0],a[1]-b[1],a[2]-b[2]]
static func cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
static func dot(a,b):return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]

static func cube(center,size):
    var vertices=[]
    for p in [[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]]:
        vertices.append([center[0]+p[0]*size[0]/2,center[1]+p[1]*size[1]/2,center[2]+p[2]*size[2]/2])
    return {"vertices":vertices,"faces":[[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],[3,7,6],[3,6,2],[0,4,7],[0,7,3],[1,2,6],[1,6,5]]}

static func prism(poly,axis,extent):
    var others=[]
    for i in range(3):
        if i!=axis:others.append(i)
    var vertices=[]
    for depth in [-extent/2,extent/2]:
        for point in poly:
            var v=[0.0,0.0,0.0];v[axis]=depth;v[others[0]]=point[0];v[others[1]]=point[1];vertices.append(v)
    var count=poly.size();var faces=[]
    for i in range(1,count-1):faces.append([0,i,i+1]);faces.append([count,count+i,count+i+1])
    for i in range(count):
        var j=(i+1)%count;faces.append([i,j,count+j]);faces.append([i,count+j,count+i])
    var center=[0.0,0.0,0.0]
    for v in vertices:
        for i in range(3):center[i]+=v[i]/vertices.size()
    for index in range(faces.size()):
        var f=faces[index];var a=vertices[f[0]];var b=vertices[f[1]];var c=vertices[f[2]]
        var normal=cross(sub(b,a),sub(c,a));var fc=[]
        for i in range(3):fc.append((a[i]+b[i]+c[i])/3-center[i])
        if dot(normal,fc)<=0:faces[index]=[f[0],f[2],f[1]]
    return {"vertices":vertices,"faces":faces}

static func add_box(parts,label,center,size):
    var geometry=cube(center,size);geometry.name=label;parts.append(geometry)

static func add_prism(parts,label,poly,axis,extent):
    var geometry=prism(poly,axis,extent);geometry.name=label;parts.append(geometry)

static func geometry(obj):
    var kind=str(obj.prefab);var w=float(obj.size[0]);var h=float(obj.size[1]);var d=float(obj.size[2]);var parts=[]
    var count=int(obj.get("steps",16));var thickness=float(obj.get("thickness",minf(w,d)*.12))
    match kind:
        "box","platform","wall":add_box(parts,"box",[0,0,0],[w,h,d])
        "ramp":
            parts.append({"name":"ramp","vertices":[[-w/2,-h/2,-d/2],[w/2,-h/2,-d/2],[-w/2,-h/2,d/2],[w/2,-h/2,d/2],[-w/2,h/2,d/2],[w/2,h/2,d/2]],"faces":[[0,3,2],[0,1,3],[2,5,4],[2,3,5],[0,2,4],[1,5,3],[0,5,1],[0,4,5]]})
        "stairs":
            count=int(obj.get("steps",4))
            for i in range(count):
                var height=h*(i+1)/count
                add_box(parts,"step"+str(i),[0,-h/2+height/2,-d/2+d*(i+.5)/count],[w,height,d/count])
        "bench_wall":
            add_box(parts,"seat",[0,-h*.05,0],[w,h*.16,d]);add_box(parts,"back",[0,h*.25,d*.42],[w,h*.5,d*.16])
            for x in [-.38,.38]:
                for z in [-.3,.3]:add_box(parts,"leg"+str(parts.size()),[x*w,-h*.315,z*d],[w*.08,h*.37,d*.12])
        "step_wall":
            add_box(parts,"low",[0,-h*.275,-d*.175],[w,h*.45,d*.65]);add_box(parts,"high",[0,0,d*.325],[w,h,d*.35])
        "l_wall","u_wall":
            add_box(parts,"back",[0,0,(d-thickness)/2],[w,h,thickness]);add_box(parts,"left",[-(w-thickness)/2,0,-thickness/2],[thickness,h,d-thickness])
            if kind=="u_wall":add_box(parts,"right",[(w-thickness)/2,0,-thickness/2],[thickness,h,d-thickness])
        "curved_wall":
            var arc=deg_to_rad(float(obj.get("arc",90)));var rx=w/(1-cos(arc));var rz=d;var cx=rx*(1+cos(arc))/2;var angles=[]
            for i in range(count+1):angles.append(arc*i/count)
            if not angles.has(PI/2):angles.append(PI/2)
            angles.sort()
            for i in range(angles.size()-1):
                var a=angles[i];var b=angles[i+1]
                add_prism(parts,"arc"+str(i),[[rx*cos(a)-cx,rz*sin(a)-d/2],[rx*cos(b)-cx,rz*sin(b)-d/2],[(rx-thickness)*cos(b)-cx,(rz-thickness)*sin(b)-d/2],[(rx-thickness)*cos(a)-cx,(rz-thickness)*sin(a)-d/2]],1,h)
        "curved_ramp":
            for i in range(count):
                var z0=-d/2+d*i/count;var z1=-d/2+d*(i+1)/count;var h0=h*(1-cos(PI*.5*i/count));var h1=h*(1-cos(PI*.5*(i+1)/count))
                var poly=[[-h/2,z0],[-h/2,z1],[h1-h/2,z1]]
                if i:poly.append([h0-h/2,z0])
                add_prism(parts,"slope"+str(i),poly,0,w)
        "cylinder":
            count=maxi(8,4*int(ceil(float(count)/4)));var poly=[]
            for i in range(count):poly.append([w/2*cos(2*PI*i/count),d/2*sin(2*PI*i/count)])
            add_prism(parts,"column",poly,1,h)
        "arch_wall":
            count=2*int(ceil(float(count)/2))
            for i in range(count):
                var a=PI*i/count;var b=PI*(i+1)/count
                add_prism(parts,"arch"+str(i),[[w/2*cos(a),h*sin(a)-h/2],[w/2*cos(b),h*sin(b)-h/2],[(w/2-thickness)*cos(b),(h-thickness)*sin(b)-h/2],[(w/2-thickness)*cos(a),(h-thickness)*sin(a)-h/2]],2,d)
    return parts

static func definition(obj,file,color):
    var parts=[]
    for geometry_part in geometry(obj):
        var vertices=[];var faces=[];var uv=[]
        for f in geometry_part.faces:
            var tri=[]
            for index in f:tri.append(geometry_part.vertices[index])
            var n=cross(sub(tri[1],tri[0]),sub(tri[2],tri[0]));var axis=0
            for i in [1,2]:
                if absf(n[i])>absf(n[axis]):axis=i
            var axes=[]
            for i in range(3):
                if i!=axis:axes.append(i)
            var start=vertices.size();vertices.append_array(tri);faces.append([start,start+1,start+2])
            for point in tri:uv.append([point[axes[0]]/30,-point[axes[1]]/30])
        parts.append({"name":geometry_part.name,"vertices":vertices,"faces":faces,"uv":uv,"texture":file,"color":"#ffffff" if file!="" else color,"collision":true,"ignore_render":false,"property":"<property><ground/></property>"})
    return {"name":str(obj.prefab),"source_prefab":str(obj.prefab),"family":"積木","size":obj.size.duplicate(),"parts":parts}
