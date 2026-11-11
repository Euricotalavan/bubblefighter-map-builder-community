"""Evidence-based WB v2 type-0/type-1 codec; unknown semantics remain raw U32.
No engine, injection, or live-client writes. Reject unknown record types.
Grammar evidence: native-wb-skip-record.txt, native-wb-material-animation.txt,
native-wb-key-reader.txt and existing WB samples.
"""
import struct,json,pathlib,hashlib,collections
ROOT=pathlib.Path(__file__).resolve().parent

class WBError(ValueError):pass
class Reader:
    def __init__(self,data):self.data=data;self.pos=0
    def raw(self,n):
        if n<0 or self.pos+n>len(self.data):raise WBError(f'truncated at 0x{self.pos:x}, need {n}')
        b=self.data[self.pos:self.pos+n];self.pos+=n;return b
    def u32(self):return struct.unpack('<I',self.raw(4))[0]
    def words(self,n):return [self.u32() for _ in range(n)]
    def text(self):
        # Bytes are preserved as hex. The engine's text-codepage is not guessed.
        return self.raw(self.raw(1)[0]).hex()
    def count(self,cap=100000):
        n=self.u32()
        if n>cap:raise WBError(f'unsupported count {n} at 0x{self.pos-4:x}')
        return n

def text(s):return s.encode('ascii').hex()
def display(s):return bytes.fromhex(s).decode('ascii',errors='backslashreplace')
def animation(r):
    a={'scale_bits':r.u32(),'channels':[]}
    for _ in range(6):
        n=r.count();c={'count':n}
        if n:
            kind=r.u32();c.update(key_type=kind,keys=[r.words(4 if kind==0 else 2) for _ in range(n)])
        a['channels'].append(c)
    return a

def decode(data):
    r=Reader(data);version=r.u32()
    if version!=2:raise WBError('unsupported WB version '+str(version))
    doc={'version':version,'header_float_bits':r.u32(),'records':[]}
    while r.pos<len(data):
        if len(doc['records'])>=100000:raise WBError('too many records')
        start=r.pos;name=r.text();kind=r.u32();rec={'name_hex':name,'kind':kind}
        try:
            if kind==1:rec.update(property_hex=r.text(),transform_bits=r.words(6))
            elif kind==0:
                rec.update(surface_property_hex=r.text(),center_bits=r.words(3));n=r.count(10000)
                rec['material_indices']=r.words(n);rec['materials']=[]
                for _ in range(n):
                    t=r.text();m={'texture_hex':t}
                    if display(t)!='No Texture':
                        m.update(texture_field=r.u32(),name_hex=r.text(),color_bits=r.words(9),property_hex=r.text(),has_lightmap=r.u32())
                        if m['has_lightmap']==1:m['lightmap_hex']=r.text()
                        m['state_words']=r.words(8);m['animation']=animation(r)
                    rec['materials'].append(m)
            else:raise WBError('unsupported record type '+str(kind))
        except (WBError,struct.error) as ex:raise WBError(f'{display(name)!r} at 0x{start:x}: {ex}') from ex
        rec['source_offset']=start;rec['source_end']=r.pos;doc['records'].append(rec)
    return doc

def encode(doc):
    b=bytearray()
    def u(n):b.extend(struct.pack('<I',n))
    def words(v):
        for n in v:u(n)
    def s(h):
        v=bytes.fromhex(h)
        if len(v)>255:raise WBError('string >255 bytes')
        b.append(len(v));b.extend(v)
    if doc['version']!=2:raise WBError('unsupported writer version')
    u(2);u(doc['header_float_bits'])
    for rec in doc['records']:
        s(rec['name_hex']);u(rec['kind'])
        if rec['kind']==1:s(rec['property_hex']);words(rec['transform_bits'])
        elif rec['kind']==0:
            s(rec['surface_property_hex']);words(rec['center_bits']);n=len(rec['material_indices'])
            if n!=len(rec['materials']):raise WBError('material index/count mismatch')
            u(n);words(rec['material_indices'])
            for m in rec['materials']:
                s(m['texture_hex'])
                if display(m['texture_hex'])=='No Texture':continue
                u(m['texture_field']);s(m['name_hex']);words(m['color_bits']);s(m['property_hex']);u(m['has_lightmap'])
                if m['has_lightmap']==1:s(m['lightmap_hex'])
                words(m['state_words']);a=m['animation'];u(a['scale_bits'])
                if len(a['channels'])!=6:raise WBError('six animation channels required')
                for c in a['channels']:
                    u(c['count'])
                    if c['count']:
                        if len(c['keys'])!=c['count']:raise WBError('key count mismatch')
                        u(c['key_type'])
                        for key in c['keys']:words(key)
        else:raise WBError('unsupported writer record')
    return bytes(b)

def test_samples():
    out=ROOT/'wb-codec';out.mkdir(exist_ok=True);results=[]
    samples=list((ROOT/'sample/Maps/rel_trainingRoom01').glob('*.wb'))+list((ROOT/'sample/Maps/rel_trainingRoom01').glob('*.WB'))+list((ROOT/'standalone710/marker-samples/Maps').glob('*/track.wb'))
    for p in samples:
        b=p.read_bytes();row={'source':str(p),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
        try:
            doc=decode(b);again=encode(doc);assert again==b
            row.update(roundtrip=True,records=len(doc['records']),types=dict(collections.Counter(x['kind'] for x in doc['records'])),materials=sum(len(x.get('materials',[])) for x in doc['records']))
            name=p.parent.name+'_'+p.name.lower().replace('.wb','')
            (out/(name+'.json')).write_text(json.dumps(doc,indent=2),encoding='utf-8')
        except Exception as ex:row.update(roundtrip=False,error=str(ex))
        results.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
    (out/'SAMPLE-RESULTS.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    return all(x['roundtrip'] for x in results)

if __name__=='__main__':raise SystemExit(0 if test_samples() else 1)
