"""Save bounded original per-cast override bytes/dispatch evidence, offline."""
from pathlib import Path
import contextlib,hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path[:0]=[str(CORE/'static'),str(CORE)]
import current_listen_static as n

def build():
    spans=[(0x371a6f2,0x1b,'default FullSkill behavior copied to descriptor94'),
        (0x371a7ca,0x13f,'event prepass overrides descriptor94/98'),
        (0x371ad20,36,'prepass jump targets'),(0x371ad44,58,'prepass compact selectors'),
        (0x3718221,5,'descriptor initializer called'),(0x371833b,5,'behavior constructor called later'),
        (0x3718e1f,0x29,'behavior manager lookup uses descriptor94'),
        (0x3bee43a,0x2a,'event58u8 decoder'),(0x3bee79a,0x18,'event59i32 route')]
    doc=dict(schema='original15f-per-cast-behavior-override-v1',read_only=True,
        saved_text_sha256=hashlib.sha256(n.DUMP).hexdigest(),
        events={'58':dict(name='stStrikeType',wire='u8',descriptor_offset='0x98'),
                '59':dict(name='stBehaviorID',wire='BEi32',descriptor_offset='0x94')},
        guards=[dict(va=hex(a),size=size,description=label,bytes=n.rd(a,size).hex(),
            sha256=hashlib.sha256(n.rd(a,size)).hexdigest())for a,size,label in spans],
        facts=['Descriptor371A6A0 event prepass runs before behavior constructor3718C10.',
            'Initial FullSkill behavior0 is replaceable per cast with event59 before native behavior lookup.',
            'Event35 is stEffectChangeHurtBehavior, a later per-target existing-behavior mutation; not this caster prepass.',
            'Trailing15F SkillColorDeco is unrelated; no global SkillData or selected decorator set is changed.'],
        limits=['Original branch conditions remain caller responsibility.',
            'Codec/descriptor CPU fixture is not live render verification.',
            'Descriptor CPU fixture stubs only logging and positive-selector CDQE equivalence; no target code is executed.'])
    (HERE/'skill_behavior_protocol_native.json').write_text(json.dumps(doc,indent=2),encoding='utf8')
    with (HERE/'skill_behavior_descriptor_native.txt').open('w',encoding='utf8')as out,contextlib.redirect_stdout(out):
        for a,size,label in spans:
            print(label)
            if 'jump'in label or 'selectors'in label:print(hex(a),n.rd(a,size).hex())
            else:n.dis(a,size)
    return doc
if __name__=='__main__':build();print('Saved original58/59 per-cast descriptor evidence; no live operations')
