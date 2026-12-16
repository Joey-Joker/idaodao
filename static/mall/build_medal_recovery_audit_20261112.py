"""汇总商城战令原脚本、候选日期、等级奖励引用和恢复缺口；不开放使用。"""
from pathlib import Path
from datetime import datetime,timezone,timedelta
from collections import Counter
import hashlib,json,re
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
ZONE=timezone(timedelta(hours=8))

if __name__=='__main__':
    paths=['static/gifts/item_gift_rows.json','static/mall/item_catalog.json','static/mall/original_resource_audit_20261111.json','static/mall/catalog.json',
        'medal_protocol.py','static/mall/build_medal_recovery_audit_20261112.py','static/mall/medal_resources/protocol_verification_20261112.json']
    proof_name='static/mall/medal_resources/common_reward_ptt_verification_20261112.json'
    payload_name='static/mall/medal_resources/medal_reward_payloads_20261112.json'
    reward_proof=json.loads((ROOT/proof_name).read_bytes())
    assert reward_proof['schema']=='original-common-reward-ptt-independent-verification-v1'
    assert reward_proof['runtime_enabled']is False and reward_proof['differences']==[]
    for name,digest in reward_proof['source_hashes'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
        if name not in paths:paths.append(name)
    paths.extend((proof_name,payload_name))
    payload_bytes=(ROOT/payload_name).read_bytes()
    assert hashlib.sha256(payload_bytes).hexdigest()==reward_proof['reward_payloads_sha256']
    decoded_rewards=json.loads(payload_bytes)
    seasons=[]
    for offset in(599482751,673298318,1815586679):
        name=f'static/mall/medal_resources/MedalSeasonCfgTable_{offset}.xml';paths.extend((name,name+'.rows.json'))
        nodes=json.loads((ROOT/(name+'.rows.json')).read_bytes())['rows']
        seasons.append(dict(source=name,rows={int(n['attributes']['seasonId']):n['attributes']for n in nodes if 'seasonId'in n['attributes']}))
    level_name='static/mall/medal_resources/MedalLevelCfgTable_1341133175.xml';paths.extend((level_name,level_name+'.rows.json'))
    levels=[n['attributes']for n in json.loads((ROOT/(level_name+'.rows.json')).read_bytes())['rows']if 'season_id'in n['attributes']]
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    usage=json.loads((ROOT/'static/mall/usage_audit_20261111.json').read_bytes())
    products=json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
    now=datetime.now(ZONE);rules={};required=set()
    for x in usage['item_details']:
        row=rows.get(str(x['id']),{});m=re.fullmatch(r'LuaUnlockMedal\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)',row.get('other_effect',''))
        if not m:continue
        sid,mid,tier=map(int,m.groups());dates=[];attrs=[]
        for candidate in seasons:
            attr=candidate['rows'].get(sid)
            if attr is None:continue
            start=datetime(*map(int,attr['startTime'].split(';')),tzinfo=ZONE)
            end=datetime(*map(int,attr['endTime'].split(';')),tzinfo=ZONE)
            state='not_started'if now<start else'ended'if now>=end else'active'
            dates.append(dict(source=candidate['source'],start=start.isoformat(),end=end.isoformat(),state=state));attrs.append(attr)
        assert dates
        relevant=[a for a in levels if int(a['season_id'])==sid and int(a.get('medal_id','0'))==mid]
        reward_ids={int(n)for a in relevant for k in('freeRewardId','payRewardId','eliteRewardId')for n in a.get(k,'').split(';')if n and int(n)>0}
        for attr in attrs:
            for k in('payMedalExtraRewardId','eliteMedayExtraRewardId'):
                reward_ids.update(int(n)for n in attr.get(k,'').split(';')if n and int(n)>0)
        required.update(reward_ids);states={d['state']for d in dates}
        rules[str(x['id'])]=dict(template_id=x['id'],name=row['name'],season_id=sid,medal_id=mid,tier=tier,min_level=row['min_level'],
            script=row['other_effect'],source_policy=audit['item_policies'][str(x['id'])],season_candidates=attrs,date_candidates=dates,
            calendar_state=next(iter(states))if len(states)==1 else'candidate_dates_disagree',
            level_records=len(relevant),required_reward_ids=sorted(reward_ids),
            missing_retained_reward_payloads=sorted(tid for tid in reward_ids if str(tid)not in audit['rewards']),
            missing_decoded_reward_payloads=sorted(tid for tid in reward_ids if str(tid)not in decoded_rewards),
            products=[dict(product_id=p['id'],show_in_store=p['show_in_store'],show_in_store_client=p['show_in_store_client'])for p in products if any(i['template_id']==x['id']for i in p['items'])])
    assert len(rules)==62
    result=dict(schema='original-medal-unlock-recovery-audit-v1',read_only=True,as_of=now.isoformat(),runtime_enabled=False,items=rules,
        source_hashes={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in paths},
        summary=dict(items=62,calendar_counts=dict(Counter(x['calendar_state']for x in rules.values())),unique_required_rewards=len(required),
            retained_reward_payloads=sum(str(i)in audit['rewards']for i in required),
            decoded_reward_payloads=sum(str(i)in decoded_rewards for i in required),
            independently_compared_reward_records=reward_proof['independent_snapshot_records'],
            independent_reward_field_comparisons=reward_proof['independent_field_comparisons'],
            active_items=[v['template_id']for v in rules.values()if v['calendar_state']=='active']),
        findings=['两份51行来源的赛季日期不同，另有49行旧来源缺37/1012；不能任选第一张表或按长度判正式/测试服。当前62物品的有效/已结束判断在现有候选表之间一致。',
            '原等级表有3620行，当前季奖励到50/25级而seasonMaxLevel为150；超过已知行的行为未恢复，不能虚构或重复发奖。',
            '原7EF7..7EFC协议已由专属3CB6180分发器解释验证；39A39B0不分发此族。',
            '已用原SFC索引精确提取Cache\\Data\\Table\\CommonRewardPttTable.bin，解码7685条奖励；与独立1200条原快照的22800个字段完全一致。所需81个解锁/等级奖励均已恢复。',
            'CBC IV结构哈希387521360已从原元数据类型标记乘积独立复算；RSA签名包尚未独立验签。数据恢复不等于运行时消费者通过。EventRewardCfgTable同号属不同名字空间，未混用。',
            '未接入解锁、经验获取、持久化或发奖，不把协议解码通过当成商品可用。'])
    (HERE/'medal_recovery_audit_20261112.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(result['summary'],ensure_ascii=False))
