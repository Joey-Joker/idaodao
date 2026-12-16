"""Original saved native-text immediate references; no process operations.

Numeric bytes alone are not instructions. Only decode from an original PE
exception function start, then require an exact immediate operand match.
Negative results do not exclude dynamic table/attribute-driven mechanics.
"""
from pathlib import Path
import bisect,json,struct,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'static'))
import current_listen_static as native
from capstone.x86 import X86_OP_IMM
import pefile
native.PE.parse_data_directories([pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXCEPTION']])
functions=sorted((native.IB+e.struct.BeginAddress,native.IB+e.struct.EndAddress)
                 for e in native.PE.DIRECTORY_ENTRY_EXCEPTION)
starts=[x[0]for x in functions]
capture=ROOT/'static/cultivation/runtime_20261101_003231/events.jsonl'
snapshot=json.loads(capture.read_text(encoding='utf8').splitlines()[0])['payload']['snapshot']
families=[c['id']for c in snapshot['wudu_buff_domain']['candidates']if c['row']['name']=='蜃楼']
ids=[171013,171300,17131101,*families];rows=[];cache={}
for value in ids:
    needle=struct.pack('<I',value);raw_hits=[];verified=[]
    for region in native.MAP['regions']:
        raw=native.DUMP[region['off']:region['off']+region['size']];pos=0
        while True:
            at=raw.find(needle,pos)
            if at<0:break
            pos=at+1;va=region['va']+at;raw_hits.append(va)
            index=bisect.bisect_right(starts,va)-1
            if index<0:continue
            begin,end=functions[index]
            if not begin<=va<end or end-begin>100000:continue
            if begin not in cache:cache[begin]=list(native.MD.disasm(native.rd(begin,end-begin),begin))
            for n,ins in enumerate(cache[begin]):
                if ins.address<=va<ins.address+ins.size and any(o.type==X86_OP_IMM and o.imm==value for o in ins.operands):
                    context=cache[begin][max(0,n-5):n+6]
                    verified.append(dict(address=ins.address,function_start=begin,function_end=end,
                        instructions=[dict(address=x.address,bytes=bytes(x.bytes).hex(),mnemonic=x.mnemonic,operands=x.op_str)for x in context]))
    rows.append(dict(id=value,raw_hits=raw_hits,verified_immediates=verified))
out=dict(scope='Historical saved native text only; exact function-boundary disassembly, no assertion of current memory equality',
         dump=str(native.DUMP_PATH),ids_from_actual_capture=str(capture),rows=rows)
Path(__file__).with_name('gauge_native_id_audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
print([(r['id'],len(r['raw_hits']),len(r['verified_immediates']))for r in rows])
for r in rows:
    for hit in r['verified_immediates']:print(r['id'],hex(hit['address']),hex(hit['function_start']))
