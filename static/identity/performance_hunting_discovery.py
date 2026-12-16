"""Bounded original saved-artifact discovery; no process access or writes outside audit."""
from pathlib import Path
import sys,importlib.util,inspect,json,re,hashlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as native
spec=importlib.util.spec_from_file_location('performance_native_names',HERE.parent/'skills/native_names.py')
names=importlib.util.module_from_spec(spec);spec.loader.exec_module(names)
source=inspect.getsource(names.lookup).replace('range(100)','range(1000)')
# SUB/ADD write flags too; the old helper's comparison-only state can misroute
# a direct JE following a subtract-based selector.
source=source.replace("n=ins.reg_name(ops[0].reg);setreg(n,getreg(n)+(1 if s=='add' else -1)*read(ops[1],ins))", "n=ins.reg_name(ops[0].reg);a=getreg(n);b=read(ops[1],ins);cmp=(a,b if s=='sub' else -b,ops[0].size*8);setreg(n,a+(1 if s=='add' else -1)*b)")
exec(source,names.__dict__)
TERMS=re.compile(r'MUSIC|PERFORM|COMPOSE|POEM|HUNT|ANIMAL|TRAP|YA.?JI|QUIZ|ANSWER|SHOOT|INSTRUMENT|LITERAT|PAINT|DRAW|RECITE|MELODY|SCORE|LYRIC|FREE_PLAY|PLAY_NOTE|TUNE|ESSAY')

def main():
    result={'source':str(native.EXE_PATH),'exe_sha256':hashlib.sha256(native.EXE_PATH.read_bytes()).hexdigest(),'opcodes':[],'resources':[],'compilers':[]}
    for mid in range(1,0x9000):
        try:name=names.lookup(mid)
        except ValueError as error:raise RuntimeError((hex(mid),str(error))) from error
        if name and TERMS.search(name):result['opcodes'].append({'mid':mid,'opcode':hex(mid),'name':name})
    keys=re.compile('music|perform|compose|poem|hunt|animal|trap|ya.?ji|quiz|answer|shoot|instrument|literat|paint|draw|recite|melody|score|lyric|essay',re.I)
    inventory=json.loads((HERE/'resource_inventory.json').read_text(encoding='utf8'))
    result['resources']=[o for o in inventory['objects'] if keys.search(o['object_name'])]
    result['compilers']=[o for o in json.loads((HERE/'compiler_inventory.json').read_text(encoding='utf8')) if keys.search(o['header'])]
    (HERE/'performance_hunting_discovery.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result['opcodes'],indent=2))
if __name__=='__main__':main()
