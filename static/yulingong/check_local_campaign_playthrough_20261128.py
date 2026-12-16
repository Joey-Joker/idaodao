"""首路线21关真实临时会话验收；默认只显示准备状态，--run才占用实战位。"""
import argparse
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import time
import traceback
import uuid
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]


def execute(output, report):
    # 夹具和生产模块延迟导入，默认运行及--help不初始化重型资源。
    sys.path[:0] = [str(CORE), str(CORE / 'static')]
    from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture, opcode
    from static.dungeons.test_dungeon_runtime import request as cast_request
    from dungeon_journal import reward_key
    from gm_core import validate_command
    from native_dungeon_runtime import actor_id
    from native_dungeon_units import position
    from native_item_cooldowns import ITEM_CD
    from native_item_effects import build_power_sync
    from native_recovery_medicine import TICK_MS
    from native_yulingong import instance as yulingong_instance, random_reward_items, rows_for_wave, wood_reward_row
    from yulingong_affixes import node_info
    from yulingong_catalog import campaign_nodes, challenge_node, master_node_ids, node_at
    from yulingong_cycles import week_start
    from yulingong_plans import rating
    from yulingong_season import initial as season_initial
    from yulingong_state import INITIAL_STAMINA, RECOVER_INTERVAL, local_progress, progress, refreshed
    import yulingong_protocol as wire

    class Campaign:
        def __init__(self, fixture):
            self.f = fixture
            self.game, self.c = fixture.game, fixture.c
            self.store = fixture.store
            self.actor, self.store_path = fixture.actor, fixture.store.path.resolve()
            assert self.store_path.is_relative_to(self.game.fixture.f.root.resolve())
            assert self.c.gm.bus.path.resolve().is_relative_to(self.game.fixture.f.root.resolve())
            self.store.mono_clock = self.game.clock
            self.c.active[1].bag.effect_handler.clock = self.game.clock
            self.flow, self.recovered, self.spent = 3000, 0, 0
            self.step = None
            self.player_xy = None
            self.packets = Counter()
            self.native_receipts = copy.deepcopy(local_progress(self.store.state.travel)['receipts'])
            report.update(actor=str(self.actor), fixture_role_level=self.c.role['level'],
                          source_temporary_store=str(self.store_path), nodes=[], recoveries=[], supplies=[],
                          bag_expansions=[])
            self.log = (output / 'events.jsonl').open('x', encoding='utf8')

        def record(self, stage, **values):
            entry = dict(stage=stage, node_id=self.step['node_id'] if self.step else None, **values)
            encoded = json.dumps(entry, ensure_ascii=False)
            self.log.write(encoded + chr(10))
            self.log.flush()
            print(encoded, flush=True)

        def collect(self, packets):
            self.packets.update(opcode(packet) for packet in packets)
            if self.step is not None:
                for packet in packets:
                    if opcode(packet) == wire.FINISH:
                        values = struct.unpack_from('>7iB', packet, 12)
                        self.step['finish_replies'].append(list(values))
            return packets

        def send(self, mid, body):
            return self.collect(self.f.send(mid, body))

        def advance(self, seconds):
            self.game.clock.advance(seconds)
            self.game.wall_clock.advance(seconds)

        def sample(self, x, y):
            self.player_xy = (round(x), round(y))
            self.game.sample(self.c, *self.player_xy, self.c.yulingong_dungeon.context['map_id'])

        def poll(self, seconds=0):
            if self.step is not None and time.monotonic() > self.step_deadline:
                raise TimeoutError(f'节点{self.step["node_id"]}超过20分钟实时时限')
            self.advance(seconds)
            self.c.gm.next_poll = 0
            return self.collect(self.c.poll_replies())

        def saved(self, checkpoint=None):
            assert self.c.role['actor_id'] == self.actor
            assert self.f.store is self.store and self.store.path.resolve() == self.store_path
            document = self.f.assert_saved()
            assert document['travel']['instance'] == self.store.state.travel['instance']
            assert document['wallets'] == self.store.state.wallets
            assert document['powers']['0'] == list(self.store.state.powers[0])
            if checkpoint is not None:
                raw = self.store_path.read_bytes()
                destination = output / checkpoint
                destination.write_bytes(raw)
                assert destination.read_bytes() == raw
                self.step['save_evidence'] = str(destination)
                self.step['save_sha256'] = hashlib.sha256(raw).hexdigest()
            return document

        def refresh(self, route=1):
            before = copy.deepcopy(progress(self.store.state.travel))
            now = int(self.game.wall_clock())
            expected = refreshed(before, now)
            expected_local = copy.deepcopy(local_progress({'yulingong': before}))
            season = expected_local.setdefault('season', season_initial())
            cycles = expected_local.setdefault('cycles', {})
            nodes, _, _ = campaign_nodes(route)
            boundary = week_start(now)
            key = str(route)
            cycle = cycles.get(key)
            if cycle is None:
                cycles[key] = dict(id=boundary, round=0,
                                   cleared_nodes=sorted(set(before['cleared_nodes']) & set(nodes)),
                                   boss_failures={}, leaders_recleared=[], pending_round=False)
            elif boundary > cycle['id'] or cycle['pending_round']:
                travel = self.store.state.travel
                can_reset = travel['pending'] is None and not yulingong_instance(travel['instance'])
                candidates = any(camp['candidates'] for scope, camp in expected_local['camps'].items()
                                 if scope.startswith(f'{route}:'))
                if can_reset and not candidates:
                    cycles[key] = dict(id=max(boundary, cycle['id']), round=cycle['round'] + 1,
                                       cleared_nodes=[], boss_failures={},
                                       leaders_recleared=[], pending_round=False)
                    expected_local['camps'] = {scope: camp for scope, camp in expected_local['camps'].items()
                                               if not scope.startswith(f'{route}:')}
                    for node in nodes:
                        record = expected_local['nodes'].get(str(node))
                        if record is not None:
                            expected_local['nodes'][str(node)] = dict(record, refreshes=0, quality=0, affixes=[])
            completed = max((level for level in range(1, 12)
                             if set(before['cleared_nodes']).intersection(master_node_ids(level))), default=0)
            zhanli = rating(self.c.profile)['zhanli']
            previous = season['observed']
            season['observed'] = dict(highest_level=max(completed, previous['highest_level']) if previous else completed,
                                      highest_zhanli=max(zhanli, previous['highest_zhanli']) if previous else zhanli)
            packets = self.send(wire.QUERY, struct.pack('>i', route))
            reply = self.f.reply(packets, wire.QUERY_REPLY)
            current = progress(self.store.state.travel)
            assert current.keys() == before.keys() | {'local'}, ('QUERY顶层字段变化', before.keys(), current.keys())
            for field in ('stamina', 'stamina_at'):
                assert current[field] == expected[field], ('QUERY体力恢复不符', field, before[field], expected[field], current[field])
            for field in before.keys() - {'local', 'stamina', 'stamina_at'}:
                assert current[field] == before[field], ('QUERY历史进度变化', field, before[field], current[field])
            assert current['local'].keys() == expected_local.keys(), ('QUERY本地字段变化', expected_local.keys(), current['local'].keys())
            for field, value in expected_local.items():
                assert current['local'][field] == value, ('QUERY本地契约不符', route, field, value, current['local'][field])
            self.recovered += current['stamina'] - before['stamina']
            self.saved()
            return reply

        def recover_for(self, cost):
            assert self.store.state.travel['instance'] is None
            self.refresh()
            current = progress(self.store.state.travel)
            if current['stamina'] < cost:
                before = copy.deepcopy(current)
                periods = cost - current['stamina']
                seconds = max(0, current['stamina_at'] + periods * RECOVER_INTERVAL
                              - int(self.game.wall_clock()))
                assert seconds > 0
                self.advance(seconds)
                self.refresh()
                recovery = dict(seconds=seconds, before=before['stamina'],
                                after=progress(self.store.state.travel)['stamina'])
                report['recoveries'].append(recovery)
                self.record('stamina_recovered_by_query', **recovery)
            assert progress(self.store.state.travel)['stamina'] >= cost

        def expand_bag(self):
            # 75种原奖励模板加上初始物品；通过正常购包安装预留普通格。
            for _ in range(2):
                product = self.c.active[2].catalog.products[9790]
                assert product['items'] == [dict(template_id=9554077, count=1)]
                assert product['currency_id'] == 0 and product['bound'] == 0
                price = product['price']
                before_items = self.item_counts()
                before_wallets = dict(self.store.state.wallets)
                before_guids = {item.guid for item in self.store.state.items}
                before_slots = self.store.state.bag_slots
                before_installed = copy.deepcopy(self.store.state.installed_bags)
                body = struct.pack('>Bi', 0, 1) + struct.pack('>iiiB', product['id'], 1, price, 0)
                body += bytes(5) + struct.pack('>ii', -1, 0)
                reply = self.f.reply(self.send(0x3A6B, body), 0x3A6C)
                assert struct.unpack_from('>i', reply, 12) == (0,), reply.hex()
                assert self.store.state.wallets == dict(before_wallets, points=before_wallets['points'] - price)
                assert self.item_counts() == before_items + Counter({(9554077, 0): 1})
                source, = [item for item in self.store.state.items if item.guid not in before_guids]
                body = struct.pack('>BBHBIHHHi', 3, 2, source.position, 0, 0, 1, 0, 0, 0)
                reply = self.f.reply(self.send(0x3E80, body), 0x3E81)
                assert struct.unpack_from('>BiIi', reply, 12) == (3, 0, 9554077, 0), reply.hex()
                assert self.store.state.bag_slots == before_slots + 40
                assert self.store.state.installed_bags[:-1] == before_installed
                assert self.store.state.installed_bags[-1].guid == source.guid
                assert self.item_counts() == before_items
                self.saved()
                result = dict(template_id=source.template_id, guid=str(source.guid), price=price,
                              capacity_before=before_slots, capacity_after=self.store.state.bag_slots)
                report['bag_expansions'].append(result)
                self.record('real_mall_bag_installed', **result)

        def resupply(self):
            assert self.c.scene_ready and self.store.state.travel['instance'] is None
            assert self.store.state.travel['pending'] is None
            current, maximum = self.store.state.powers[0]
            assert current > 0, '角色已死亡，关间回复药不能替代复活'
            if current == maximum:
                return
            medicine, commodity = 9554005, 72
            cooldown_wait = max(0, self.store.state.ready_at.get(medicine, 0) - self.game.clock())
            if cooldown_wait:
                self.poll(cooldown_wait)
            assert medicine not in self.store.state.medicine_recoveries
            product = self.c.active[2].catalog.products[commodity]
            assert product['items'] == [dict(template_id=medicine, count=1)]
            assert product['currency_id'] == 0 and product['bound'] == 0
            price = product['price']
            before_items = self.item_counts()
            before_wallets = dict(self.store.state.wallets)
            before_receipts = set(self.store.state.receipts)
            before_progress = copy.deepcopy(progress(self.store.state.travel))
            body = struct.pack('>Bi', 0, 1) + struct.pack('>iiiB', commodity, 1, price, 0)
            body += bytes(5) + struct.pack('>ii', -1, 0)
            reply = self.f.reply(self.send(0x3A6B, body), 0x3A6C)
            assert struct.unpack_from('>i', reply, 12) == (0,), reply.hex()
            expected_wallets = dict(before_wallets, points=before_wallets['points'] - price)
            assert self.store.state.wallets == expected_wallets
            assert self.item_counts() == before_items + Counter({(medicine, 0): 1})
            source = next(item for item in self.store.state.items
                          if item.template_id == medicine and item.flags == 0 and item.container == 2)
            body = struct.pack('>BBHBIHHHi', 3, 2, source.position, 0, 0, 1, 0, 0, 0)
            packets = self.send(0x3E80, body)
            reply = self.f.reply(packets, 0x3E81)
            assert struct.unpack_from('>BiIi', reply, 12) == (3, 0, medicine, 0), reply.hex()
            immediate = min(maximum, current + maximum // 2)
            assert self.store.state.powers[0] == (immediate, maximum)
            assert build_power_sync(self.actor, {0: (immediate, maximum)}) in packets
            assert self.item_counts() == before_items
            assert self.store.state.ready_at[medicine] == self.game.clock() + ITEM_CD[medicine]['individual_ms'] / 1000
            assert self.store.state.medicine_recoveries[medicine] == round(self.game.wall_clock() * 1000) + TICK_MS
            self.saved()
            packets = self.poll(TICK_MS / 1000)
            assert medicine not in self.store.state.medicine_recoveries
            assert self.store.state.powers[0] == (maximum, maximum)
            assert build_power_sync(self.actor, {0: (maximum, maximum)}) in packets
            assert self.store.state.wallets == expected_wallets and self.item_counts() == before_items
            assert progress(self.store.state.travel) == before_progress
            receipts = sorted(set(self.store.state.receipts) - before_receipts)
            assert len(receipts) == 2 and sum(token.startswith('recovery.') for token in receipts) == 1
            self.saved()
            supply = dict(before_node=self.step['node_id'], commodity=commodity, template=medicine,
                          quantity=1, currency='points', price=price, hp_before=current,
                          hp_immediate=immediate, hp_after=maximum, cooldown_wait=cooldown_wait,
                          delayed_seconds=TICK_MS / 1000, receipts=receipts)
            report['supplies'].append(supply)
            self.record('real_mall_medicine_settled', **supply)

        def enter(self, camp, node_pos, node):
            node_id, cost = int(node['Id']), int(node['Tili'])
            self.step = dict(node_id=node_id, title=node['strNodeTitle'], camp=camp,
                             node_pos=node_pos, status='entering', casts=0, finish_replies=[])
            self.step_deadline = time.monotonic() + 1200
            report['nodes'].append(self.step)
            self.recover_for(cost)
            self.resupply()
            before = copy.deepcopy(progress(self.store.state.travel))
            assert before['cleared_nodes'] == list(range(1, node_id))
            assert challenge_node(1, camp, node_pos, before['cleared_nodes']) is not None
            assert node_info(self.store.state.travel, node_id)['attempts'] == 0
            self.step.update(stamina_before=before['stamina'], cost=cost,
                             forge_score_before=before['forge_total_score'])
            packets = self.send(wire.CHALLENGE, struct.pack('>4iB', 1, camp - 1, node_pos - 1, 0, 0))
            reply = self.f.reply(packets, wire.CHALLENGE_REPLY)
            assert struct.unpack_from('>4iQ', reply, 12) == (1, camp - 1, node_pos - 1, 0, self.actor), self.game.fixture.events[-1]
            context = self.store.state.travel['instance']
            assert context['phase'] == 'loading' and context['yulingong']['node_id'] == node_id
            assert progress(self.store.state.travel)['stamina'] == before['stamina'] - cost
            self.spent += cost
            self.collect(self.game.load(self.c, context['map_id']))
            runtime = self.c.yulingong_dungeon
            assert runtime.context['phase'] == 'active' and self.store.state.travel['pending'] is None
            assert runtime.context['yulingong']['training'] is False
            assert node_info(self.store.state.travel, node_id)['attempts'] == 1
            self.step.update(status='active', instance_id=str(context['id']),
                             row_count=len(runtime.rows), started_at=self.game.wall_clock(),
                             player_hp_at_entry=list(self.store.state.powers[0]))
            self.player_xy = None
            self.items_before = self.item_counts()
            self.record('loaded', instance_id=str(context['id']), rows=len(runtime.rows), stamina=before['stamina'] - cost)
            self.saved()

        def spawn(self, row):
            runtime = self.c.yulingong_dungeon
            target = actor_id(runtime.instance, row['boss_id'])
            self.collect(self.game.spawn_rows(self.c, row, runtime.context['map_id'])[1])
            limit = 2 * ((len(runtime.rows) + 63) // 64) + 6
            for _ in range(limit):
                if target in runtime.dungeon_units:
                    return runtime.dungeon_units[target]
                self.poll()
            raise AssertionError(f'实际出生未产生目标{target}，槽位{row["boss_id"]}')

        def cast(self, spell, target=0, offset=100):
            runtime = self.c.yulingong_dungeon
            assert self.store.state.powers[0][0] > 0, '角色已死亡，禁止注入回血后续跑'
            assert self.flow < 65535 and self.step['casts'] < 12000, '技能请求达到有界上限'
            self.flow += 1
            self.step['casts'] += 1
            player_hp_before = self.store.state.powers[0][0]
            self.advance(3.25 if spell == 341015 else 2)
            if target:
                physical, _ = position(runtime.dungeon_units[target], self.game.clock())
                self.sample(physical[0] - offset, physical[1])
            else:
                assert self.player_xy is not None
                self.sample(*self.player_xy)
            before_hp = runtime.context['hp'].get(str(target), [None])[0]
            packets = self.c.handle_request(0x172, cast_request(spell, self.flow, target, actor=self.actor))
            self.collect(packets)
            if spell in (341009, 341015, 341017, 341019):
                cast = runtime.casts.get((spell, self.flow))
                assert cast is not None, (spell, self.flow, packets)
                result = dict(spell=cast['request']['spell_id'], flow=self.flow,
                              accepted=cast['accepted'], charged=cast['charged'], hit=cast['hit'])
            else:
                result = copy.deepcopy(self.c.active[0].entry_skills.last_result)
            assert result and result.get('spell') == spell and result.get('accepted') is True, (spell, self.flow, result)
            receipt = f'{runtime.instance}:{spell}:{self.flow}'
            for _ in range(9):
                self.poll()
                hp = runtime.context['hp'].get(str(target), [None])[0]
                if receipt in runtime.context['casts'] or target in runtime.context['dead'] or (hp is not None and before_hp is not None and hp < before_hp):
                    break
                self.advance(.25)
                if target and target in runtime.dungeon_units:
                    physical, _ = position(runtime.dungeon_units[target], self.game.clock())
                    self.sample(physical[0] - offset, physical[1])
                else:
                    self.sample(*self.player_xy)
            after_hp = runtime.context['hp'].get(str(target), [None])[0]
            self.record('cast', spell=spell, flow=self.flow, target=str(target),
                        hp_before=before_hp, hp_after=after_hp, entry_result=result,
                        player_hp_before=player_hp_before, player_hp_after=self.store.state.powers[0][0],
                        transaction_receipt=receipt in runtime.context['casts'])
            assert self.store.state.powers[0][0] > 0, '实战角色死亡'
            return receipt

        def kill(self, row):
            runtime = self.c.yulingong_dungeon
            target = actor_id(runtime.instance, row['boss_id'])
            if target in runtime.context['dead']:
                return
            self.spawn(row)
            stalled = 0
            for _ in range(60):
                if target in runtime.context['dead']:
                    return
                assert runtime.context['phase'] == 'active', runtime.context
                before = runtime.context['hp'][str(target)][0]
                self.cast(17100001, target)
                after = runtime.context['hp'][str(target)][0]
                stalled = stalled + 1 if after >= before else 0
                assert stalled < 8, f'连续8次真实施放未伤及目标{target}'
            assert target in runtime.context['dead'], f'60次施放后目标{target}仍未击败'

        def clear_waves(self):
            runtime = self.c.yulingong_dungeon
            while runtime.context['phase'] == 'active':
                remaining = [row for row in rows_for_wave(runtime.rows, runtime.context)
                             if actor_id(runtime.instance, row['boss_id']) not in runtime.context['dead']]
                assert remaining, ('波次未由实际死亡事务推进', runtime.context['yulingong'])
                self.kill(remaining[0])
            assert set(runtime.context['dead']) == {actor_id(runtime.instance, row['boss_id']) for row in runtime.rows}
            self.step['mode'] = 'all_authored_waves_via_real_casts'

        def gm_fire(self, operation):
            runtime = self.c.yulingong_dungeon
            command = dict(action='yulingong_fire', operation=operation, instance_id=str(runtime.instance))
            validate_command(command, self.c.active[2].catalog.policies)
            request_id = uuid.uuid4().hex
            bus = self.c.gm.bus
            bus.submit(self.actor, command, request_id)
            for _ in range(4):
                self.poll()
                row = next(row for row in bus.history() if row['id'] == request_id)
                if row['state'] != 'pending':
                    break
            assert row['state'] == 'applied', row
            assert request_id in self.store.state.gm_history
            self.step.setdefault('gm_requests', []).append(dict(id=request_id, operation=operation))
            self.saved()

        def fire(self):
            runtime = self.c.yulingong_dungeon
            if runtime.context['plane_id'] == 43004:
                self.step['mode'] = 'fire_boss_via_real_casts'
                bosses = [row for row in runtime.rows if row['template_id'] == 2698004]
                assert len(bosses) == 1
                self.kill(bosses[0])
                fire = runtime.context['yulingong']['fire']
                assert fire['phase'] == 'complete' and fire['quality'] == fire['iron'] == 0, fire
                assert fire['kills'] == [bosses[0]['boss_id']]
            else:
                self.step['mode'] = 'fire_real_kills_npc_start_live_gm_forging'
                for row in runtime.rows:
                    if len(runtime.context['yulingong']['fire']['kills']) >= 3:
                        break
                    self.kill(row)
                fire = runtime.context['yulingong']['fire']
                assert len(fire['kills']) >= 3 and fire['iron'] == len(fire['kills'])
                assert fire['phase'] == 'waiting' and fire['quality'] == 0
                point = self.c.npcs.points['4']
                assert (point['template_id'], point['instance_id']) == (2694051, 4)
                self.sample(point['x'], point['y'])
                self.collect(self.c.npcs.poll_replies())
                self.collect(self.c.npcs.poll_replies())
                assert point['actor'] in self.c.npcs.visible
                self.send(0xCDC, struct.pack('>Q', point['actor']))
                self.collect(self.c.npcs.poll_replies())
                assert self.c.npcs.talking == point['actor']
                reply = self.f.reply(self.send(0x151A, struct.pack('>QiI', point['actor'], 269405100, 0)), 0x1519)
                assert struct.unpack('>IIIiQiI', reply) == (32, 0x1519, 0x1519, 0, point['actor'], 269405100, 0)
                assert runtime.context['yulingong']['fire']['phase'] == 'forging'
                self.gm_fire('heat')
                self.gm_fire('cool')
                for quality in (20, 40, 60, 80, 100):
                    for _ in range(3):
                        if runtime.context['yulingong']['fire']['temp'] >= 830:
                            break
                        self.gm_fire('heat')
                    assert runtime.context['yulingong']['fire']['temp'] >= 830
                    self.gm_fire('forge')
                    assert runtime.context['yulingong']['fire']['quality'] == quality
                fire = runtime.context['yulingong']['fire']
                assert (fire['phase'], fire['quality'], fire['iron']) == ('complete', 100, len(fire['kills']) - 3)
            self.step['fire'] = copy.deepcopy(runtime.context['yulingong']['fire'])

        def wood(self):
            runtime = self.c.yulingong_dungeon
            self.step['mode'] = 'wood_real_capture_face_battle_boss_and_reward_npc'
            self.step['captures'] = []
            for spell in (341015, 341017, 341019, 341015, 341017):
                wood = runtime.context['yulingong']['wood']
                assert wood['phase'] == 'capture'
                candidates = [row for row in rows_for_wave(runtime.rows, runtime.context)
                              if row['template_id'] in (2692001, 2692002)
                              and actor_id(runtime.instance, row['boss_id']) not in runtime.context['dead']]
                assert candidates, '乾金环未用完但无可捕捉目标'
                row = max(candidates, key=lambda row: row['template_id'])
                target = self.spawn(row)['actor']
                before = copy.deepcopy(wood)
                receipt = self.cast(spell, target, 300 if spell == 341015 else 900 if spell == 341017 else 100)
                wood = runtime.context['yulingong']['wood']
                captured = set(wood['captured']) - set(before['captured'])
                assert receipt in runtime.context['casts'] and len(captured) == 1, (spell, before, wood)
                actual = next(row for row in runtime.rows if actor_id(runtime.instance, row['boss_id']) in captured)
                delta = 20 if actual['template_id'] == 2692002 else 3
                assert wood['score'] == before['score'] + delta and wood['rings'] == before['rings'] - 1
                assert wood['baby_buffs'] == before['baby_buffs'] + int(delta == 20)
                self.step['captures'].append(dict(spell=spell, actor=str(next(iter(captured))), score_delta=delta))
            assert runtime.context['yulingong']['wood']['rings'] == 0
            receipt = self.cast(341009)
            assert receipt in runtime.context['casts']
            assert runtime.context['yulingong']['wood']['phase'] == 'boss' and runtime.context['yulingong']['wave'] == 1
            boss, = [row for row in runtime.rows if row['template_id'] == 2692003]
            self.kill(boss)
            wood = runtime.context['yulingong']['wood']
            assert wood['phase'] == 'complete' and wood['boss_actor'] == actor_id(runtime.instance, boss['boss_id'])
            assert wood['reward_until'] > self.game.wall_clock()
            reward = wood_reward_row(runtime.context)
            target = self.spawn(reward)['actor']
            physical, _ = position(runtime.dungeon_units[target], self.game.clock())
            self.sample(physical[0], physical[1])
            self.send(0xCDC, struct.pack('>Q', target))
            self.step['wood'] = copy.deepcopy(runtime.context['yulingong']['wood'])

        def item_counts(self):
            counts = Counter()
            for item in self.store.state.items:
                counts[item.template_id, item.flags] += getattr(item, 'count', 1)
            return counts

        def finish(self, node):
            runtime = self.c.yulingong_dungeon
            node_id = int(node['Id'])
            assert runtime.context['phase'] == 'complete'
            assert progress(self.store.state.travel)['cleared_nodes'] == list(range(1, node_id + 1))
            expected = Counter()
            for item in random_reward_items(runtime.context):
                expected[item['template'], int(item['bound'])] += item['count']
            key = reward_key(f'yulingong:{runtime.instance}:{node_id}')
            for _ in range(5):
                self.poll(2)
                if key in self.store.state.travel['dungeons']['delivered']:
                    break
            journal = self.store.state.travel['dungeons']
            assert journal['delivered'].count(key) == 1 and not journal['pending'], journal
            assert self.item_counts() == self.items_before + expected, (self.item_counts() - self.items_before, expected)
            expected_score = self.step['forge_score_before'] + int(node.get('FirstPassForgeScore', 0))
            assert progress(self.store.state.travel)['forge_total_score'] == expected_score, ('正式首通积分不符', node_id, expected_score, progress(self.store.state.travel))
            assert len(self.step['finish_replies']) == 1
            reply = self.step['finish_replies'][0]
            assert (reply[0], reply[1], reply[2], reply[3], reply[6], reply[7]) == (1, self.step['camp'] - 1, self.step['node_pos'] - 1, 1, 0, 0), reply
            assert local_progress(self.store.state.travel)['receipts'] == self.native_receipts
            assert node_info(self.store.state.travel, node_id)['attempts'] == 1
            self.step.update(status='passed', dead_count=len(runtime.context['dead']), forge_score=expected_score,
                             player_hp_at_finish=list(self.store.state.powers[0]),
                             elapsed_test_seconds=self.game.wall_clock() - self.step['started_at'],
                             rewards=[dict(template=k[0], bound=k[1], count=v) for k, v in sorted(expected.items())])
            self.saved(f'node_{node_id:02d}.mall.json')
            self.record('node_passed', mode=self.step['mode'], casts=self.step['casts'], rewards=sum(expected.values()))
            origin = runtime.context['origin']['map_id']
            response = self.f.reply(self.send(wire.QUIT, struct.pack('>i', 0)), wire.QUIT_REPLY)
            assert struct.unpack_from('>i', response, 12) == (0,)
            self.collect(self.game.load(self.c, origin))
            assert self.store.state.travel['instance'] is None and self.store.state.travel['pending'] is None
            self.saved()

        def run(self):
            assert progress(self.store.state.travel)['cleared_nodes'] == []
            assert progress(self.store.state.travel)['stamina'] == INITIAL_STAMINA
            assert self.c.role['level'] >= 120
            if not self.c.scene_ready:
                self.collect(self.game.load(self.c, self.c.travel.location['map_id']))
            self.refresh()
            self.expand_bag()
            for camp in range(1, 7):
                for node_pos in range(1, 6):
                    node = node_at(1, camp, node_pos)
                    if node is None:
                        continue
                    self.enter(camp, node_pos, node)
                    challenge = self.c.yulingong_dungeon.context['yulingong']
                    if 'fire' in challenge:
                        self.fire()
                    elif 'wood' in challenge:
                        self.wood()
                    else:
                        self.clear_waves()
                    self.finish(node)
            reply = self.refresh(2)
            assert struct.unpack_from('>2i', reply, 12) == (2, 1)
            unlocked = [int(node_at(2, c, p)['Id']) for c in range(1, 7) for p in range(1, 6)
                        if challenge_node(2, c, p, progress(self.store.state.travel)['cleared_nodes'])]
            assert unlocked == [22, 26, 30, 34, 38]
            assert len(report['nodes']) == 21 and self.spent == 455
            assert progress(self.store.state.travel)['stamina'] == INITIAL_STAMINA + self.recovered - self.spent
            errors = [event for event in self.game.fixture.events if event[0][0] == 'gm_bridge_error']
            assert not errors, errors
            report.update(status='passed', next_route_unlocked=unlocked, next_route_battle_tested=False,
                          stamina_spent=self.spent, stamina_recovered=self.recovered,
                          final_stamina=progress(self.store.state.travel)['stamina'],
                          cleared_nodes=list(progress(self.store.state.travel)['cleared_nodes']),
                          gm_history_count=len(self.store.state.gm_history),
                          native_receipts_unchanged=True)

    fixture, driver = LocalCoordinatorFixture(), None
    sources = ['native_yulingong.py', 'native_yulingong_reward.py', 'native_travel.py',
               'travel_state.py', 'native_yulingong_hunyuan.py',
               'native_purchase_store.py', 'yulingong_catalog.py', 'yulingong_state.py',
               'yulingong_affixes.py', 'yulingong_fire.py', 'yulingong_cycles.py',
               'yulingong_season.py', 'yulingong_plans.py', 'static/yulingong/zhanli_catalog.json',
               'yulingong_gear.py', 'yulingong_growth.py', 'yulingong_smelter.py',
               'tianbofu_dungeon.py',
               'native_dungeon_runtime.py', 'native_entry_skills.py', 'career_session.py',
               'native_dungeon_damage.py', 'native_dungeon_units.py', 'native_entry_runtime.py',
               'native_career_phase_bridge.py', 'native_career_action_owner.py',
               'gm_core.py',
               'native_mall.py', 'native_mall_catalog.py', 'mall_protocol.py',
               'native_recovery_medicine.py', 'native_recovery_medicine_action.py',
               'native_item_effects.py', 'native_item_cooldowns.py', 'static/mall/catalog.json',
               'native_bag_expansion.py', 'original_bag_layout.py',
               'static/items/bag_expansion_catalog.json',
               'static/yulingong/runtime.json', 'static/yulingong/test_yulingong_session.py',
               'static/yulingong/test_yulingong_local_playthrough.py',
               'static/yulingong/check_local_campaign_playthrough_20261128.py']
    before = {name: hashlib.sha256((CORE / name).read_bytes()).hexdigest() for name in sources}
    report['source_sha256_before'] = before
    try:
        with patch('gm_core.backup_store'):
            fixture.setUp()
            # 连续闯关需约四天测试时间；从周一重置后一小时起跑，避免受执行日影响。
            start = week_start(int(fixture.game.wall_clock())) + 7 * 86400 + 3600
            fixture.game.wall_clock.now = start
            report['test_week_start'] = week_start(start)
            report['test_wall_start'] = start
            driver = Campaign(fixture)
            driver.run()
    finally:
        try:
            if driver is not None:
                raw = driver.store_path.read_bytes()
                path = output / 'offline_inventory.mall.json'
                path.write_bytes(raw)
                assert path.read_bytes() == raw
                report.update(save_evidence=str(path), save_evidence_byte_identical=True,
                              save_sha256=hashlib.sha256(raw).hexdigest(),
                              packet_counts={hex(mid): count for mid, count in driver.packets.items()},
                              stamina_spent=driver.spent, stamina_recovered=driver.recovered,
                              player_hp=list(driver.store.state.powers[0]),
                              gm_history_count=len(driver.store.state.gm_history),
                              native_receipts_unchanged=local_progress(driver.store.state.travel)['receipts'] == driver.native_receipts,
                              last_events=driver.game.fixture.events[-30:])
                driver.log.close()
            after = {name: hashlib.sha256((CORE / name).read_bytes()).hexdigest() for name in sources}
            report['source_sha256_after'] = after
            report['source_changed'] = [name for name in sources if before[name] != after[name]]
            if report['source_changed'] and sys.exception() is None:
                raise AssertionError('实战期间共享源码发生变化，不能作为冻结基准通过')
        finally:
            fixture.doCleanups()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', help='重型位可用时显式启动21关真实会话')
    parser.add_argument('--output', type=Path, help='新建证据目录；角色实际存档始终由临时夹具隔离')
    args = parser.parse_args()
    if not args.run:
        print('prepared_not_executed: 21关真实会话需显式 --run；未初始化夹具、未实战。')
        return 0
    if args.output is None:
        output = Path(tempfile.mkdtemp(prefix='yulingong-campaign-20261128-'))
    else:
        output = args.output.resolve()
        output.mkdir(parents=True, exist_ok=False)
    report = dict(status='running', output=str(output), production_writes=False,
                  scope='one_persistent_temporary_role_real_coordinator_21_nodes',
                  browser_tested=False, native_game_client_tested=False)
    print(f'Artifacts: {output}', flush=True)
    code = 0
    try:
        execute(output, report)
    except Exception as error:
        report.update(status='failed', error=f'{type(error).__name__}: {error}', traceback=traceback.format_exc())
        traceback.print_exc()
        code = 1
    finally:
        (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + chr(10), encoding='utf8')
        print(f'Result: {report["status"]}; {output / "report.json"}', flush=True)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
