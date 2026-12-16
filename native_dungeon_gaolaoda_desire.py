"""高老大欲望深渊、持花吸取与单人失去挑战资格。"""
from native_buff_protocol import build_buff_add, build_buff_remove
from native_career_target_registry import inside_radius
from native_dungeon_gaolaoda_coins import DESIRE_PER_HIT, RAGE
from native_dungeon_gaolaoda_trial import MAX_DESIRE, TARGET_THRESHOLD
from native_dungeon_packets import build_npc_stop
from native_dungeon_units import position as unit_position
from static.travel.position_correction import build_physical_correction


NPC_DESIRE, EMPOWER, THRESHOLD = 60002, 60039, 40
EXIT = (81148, 132266)  # 两图场外区域 300050


class GaoDesire:
    def __init__(self, owner):
        self.owner = owner
        self.next_at = None
        self.shown = {}
        self.exiting = False
        self.landing = self.sent = None

    @property
    def saved(self):
        return self.owner.saved.get('desire', dict(boss=0, absorbed=0))

    @property
    def player(self):
        return self.player_layers(self.owner.saved)

    @staticmethod
    def player_layers(state):
        hits = sum(state[key]['hits'] for key in ('coins', 'final_coins') if key in state)
        absorbed = state['desire']['absorbed'] if 'desire' in state else 0
        penalty = state['bloom']['penalty'] if 'bloom' in state else 0
        return min(MAX_DESIRE, absorbed + hits * DESIRE_PER_HIT + penalty)

    def lost(self):
        return self.player == MAX_DESIRE

    def damage_multiplier(self):
        return (2 if self.saved['boss'] >= THRESHOLD else 1) * RAGE.get(self.owner.coins.rage_buff(), 1.)

    def sync_layers(self, actor, layers):
        old = self.shown.get(actor, 0)
        if old == layers:
            return []
        boss = actor == self.owner.boss['actor']
        boost, threshold = (EMPOWER, THRESHOLD) if boss else (60041, TARGET_THRESHOLD)
        packets = []
        if old:
            packets.append(build_buff_remove(actor, NPC_DESIRE, NPC_DESIRE))
        if layers:
            packets.append(build_buff_add(actor, NPC_DESIRE, actor, NPC_DESIRE, 0, layers=layers, run_forever=True))
        if old < threshold <= layers:
            packets.append(build_buff_add(actor, boost, actor, boost, 0, run_forever=True))
            name = '高老大' if boss else '杀手目标'
            packets.extend(self.owner.r._notice(f'{name}欲望达到{threshold}层，伤害增加100%。持花可吸取欲望。'))
        elif layers < threshold <= old:
            packets.append(build_buff_remove(actor, boost, boost))
        self.shown[actor] = layers
        return packets

    def advance(self, now):
        m = self.owner
        state = self.saved
        if self.next_at is None and (m.boss['aggro'] or m.saved['flight']):
            self.next_at = now + 1
        packets = []
        if self.next_at is not None and now >= self.next_at:
            ticks = int(now - self.next_at) + 1
            # 杀手任务期间由在场目标承接每秒一层，高老大保留隐身前的层数。
            target = next((t for t in (m.trial, m.star) if t.node is not None and t.saved['phase'] == 'target'), None)
            layers = target.layers if target else state['boss']
            moved = 0
            if m.saved['held']:
                moved = min(ticks, MAX_DESIRE - self.player)
                if target:
                    moved = min(layers, moved)
                layers = max(0, layers - moved)
            else:
                layers = min(MAX_DESIRE, layers + ticks)
            after = dict(boss=state['boss'] if target else layers, absorbed=state['absorbed'] + moved)
            # 最后一层同时令角色满层时，先失去资格，不触发任务回场。
            if target and layers != target.layers and self.player + moved < MAX_DESIRE:
                packets = target.change_desire(layers, after)
            elif after != state:
                packets = m.commit('desire', desire=after)
            if packets is None:
                return None
            self.next_at += ticks
        return packets + self.sync_layers(m.boss['actor'], self.saved['boss'])

    def depart(self, now):
        m, r = self.owner, self.owner.r
        packets = []
        if not self.exiting:
            self.exiting = True
            b = m.boss
            r._cancel_followups('desire', packets=packets)
            r._cancel_walk_query()
            at, wire = unit_position(b, now)
            b.update(physical=at, wire=wire, step=None, aggro=False)
            packets.extend(r._interrupt_boss_stage(b, now))
            packets.append(build_npc_stop(b['actor'], wire, 0.))
            packets.extend(m.cleanup())
            packets.extend(m.coins.sync_player())
            packets.extend(r.barrier.clear('desire'))
            packets.extend(r._notice('欲望深渊达到100层，失去挑战资格，返回场外。'))
        if self.landing is None:
            ground = m.ground('desire-exit', {'exit': EXIT}, now)
            if ground is None or not 0 <= ground['exit']['physical_z'] < 2**24:
                return packets
            p = ground['exit']
            self.landing = (*EXIT, round(p['physical_z']), p['layer'])
        record = r.terrain.player_sample_record(r.scene, m.actor, m.map_id)
        if record is None:
            return packets
        sample = record['sample']
        seq = sample.get('placement_sequence')
        if self.sent is not None:
            sent_at, sent_seq = self.sent
            point = (*sample['physical_position'], sample['position'][3])
            if (record['received_at'] > sent_at and (seq is None or sent_seq is None or seq > sent_seq)
                    and inside_radius(self.landing, point, 200, height_cm=300)):
                before = r.store.state
                try:
                    return packets + r._reset_leash(point)
                except OSError as error:
                    if r.store.state is not before:
                        raise
                    r.emit('gaolaoda_store_deferred', instance=r.instance, operation='desire-exit', reason=str(error))
                    return packets
            if r.terrain.clock() < sent_at + 1:
                return packets
        self.sent = r.terrain.clock(), seq
        return packets + [build_physical_correction(m.actor, *self.landing)]
