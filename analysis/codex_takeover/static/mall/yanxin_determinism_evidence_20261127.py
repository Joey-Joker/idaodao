"""定点复核无象衍心原行、候选与现有消费合同；不启用玩法。"""
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from decode_common_reward_ptt_20261112 import Reader
import xinfa_catalog as catalog

ITEM_IDS = (151102, 151202, 2491891, 2491892)
ITEM_FIELDS = (
    'dwStringID', 'szName', 'nUseNum', 'UseCondition', 'OtherEffect',
    'OtherBatchEffect', 'OtherClientEffect', 'nGiftDropCtrlID', 'nRewardID',
    'nUseRewardArray', 'fCDLength', 'bCostItem', 'nCostItemid', 'nCostItemNumArray',
)
TABLES = (
    'XinFa2HuajuanTable', 'XinFa2ChengwuPoolTable',
    'XinFa2ChengwuEfficiencyTable', 'XinFa2NingxinAttrPoolTable',
    'XinFa2MilestoneTable', 'XinFa2UpgradeTable',
)


def collect_evidence():
    resources = HERE / 'general_item_resources_20261112'
    plain = resources / 'ItemTable_Retail_plain.bin'
    raw = plain.read_bytes()
    crypto = json.loads((resources / 'item_table_crypto_progress.json').read_bytes())
    assert hashlib.sha256(raw).hexdigest() == crypto['plain_sha256']
    fields_path = ROOT / 'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json'
    fields = json.loads(fields_path.read_bytes())
    index = json.loads((resources / 'normal_item_policy_rows.json').read_bytes())
    items = {}
    for tid in ITEM_IDS:
        identity = index[str(tid)]
        start, size = identity['source_offset'], identity['source_size']
        reader = Reader(raw)
        reader.pos = start
        assert reader.number('<H') == len(fields) == 233
        row = {}
        for field in fields:
            name, kind = field['name'], field['kind']
            if name in ('ExpireCronArray', 'ExpireCron2Array'):
                value = [reader.field('qstring') for _ in range(reader.number('<I'))]
            elif kind == 'f32':
                value = reader.number('<f')
            elif kind == 'fvector':
                value = [reader.number('<f') for _ in range(reader.number('<I'))]
            else:
                value = reader.field(kind)
            row[name] = value
        assert row['dwStringID'] == tid and reader.pos == start + size
        items[str(tid)] = {
            'source_path': str(plain), 'source_offset': start, 'source_size': size,
            'row_sha256': hashlib.sha256(raw[start:start + size]).hexdigest(),
            'fields': {key: row[key] for key in ITEM_FIELDS},
        }

    candidates = {}
    for tid in (151102, 151202):
        scroll, = [r for r in catalog.rows('XinFa2HuajuanTable')
                   if catalog.integer(r, 'm_nHuajuanItemID') == tid]
        cw, nx = (catalog.integer(scroll, key) for key in
                  ('m_nChengwuQualityGroup', 'm_nNingxinQualityGroup'))
        efficiencies = [r for r in catalog.rows('XinFa2ChengwuEfficiencyTable')
                        if catalog.integer(r, 'm_nChengwuQualityGroup') == cw]
        attributes = [r for r in catalog.rows('XinFa2NingxinAttrPoolTable')
                      if catalog.integer(r, 'm_nNingxinQualityGroup') == nx]
        milestone, = [r for r in catalog.rows('XinFa2MilestoneTable')
                      if catalog.integer(r, 'm_nMilestoneGroupID') ==
                      catalog.integer(scroll, 'm_nMilestoneGroupID')]
        candidates[str(tid)] = dict(
            scroll=scroll, efficiencies=efficiencies, ningxin_row_count=len(attributes),
            ningxin_qualities=sorted({catalog.integer(r, 'm_nNingxinQuality') for r in attributes}),
            ningxin_select_group_counts=sorted({catalog.integer(r, 'm_nSelectGroupCount') for r in attributes}),
            ningxin_rows_sha256=hashlib.sha256(
                json.dumps(attributes, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest(),
            milestone=milestone,
        )

    from gift_catalog import load_catalog
    gifts = load_catalog()
    products = json.loads((HERE / 'catalog.json').read_bytes())['products']
    from static.mall.emulate_empty_actor import CPU, OUTPUT, m as original
    observed = []
    for tid in (151102, 151202):
        body = struct.pack('>Hii', 2, tid, 1)
        cpu = CPU(body)
        result, consumed = cpu.run(0x3985c50)
        observed.append(dict(item_id=tid, wire_hex=body.hex(), result=result, consumed=consumed,
                             fields=[cpu.read(OUTPUT, 2), cpu.read(OUTPUT + 2, 4), cpu.read(OUTPUT + 6, 4)]))

    sources = [
        Path(__file__), HERE / 'test_yanxin_consumer_evidence_20261127.py', plain, fields_path,
        resources / 'item_table_crypto_progress.json', resources / 'normal_item_policy_rows.json',
        HERE / 'decode_common_reward_ptt_20261112.py', HERE / 'catalog.json',
        ROOT / 'static/xinfa/catalog.json', ROOT / 'static/xinfa/lua_config.json',
        ROOT / 'native_xinfa.py', ROOT / 'xinfa_tengxin.py',
        ROOT / 'xinfa_tengxin_protocol.py', ROOT / 'xinfa_protocol.py',
        ROOT / 'cultivation_adapters.py', ROOT / 'native_cultivation.py',
        ROOT / 'native_role_store.py', ROOT / 'native_mall_catalog.py',
        ROOT / 'gift_catalog.py', ROOT / 'gift_weighted_rules.py',
        ROOT / 'static/gifts/fixed_gift_catalog.json', ROOT / 'static/gifts/item_gift_rows.json',
        HERE / 'original_resource_audit_20261111.json', HERE / 'item_catalog.json',
        resources / 'all_item_policies_39654.json',
        HERE / 'emulate_empty_actor.py', ROOT / 'static/current_listen_static.py',
        original.DUMP_PATH, original.MAP_PATH, ROOT / 'static/xinfa/tengxin_codec.txt',
    ]
    for name in TABLES:
        source = catalog.tables()[name]['source']
        path = ROOT / 'static/xinfa' / source['file']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == source['sha256']
        sources.append(path)
    return dict(
        schema='yanxin-determinism-evidence-v1', task_date='2026-11-27',
        scope='two_original_mall_gift_consumers_only',
        decision=dict(status='pending_retained_authoritative_settlement_missing',
                      production_changes=[], newly_supported_products=[],
                      original_odds_invented=False, consumer_success_claimed=False),
        products=[p for p in products if p['id'] in (11608, 11609)],
        original_item_rows=items, candidates=candidates,
        current_gift_rules={str(tid): gifts['items'][str(tid)] for tid in (2491891, 2491892)},
        gift_rule_scope='1167支路已由当前runtime原权重规则支持；礼包开出卷轴不等于卷轴已可生成心法。',
        request=dict(mid='0x456c', response_mid='0x456d', decoder_va='0x3985c50',
                     body_format='>Hii', body_size=10, fields=['position', 'item_id', 'count'],
                     result_selector_present=False, decoder_observations=observed,
                     provenance='保存的原指令离线解释；不是实机成功样本，也未断言与当前PE字节一致。',
                     decoder_slice=dict(source_path=str(original.DUMP_PATH), va='0x3985c50', size=235,
                                        sha256=hashlib.sha256(original.rd(0x3985c50, 235)).hexdigest())),
        proven=[
            '151102/151202原行nUseNum=0，普通使用/奖励/客户端脚本为空，不能以普通双击绕过衍心请求。',
            '2491892固定发151102；2491891固定发151202并调用已注册的1167原权重礼包支路。',
            '151102有承武效率1/2/3及45条凝心候选；151202有1/2/3/4及76条候选。',
            '仅151202效率4标m_bHasFullEpiphany=TRUE，不能将所有镇派结果强制设为该档。',
            '已检查承武来源/效率/凝心候选表没有概率权重字段；效率百分比是技能效率，不是抽中概率。',
            '原表给出保底阈值，但不足以证明抽取、触发先后及联动重置语义。',
            '0x456C已有CareerSession/Cultivation适配路由；当前native_xinfa.quote返回-120008且不扣卷。',
            '原0x457E残页合成成本100:1已存在，是取得卷轴的链，不是生成心法的链。',
        ],
        missing=[
            dict(id='authoritative_settlement', layer='first_missing_business_hop',
                 fields=['承武来源与效率的选择规则/权重', '凝心品质与属性的选择规则/权重',
                         'm_nSelectGroupCount=5的生成与选择语义', '保底先后、联动与重置',
                         '镇派完全承武及多槽初始结果语义'],
                 rejects_shortcuts=['不接本地等权planner', '不用技能效率百分比当概率', '不把效率4强制应用于镇派']),
            dict(id='authoritative_quest_projection', layer='required_input_integration',
                 fields=['原任务61951完成状态向拥有者quote角色上下文的权威投影'],
                 evidence='离线planner读取quest_states；当前持久角色schema不接受该字段，Cultivation仅复制role，不能以fixture作为生产来源。'),
            dict(id='milestone_restore', layer='required_output_integration',
                 fields=['非空milestones生产45AC初始/重发链'],
                 evidence='xinfa_protocol.info明确拒绝非空milestones；专用info_with_milestones已存在但未替代生产initial。'),
        ],
        minimum_integration_contract=dict(
            route='CareerSession -> Cultivation -> cultivation_adapters.xinfa_quote -> native_xinfa.quote',
            owner='沿用该角色现有Mall.store和Cultivation事务；无需另开购买/双击入口。',
            inputs=['校验actor的10字节原请求', '真实等级及任务完成来源',
                    '原心法满突破/满穴位、卷轴适配、容量', '权威结算规则及持久事务身份'],
            plan=['原表卷轴成本*count的materials', '已确定且完整的new_bag/承武/凝心结果',
                  '同事务milestones/保底状态', '原0x456D响应及可恢复45AC快照'],
            durability=['原材料扣除、结果、进度及回执同事务落盘',
                        '失败不扣；同一持久事务重放不得重新抽取或重复扣卷',
                        '冷重登从已落盘结果及milestones恢复，不靠重新生成结果'],
            current_safe_action='保留11608/11609的yanxin_scroll_consumer_pending；不更改4条件支持/16pending统计。'),
        next_evidence=dict(
            priority=1,
            target='权威服务端衍心settlement配置/处理逻辑；或可归属同版本的0x456D成功样本及完整前后状态',
            sample_fields=['请求与源心法/卷轴身份', '生成行全部CW/NX及候选字段',
                           '结算前后卷轴、milestone/保底及45AC冷重登快照',
                           'type2效率4与非4的对照'],
            limit='单个成功包只能核对字段与状态变化，不能据此推断概率；权重仍须权威来源。'),
        source_hashes={str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in sources},
        validation=dict(status='not_run', consumer_successes=0, fixture_is_production_state=False),
    )


if __name__ == '__main__':
    import time
    import unittest
    from static.mall.test_yanxin_consumer_evidence_20261127 import YanxinConsumerEvidenceTests

    started = time.perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(YanxinConsumerEvidenceTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = YanxinConsumerEvidenceTests.evidence
    report['validation'].update(
        status='passed' if result.wasSuccessful() else 'failed',
        command="& 'E:/Python315/python.exe' -B static/mall/yanxin_determinism_evidence_20261127.py",
        working_directory=str(ROOT), tests_run=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped),
        duration_seconds=round(time.perf_counter() - started, 6),
        exit_code=0 if result.wasSuccessful() else 1,
        scope='原资源及保存指令解释、真实适配器与纯quote边界；非商城成功/持久事务/实机采样验证。',
    )
    target = Path(__file__).with_suffix('.json')
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(report=str(target), source_count=len(report['source_hashes']),
                          status=report['decision']['status']), ensure_ascii=False))
    sys.exit(0 if result.wasSuccessful() else 1)
