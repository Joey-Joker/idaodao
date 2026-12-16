"""Focused RIP xrefs in retained native text, never a live process."""
from pathlib import Path
import contextlib,io,json,re,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as native
TARGETS={0x67efa48:'vitality_manager',0x550e100:'A2C_GET_CUR_VITALITY',
         0x55c4cb8:'A2C_GET_HUOLI_DATA',0x55c51a0:'A2C_GET_HUO_LI_DATA',
         0x552f070:'setHuoLiPropertyInfo',0x54f2508:'VitalityRestoreCfgTable_path'}
def main():
    refs=[]
    for region in native.MAP['regions']:
        data=native.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',data):
            at=region['va']+m.start();target=at+7+struct.unpack_from('<i',data,m.start()+3)[0]
            if target in TARGETS:refs.append({'instruction':hex(at),'target':hex(target),'name':TARGETS[target]})
    (HERE/'vitality_native_refs.json').write_text(json.dumps(refs,indent=2),encoding='utf-8')
    print('\n'.join(r['instruction']+' '+r['name'] for r in refs))
if __name__=='__main__':main()
