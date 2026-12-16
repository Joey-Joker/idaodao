"""Detached descriptors for the 65 base maps and Jiuhua weekly arena.

No process, wallet, saves or packets are touched. Production routing is owned
upstream. rewards delegates to the separate normalized-pool authority at call
time so content inspection does not require the reward module to be loaded.
"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json
PATH=Path(__file__).resolve().parent/'static/dungeons/all_offline_content.json'
RULE_VERSION='offline-all-65-exact-scenes-v1'
class ContentRejected(ValueError):pass
@lru_cache(maxsize=1)
def _catalog():
 data=json.loads(PATH.read_text(encoding='utf8'))
 if data.get('schema')!='offline-all-dungeon-content' or data.get('version')!=1 or data.get('rule_version')!=RULE_VERSION:raise ContentRejected('unsupported_expanded_content_version')
 return data
def supported_maps():return frozenset(int(mid) for mid in _catalog()['maps'])
@lru_cache(maxsize=1)
def kuilei_arena():
 return json.loads((PATH.parent/'kuilei_arena.json').read_bytes())

def playable_maps():
 # 原65图清单用于核验既有配置，另从九华周常位面提供傀儡杀场。
 return supported_maps() | {kuilei_arena()['content']['map_id']}

def _map(map_id):
 if type(map_id) is not int:raise ContentRejected('invalid_map_id')
 if map_id==10127:return kuilei_arena()['content']
 try:return _catalog()['maps'][str(map_id)]
 except KeyError:raise ContentRejected('unsupported_map') from None
def content(map_id):
 from native_tianfeng_rules import apply_content
 result=apply_content(copy.deepcopy(_map(map_id)))
 if map_id in(11605,11607):
  boss=next(b for b in result['bosses']if b['boss_id']==1)
  boss['max_hp']=30000000
  boss['differences'].append('话本附件明确鬼捕阳挑战3000万气血，原2400万属性快照保留。')
 if map_id in(11611,11612,11613,11614):
  boss=next(b for b in result["bosses"]if b["boss_id"]==1)
  boss["max_hp"]=25000000 if map_id in(11611,11613)else 50000000
  boss["differences"].append("话本附件明确蛟王普通2500万/挑战5000万，原2000万/4000万属性快照保留。")
 return result
def reward_route(map_id,boss_id):
 """Pure routing metadata. UI ordinal can differ from encounter ordinal."""
 if type(boss_id) is not int:raise ContentRejected('invalid_boss_id')
 from heart_sword_content import MAPS,panel_maps
 if type(map_id) is int and map_id not in MAPS and map_id in panel_maps():
  if boss_id not in (1,2,3):raise ContentRejected('unsupported_boss')
  return dict(kind='none',map_id=map_id,boss_id=boss_id,reason='heart_sword_level_reward_unbound')
 boss=next((b for b in _map(map_id)['bosses'] if b['boss_id']==boss_id),None)
 if boss is None:raise ContentRejected('unsupported_boss')
 if not boss['reward_finalize']:return dict(kind='none',map_id=map_id,boss_id=boss_id,reason='composite_not_final_member')
 ui=boss.get('reward_ui_boss_id');group=boss.get('drop_group_id') or boss.get('reward',{}).get('drop_group_id')
 if ui is not None and group:return dict(kind='original_ui_drop_group',map_id=map_id,boss_id=boss_id,ui_boss_id=ui,group_id=group)
 return dict(kind='offline_original_script_candidates',map_id=map_id,boss_id=boss_id,candidates=copy.deepcopy(boss['offline_script_reward_candidates']),source_map_id=_map(map_id).get('fallback_reward_source_map',map_id))
def reward_quote(map_id,boss_id,rng):
 from native_all_dungeon_rewards import reward_quote as quote
 return quote(map_id,boss_id,rng)
def validate_sources():
 base=Path(__file__).resolve().parent;checked=[]
 for relative,expected in _catalog()['sources'].items():
  raw=(base/relative).read_bytes()
  if len(raw)!=expected['length'] or hashlib.sha256(raw).hexdigest()!=expected['sha256']:raise ContentRejected('source_hash_mismatch:'+relative)
  checked.append(relative)
 return checked
