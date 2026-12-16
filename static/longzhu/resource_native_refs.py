"""Bounded retained native references for resource fields and managers."""
import sys,re,struct,contextlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as n
HERE=Path(__file__).resolve().parent
terms=[b'stEquipPosTeJiLevelInfo',b'EquipPosTeJiLevelTable',b'iInitialTeJiID',b'iAlloc_Level',b'iAlloc_Judge_Level',
 b'TeJiItemTable',b'stTeJiItem',b'TeJiFanHuanTable',b'm_pEquipTeJiTable',b'm_pEquipPosTejiLevelTable',b'mEquipTeJiBehaviorDecoTable',
 b'Data.Table.EquipTejiTable.TeJiItemTable',b'Data.Table.EquipTejiTable.EquipPosTejiLevelTable',b'Data.Table.EquipTejiTable.EquipTeJiTable',
 b'Data.Table.EquipTejiTable.EquipTeJiBehaviorDecoTable',b'nEquipPos',b'decorateSkillGroupId',b'decorateSkillGroupId2',b'bNewTeJi']
terms += [b'stEquipTeJiInfo',b'stEquipTeJiBehaviorDeco',b'iGroup_id',b'iJiangxin_level',b'iAttrIDArray',b'iDecoIDArray',b'iBehaviorDecoIDArray',b'iUse_level',b'iJudge_level']
targets={};raw=n.EXE_PATH.read_bytes()
for term in terms:
    off=0
    while (off:=raw.find(term+b'\0',off))>=0:
        try:targets[n.IB+n.PE.get_rva_from_offset(off)]=term.decode()
        except Exception:pass
        off+=1
refs=[]
for region in n.MAP['regions']:
    code=n.DUMP[region['off']:region['off']+region['size']]
    for m in re.finditer(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
        i=m.start();va=region['va']+i
        if i+7>len(code):continue
        target=va+7+struct.unpack_from('<i',code,i+3)[0]
        if target in targets:refs.append((va,targets[target]))
with (HERE/'resource_native_refs.txt').open('w',encoding='utf-8') as f,contextlib.redirect_stdout(f):
    print('TARGETS',targets);print('REFS',refs)
    for va,term in refs:
        print('\nTERM',term);n.dis(va,100)
(HERE/'resource_native_refs.json').write_text(__import__('json').dumps({'targets':{hex(k):v for k,v in targets.items()},'refs':[(hex(a),s)for a,s in refs]},indent=2),encoding='utf-8')
print([(hex(a),s)for a,s in refs])
