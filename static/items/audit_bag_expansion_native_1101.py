"""Read-only saved-code audit for the original eight installed-bag slots.

Run offline; writes only its own evidence reports. Does not touch the client,
inventory saves or production modules. The retained text dump is historical.
"""
from pathlib import Path
import contextlib, hashlib, io, json, re, struct, sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as s

raw=s.EXE_PATH.read_bytes()
name=b'.?AVQSBagExpandSlot@@'
off=raw.find(name)
assert off>=0
td=s.IB+s.PE.get_rva_from_offset(off)-16
cols=[]
for m in re.finditer(re.escape(struct.pack('<I',td-s.IB)),raw):
    p=m.start()-12
    if p<0 or p+24>len(raw):continue
    sig,offset,cd,typ,hierarchy,self_rva=struct.unpack_from('<6I',raw,p)
    try:col=s.IB+s.PE.get_rva_from_offset(p)
    except Exception:continue
    if sig==1 and self_rva==col-s.IB:cols.append(col)
vts=[]
for col in cols:
    for m in re.finditer(re.escape(struct.pack('<Q',col)),raw):
        vt=s.IB+s.PE.get_rva_from_offset(m.start())+8
        methods=struct.unpack('<48Q',s.rd(vt,384))
        vts.append(dict(address=hex(vt),col=hex(col),methods={hex(i*8):hex(v) for i,v in enumerate(methods)}))
assert td==0x64e5aa0
assert any(v['address']=='0x549eb78' and v['methods']['0x30']=='0x1929ec0' for v in vts)

buf=io.StringIO()
with contextlib.redirect_stdout(buf):
    for va,size in ((0x376e610,0x80),(0x376e690,0xd0),
                    (0x1d41042,0xa0),(0x1e743c7,0x23),
                    (0x1e74585,0x52),(0x1e7462e,0xb),
                    (0x1929cb0,0xc0),(0x1929ec0,0x9e),
                    (0x192a040,0x98),(0x1d3a860,0x120)):
        s.dis(va,size)
report=dict(schema='tianya-original-installed-bag-audit',version=1,
            executable=str(s.EXE_PATH),executable_sha256=hashlib.sha256(raw).hexdigest(),
            saved_code=str(s.DUMP_PATH),saved_code_sha256=hashlib.sha256(s.DUMP).hexdigest(),
            runtime_observed=False,type_descriptor=hex(td),vtables=vts,
            evidence={
                'installed_bag_slots':'container3 positions0..7; combined815..822 (0x32f..0x336)',
                'mapping':'376e610 inputcontainer3 maps pos to0x32f+pos;3E82 consumer1d4107c uses same mapping',
                'ui':'1e743c7..1e74633 loops8 expand_itemslot names and binds0x32f+index',
                'remove':'QSBagExpandSlot+30 1929ec0 checks1929cb0, finds actual ordinary empty slot1af6630, transfers via1df59b0',
                'drag_remove':'QSBagExpandSlot+68 192a040 also delegates1df59b0 after removal-space check',
                'capacity':'6F5 consumer1d3a860 subtracts300 whencurrent/max[2]>300 before setting ordinary capacity',
                'item_resource':'static/mall/item_catalog.json9554009 normal/extParam0/stack1, minlevel1; fullUseCondition absent from prior gift-filtered capture',
                'ext_table':'static/items/ext_items.xml9554009=>18, world+598 uses vector20..28 stride8 confirmed1929d14..4f'},
            unknowns=['Full loaded9554009 UseCondition/OtherEffect/OtherClientEffect/preprocess and count_limit',
                      'Original auto-install slot selection/replacement ordering when eight full',
                      'Exact base ordinary slots and authoritative aggregate capacity formula; ext-table nValue alone does not prove base32',
                      'Whether current normal item9554009 script intentionally uses legacy bag slots; capture original full row before implementation'],
            capture_request=dict(normal_table_offset='0x230',vector_offset='0x78',stride='0x6e8',
                ids=[10901020,10901021,10901022,10901023,10901024,10901025,10901026,10901027,9554009,9554007,9554008,9554026,9554051,9554069,9554077],
                fields=['id/name','minmaxlevel','binding','sex/careers vectors','active_open','use_num',
                        'UseCondition+c0','UseConditionFailTip+c8','preprocess+d0','OtherEffect+d8',
                        'OtherBatchEffect+e0','OtherClientEffect+e8','skill+f0','extra_type+f8/param+fc',
                        'use_rewards+110','gift_drop+148/reward+14c','count_limit+1e0',
                        'extParamType+284/typeParam+288','explain+4d0','raw first288 and bounded scripts'],
                ext_table=dict(world_offset='0x598',vector='0x20..0x28',stride=8,
                               row='u32 templateID, s32 nValue'),
                current_owned_inventory='Read current original client container3 slots0..7 and ordinary capacity; no write, hook or calls'))
HERE.joinpath('bag_expansion_native_1101.txt').write_text(buf.getvalue(),encoding='utf8')
HERE.joinpath('bag_expansion_native_audit_1101.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'type_descriptor':report['type_descriptor'],'vtables':len(vts),'installed_slots':8,'reports':['bag_expansion_native_1101.txt','bag_expansion_native_audit_1101.json']},ensure_ascii=False))
