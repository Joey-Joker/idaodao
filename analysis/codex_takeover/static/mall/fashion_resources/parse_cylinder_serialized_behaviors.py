from pathlib import Path
import hashlib,json,math,struct
HERE=Path(__file__).resolve().parent
BASE=json.loads((HERE/'cylinder_binary_reflection_schemas_20261112.json').read_text())
SCALARS={'0x70bf50':'i','0x70c1c0':'B','0x70bb60':'f','0x70bcf0':'H','0x6dadf0':'i','0x70be90':'B','0x70c4e0':'string'}

def normalize(key,fields):
    fields=list(fields);out=[];i=0
    while i<len(fields):
        field=fields[i];i+=1
        if key=='animation'and field['field']in('mPriorities','mSpeedScales')and field['constructor']=='0x70c6b0':i+=2;continue
        if key=='animation'and field['field']=='mTimeBenchmarks'and field['constructor']=='0x70bb60':continue
        if key=='effect'and field['field']=='mRandomEffectAreas'and field['constructor']=='0x70c6b0':i+=6;continue
        if out and out[-1]['field']==field['field']:continue
        out.append(field)
    return out

SCHEMAS={k:normalize(k,v['fields'])for k,v in BASE.items()}
EXTRA=HERE/'cylinder_extra_reflection_schemas_20261112.json'
if EXTRA.exists():
    for k,v in json.loads(EXTRA.read_text()).items():SCHEMAS[k]=normalize(k,v['fields'])

class Reader:
    def __init__(self,raw,offset):self.raw=raw;self.offset=offset;self.trace=[]
    def scalar(self,fmt):
        n=struct.calcsize('<'+fmt);value=struct.unpack_from('<'+fmt,self.raw,self.offset)[0];self.offset+=n
        if fmt=='f'and not math.isfinite(value):raise ValueError('Nonfinite original scalar')
        return value
    def string(self,field):
        tag=self.scalar('B')
        if tag<0xc0:raise ValueError(f'Unsupported original string length tag{tag:x} in{field} at{self.offset-1}, context{self.raw[self.offset-12:self.offset+24].hex()}')
        n=tag&63;value=self.raw[self.offset:self.offset+n].decode('utf8');self.offset+=n;return value
    def vector(self,kind):
        n=self.scalar('I')
        if not 0<=n<=4096:raise ValueError(f'Vector bounds {kind}:{n} at{self.offset-4}')
        if n and kind not in SCHEMAS and kind!='f':raise ValueError(f'NEED_SCHEMA {kind} count{n} at{self.offset}')
        return[self.scalar('f')if kind=='f'else self.record(kind)for _ in range(n)]
    def record(self,kind):
        start=self.offset;fields=SCHEMAS[kind];count=self.scalar('H')
        if count!=len(fields):raise ValueError(f'Field count {kind}:{count} expected{len(fields)} at{start}')
        out={}
        for field in fields:
            name=field['field'];ctor=field['constructor']
            if(kind,name)in(('skill','mBehaviorElements'),):value=self.vector('element')
            elif kind=='element'and name.endswith('Infos'):value=self.vector('strike')
            elif(kind,name)==('strike','mBehaviorCases'):value=self.vector('case')
            elif(kind,name)==('buff_element','mBehaviorCases'):value=self.vector('buff_case')
            elif kind=='buff_case'and name in('addSection','persistSection','removeSection'):value=self.record('buff_atom')
            elif(kind,name)==('case','mBehaviorAtom'):value=self.record('atom')
            elif kind in('atom','buff_atom'):value=self.vector(ATOM_TYPES.get(name,name))
            elif(kind,name)==('animation','mPriorities'):value=self.vector('priority')
            elif(kind,name)==('animation','mSpeedScales'):value=self.vector('speedscale')
            elif(kind,name)==('animation','mTimeBenchmarks'):value=self.vector('f')
            elif(kind,name)==('effect','mRandomEffectAreas'):value=self.vector('random_effect_area')
            elif(kind,name)==('move3d','mMove'):value=self.record('vec3')
            elif kind=='effect'and name in('yaw','roll','pitch'):value=self.record('random_range')
            elif kind=='effect'and name in('mRotBlend','mTranslateBlend','mScaleBlend'):value=self.record({'mRotBlend':'rotation_blend','mTranslateBlend':'translate_blend','mScaleBlend':'scale_blend'}[name])
            elif(kind,name)==('custom_effect','mAttachedAvatars'):
                n=self.scalar('I')
                if n>4096:raise ValueError('Fixed custom attached avatar count')
                value=[self.scalar('i')for _ in range(n)]
            elif(kind,name)==('custom_effect','mConfig'):value=self.record('custom_config')
            elif ctor in('0x70c4e0','0x70c440'):value=self.string(kind+'.'+name)
            elif ctor in SCALARS:value=self.scalar(SCALARS[ctor])
            else:raise ValueError(f'Unknown original field {kind}.{name} constructor{ctor} at{self.offset}')
            out[name]=value
        out['_serialized_offset']=start;out['_serialized_bytes']=self.offset-start;out['_serialized_sha256']=hashlib.sha256(self.raw[start:self.offset]).hexdigest()
        if kind not in('vec3','move3d'):self.trace.append((kind,start,self.offset,out))
        return out

ATOM_TYPES={'m_vecMove3DBehaviorSet':'move3d','m_vecAnimationBehaviorSet':'animation','m_vecEffectBehaviorSet':'effect','m_vecSoundBehaviorSet':'sound','m_vecSoundMoodBehaviorSet':'sound_mood','m_vecBuffBehaviorSet':'buff_event','m_kKeyEventBehaviorSet':'key_event','m_vecWeaponBehaviorSet':'weapon','m_vecSwitchWeaponMountBehaviorSet':'switch_weapon','m_vecEquipmentAnimBehaviorSet':'equipment_anim','m_kWeaponStateBehaviorSet':'weapon_state'}
ATOM_TYPES.update(m_kAdjustPosBehaviorSet='adjust_pos',m_kAdjustDirBehaviorSet='adjust_dir',m_kResetClothBehaviorSet='reset_cloth')
ATOM_TYPES.update(m_kExportCameraBehaviorSet='export_camera',m_kOperaCameraBehaviorSet='opera_camera')
ATOM_TYPES.update(m_kCustomEffectBehaviorSet='custom_effect',m_vecChangeMorphemeStateSet='change_morpheme')
ATOM_TYPES.update(m_kHeaderInfoBehaviorSet='header_info')
for key,defs in {'priority':[('mTime','0x70bb60'),('mPriority','0x70c4e0')],'speedscale':[('mTime','0x70bb60'),('mScale','0x70bb60')],'random_effect_area':[('offsetX','0x70bb60'),('offsetY','0x70bb60'),('offsetZ','0x70bb60'),('radius','0x70bb60'),('randomEffectItemId','0x70bf50'),('debugVisible','0x70c1c0')]}.items():SCHEMAS[key]=[dict(field=n,constructor=c)for n,c in defs]
SCHEMAS['vec3']=[dict(field=n,constructor='0x70bb60')for n in('x','y','z')]

def main():
    raw=(HERE/'cylinder_Data_Table_SkillBehavior_SkillBehavior_Fashion.cbc_partial.bin').read_bytes()
    result=[]
    for bid in(20162021,20182871,20200709,20200714,20200717,20200718,20200861,20200915):
        marker=struct.pack('<I',bid);offset=raw.find(marker)
        if offset<0 or raw.find(marker,offset+4)>=0:raise ValueError('Unique original ID byte occurrence required')
        reader=Reader(raw,offset-2)
        try:row=reader.record('skill');result.append(dict(id=bid,row=row));print(json.dumps(dict(id=bid,end=reader.offset,elements=[(e['mElementUsage'],[(name,len(e[name]))for name in('mAttackerInfos','mDefenderInfos','mPuppetInfos','mAffectedInfos')])for e in row['mBehaviorElements']]),ensure_ascii=False))
        except ValueError as exc:print(json.dumps(dict(id=bid,error=str(exc),last=[(k,a,b)for k,a,b,r in reader.trace[-3:]]),ensure_ascii=False));return
    out=HERE/'cylinder_parsed_skill_behaviors_20261112.json'
    with out.open('x',encoding='utf8')as f:json.dump(dict(schema='original-static-cbc-skill-behavior-records-v1',rows=result),f,ensure_ascii=False,indent=2)

if __name__=='__main__':main()
