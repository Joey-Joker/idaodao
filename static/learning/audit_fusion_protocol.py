"""Bounded offline evidence for original Wenxin UI and merge/query codecs."""
from pathlib import Path
import contextlib,hashlib,json,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path.insert(0,str(CORE/'static'))
import current_listen_static as n
PROBES=[(0x36091e3,0x78,'Original blend/decompose UI dispatch'),
    (0x3633ee1,0x2e,'Merge confirmation sends serial/op0 at1B3B'),
    (0x36341c0,0x35,'Separate confirmation sends serial/op1 at1B3B'),
    (0x3cbc7c4,0x58,'Request debug names Merge_cfg_id and Op_type'),
    (0x3cbd5f7,0x38,'Original1B3B/1B3C decoder dispatch'),
    (0x1d5ee93,0x14,'Original1B3C receiver registration'),
    (0x363b354,0x5c,'Original receiver serial/op/error offsets'),
    (0x363b43a,0x32,'Original selected group/variant cache update'),
    (0x3b2a303,0x5f,'Original merged records native count max5 and stride28'),
    (0x3b2b1d4,0x35,'Original query merge/config/guarantee nested codec offsets')]
def build():
    doc=dict(schema='original-wenxin-fusion-ui-codec-proof-v1',read_only=True,
        saved_text_sha256=hashlib.sha256(n.DUMP).hexdigest(),
        opcodes={'query_req':'0x1b31','query_rsp':'0x1b32','merge_req':'0x1b3b','merge_rsp':'0x1b3c'},
        request=dict(fields=['iMerge_cfg_id:BEi32(original serial_id)','iOp_type:BEi32(0 merge,1 separate)'],bytes=8),
        response=dict(fields=['original serial_id:BEi32','op:BEi32','error:BEi32'],bytes=12,consumer='0x363b320'),
        decoders=dict(group_wrapper='0x3cbddd0',dispatcher='0x3cbd4c0',request='0x38f3320',response='0x38ff400',query='0x3b2b100'),
        fusion_query_segment=dict(wire_offset=29,native_offset='0x1454',fields=['MergeCount:i32','serial_id:i32','OriSpellCount:i32','OriSpellIDs:i32[count]'],
            empty_total_wire_bytes=47,one_pair_total_wire_bytes=63,unrelated_fields='Offline snapshot leaves unrecovered Wenxin training fields0; no quest/realm accomplishment claim.'),
        guards=[dict(va=hex(a),size=size,label=label,bytes=n.rd(a,size).hex(),sha256=hashlib.sha256(n.rd(a,size)).hexdigest())for a,size,label in PROBES],
        limits=['Native opcode/body/consumer confirmed statically and original decoder CPU; no live UI/render test.',
            'Store transaction and selected-profile permissions are separate from client UI cache.',
            'Original quest1 completion is unknown; offline local selection bypass is disclosed, not forged completion.'])
    (HERE/'fusion_protocol_native.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    with(HERE/'fusion_protocol_native.txt').open('w',encoding='utf8')as out,contextlib.redirect_stdout(out):
        for a,size,label in PROBES:print(label);n.dis(a,size)
    return doc
if __name__=='__main__':build();print('Original Wenxin UI/codecs evidence saved; no live operations')
