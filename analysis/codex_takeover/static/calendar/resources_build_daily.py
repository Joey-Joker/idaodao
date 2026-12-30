"""保留 runtime Growth 原行、字段偏移和原减负令脚本，生成每日服务目录。"""
from pathlib import Path
import ast
import hashlib
import json
import re
import struct

HERE = Path(__file__).resolve().parent


def main():
    snapshot = json.loads((HERE / 'resources_daily_current.json').read_text(encoding='utf8'))
    static = json.loads((HERE / 'resources_daily_growth_rows.json').read_text(encoding='utf8'))
    pieces = (HERE / 'resources_daily_growth_native_fields.txt').read_text(encoding='utf8').split('FIELD ')
    fields = {}
    for index in range(len(pieces) - 1):
        name = ast.literal_eval(pieces[index + 1].splitlines()[0])[0]
        if name == 'UnitAttrGrowthTable':
            continue
        offsets = re.findall(r'add rdx, (0x[\da-f]+|\d+)', pieces[index])
        offset = int(offsets[-1], 0) if offsets else 0
        fmt = 'Q' if name.startswith('ull') else 'f' if name.startswith('f') else 'i'
        fields[name] = dict(offset=offset, format=fmt)
    fields['iQuestId'] = dict(offset=0xcc, format='i')
    growth = {}
    for raw_row in snapshot['growth_rows']:
        raw = bytes.fromhex(raw_row['raw_hex'])
        typed = {name: struct.unpack_from('<' + field['format'], raw, field['offset'])[0]
                 for name, field in fields.items()}
        typed['raw_hex'] = raw.hex()
        growth[str(typed['iLevel'])] = typed
    assert len(growth) == len(static) == 200
    for row in static:
        actual = growth[row['iLevel']]
        for name, value in row.items():
            converted = float(value) if fields[name]['format'] == 'f' else int(value)
            assert actual[name] == converted, (row['iLevel'], name, actual[name], value)
    items = json.loads((HERE.parent / 'gifts/item_gift_rows.json').read_text(encoding='utf8'))['items']
    shortcut = {}
    for item_id in ('9554047', '9554048', '9554049', '9554050'):
        item = dict(items[item_id])
        if item_id in ('9554047', '9554048', '9554050'):
            script = item['other_effect']
            item['reward_steps_descending'] = [dict(min_level=int(level), amount=int(amount)) for level, amount in
                re.findall(r'CheckActorMinLevel\((\d+)\) then a=(\d+)', script)]
            item['reward_steps_descending'].append(dict(min_level=1, amount=int(re.search(r'else a=(\d+) end', script).group(1))))
            item['exp_source'] = 67 if item_id == '9554047' else 1
            item['native_pool_index'] = 5 if item_id == '9554047' else 0
        shortcut[item_id] = item
    gameplay = json.loads((HERE / 'resources_catalog.json').read_text(encoding='utf8'))['gameplay']
    daily_rows = [r for r in gameplay if r.get('enGamePlayType') in (
        'E_Type_MPDZ', 'E_Type_DK_Daily', 'E_TYPE_FAMILY_APPOINTMENT', 'E_TYPE_JIANGHU_REWARD')]
    sources = [HERE / 'resources_daily_current.json', HERE / 'tables_UnitAttrGrowthTable.xml',
        HERE / 'resources_daily_growth_native_fields.txt', HERE / 'resources_daily_growth_quest_field.txt',
        HERE / 'resources_daily_pool_decoder_schema_proof.txt', HERE / 'tables_RecommendedGamePlayCfg_0.xml',
        HERE.parent / 'gifts/item_gift_rows.json']
    result = dict(schema='original-calendar-daily-runtime-v1',
        sources={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        growth=growth, growth_fields=fields, items=shortcut, daily_gameplay=daily_rows,
        pool_protocol=dict(exp_sync=0xD36, xiuwei_sync=0xD3A, endian='big', count=6, width=8,
            exp_pool_offset=0x1e5, xiuwei_pool_offset=0x21d,
            known_indices={'monster_exp': 0, 'mpdz_exp': 5, 'mpdz_xiuwei': 5}),
        reset=dict(utc_offset_seconds=28800, hour=10, minute=0,
            evidence=['门派打坐原推荐说明：获取刷新时间为每日10点',
                '怪物consumer2299F89/打坐consumer229919C：原network time+0x7080，计算至下一10点的倒计时'],
            initial_pool='unknown in original server; snapshot all zero is uninitialized offline cache',
            original_server_clamp='unknown: ActorAddExpCount/ActorAddXiuweiCount server implementations not recovered',
            ui_reward_clamp='confirmed: MPDZ22990E9..2299163 and monster2299F10..2299F32 clamp display to min(daily, remaining)'),
        unimplemented_original_side_effects={'9554047': ['LuaActorFinishBattleFieldEvent(50001,100)'],
            '9554049': ['LuaActorCanQuickCompleteForceTask(1)', 'LuaActorQuickCompleteForceTask(2)']})
    (HERE / 'resources_daily_catalog.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print('daily catalog: 200 runtime Growth行与原XML逐字段匹配，4道具完整脚本和阶梯')


if __name__ == '__main__':
    main()
