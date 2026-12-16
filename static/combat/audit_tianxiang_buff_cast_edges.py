"""Original captured Buff->CastSkill edges and older32-word leaf prefixes only."""
from pathlib import Path
import copy,hashlib,json,struct
CORE=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent

def build():
    paths=['static/combat/5aa04bf06ca9409c98864b9e1849ac20_entry_buff_conditions.json',
        'static/feature_resources/runtime_20261029_082307/skills.json']
    sources={};docs=[]
    for path in paths:
        raw=(CORE/path).read_bytes();sources[path]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest());docs.append(json.loads(raw))
    buffs={r['id']:r for r in docs[0]['conditions']['rows']};leafs={r['id']:r for r in docs[1]['rows']if r['id']in(12106101,12106301,12106401)};edges=[]
    for bid in(121060,121062,121063):
        for fn,expr in buffs[bid]['functions'].items():
            for frame in expr['frames']:
                for cell in frame['operations']:
                    if cell['operation_name']!='CastSkill':continue
                    args=[a['value']for a in cell['arguments']];sid=int(args[2]);row=leafs[sid];w=row['words']
                    edges.append(dict(buff_id=bid,function=fn,frame=frame['index'],conditions=copy.deepcopy(frame['conditions']),arguments=args,
                        leaf=copy.deepcopy(row),primitive=dict(type=w[24],flat=struct.unpack('<i',struct.pack('<I',w[25]))[0],
                            factor=struct.unpack('<f',struct.pack('<I',w[26]))[0],param=struct.unpack('<f',struct.pack('<I',w[27]))[0]),
                        behavior_id=None,selection=None,full8QS=None,complete_fullskill=False))
    if len(edges)!=3:raise ValueError('Exact three original Tianxiang Buff edges expected')
    return dict(schema='original-tianxiang-buff-cast-edge-material-v1',read_only=True,sources=sources,edges=edges,
        limits=['These are original conditional SkillOut edges,not a declaration to execute all variants.',
            '12106101 and12106401 original negative type9 primitives are healing,not NPC damage.',
            '12106301 prefix has no primitive damage/heal coefficients;do not invent one.',
            'Old source contains only32-word prefixes,not behavior+1A0,selection or fullQS. These fields remain unknown.',
            'Current career_fullskills/327 entry rows do not contain these3 IDs;native behaviorID cannot be inferred from the ID.'])

if __name__=='__main__':
    d=build();(HERE/'tianxiang_buff_cast_edges.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8');print(len(d['edges']))
