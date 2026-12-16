"""Exact original solo treasure selection. No rewards or encounter stats invented."""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import json
PATH=Path(__file__).resolve().parent/'static/identity/treasure_catalog.json'

class TreasureRuleError(ValueError):
    pass

class TreasureCatalog:
    def __init__(self,data=None):
        self.data=deepcopy(data)if data is not None else json.loads(PATH.read_text('utf8'))
        if self.data.get('schema')!='original-single-treasure-catalog-v1':raise TreasureRuleError('treasure_catalog_schema')
        if len(self.data['config'])!=1:raise TreasureRuleError('ambiguous_treasure_config')
        self.config=deepcopy(self.data['config'][0])

    def spawn(self,map_id):
        rows=[r for r in self.data['spawns']if int(r['iMapId'])==map_id]
        if len(rows)!=1:raise TreasureRuleError('unsupported_treasure_map')
        return deepcopy(rows[0])

    def regions(self,map_id):
        self.spawn(map_id)
        return tuple(deepcopy(r)for r in self.data['regions']if int(r['iMapID'])==map_id and r['bGroupTreasure']=='FALSE')

    def reward(self,map_id,actor_level,skill_level,*,reward_id=None,team_count=1):
        spawn=self.spawn(map_id)
        reward_id=int(spawn['iRewardId'])if reward_id is None else reward_id
        rows=[r for r in self.data['rewards']if int(r['iId'])==reward_id and int(r['iMapId'])==map_id
              and int(r['iSkillLevel'])==skill_level and int(r['iMinLevel'])<=actor_level<=int(r['iMaxLevel'])
              and int(r['iTeamActorNum'])==team_count]
        if len(rows)!=1:raise TreasureRuleError('missing_or_ambiguous_original_reward')
        return deepcopy(rows[0])

    def branches(self,row):
        result=[]
        for i in range(1,7):
            weight=int(row['iReward%dWeight'%i])
            if weight<0:raise TreasureRuleError('negative_original_reward_weight')
            result.append(dict(index=i,type=row['enReward%dType'%i],id=int(row['iReward%dParam1'%i]),
                weight=weight,parameter2=row['fReward%dParam2'%i]))
        if sum(r['weight']for r in result)<=0:raise TreasureRuleError('empty_original_reward_weights')
        return result

    def select_branch(self,row,ticket):
        if type(ticket)is not int or ticket<0:raise TreasureRuleError('trusted_server_ticket_required')
        rows=self.branches(row);n=ticket%sum(r['weight']for r in rows)
        for r in rows:
            if n<r['weight']:return deepcopy(r)
            n-=r['weight']
        raise AssertionError('weighted original row')

    def practice(self):
        rows=[r for r in self.data['practice']if r.get('enType')=='RES_PRACTICE_PLAY_TYPE_WABAO'
              or 'RES_PRACTICE_PLAY_TYPE_WABAO'in r.values()]
        if len(rows)!=1:raise TreasureRuleError('missing_original_treasure_practice')
        return deepcopy(rows[0])

@lru_cache(maxsize=1)
def catalog():return TreasureCatalog()
