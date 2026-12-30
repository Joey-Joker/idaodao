"""Bounded offline evidence for the original Wenxin 1B35 insight extraction."""
from pathlib import Path
import hashlib
import json
import struct
import sys

HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path.insert(0,str(CORE/'static'))
import current_listen_static as n

# 1B35 stWuxing_extract_req / 1B36 stWuxing_extract_rsp.
PROBES=[(0x3cbd4ef,0x2b,'1B31/1B35 group decoder reads exactly one request byte'),
    (0x39724c0,0x66,'1B36 decoder: 4+8+8+4 result fields'),
    (0x38e8430,0x60,'Shared BE i64 field codec used by 1B36/1B43'),
    (0x39f74b0,0x1a,'1B35 request field name b_reserve'),
    (0x3cbc520,0x110,'1B36 field names iRet/llWuxing_val/llCur_wuxing_val/iLast_refresh_time'),
    (0x3cbd8b9,0x40,'1B35 stWuxing_extract_req debug dispatch'),
    (0x3cbd909,0x40,'1B36 stWuxing_extract_rsp debug dispatch'),
    (0x1d5eecf,0x20,'1B36 receiver registration 363A890'),
    (0x363a890,0x99,'1B36 receiver: iRet tip, common refresh, gained insight UI'),
    (0x35f8f41,0xc0,'Long press WenxinXiuXiPanel_WuXingUp 2000ms then sends 1B35'),
    (0x35f9004,0x1c,'1B35 sender: one zero byte at 1B35'),
    (0x3621b50,0xbd,'Client extractable insight from 1B32 cap/refresh and WenxinCommTable')]
FIELD_WORDS=[(0x57b9758,'[b_reserve]'),(0x57f86e0,'[stWuxing_extract_req]'),
    (0x57f86f8,'[stWuxing_extract_rsp]'),(0x57b183c,'[iRet]'),(0x57d8a00,'[llWuxing_val]'),
    (0x57f7b70,'[llCur_wuxing_val]'),(0x57b0ff0,'[iLast_refresh_time]'),
    (0x57d8a10,'[llWuxing_cap_val]'),(0x57d8a28,'[iWuxing_cap_update_time]'),
    (0x57d89b0,'[bExtracted]'),(0x57d89c0,'[iWuxing_val_from_buff]'),
    (0x52c2530,'wuxing_extract_cost_xiuwei_rate')]


def rd(va,size):
    data=n.rd(va,size)
    if len(data)!=size:raise ValueError('saved image region unavailable: %#x'%va)
    return data


def build():
    row,=json.loads((HERE/'WenxinCommTable_rows.json').read_bytes())
    doc=dict(schema='original-wenxin-wuxing-extract-proof-v1',read_only=True,
        saved_text_sha256=hashlib.sha256(n.DUMP).hexdigest(),
        opcodes=dict(extract_req='0x1b35',extract_rsp='0x1b36',
            names=['CS_MSGID_WENXIN_WUXING_EXTRACT_REQ','CS_MSGID_WENXIN_WUXING_EXTRACT_RSP']),
        request=dict(struct='stWuxing_extract_req',
            fields=['b_reserve:u8 (original long press always sends 0)'],bytes=1,
            sender='0x35f900e',decoder='0x3cbd4ef',note='same one byte codec as 1B31'),
        response=dict(struct='stWuxing_extract_rsp',
            fields=['iRet:BEi32','llWuxing_val:BEi64(本次获得悟性)','llCur_wuxing_val:BEi64(当前悟性余额)',
                'iLast_refresh_time:BEi32'],bytes=24,decoder='0x39724c0',consumer='0x363a890'),
        extractable=dict(
            snapshot_fields=['llWuxing_val:BEi64','llWuxing_cap_val:BEi64(已累计基数)',
                'iWuxing_cap_update_time:BEi32(上次结算秒)','bExtracted:u8','iWuxing_val_from_buff:BEi32'],
            client_formula='min(wuxing_acc_max_val, llWuxing_cap_val + (now-iWuxing_cap_update_time)//wuxing_inc_time*wuxing_inc_val)',
            resolver='0x3621b50',namer='0x3b291c0'),
        table=dict(wuxing_acc_max_val=int(row['wuxing_acc_max_val']),wuxing_inc_val=int(row['wuxing_inc_val']),
            wuxing_inc_time=int(row['wuxing_inc_time']),
            wuxing_extract_cost_xiuwei_rate=int(row['wuxing_extract_cost_xiuwei_rate']),
            full_wuxing_val=int(row['full_wuxing_val']),open_actor_level=int(row['open_actor_level'])),
        error_codes=dict(level_limit=-7822701,can_extract_wuxing_zero=-7822719,xiuwee_no_enough=-7822723),
        guards=[dict(va=hex(a),size=size,label=label,bytes=rd(a,size).hex(),
                     sha256=hashlib.sha256(rd(a,size)).hexdigest())for a,size,label in PROBES],
        limits=['Original 0x1b35/0x1b36 opcode, 1/24 byte bodies, field names/offsets and the client '
                'extractable formula are read from the saved original image.',
            'The server side cost rule uses WenxinCommTable wuxing_extract_cost_xiuwei_rate=1000.'
            ' Original server C++ for the charge order is not recovered; the offline transaction charges'
            ' amount*rate from the xiuwei wallet and resets the extractable base.',
            'No live client, frida attach or real role save was used.'])
    return doc


if __name__=='__main__':
    doc=build()
    for va,word in FIELD_WORDS:
        got=rd(va,len(word)).decode('ascii')
        if got!=word:raise SystemExit('field name evidence mismatch at %#x: %r'%(va,got))
    doc['field_name_strings']=[dict(va=hex(va),text=word)for va,word in FIELD_WORDS]
    (HERE/'wenxin_extract_protocol_native.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    table=doc['table']
    assert table==dict(wuxing_acc_max_val=2000,wuxing_inc_val=1,wuxing_inc_time=300,
        wuxing_extract_cost_xiuwei_rate=1000,full_wuxing_val=405000,open_actor_level=155),table
    print('Original 1B35/1B36 evidence saved:',len(doc['guards']),'guards')
