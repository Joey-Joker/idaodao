"""Retain only manually identified owner constructors and finite uses."""
from pathlib import Path
import contextlib,json,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from cfg_skill_provenance import n,analyze
PROBES=[(0x1c92028,0x38,'alloc shared context1C8 ->1B1B7A0 ->67EF848'),
        (0x1b1b7a0,0x1c0,'shared context ctor, plain tag and owned containers'),
        (0x1a7de30,0x138,'client expression blocked skill request caller'),
        (0x1b20530,0x292,'context8 ->SkillData and InAir/InSoar validation'),
        (0x1b1e320,0x1b0,'compiled expression action dispatcher'),
        (0x1b1e530,0x340,'compiled expression condition dispatcher'),
        (0x3238310,0x370,'stack-local search context and candidate float sort'),
        (0x3238680,0x22e,'second stack-local search context caller'),
        (0x32388b0,0x60a,'candidate weighting consumer context58'),
        (0x1c9d950,0x52,'alloc resource manager60 ->485EF30 ->67ED4B8'),
        (0x485ef30,0x155,'TargetSearchWeightConfig resource ctor'),
        (0x37187cd,0x74,'same context global, tag2, compiled playback expression'),
        (0x1d13c60,0x9,'packet+4 tail to playback3717D40'),
        (0x1d5383b,0x14,'original15F receiver registration')]
with (HERE/'heap_followup_native.txt').open('w',encoding='utf-8') as fp,contextlib.redirect_stdout(fp):
    for va,size,name in PROBES:print('PROBE',name);n.dis(va,size)
# Manually proven structure->SkillData load sites; CFG resumes immediately
# after the original load, rather than assuming every object+8 is SkillData.
seeds=[(0x1b20530,0x1b207c2,0x1b20544,{'rdi':{0}},'context+8 original load1B20540'),
       (0x32388b0,0x3238eba,0x32389b5,{'rcx':{0}},'target search context+58 original load32389B1')]
rows=[]
for a,b,start,initial,note in seeds:
    ins=list(n.MD.disasm(n.rd(a,b-a),a));r=analyze(ins,start,initial)
    rows.append({'note':note,'start':hex(start),'initial':{k:list(v) for k,v in initial.items()},**r})
(HERE/'heap_known_load_cfg.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
print(json.dumps([{'note':r['note'],'fields':r['fields'],'unresolved':r['unresolved']} for r in rows],indent=2))
