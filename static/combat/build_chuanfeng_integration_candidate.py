"""Generate isolated module copies. Never edits the frozen production tree."""
from pathlib import Path
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
def build():
    edits={
    'native_common_skills.py':[("    plan['common_policy']=POLICY", "    from static.combat.wudu_chuanfeng_candidate import prepare_fast_roll\n    plan['stages']=prepare_fast_roll(e,plan,old)['stages']\n    plan['common_policy']=POLICY")],
    'native_entry_effects.py':[("    if healing(row):", "    from static.combat.chuanfeng_owner_candidate import entry_effect\n    entry_effect(controller,root,state,context,plan,packets)\n    if healing(row):")],
    'native_entry_world.py':[
      ("    from native_entry_motion import prepare,committed", "    context['_chuanfeng_phase_receipt']=receipt\n    from native_entry_motion import prepare,committed"),
      ("        from native_entry_effects import apply\n        apply(e,", "        from native_entry_effects import apply\n        if area_quotes:\n            from static.combat.chuanfeng_owner_candidate import entry_effect\n            for area_quote in area_quotes:entry_effect(e,key[0],state,context,area_quote['damage_plan'],status)\n        apply(e,")],
    'native_entry_runtime.py':[("    from native_entry_motion import prepare as prepare_motion,committed as committed_motion", "    context['_chuanfeng_phase_receipt']=receipt\n    from native_entry_motion import prepare as prepare_motion,committed as committed_motion")],
    'native_world_mob_runtime.py':[
      ("                self._install_hit(newstate,quotes,key,cast,info)\n            elif info['is_default']", "                extra.extend(self._install_hit(newstate,quotes,key,cast,info)or[])\n            elif info['is_default']"),
      ("        self.state=newstate;self.state['receipts']", "        from static.combat.chuanfeng_owner_candidate import quote_owner,install_owner\n        wind=None if cast.get('entry_controller')is not None else quote_owner(self,key[0],[q['damage_plan']for q in quotes],f'world:{self.scene}:{cast[\"serial\"]}')\n        self.state=newstate;self.state['receipts']"),
      ("        cast['hit']=True\n\n    def _charge", "        cast['hit']=True\n        return install_owner(self,wind)\n\n    def _charge"),
      ("                self._install_hit(newstate,quotes,key,cast,info)\n            except (DamageRejected", "                feedback.extend(self._install_hit(newstate,quotes,key,cast,info)or[])\n            except (DamageRejected")],
    'native_dungeon_runtime.py':[
      ("            self._commit(proposed);b['hp']=tuple(plan['new_hp']);b['dingli']=tuple(plan['new_dingli']);b['aggro']=True", "            from static.combat.chuanfeng_owner_candidate import quote_owner,install_owner\n            wind=quote_owner(self,key[0],[plan],'dungeon:'+receipt)\n            self._commit(proposed);b['hp']=tuple(plan['new_hp']);b['dingli']=tuple(plan['new_dingli']);b['aggro']=True\n            wind_packets=install_owner(self,wind)"),
      ("            result.extend([replacement,build_unit_powers(b['actor'],hp=b['hp'],dingli=b['dingli'])])", "            result.extend([replacement,build_unit_powers(b['actor'],hp=b['hp'],dingli=b['dingli']),*wind_packets])")]
    }
    results={}
    markers={name:("_chuanfeng_phase_receipt"if name=='native_entry_runtime.py'else'native_wudu_chuanfeng')for name in edits}
    ready={name:marker in(CORE/name).read_text(encoding='utf8')for name,marker in markers.items()}
    if any(ready.values()):
        if not all(ready.values()):raise ValueError('Partial Chuanfeng production merge')
        return {name:CORE/name for name in edits}
    for name,changes in edits.items():
        text=(CORE/name).read_text(encoding='utf8')
        for old,new in changes:
            if text.count(old)!=1:raise ValueError('Source anchor changed: '+name+' '+old[:60])
            text=text.replace(old,new,1)
        path=HERE/('chuanfeng_candidate_'+name);path.write_text(text,encoding='utf8');results[name]=path
    return results
if __name__=='__main__':print(build())
