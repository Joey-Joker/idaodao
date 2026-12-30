"""Resolve original fishing decoder/debug jump tables and retain exact code."""
from pathlib import Path
import contextlib,io,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as native
from capstone.x86 import X86_OP_IMM,X86_OP_MEM,X86_REG_RIP

def instructions(start,size=6000):
    out=[]
    for ins in native.MD.disasm(native.rd(start,size),start):
        out.append(ins)
        if ins.mnemonic=='ret':break
    return out

def calls(start,size):
    out=[]
    for ins in instructions(start,size):
        if ins.mnemonic=='call' and ins.operands[0].type==X86_OP_IMM:out.append(ins.operands[0].imm)
        if ins.mnemonic=='jmp':break
    return out

def labels(start):
    out=[]
    for ins in instructions(start):
        for op in ins.operands:
            if op.type==X86_OP_MEM and op.mem.base==X86_REG_RIP:
                target=ins.address+ins.size+op.mem.disp;text=native.string(target)
                if text and text.startswith('['):out.append({'label':text,'at':hex(ins.address),'string_va':hex(target)})
    return out

def main():
    rows=[];code=io.StringIO();ranges=set()
    names={r['mid']:r['name'] for r in json.loads((HERE/'fishing_opcode_inventory.json').read_text())}
    for mid in range(0x6401,0x641d):
        if mid not in names:continue
        index=mid-0x6401
        decoder_case=native.IB+struct.unpack('<I',native.rd(0x3c90244+index*4,4))[0]
        debug_case=native.IB+struct.unpack('<I',native.rd(0x3c90b70+index*4,4))[0]
        dec_calls=calls(decoder_case,100);debug_calls=calls(debug_case,100)
        decoder=dec_calls[-1] if dec_calls else None
        debug=debug_calls[-1] if debug_calls else None
        row={'mid':mid,'opcode':hex(mid),'name':names[mid],'decoder_case':hex(decoder_case),
             'decoder':hex(decoder) if decoder else None,'debug_case':hex(debug_case),
             'debug':hex(debug) if debug else None,'fields':labels(debug) if debug else []}
        rows.append(row)
        for target,size in ((decoder_case,100),(debug_case,100),(decoder,5000),(debug,6000)):
            if target is None or target in ranges:continue
            ranges.add(target)
            ins=instructions(target,size)
            if not ins:continue
            with contextlib.redirect_stdout(code):native.dis(target,ins[-1].address+ins[-1].size-target)
    (HERE/'fishing_codec_map.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    (HERE/'fishing_codec_native.txt').write_text(code.getvalue(),encoding='utf-8')
    print('\n'.join(r['opcode']+' '+r['name']+' '+str(r['decoder'])+' '+str(r['debug'])+' '+','.join(x['label'] for x in r['fields']) for r in rows))

if __name__=='__main__':main()
