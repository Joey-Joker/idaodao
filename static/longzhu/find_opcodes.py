from pathlib import Path
import sys,json,importlib.util
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('original_opcode_names',HERE.parent/'ling_jingwei/map_names.py')
names=importlib.util.module_from_spec(spec);spec.loader.exec_module(names)
rows=[]
for mid in range(1,0x9000):
    label=names.name(mid)
    if label and (0x4320<=mid<=0x4370 or any(word in label for word in ('TEJI','LONGZHU','XINYUAN','XIN_YUAN','EQUIP_GROW','EQUIP_FORGE','EQUIP_ENHANCE'))):
        rows.append(dict(mid=mid,hex=hex(mid),name=label))
(HERE/'opcodes.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
print(json.dumps(rows,indent=2))
