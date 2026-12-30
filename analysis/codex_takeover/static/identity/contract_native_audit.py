"""Retained-static-only contract protocol/resource cross references."""
from pathlib import Path
import contextlib,re,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent));import current_listen_static as s
terms=(b'mCompleteRewardCargoMoney',b'mBaseRewardCargoMoney',b'mCostItem',b'mCargoMax',b'DartCarPathNodeTable',b'ArrestEstimateRewardTable',b'ArrestEntryCfgTable',b'PveAssassinationTable')
raw=s.EXE_PATH.read_bytes();targets={}
for term in terms:
    for m in re.finditer(re.escape(term)+b'\0',raw):
        try:targets[s.IB+s.PE.get_rva_from_offset(m.start())]=term.decode()
        except Exception:pass
with(HERE/'contract_native_refs.txt').open('w',encoding='utf8')as out,contextlib.redirect_stdout(out):
    print('STRINGS',targets)
    for reg in s.MAP['regions']:
        b=s.DUMP[reg['off']:reg['off']+reg['size']]
        for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]....',b,re.S):
            a=reg['va']+m.start();t=a+7+struct.unpack_from('<i',m[0],3)[0]
            if t in targets:print('REF',hex(a),targets[t]);s.dis(a-0x28,0x65)
    for mid in (0x48f9,0x48fa,0x4903,0x4906,0x490a,0x515f,0x5163,0x5169,0x516b,0x516c):
        for reg in s.MAP['regions']:
            b=s.DUMP[reg['off']:reg['off']+reg['size']]
            for m in re.finditer(re.escape(struct.pack('<I',mid)),b):
                a=reg['va']+m.start();print('MID',hex(mid),hex(a));s.dis(a-0x20,0x80)
s.PE.parse_data_directories(directories=[3])
with(HERE/'contract_codec_native.txt').open('w',encoding='utf8')as out,contextlib.redirect_stdout(out):
    for e in s.PE.DIRECTORY_ENTRY_EXCEPTION:
        a=e.struct.BeginAddress+s.IB;z=e.struct.EndAddress+s.IB
        if 0x3c47e00<=a<0x3c4af00 or 0x3c58200<=a<0x3c59800:s.dis(a,z-a)
print('wrote contract_native_refs.txt / contract_codec_native.txt')
