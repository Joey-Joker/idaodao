from pathlib import Path
import hashlib,json,struct
import parse_cylinder_serialized_behaviors as base
from parse_peach_original_behaviors import PeachReader

HERE=Path(__file__).resolve().parent
for key,data in json.loads((HERE/'peach_original_buff_behaviors_20261112.json').read_text('utf8'))['reflection'].items():
    base.SCHEMAS[key]=base.normalize(key,data['fields'])
for key,file in [('state_animation','youyu_state_animation_reflection_probe_20261112.json'),('morpheme_param','youyu_morpheme_param_reflection_probe_20261112.json'),('map_skill_key','youyu_map_skill_key_reflection_probe_20261112.json')]:
    base.SCHEMAS[key]=base.normalize(key,json.loads((HERE/file).read_text('utf8'))['fields'])
base.ATOM_TYPES.update(m_kToNPCModelBehaviorSet='to_npc_model',m_kBehaviorStateSet='behavior_state',m_kDynamicSkillBehaviorSet='dynamic_skill',m_kStateAnimationSet='state_animation',m_kMapSkillToKeyBehaviorSet='map_skill_key')

class YouyuReader(PeachReader):
    def record(self,kind):
        if kind!='change_morpheme':return super().record(kind)
        start=self.offset;fields=base.SCHEMAS[kind]
        if self.scalar('H')!=len(fields):raise ValueError('Original change morpheme field count')
        out={}
        for field in fields:
            name=field['field']
            if name in('mParams','mInvalidParams'):out[name]=self.vector('morpheme_param')
            else:out[name]=self.scalar(base.SCALARS[field['constructor']])
        out.update(_serialized_offset=start,_serialized_bytes=self.offset-start,_serialized_sha256=hashlib.sha256(self.raw[start:self.offset]).hexdigest())
        return out

def main():
    rows=[]
    for name,kind,ids in [('cylinder_Data_Table_SkillBehavior_SkillBehavior_Fashion.decrypted.bin','skill',[20201002]),('cylinder_Data_Table_BuffBehavior_BuffBehaviorWaiZhuang.decrypted.bin','buff_element',[401265,401267])]:
        raw=(HERE/name).read_bytes()
        for bid in ids:
            needle=struct.pack('<I',bid);at=raw.find(needle)
            if at<0 or raw.find(needle,at+4)>=0:raise ValueError('Unique fixed behavior ID occurrence required')
            reader=YouyuReader(raw,at-2);row=reader.record(kind)
            assert row['mID']==bid
            tag=struct.pack('<H',len(base.SCHEMAS[kind]))
            assert raw[reader.offset:reader.offset+2]==tag
            rows.append(dict(id=bid,kind=kind,row=row,source_file=name,source_sha256=hashlib.sha256(raw).hexdigest(),next_bytes=raw[reader.offset:reader.offset+8].hex()))
    out=HERE/'youyu_fixed_original_behavior_records_20261112.json'
    out.write_text(json.dumps(dict(rows=rows),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),records=[dict(id=r['id'],bytes=r['row']['_serialized_bytes'])for r in rows]),ensure_ascii=False))

if __name__=='__main__':main()
