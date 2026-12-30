"""用临时双角色交替测天峰和云台的起手确认及一次分派。"""
import argparse
from contextlib import nullcontext
from hashlib import sha256
import json
import marshal
from pathlib import Path
import time
from unittest.mock import patch

from native_local_server import FrameReader, LocalServer, wire
import native_player_combat_phase as phase
from native_player_combat_skills import LEAVES
from native_player_combat_transfer import _request_values, _stamp
from native_taibai_mechanics import TIANFENG, YUNTAI
from skill_cast_routines import START
from static.skill_semantics.test_player_combat_taibai_tianfeng import TianfengPlayerTests
from static.skill_semantics.test_taibai_stream_reply import feedback, received
from static.world_mobs.test_world_mob_runtime import request

ROOT = Path(__file__).resolve().parents[2]
SOURCES = (
    'native_player_combat_phase.py', 'native_player_combat_zhenwu_area.py',
    'native_player_combat_fenglei_area.py', 'native_player_combat_service.py',
    'native_player_combat_transfer.py', 'native_player_combat_receiver.py',
    'native_player_combat_damage.py', 'native_player_combat_skills.py',
    'native_career_phase_sources.py', 'native_career_manual_groups.py',
    'native_player_combat_weiming.py', 'native_dungeon_damage.py',
    'native_career_sequence.py', 'native_career_cast_bridge.py', 'native_entry_skills.py',
    'native_entry_runtime.py', 'native_entry_world.py', 'native_local_server.py', 'career_session.py',
    'static/skill_semantics/test_player_combat_session.py',
    'static/skill_semantics/test_taibai_stream_reply.py',
    'static/skill_semantics/test_player_combat_taibai_tianfeng.py',
    'static/skill_semantics/test_player_combat_taibai_ordinary_area.py',
    'static/skill_semantics/measure_taibai_player_start.py',
)


def hashes():
    return {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCES}


def timed_request(owner, packet, skill, flow):
    reader = FrameReader()
    replies = []
    first = None
    started = time.perf_counter_ns()
    (frame, boundary), = owner.replay.receive_frames(reader, packet)
    for p in owner.replay.iter_received(frame, boundary):
        LocalServer._send_response(None, owner.server, p, owner.replay, reader)
        if first is None and feedback([p], owner.e.actor, flow) == [(skill, START)]:
            while first is None:
                reply = owner.receive()
                replies.append(reply)
                if feedback([reply], owner.e.actor, flow) == [(skill, START)]:
                    first = time.perf_counter_ns()
    finished = time.perf_counter_ns()
    assert first is not None, (flow, owner.e.last_result)
    return replies, round((first-started)/1e6, 4), round((finished-started)/1e6, 4)


def measure(skill):
    pair = TianfengPlayerTests()
    runs = []
    try:
        duel = pair.prepare()
        src, dst = duel.a, duel.b
        assert all(p.store.path.is_relative_to(duel.f.root) for p in (src, dst))

        def prepare_series():
            src.c.world_mobs.rng.seed(0)
            src.effect.powers[9] = (0, 5)
            src.c.fashion_youyu.publish_current()

        # 先预热一轮，随后对每个式次分别做正序、反序对照。保留正常轮询和实际调息。
        for series, mode in enumerate(('warmup', 'one', 'all', 'all', 'one')):
            if series:
                duel.advance(17 if skill == TIANFENG else 3)
            src.call(prepare_series)
            duel.flush(2)
            original = patch.object(phase, 'taibai_hit_caster', lambda caster, node: caster)
            with original if mode == 'all' else nullcontext():
                for step, leaf in enumerate(LEAVES[skill], 1):
                    flow = 8700 + 6*series + step
                    packet = wire(request(skill, flow, dst.e.actor, actor=src.e.actor, direction=0.))
                    hp = dst.call(lambda: dst.store.state.powers[0][0])
                    replies, first, total = src.call(lambda: timed_request(src, packet, skill, flow))
                    replies.extend(received(src))
                    assert feedback(replies, src.e.actor, flow).count((skill, START)) == 1
                    duel.sent[src.e.actor].extend(replies)
                    duel.advance(.9)
                    duel.flush(6)
                    prefix = f'player:{skill}:' if skill == TIANFENG else 'taibai-yuntai:'
                    job, = [j for j in duel.service.transfers.jobs.values()
                            if j.request.key.startswith(f'{prefix}{flow}:')]
                    assert job.status == 'settled' and job.target_committed and job.ack.accepted
                    assert job.ack.value['hit'] and job.ack.value['plan']['skill_id'] == leaf
                    after = dst.call(lambda: dst.store.state.powers[0][0])
                    assert hp > after
                    nodes = job.request.payload['source']['caster']['skill_catalog']['nodes']
                    assert (len(nodes) > 1 if mode == 'all' else set(nodes) == {str(leaf)})
                    end = src.call(lambda: src.c.world_mobs.cooldowns[skill])
                    sword = src.call(lambda: src.effect.powers[9][0])
                    assert sword == int(step == len(LEAVES[skill]))
                    runs.append(dict(mode=mode, series=series, step=step, stage=leaf, flow=flow,
                                     nodes=len(nodes), node_hash=_stamp(nodes[str(leaf)]),
                                     request_bytes=len(marshal.dumps(_request_values(job.request), 2)),
                                     first_ms=first, dispatch_ms=total, lost_hp=hp-after, hit=True,
                                     sword=sword, remaining_ms=round((end-duel.now)*1000)))
                    duel.advance(.02)
            print(skill, series, mode, len(runs), flush=True)
    finally:
        pair.doCleanups()
    return runs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('skill', choices=('tianfeng', 'yuntai'))
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    inputs = hashes()
    runs = measure(TIANFENG if args.skill == 'tianfeng' else YUNTAI)
    changes = [k for k, digest in hashes().items() if digest != inputs[k]]
    with args.output.open('x', encoding='utf8') as file:
        json.dump(dict(skill=args.skill, inputs=inputs, runs=runs, changes=changes,
                       client=False, temporary_roles=True), file, ensure_ascii=False, indent=2)
        file.write('\n')
    assert not changes, changes
