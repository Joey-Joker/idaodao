"""Read-only saved executable audit; does not load or modify the game."""
import bisect,contextlib,io,json,struct,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m
from capstone.x86 import X86_OP_IMM,X86_OP_MEM

constants={0x20000,0x20004,0x40004,0x40008,0x40010,0x40018,
           0x40020,0x40028,0x40030,0x40038,0x40040,0x40048}
directory=m.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
raw=m.rd(m.IB+directory.VirtualAddress,directory.Size)
functions=[(m.IB+a,m.IB+b) for a,b,_ in struct.iter_unpack('<III',raw) if a and b>a]
starts=[a for a,b in functions]
candidates=set()
for region in m.MAP['regions']:
    blob=m.DUMP[region['off']:region['off']+region['size']]
    for constant in constants-{0x20000}:
        pattern=struct.pack('<I',constant)
        cursor=0
        while (offset:=blob.find(pattern,cursor))>=0:
            cursor=offset+1
            va=region['va']+offset
            n=bisect.bisect_right(starts,va)-1
            if n>=0 and functions[n][0]<=va<functions[n][1]:candidates.add(functions[n])

for start,end in sorted(candidates):
    selected=[]
    for instruction in m.MD.disasm(m.rd(start,end-start),start):
        matched=[]
        for operand in instruction.operands:
            value=operand.imm if operand.type==X86_OP_IMM else operand.mem.disp if operand.type==X86_OP_MEM else None
            if value in constants:matched.append(value)
        if matched:selected.append((instruction,matched))
    # Connection layout's metadata fields are sufficiently distinctive;
    # 0x20000 alone is a common unrelated data size and is not a class proof.
    if not any(any(x in {0x40004,0x40008,0x40020,0x40028,0x40030,0x40038,0x40040,0x40048} for x in match) for _,match in selected):continue
    print(f'FUNCTION {start:#x}..{end:#x}')
    for instruction,matched in selected:
        print(f'{instruction.address:08x} {instruction.bytes.hex():24} {instruction.mnemonic:8} {instruction.op_str}')
