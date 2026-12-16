from pathlib import Path
import hashlib,json,struct
import extract_cylinder_binary_schemas as reflection
import parse_cylinder_serialized_behaviors as original
HERE=Path(__file__).resolve().parent

class PeachReader(original.Reader):
    def string(self,field):
        tag=self.raw[self.offset]
        if tag>=0xc0:return super().string(field)
        if not 0x80<=tag<0xc0:raise ValueError('Unexpected fixed peach string tag')
        self.scalar('B');n=(tag&0x3f)|(self.scalar('B')<<6)
        value=self.raw[self.offset:self.offset+n].decode('utf8');self.offset+=n
        return value
    def record(self,kind):
        if kind!='dynamic_skill':return super().record(kind)
        fields=original.SCHEMAS[kind];start=self.offset
        if self.scalar('H')!=len(fields):raise ValueError('Original peach dynamic skill field count')
        out={}
        for field in fields:
            name=field['field'];ctor=field['constructor']
            if name=='mSkillLevelGroups':
                n=self.scalar('I')
                if n>4096:raise ValueError('Original dynamic skill vector bound')
                out[name]=[self.scalar('i')for _ in range(n)]
            else:out[name]=self.scalar(original.SCALARS[ctor])
        out.update(_serialized_offset=start,_serialized_bytes=self.offset-start,_serialized_sha256=hashlib.sha256(self.raw[start:self.offset]).hexdigest())
        return out

def main():
    native=reflection.s;d=native.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    runtime_functions=list(struct.iter_unpack('<III',native.PE.get_data(d.VirtualAddress,d.Size)))
    schemas={}
    for name,ref in(('to_npc_model',0x4a363a4),('behavior_state',0x4a32241),('dynamic_skill',0x4a2b891)):
        a,b=next((x+native.IB,y+native.IB)for x,y,z in runtime_functions if x<=ref-native.IB<y)
        fields=reflection.schema(a,b)
        original.SCHEMAS[name]=original.normalize(name,fields)
        schemas[name]=dict(va=hex(a),end=hex(b),sha256=hashlib.sha256(native.rd(a,b-a)).hexdigest(),fields=fields)
    original.ATOM_TYPES['m_kToNPCModelBehaviorSet']='to_npc_model'
    original.ATOM_TYPES['m_kBehaviorStateSet']='behavior_state'
    original.ATOM_TYPES['m_kDynamicSkillBehaviorSet']='dynamic_skill'
    path=HERE/'cylinder_Data_Table_BuffBehavior_BuffBehaviorWaiZhuang.decrypted.bin';raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='a643b093f5be1709307e11f3459fc0f5d913e3332245b51d0a71df6ea5c06cd2':raise ValueError('Original decoded carrier changed')
    rows=[]
    for bid in range(401655,401661):
        term=struct.pack('<I',bid);at=raw.find(term)
        if at<0 or raw.find(term,at+4)>=0:raise ValueError('Unique fixed original peach behavior ID required')
        reader=PeachReader(raw,at-2);row=reader.record('buff_element')
        if row['mID']!=bid or raw[reader.offset:reader.offset+2]!=b'\x05\0':raise ValueError('Complete original peach row/next-record boundary required')
        rows.append(row)
    out=HERE/'peach_original_buff_behaviors_20261112.json'
    with out.open('x',encoding='utf8')as f:json.dump(dict(schema='original-six-peach-buff-behaviors-v1',source=dict(file=path.name,sha256=hashlib.sha256(raw).hexdigest()),reflection=schemas,rows=rows),f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(file=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),schema_fields=[(f['field'],f['constructor'])for f in fields],inventory=[dict(id=r['mID'],name=r['szName'],cases=[dict(sex=c['enSex'],phases={p:{f:v for f,v in c[p].items()if isinstance(v,list)and v}for p in('addSection','persistSection','removeSection')})for c in r['mBehaviorCases']])for r in rows]),ensure_ascii=False))

if __name__=='__main__':main()
