"""Pure20Boss FullSkill/quote/packet validation; no game/save operations."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
sys.path.insert(0,str(HERE.parent/'mall'))
from emulate_empty_actor import CPU
from native_dungeon_content import content
from native_dungeon_damage import (Combatant,POLICY,DamageRejected,
    catalog_from_profile,npc_from_content,quote_attack)
from native_dungeon_packets import build_npc_attack

# Explicit OFFLINE basic selection. These are original resource IDs, not a
# claim that first AI phase/target timing has been restored.
CHOICES={10940:[62105,61001,66515],10906:[62105,61001,66515,64010],
    10924:[62106,61001,66515,64010],10352:[78958,78010,79265,77307],
    10353:[78958,78010,79265,77307,62105]}
ALTERNATIVES={66515:[66601],78958:[78959],78010:[78011]}


def validate():
    source=HERE/'dungeon_npc_skills.json';raw=source.read_bytes()
    data=json.loads(raw.decode('utf8'));catalog=catalog_from_profile(data)
    rows={r['id']:r for r in data['resources']['rows']}
    if not data['complete_requested'] or data['missing']:
        raise ValueError('FullSkill coverage incomplete')
    if not set(data['requested'])<=rows.keys():raise ValueError('seed capture mismatch')
    results=[]
    def metadata(sid):
        row=rows[sid];sel=row['selection']
        return {'skill_id':sid,'behavior_id':row['behaviorID'],
            'minimum_reach':max(0,sel['distanceMin']),
            'maximum_reach':sel['distanceMax'] if sel['distanceMax']>0 else sel['range'],
            'cooldown_ms':row['cdLength'],'selection':sel,
            'original_damage_fields':catalog['nodes'][str(sid)]['fields'],
            'original_ai_schedule_restored':False,
            'geometry_note':'selected-target scalar reach is an OFFLINE reconstruction; original area/fan/phase targeting is not executed'}
    for mid,choices in CHOICES.items():
        bosses=content(mid)['bosses']
        if len(bosses)!=len(choices):raise ValueError('Boss count changed')
        for boss,sid in zip(bosses,choices):
            if boss['template_id']!=20110003 and sid not in boss['skills']:
                raise ValueError('recommended ID absent from original AI list')
            meta=metadata(sid)
            npc=npc_from_content(boss,0x2000000000001,position=(0,0,0,0))
            player=Combatant(0x1000000000001,'player',100000000,100000000,
                level=130,position=(100,0,0,0))
            quote=quote_attack(sid,npc,player,policy=POLICY,rng=lambda:0.0,catalog_data=catalog)
            if quote['damage']<=0 or quote['non_damaging'] or len(quote['hits'])!=1:
                raise ValueError('basic quote does not produce one offline hit')
            if (quote['minimum_reach'],quote['maximum_reach'])!=(meta['minimum_reach'],meta['maximum_reach']):
                raise ValueError('reach extraction differs from actual quote')
            visual,power=build_npc_attack(sid,npc.actor_id,1,routine=1,direction=0.0,
                target=player.actor_id,damage=quote['damage'],current_hp=quote['new_hp'][0],
                maximum_hp=player.max_hp)
            for packet,va in ((visual,0x3befef0),(power,0x3ade570)):
                if CPU(packet[12:]).run(va)!=(0,len(packet)-12):
                    raise ValueError('original packet decoder rejected basic attack')
            outside=Combatant(player.actor_id,'player',player.hp,player.max_hp,
                level=130,position=(meta['maximum_reach']+1,0,0,0))
            try:quote_attack(sid,npc,outside,policy=POLICY,rng=lambda:0.0,catalog_data=catalog)
            except DamageRejected as e:
                if e.code!='target_out_of_range':raise
            else:raise ValueError('original maximum scalar range not enforced')
            results.append({'map_id':mid,'boss_id':boss['boss_id'],'template_id':boss['template_id'],
                'name':boss['name'],'basic':meta,'alternatives':[metadata(s) for s in ALTERNATIVES.get(sid,[])],
                'source_kind':'explicit_offline_cross_boss_fallback' if boss['template_id']==20110003 else 'original_AI_list_ID_and_original_FullSkill_parameters',
                'validation':{'positive_one_hit_quote':True,'out_of_range_rejected':True,
                    'original15f_decoder':True,'originalDA3_decoder':True,
                    'runtime_animation_or_hit_observed':False}})
    if len(results)!=20:raise ValueError('20Boss validation bound')
    # Remote Yingyan basic has a genuine700 dead-zone. Preserve it; select
    # the separately original close attack66515, rather than erasing minRange.
    remote=metadata(66601)
    if (remote['minimum_reach'],remote['maximum_reach'])!=(700,3500):
        raise ValueError('original Yingyan remote range changed')
    return {'schema':'offline-original-parameter-basic-recommendations','version':1,
        'source':str(source.relative_to(HERE.parents[1])),
        'source_sha256':hashlib.sha256(raw).hexdigest(),
        'captured_rows':len(rows),'captured_entrances':len(data['requested']),
        'all20_quote_and_packet_validation':True,'bosses':results,
        'remaining':['XiaoSiwu original AI/skill assignment unrecovered; explicit cross-Boss fallback only',
            'NPC animation assets/weapon attachment and hit-feedback need real client validation',
            'compiled dynamic Logic beyond declared subSkills not newly captured',
            'original AI phase timing, area/cone/LOS targeting and server arithmetic remain reconstructed offline policy']}


if __name__=='__main__':
    result=validate();dest=HERE/'dungeon_npc_attack_recommendations.json'
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'path':str(dest),'bosses':len(result['bosses']),
        'captured_rows':result['captured_rows'],'entrances':result['captured_entrances'],
        'quote_and_original_packet_decoders':True},ensure_ascii=False))
