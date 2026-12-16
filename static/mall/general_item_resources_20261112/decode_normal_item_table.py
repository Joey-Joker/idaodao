"""完整读取原普通道具表；恢复Cron文本等缺失字段，不启用新游戏规则。"""
from pathlib import Path
import hashlib,json,sys

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'static/mall'))
from decode_common_reward_ptt_20261112 import Reader

HERE=Path(__file__).resolve().parent
FIELDS=ROOT/'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json'
ALIASES={'name':'szName','min_level':'nLimitLVMin','max_level':'nLimitLVMax','use_num':'nUseNum',
    'sex':'enumSexDemandArray','careers':'szMartialArtDemandArray','cooldown':'fCDLength',
    'condition':'UseCondition','other_effect':'OtherEffect','other_batch_effect':'OtherBatchEffect',
    'client_effect':'OtherClientEffect','skill':'dwSkillEffect','quest':'dwQuestID','preprocess':'enumPreProcessType',
    'extra_type':'eExtraEffectType','extra_param':'nExtraEffectParam','gift_drop_ctrl':'nGiftDropCtrlID',
    'reward_id':'nRewardID','use_rewards':'nUseRewardArray','multi_select':'bIsMultiSelectReward',
    'choose_num':'nChooseNum','cost_item':'bCostItem','cost_item_id':'nCostItemid','cost_item_counts':'nCostItemNumArray'}
POLICIES={'binding':'enumBinding','expire_type':'enumExpireType','expire_duration':'nExpireDuration',
    'expire_type2':'enumExpireType2','expire_duration2':'nExpireDuration2','count_limit_id':'dwCountLimitID'}


def main():
    raw=(HERE/'ItemTable_Retail_plain.bin').read_bytes()
    crypto=json.loads((HERE/'item_table_crypto_progress.json').read_bytes())
    assert hashlib.sha256(raw).hexdigest()==crypto['plain_sha256']
    fields=json.loads(FIELDS.read_bytes())
    original=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    policies=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['item_policies']
    wanted={3330300,3000375,1001560,1001561,9554047,9554048,9554049,2491252,2491253}
    reader=Reader(raw);assert reader.qname()==reader.qname()=='ItemTable'and reader.number('<H')==1
    count=reader.number('<I');ids=[];selected={};recovered={};row_matches=policy_matches=0
    scalar_comparisons=policy_comparisons=0
    for index in range(count):
        start=reader.pos;assert reader.number('<H')==len(fields),(index,start)
        row={}
        for f in fields:
            position=reader.pos
            try:
                if f['name']in ('ExpireCronArray','ExpireCron2Array'):
                    value=[reader.field('qstring')for _ in range(reader.number('<I'))]
                elif f['kind']=='f32':value=reader.number('<f')
                elif f['kind']=='fvector':value=[reader.number('<f')for _ in range(reader.number('<I'))]
                else:value=reader.field(f['kind'])
            except (ValueError,UnicodeDecodeError) as error:
                raise ValueError(f'Normal item row {index} at {start}, field {f["name"]} at {position}: {raw[position:position+24].hex()}')from error
            row[f['name']]=value
        tid=row['dwStringID'];key=str(tid);ids.append(tid)
        if key in original:
            old=original[key]
            for previous,current in ALIASES.items():
                assert old[previous]==row[current],(tid,previous,old[previous],row[current])
                scalar_comparisons+=1
            row_matches+=1
        if key in policies:
            old=policies[key]
            for previous,current in POLICIES.items():
                assert old[previous]==row[current],(tid,previous,old[previous],row[current])
                policy_comparisons+=1
            for previous,current in (('expire_cron_bytes','ExpireCronArray'),('expire_cron2_bytes','ExpireCron2Array')):
                assert old[previous]==16*len(row[current]),(tid,previous,old[previous],row[current])
                policy_comparisons+=1
            policy_matches+=1
        policy={name:row[field]for name,field in POLICIES.items()}
        policy.update(id=tid,kind='normal',name=row['szName'],expire_cron=row['ExpireCronArray'],
            expire_cron2=row['ExpireCron2Array'],cron_cycle=row['nCronCycle'],cron_cycle2=row['nCronCycle2'],
            source_offset=start,source_size=reader.pos-start)
        recovered[key]=policy
        if tid in wanted:selected[key]=dict(row,_offset=start,_size=reader.pos-start)
    assert len(set(ids))==count and set(map(int,selected))==wanted
    assert reader.qname()=='QSSplitTableBase'and reader.number('<H')==1 and reader.number('<I')==0
    assert reader.qname()=='GameObj'and reader.number('<H')==2
    assert reader.field('qstring')=='Data.Table.ItemTable.ItemTable_Retail'
    flags=reader.number('<I');assert reader.pos==len(raw)
    (HERE/'normal_item_policy_rows.json').write_text(json.dumps(recovered,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (HERE/'selected_normal_item_rows.json').write_text(json.dumps(selected,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    report=dict(schema='original-normal-item-table-static-decoding-v1',read_only=True,runtime_enabled=False,
        rows=count,fields=len(fields),read_to_eof=True,original_gift_rows_equal=row_matches,
        original_gift_field_comparisons=scalar_comparisons,original_policy_rows_equal=policy_matches,
        original_policy_field_comparisons=policy_comparisons,object_flags=flags,
        selected_ids=sorted(wanted),source_hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()for p in
            [Path(__file__),FIELDS,HERE/'ItemTable_Retail_plain.bin',HERE/'item_table_crypto_progress.json',
             ROOT/'static/gifts/item_gift_rows.json',ROOT/'static/mall/original_resource_audit_20261111.json']},
        policies_sha256=hashlib.sha256((HERE/'normal_item_policy_rows.json').read_bytes()).hexdigest(),
        selected_rows_sha256=hashlib.sha256((HERE/'selected_normal_item_rows.json').read_bytes()).hexdigest())
    (HERE/'normal_item_decoding_verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:v for k,v in report.items()if k!='source_hashes'}))


if __name__=='__main__':main()
