"""Read-only current enum registration and model-gender conversion evidence."""
from pathlib import Path
import sys,re,struct,json,io,contextlib
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as s
targets={0x51f9500:'PersonaliseGender E_GENDER_MALE',0x51f9668:'PersonaliseGender E_GENDER_LOLI',0x51f9688:'PersonaliseGender E_GENDER_FMALE',0x5219e98:'E_GENDER_MALE',0x5219eb8:'E_GENDER_FMALE',0x5219e40:'E_GENDER_LOLI',0x52639c8:'SexDemand SEX_MALE',0x52639e8:'SexDemand SEX_FEMALE',0x5263a08:'SexDemand SEX_LOLI'}
rows=[];pat=re.compile(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
for region in s.MAP['regions']:
    code=s.DUMP[region['off']:region['off']+region['size']]
    for m in pat.finditer(code):
        p=m.start()
        if p+7>len(code):continue
        va=region['va']+p;target=va+7+struct.unpack_from('<i',code,p+3)[0]
        if target not in targets:continue
        out=io.StringIO()
        with contextlib.redirect_stdout(out):s.dis(va,75)
        rows.append(dict(address=hex(va),target=targets[target],disassembly=out.getvalue()))
(HERE/'gender_enum_evidence.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
for r in rows:print(r['address'],r['target']);print('\n'.join(r['disassembly'].splitlines()[2:9]))
