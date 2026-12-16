"""Pure retained AutoCast/SN input partition with exact native field anchors.

This does not recover an authoritative server clock or an automatic dispatch
consumer. Original fields identify automatic siblings; assigning each to the
preceding manual phase follows their contiguous original group/SN ordering.
"""
from pathlib import Path
import copy,hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE/'static'))
import current_listen_static as native

def read(p):return json.loads((CORE/p).read_text(encoding='utf8'))
def stamp(p):return dict(path=p,sha256=hashlib.sha256((CORE/p).read_bytes()).hexdigest())
def anchor(va,size,claim):
    raw=native.rd(va,size)
    if len(raw)!=size:raise ValueError('Native input evidence bytes missing')
    return dict(va=hex(va),size=size,raw_hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest(),claim=claim,
                instructions=[dict(va=hex(i.address),raw_hex=i.bytes.hex(),mnemonic=i.mnemonic,operands=i.op_str)
                              for i in native.MD.disasm(raw,va)])

def build_evidence():
    evidence=dict(schema='original-basic-autocast-field-and-group-code-v1',read_only=True,
        no_live_operations=True,evidence_type='retained original unpacked code plus Capstone decoding; not REA Evidence',
        exe=dict(path=str(native.EXE_PATH),sha256=hashlib.sha256(native.EXE_PATH.read_bytes()).hexdigest()),
        retained_code=dict(path=str(native.DUMP_PATH),sha256=hashlib.sha256(native.DUMP).hexdigest(),
                           map_path=str(native.MAP_PATH),map_sha256=hashlib.sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        anchors=[
            anchor(0x49ec605,0x6b,'SkillData+0x40 pointer/offset, m_bAutoCast name and one-byte reflection binding.'),
            anchor(0x49ebda7,0x4e,'Original group enum registration for MULTI_ENTRY=6 and MULTI=7.'),
            anchor(0x1a7574b,0x71,'Client checks ENTRY types1 and6 through a shared same-group child membership gate.'),
            anchor(0x1a7b8ea,0x1a,'Client skill-start tracking accepts both COMBO2 and MULTI7 children.'),
            anchor(0x1a7ba09,0x1b,'Client compares original root child count with current child SN for terminal tracking.'),
            anchor(0x4a30135,0x21b,'KeyEventBehavior original reflection fields signature+8, enabled+A, leftTime+C; body not in current capture.')],
        literals=[dict(va='0x523c598',value=native.string(0x523c598)),
                  dict(va='0x523c318',value=native.string(0x523c318)),
                  dict(va='0x523c2f8',value=native.string(0x523c2f8))],
        limits=['AutoCast field and numbered group membership are original observations.',
            'The original server/client automatic-next dispatch consumer was not recovered.',
            'No exact native automatic delay is inferred from CastGroupParam, strike duration or only8B KeyEvent headers.',
            'AutoCast=1 rows partitioned under their preceding manual sibling in the same original numbered group is a documented reconstruction inference.'])
    if evidence['literals'][0]['value']!='m_bAutoCast':raise ValueError('Exact original AutoCast field name')
    code=bytes.fromhex(evidence['anchors'][0]['raw_hex'])
    if b'\x48\x83\xc1\x40'not in code or b'\x48\x83\xc2\x40'not in code or b'\x41\xb8\x01\x00\x00\x00'not in code:
        raise ValueError('Original one-byte AutoCast field binding changed')
    return evidence

def build_groups():
    catalog=read('static/combat/basic_attack_entry_resources.json')
    groups={}
    for root,entry in catalog['entries'].items():
        manual=[];guards={};partition=[]
        for index,sid in enumerate(entry['stages'],1):
            row=catalog['rows'][str(sid)];raw=bytes.fromhex(row['raw_hex'])
            kind=struct.unpack_from('<i',raw,0x78)[0];group,sn=struct.unpack_from('<ii',raw,0x98)
            auto=raw[0x40]
            if kind not in(2,7)or group!=int(root)or sn!=index or auto not in(0,1):
                raise ValueError('Original exact AutoCast/group/SN scope')
            guards[str(sid)]=dict(id=sid,cast_group_type=kind,cast_group_id=group,cast_group_sn=sn,
                original_auto_cast=bool(auto),original_auto_cast_offset=0x40,
                behavior_id=row['behaviorID'],raw_sha256=row['raw_sha256'],source=row['source'])
            if not auto:manual.append(sid);partition.append([sid])
            elif not partition:raise ValueError('Automatic phase cannot establish an input root')
            else:partition[-1].append(sid)
        groups[root]=dict(career=entry['career'],name=entry['name'],stages=entry['stages'],
            input_groups=partition,manual_stages=manual,row_guards=guards,
            basis='Original AutoCast byte and same-group consecutive SN partition; automatic attachment is documented inference.',
            automatic_native_delay=None,
            automatic_delay_policy='Existing explicit offline fallback hold; apply automatic phase only after its manual DEFAULT has been consumed.',
            native_authoritative_schedule_recovered=False)
    gb=groups['13118001']
    if gb['input_groups']!=[[13118101],[13118201,13118401],[13118301,13118501]]:
        raise ValueError('Exact Gaibang original AutoCast partition changed')
    if len(gb['manual_stages'])!=3:raise ValueError('Original described Gaibang three-input count')
    for root,entry in groups.items():
        if root!='13118001'and any(len(g)>1 for g in entry['input_groups']):
            raise ValueError('Unexpected new automatic basic phase')
    sources=copy.deepcopy(catalog['sources'])
    sources.append(stamp('static/combat/basic_attack_native_input_evidence.json'))
    sources.append(stamp('static/combat/f885eed33a044a09b05394f800e79e86_basic_motion_gaibang_transition_phases.json'))
    return dict(schema='original-basic-numbered-autocast-input-groups-v1',entries=groups,sources=sources,
        disclaimer='Exact original AutoCast flags and numbering recover the manual/automatic partition. Native trigger timing remains unavailable; offline scheduling must be labelled as such.')

def main():
    evidence=build_evidence();p=HERE/'basic_attack_native_input_evidence.json'
    p.write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    groups=build_groups();q=HERE/'basic_attack_input_groups.json'
    q.write_text(json.dumps(groups,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(evidence_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                         groups_sha256=hashlib.sha256(q.read_bytes()).hexdigest(),
                         gaibang_groups=groups['entries']['13118001']['input_groups'])))

if __name__=='__main__':main()
