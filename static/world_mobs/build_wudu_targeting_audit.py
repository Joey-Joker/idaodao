"""Retain exact Wudu area/leaf evidence without editing combat policies."""
from pathlib import Path
import hashlib,json,struct
HERE=Path(__file__).resolve().parent;STATIC=HERE.parent

def doc(rel):return json.loads((STATIC/rel).read_text(encoding='utf-8'))
def provenance(rel):
    p=STATIC/rel;return {'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
def normalized_function(fn):
    def cell(c):
        if 'arguments' in c:return {'name':c['operation_name'],'args':[a.get('value') for a in c['arguments']],'arguments_complete':True}
        return {'name':c['operation_name'],'args':[a.get('value') for a in c.get('operand_strings',[])],'arguments_complete':False,'operand_raw':c.get('payload_raw')}
    return {'pointer':fn.get('pointer'), 'frames':[{'conditions':[cell(c) for c in f.get('conditions',[])],
              'operations':[cell(c) for c in f.get('operations',[])]} for f in fn.get('frames',[])]}

def main():
    advanced=doc('advanced_skills/runtime_skills.json')
    current=doc('combat/current_combat_capture.json')
    tips=doc('skills/description_lua_audit.json')
    wanted={17104001,17104101,17104201,17104301,17106001,17106501}
    definitions={r['id']:r for r in advanced['rows'] if r['id'] in wanted}
    definitions.update({r['id']:r for r in current['snapshot']['skills']['rows'] if r['id'] in wanted})
    statement_rows={r['id']:r for r in advanced['statements'] if r['id'] in wanted}
    statement_rows.update({r['id']:r for r in current['snapshot']['statements']['rows'] if r['id'] in wanted})
    rows=[]
    for sid in sorted(wanted):
        definition=definitions[sid];statements=statement_rows[sid]
        r={'id':sid,'definition':definition,'functions':{k:normalized_function(v) for k,v in statements['functions'].items()}}
        if statements.get('raw'):
            raw=bytes.fromhex(statements['raw'])
            r['raw_skill_data']=statements['raw'];r['raw_sha256']=hashlib.sha256(raw).hexdigest()
            r['geometry_fields']={name:struct.unpack_from('<'+kind,raw,off)[0] for name,off,kind in (
                ('cooperatorType',0xb0,'i'),('refPoint',0xb4,'i'),('method',0xb8,'i'),('connectivity',0xbc,'i'),('modelType',0xc0,'i'),
                ('directionMode',0xc8,'i'),('skillDirectionOffset',0xcc,'f'),('range',0xd0,'f'),('distanceOffset',0xd4,'f'),('directionOffset',0xd8,'f'),
                ('wide',0xdc,'f'),('angle',0xe0,'f'),('defendRange',0xe4,'f'),('selectHeight',0xe8,'i'),('identity',0xec,'i'),
                ('attackAreaId',0xac,'i'),('projectExtDistance',0xf0,'i'),('needsDistanceMin',0x108,'i'),('needsDistanceMax',0x10c,'i'),
                ('cooperatorDistanceMin',0x110,'i'),('cooperatorDistanceMax',0x114,'i'))}
            r['flags']={'ignore_unselectable':bool(raw[0x4d]),'strength_field':bool(raw[0x41])}
        else:r['geometry_limitation']='Only retained typed selection subset is available here; omitted width/angle/height must come from exact raw or new pure resource read.'
        rows.append(r)
    out={'scope':'Read-only source/resource audit; no production code, private dungeon policy, saves or processes modified.',
         'sources':[provenance(r) for r in ('advanced_skills/runtime_skills.json','combat/current_combat_capture.json','skills/description_lua_audit.json')],
         'original_capture_sources':{'advanced':advanced['source'],'advanced_sha256':advanced['source_sha256'],'combat':current['source'],'combat_sha256':current['sha256']},
         'tooltips':[r for r in tips['rows'] if r['id'] in (17104001,17106001)],'rows':rows,
         'conclusions':[
             '17106001 is SM_AREA_ORIENT2/SMT_RECTANGLE4 with length1400, wide400, distanceOffset0, directionOffset0, height0; target3 selected0 must not be rejected solely for lacking an explicit target.',
             '17106001 directionMode2 is SD_CAMERA, explicitly registered49ed0b0/49ed0b7. SD_SELF is1 and SD_TARGET0. Use actual cast/request camera direction rather than an old owner heading or selected target direction.',
             '17106001 unconditional Logic has observed CastSkill first three atoms EventSource,EventTarget,17106501. Trailing parameters were not decoded in this retained capture and are not asserted. The parent search must produce each target before leaf damage is calculated.',
             '17104001 entry has no primitive damage; its logic adds171041 and1065. Its3800 range belongs to entry/tracking eligibility, not an observed surrounding damage radius.',
             '17104101 no-target form is model0/range0 with no primitive damage or LogicFunc; 17104301 has actual damage fields and SM_SELF5/SMT_ROUND2/range600 plus self-buff171041 NeedsStatus.',
             'Original tips independently describe front group targets for Lingshe and surrounding enemies for Feique.30m/+8m in Feique text refers to marked-target pursuit, not surrounding damage radius.',
             '17104101->17104301 automatic authoritative scheduling is not proved merely by adjacent IDs or the visual. The existing offline branch policy and actual client child request must remain explicit.'
         ],
         'remaining_native_questions':['Does native SMT_RECTANGLE wide mean full width or half width? Geometry consumer audit is owned by the attribute agent.',
             'Exact accepted-cast to17104301 damage timing/phase in the no-target offline branch requires explicit runtime policy; no original cross-skill CastSkill was observed in retained entry Logic.']}
    (HERE/'wudu_skill_targeting_audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'file':str(HERE/'wudu_skill_targeting_audit.json'),'rows':[(r['id'],r.get('geometry_fields',r['definition']['selection'])) for r in rows]},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
