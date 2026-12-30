from inspect_native import m,HERE
import struct,json,contextlib,re
rows=[]
for lo,hi,byte_table,jump_table in ((0xfe7,0x1132,0x3d2b660,0x3d2b604),
 (0x3ea,0x4a1,0x3d2ad08,0x3d2ac10),(0x533,0x630,0x3d2ae18,0x3d2adc0),
 (0xbce,0xc82,0x3d2b1a0,0x3d2b0ac),(0xc8c,0xd60,0x3d2b394,0x3d2b254)):
    for mid in range(lo,hi):
        i=m.rd(byte_table+mid-lo,1)[0]
        case=m.IB+struct.unpack('<I',m.rd(jump_table+i*4,4))[0]
        if case in (0x3d20057,0x3d2005f,0x3d20067,0x3d1f72f,0x3d1f801,0x3d1f9d4,0x3d1fe2e,0x3d1fe3e):
            nameva=case+7+struct.unpack('<i',m.rd(case+3,4))[0]
            rows.append(dict(mid=mid,hex=hex(mid),name=m.string(nameva),case=hex(case)))
print(rows)
(HERE/'attr_sync_opcode.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
with (HERE/'attr_sync_registration.txt').open('w',encoding='utf-8') as out,contextlib.redirect_stdout(out):
    for region in m.MAP['regions']:
        b=m.DUMP[region['off']:region['off']+region['size']]
        for row in rows:
            for hit in re.finditer(b'\xba'+struct.pack('<I',row['mid']),b):
                va=region['va']+hit.start()
                if 0x1d50000<va<0x1d60000:
                    print(row)
                    m.dis(va-7,0x22)
