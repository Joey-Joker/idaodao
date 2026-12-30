"""只读原装备表：完整233字段解码，与旧9421普通装备内存快照交叉验证。"""
from pathlib import Path
import hashlib,json,struct,sys

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'static/mall'))
from decode_common_reward_ptt_20261112 import Reader
sys.path.insert(0,str(ROOT))
from gift_catalog import parse_fixed
from gift_career_rules import BRANCH

HERE=Path(__file__).resolve().parent


def main():
    proof=json.loads((HERE/'equipment_crypto_progress.json').read_bytes())
    plain=(HERE/'EquipmentTable_Retail_plain.bin').read_bytes()
    assert hashlib.sha256(plain).hexdigest()==proof['plain_sha256']
    fields=json.loads((HERE/'item233_candidate_fields.json').read_bytes())
    old=json.loads((ROOT/'static/equipment/catalog.json').read_bytes())['items']
    sources=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    wanted={g['template_id']for k in ('2490515','2490851')for m in BRANCH.finditer(sources[k]['other_effect'].strip())for g in parse_fixed(m[2])}
    assert len(wanted)==56 and len(fields)==233
    scalar_count=0;vector_lengths=0;string_count=0;array_count=0;seen=[];found={};compared=set()
    string_keys={'szName':'name','UseCondition':'use_condition','UseConditionFailTip':'use_condition_fail_tip'}
    array_keys={'szPositionArray':'positions','szPositionPlaceArray':'position_places','szMartialArtDemandArray':'martial_art_demand',
        'JobDemandArray':'job_demand','enumSexDemandArray':'sex_demand','szEquipCareerArray':'equip_careers','nCondTypeArray':'condition_types'}
    reader=Reader(plain)
    assert reader.qname()=='ItemTable'and reader.qname()=='ItemTable'and reader.number('<H')==1
    total=reader.number('<I')
    for index in range(total):
        start=reader.pos
        assert reader.number('<H')==len(fields),(index,start)
        row={}
        for f in fields:
            kind=f['kind']
            try:
                if kind=='f32':value=reader.number('<f')
                elif kind=='fvector':value=[reader.number('<f')for _ in range(reader.number('<I'))]
                else:value=reader.field(kind)
            except Exception as error:
                raise ValueError(f'Equipment row {index} field {f["name"]} at {reader.pos}')from error
            row[f['name']]=value
        tid=row['dwStringID'];seen.append(tid)
        if str(tid)in old:
            previous=old[str(tid)];raw=bytes.fromhex(previous['raw_hex'])
            for f in fields:
                kind=f['kind'];offset=f['offset'];value=row[f['name']]
                if kind in('i32','f32','bool'):
                    packed=struct.pack({'i32':'<i','f32':'<f','bool':'<B'}[kind],value)
                    assert packed==raw[offset:offset+len(packed)],(tid,f['name'],value,raw[offset:offset+len(packed)].hex())
                    scalar_count+=1
                elif kind in('vector','fvector'):
                    begin,end=struct.unpack_from('<QQ',raw,offset)
                    assert end-begin==len(value)*4,(tid,f['name'],end-begin,len(value))
                    vector_lengths+=1
                if f['name']in string_keys:
                    assert value==previous[string_keys[f['name']]],(tid,f['name']);string_count+=1
                if f['name']in array_keys:
                    assert value==previous[array_keys[f['name']]],(tid,f['name']);array_count+=1
            compared.add(tid)
        if tid in wanted:found[str(tid)]=dict(row,_offset=start,_size=reader.pos-start)
    assert len(set(seen))==total
    assert compared==set(map(int,old)),(len(compared),len(old))
    assert set(map(int,found))==wanted
    assert reader.qname()=='QSSplitTableBase'and reader.number('<H')==1 and reader.number('<I')==0
    assert reader.qname()=='GameObj'and reader.number('<H')==2
    assert reader.field('qstring')=='Data.Table.EquipmentTable.EquipmentTable_Retail'
    flags=reader.number('<I');assert reader.pos==len(plain)
    (HERE/'timed_weapon_56_decoded.json').write_text(json.dumps(found,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (HERE/'equipment_all_ids.json').write_text(json.dumps(seen)+'\n',encoding='utf8')
    report=dict(schema='original-equipment-table-static-decoding-v1',rows=total,fields=len(fields),read_to_eof=True,
        old_equipment_rows=len(compared),scalar_fields_equal=scalar_count,vector_lengths_equal=vector_lengths,
        strings_equal=string_count,arrays_equal=array_count,target_rows=len(found),object_flags=flags,
        runtime_enabled=False,source_hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()for p in
        [Path(__file__),HERE/'equipment_crypto_progress.json',HERE/'EquipmentTable_Retail_plain.bin',
         HERE/'item233_candidate_fields.json',ROOT/'static/equipment/catalog.json',ROOT/'static/gifts/item_gift_rows.json']},
        selected_rows_sha256=hashlib.sha256((HERE/'timed_weapon_56_decoded.json').read_bytes()).hexdigest())
    (HERE/'equipment_decoding_verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:v for k,v in report.items()if k!='source_hashes'}))


if __name__=='__main__':main()
