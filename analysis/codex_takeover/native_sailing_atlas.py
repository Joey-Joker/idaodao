"""Quanzhou atlas discoveries and the original SeaCollect journal."""

from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct

from native_items import response
from story_gathering import StoryGathering


QUERY, INFO, UNLOCK = 0x7595, 0x7596, 0x7597
SOURCE = Path(__file__).with_name('static') / 'mall/east_sea_atlas_original_20261121.json'
SOURCE_SHA256 = '23ea089b2368ecb20c3cfe7871b3a5ec1f4d619261209d9d7b1eae31b173af4d'
QUANZHOU_SOURCE = SOURCE.with_name('east_sea_quanzhou_discoveries_and_rank_original_20261121.json')
QUANZHOU_SHA256 = '82b1d64f89ce27da5dd4d1003a4a84bbc9f56d452541774401baab3e0bb89dd2'


@cache
def source():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('航海图鉴原始配置发生变化')
    result = json.loads(raw)
    result['quests'] = {int(qid): row for qid, row in result['quests'].items()}
    return result


@cache
def quanzhou():
    raw = QUANZHOU_SOURCE.read_bytes()
    if sha256(raw).hexdigest() != QUANZHOU_SHA256:
        raise ValueError('泉州图鉴和航海等级原始配置发生变化')
    result = json.loads(raw)
    result['quests'] = {int(qid): row for qid, row in result['quests'].items()}
    return result


def discovered(progress):
    return tuple(int(qid) for qid, row in progress.items() if row['bits'] == 2)


def chart_status(completed):
    bits = bytearray(128)
    points = 0
    for definitions in (source()['quests'], quanzhou()['quests']):
        for qid, row in definitions.items():
            if qid not in completed:
                continue
            collect = row['collect']
            index, bit = divmod(collect['id'], 8)
            bits[index] |= 1 << bit
            points += collect['points']
    return points, bits


def status_packet(completed):
    points, bits = chart_status(completed)
    return response(INFO, struct.pack('>ii', points, len(bits)) + bits)


def unlock_packet(completed, collect_id):
    points, _ = chart_status(completed)
    return response(UNLOCK, struct.pack('>ii', points, collect_id))


@cache
def achievement_rules():
    from native_sailing_investment import source as investment_source

    settings = quanzhou()['rank']
    entries = [*settings['original_direct_main_quest_achievements'], *settings['trade_quest_achievements'],
               *investment_source()['achievements'],
               settings['first_adventure_milestone']]
    return {row['id']: row for row in entries}


def ready_achievements(state, completed, stamp):
    points, _ = chart_status((*completed, *discovered(state.sailing_discoveries)))
    return {aid: stamp for aid, rule in achievement_rules().items()
            if aid not in state.sailing_achievements and
            (rule['quest'] in completed if 'quest' in rule else points >= rule['requirement']['target'])}


def rank(completed):
    score = sum(achievement_rules()[aid]['score'] for aid in completed)
    level = max(row['level'] for row in quanzhou()['rank']['levels'] if row['minimum_score'] <= score)
    return level, score


def level_records(completed):
    if not completed:
        return ()
    level, score = rank(completed)
    # The original decoder indexes the array by line + 1. Lines 0–2 have no
    # locally tracked rank records. Rank rewards are unclaimed in this line.
    return ((0, 0, 0),) * quanzhou()['rank']['achievement_line'] + ((level, 0, score),)


def completion_packets(state, added):
    from achievement_protocol import build_achievement_complete

    from achievement_progress import totals, levels as all_levels
    points, score = totals(state)
    levels = all_levels(state)
    return [build_achievement_complete(aid, stamp, total_points=points, total_score=score, levels=levels)
            for aid, stamp in added.items()]


class AtlasGathering(StoryGathering):
    def __init__(self, quick, qid, atlas, *, side=False):
        self.side = side
        entity = atlas['entity']
        objective = dict(kind='QRT_TRIG_ENTITY', target=entity['template'], second=1,
                         name=entity['name'], points=entity['points'])
        children = atlas['children']
        stage = dict(targets=(objective,), duration_ms=entity['duration_ms'],
                     collect_distance=entity['distance'], collect_skill=entity['skill'],
                     event_quest=children[0]['id'] if children else qid)
        super().__init__(quick, qid, stage, branch='sailing_quests')

    def progress(self, state):
        if self.side:
            return state.sailing_discoveries.get(str(self.quest), {})
        return state.sailing_quests
