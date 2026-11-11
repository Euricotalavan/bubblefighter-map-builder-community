"""710 native material curves decoded from hash-verified, previously authorized code.
No process access. Pivot constants fixed by the user-authorized exact 8-byte read.
Matrix transcription follows the cached native consumer including its zero-angle branch.
Mathematical preview, not a claim of native float-bit or live frame parity.
"""
import math,struct
SEMANTICS=['opacity','translation_u','translation_v','scale_u','scale_v','rotation_angle']
DEFAULTS=[1,0,0,1,1,0]
PROVENANCE=dict(executable_sha256='6bfe9fc490bcdb408637d655cc255e9f3a1f0c53148b92fabc1d11ac9f0862b2',loader='0x010afe10',loader_offsets=[24,4,8,12,16,20],curve_evaluator='0x010b8980',material_update='0x010b09a0',uv_consumer='0x010b74e0',capture_report_sha256='0bf10aae86d3fd08eb1763fcd2da26d4b7980674a734e7a25994f966124a959f',new_process_read=False)
def f32(word):return struct.unpack('<f',struct.pack('<I',word))[0]
def decode(raw):
 channels=raw.get('channels',[])
 if not math.isfinite(f32(raw.get('scale_bits',0x3f800000))):raise ValueError('原生材質透明度基值非有限')
 if len(channels)!=6:raise ValueError('原生材質動畫需完整六通道')
 result=[]
 for i,c in enumerate(channels):
  keys=[];kind=c.get('key_type');count=c.get('count',0)
  if not isinstance(count,int) or not 0<=count<=100000 or count!=len(c.get('keys',[])):raise ValueError('原生材質動畫Key數不符')
  supported=kind in [0,1] or count==0
  for words in c.get('keys',[]):
   if len(words)!=(4 if kind==0 else 2) or any(type(w) is not int or not 0<=w<=0xffffffff for w in words):raise ValueError('原生材質動畫Key結構無效')
   values=[f32(w) for w in words[1:]]
   if not all(math.isfinite(x) for x in values):raise ValueError('原生材質動畫非有限值')
   keys.append(dict(time=words[0],value=values[0],incoming=values[1] if kind==0 else 0,outgoing=values[2] if kind==0 else 0))
  if any(b['time']<a['time'] for a,b in zip(keys,keys[1:])):raise ValueError('原生材質動畫時間次序無效')
  result.append(dict(index=i,semantic=SEMANTICS[i],default=f32(raw.get('scale_bits',0x3f800000)) if i==0 else DEFAULTS[i],key_type=kind,keys=keys,supported=supported,zero_span_constant=bool(keys and keys[-1]['time']==keys[0]['time'])))
 return dict(channels=result,base_opacity=f32(raw.get('scale_bits',0x3f800000)),provenance=dict(PROVENANCE,fixed_constants={"0x01640da0":-0.5,"0x0164053c":0.5},fixed_read_payload_bytes=8),uv_render_supported=all(c['supported'] for c in result),remaining='矩陣數學預覽；不是原生逐bit或實機畫面一致證明。時間用原生單位，需手動指定每秒ticks。')
def sample(channel,tick,loop=True):
 if not channel['supported']:raise ValueError('此key_type尚未由來源程式碼驗證')
 keys=channel['keys']
 if not keys:return channel['default']
 if not math.isfinite(tick) or tick<0:raise ValueError('動畫時間需非負有限值')
 if len(keys)==1 or keys[-1]['time']==keys[0]['time']:return keys[-1]['value']
 t=int(tick)
 if loop:t=keys[0]['time']+t%(keys[-1]['time']-keys[0]['time'])
 if t<=keys[0]['time']:return keys[0]['value']
 for a,b in zip(keys,keys[1:]):
  if t>b['time']:continue
  if channel['key_type']==1:return a['value']
  span=b['time']-a['time']
  if span==0:return b['value']
  u=(t-a['time'])/span;delta=b['value']-a['value'];m0=a['outgoing'];m1=b['incoming']
  return (((m0+m1-2*delta)*u+3*delta-2*m0-m1)*u+m0)*u+a['value']
 return keys[-1]['value']


def uv_matrix(values):
 """2x3 row-vector affine matrix [m00,m01,m10,m11,tx,ty].
 010b75cd/75fa: finite zero -> 7636, nonzero -> 75fc.
 010b768c pushes 8, 76a1 pushes4: 7654-style stack offsets must be rebased.
 The XORPS shared compiler sign-mask is interpreted as unary negation.
 710's unusual exact-zero branch is deliberately NOT simplified to a standard rotation.
 """
 if len(values)!=6 or not all(math.isfinite(v) for v in values):raise ValueError('六個材質通道必須為有限值')
 _,u,v,su,sv,angle=values;c=math.cos(angle);sn=math.sin(angle);dx=-.5-u;dy=-.5-v
 return [c*su,sn*su if angle==0 else -sn*su,-sn*sv,c*sv if angle==0 else -c*sv,.5+dx*c*su-dy*sn*sv,.5-dx*sn*su-dy*c*sv]

def transform_uv(uv,m):
 if len(uv)!=2 or len(m)!=6 or not all(math.isfinite(x) for x in [*uv,*m]):raise ValueError('UV矩陣或座標無效')
 return [uv[0]*m[0]+uv[1]*m[2]+m[4],uv[0]*m[1]+uv[1]*m[3]+m[5]]

def sample_material(decoded,tick,loop=True):
 values=[sample(c,tick,loop) for c in decoded['channels']]
 if decoded['channels'][0]['keys']:values[0]*=decoded['base_opacity']
 return dict(values=values,uv_matrix=uv_matrix(values),opacity=max(0,min(1,values[0])))
