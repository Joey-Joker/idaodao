"""Evaluate the original constant opcode-name tree offline, including high IDs."""
from pathlib import Path
import importlib.util,json
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('fishing_native_names',HERE.parent/'skills/native_names.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
def main():
    rows=[]
    for mid in range(1,0x9000):
        name=mod.lookup(mid)
        if name and 'FISH' in name:rows.append({'mid':mid,'opcode':hex(mid),'name':name})
    (HERE/'fishing_opcode_inventory.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
    print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
