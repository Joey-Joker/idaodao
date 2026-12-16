from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import inspect_native as n
HERE=Path(__file__).resolve().parent
parts=[n.dis(0x3ccee10,0x3ccef70),n.dis(0x3912230),n.dis(0x1d58e80,0x1d58fd0)]
(HERE/'monthly_encode_detail.txt').write_text('\n'.join(parts),encoding='utf8')
d=json.loads((HERE/'UI_90064018.abc.json').read_bytes())
for va in(0x1cd1a57,0x1cdcd37):
    raw=n.read(va-48,48);i=raw.rfind(bytes.fromhex('4881c1'));print(hex(va),hex(int.from_bytes(raw[i+3:i+7],'little')))
for lo,hi in((0x4aadfc0,0x4aaf563),(0x4a81320,0x4a81fdf)):
    lines=n.dis(lo,hi).splitlines();out=[]
    for i,line in enumerate(lines):
        if ' rip 'in line:pass
        if '0x5'in line and 'rip'in line:out.extend(lines[max(0,i-6):i+1])
    (HERE/('fields_'+hex(lo)+'.txt')).write_text('\n'.join(out),encoding='utf8')
print('fields saved')
