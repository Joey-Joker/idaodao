from inspect_native import m,HERE
import contextlib,re,struct
target=0x376c4a0
with (HERE/'keyboard_init_references.txt').open('w',encoding='utf-8') as out,contextlib.redirect_stdout(out):
    for region in m.MAP['regions']:
        b=m.DUMP[region['off']:region['off']+region['size']]
        for hit in re.finditer(rb'[\xe8\xe9]',b):
            at=hit.start()
            if at+5<=len(b) and region['va']+at+5+struct.unpack_from('<i',b,at+1)[0]==target:
                print('BRANCH',hex(region['va']+at))
        for hit in re.finditer(re.escape(struct.pack('<Q',target)),b):
            print('DUMP_POINTER',hex(region['va']+hit.start()))
    for sec in m.PE.sections:
        for hit in re.finditer(re.escape(struct.pack('<Q',target)),sec.get_data()):
            print('PE_POINTER',hex(m.IB+sec.VirtualAddress+hit.start()))
