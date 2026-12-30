"""Write source-qualified REVIEW hunks only. Never modify shared sources."""
import difflib
import hashlib
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def once(source,old,new):
 if source.count(old)!=1:raise ValueError('Shared review context changed: '+old[:100])
 return source.replace(old,new,1)

def main():
 originals={};changed={}
 def read(name):
  text=(ROOT/name).read_text(encoding='utf8');originals[name]=text;return text
 e=read('native_entry_skills.py')
 old="if open_routine not in(3,0x21,0x101)or default_routine!=0x101 or type(strike)is not int or not 0<=strike<=6:raise ValueError('Unproved entry phase routine/strike')"
 new="from native_career_sequence import valid_stage_routines\n                if not valid_stage_routines(plan,s,open_routine,default_routine,strike):raise ValueError('Unproved entry phase routine/strike')"
 if old in e:e=once(e,old,new)
 elif 'normal=bool(source and'in e:
  begin=e.index("                source=plan.get('_career_sequence')");end=e.index("\n                s['open']=",begin)
  e=e[:begin]+'                '+new+e[end:]
 if 'from native_career_sequence import encode_legacy_motion'not in e:
  e=once(e,"            binding,reply=self.authority('commit',plan)",
   "            from native_career_sequence import encode_legacy_motion\n            plan=encode_legacy_motion(self,plan,getattr(self,'_description_movement_owner',None))\n            binding,reply=self.authority('commit',plan)")
 if "p['next_at']=max(p['end'],now+FALLBACK_HOLD)"in e:
  e=once(e,"p['next_at']=max(p['end'],now+FALLBACK_HOLD)","p['next_at']=max(p['end'],now+(description_minimum_gap(s,FALLBACK_HOLD)if '_career_sequence'in plan else FALLBACK_HOLD))")
  e=once(e,"        p=self.pending;plan=p['plan'];now=self.clock()","        p=self.pending;plan=p['plan'];now=self.clock()\n        from native_career_sequence import minimum_gap as description_minimum_gap")
 if "self.issued[raw]['career_sequence']"not in e:
  e=once(e,"        self.issued[raw]['event_modifiers']=s.get('event_modifiers')","        self.issued[raw]['event_modifiers']=s.get('event_modifiers')\n        from native_career_sequence import phase_annotation\n        self.issued[raw]['career_sequence']=phase_annotation(plan,ordinal)")
 if 'expired.extend(revoke('not in e and 'expired.extend(revoke_bound('not in e:
  e=once(e,"        expired=list(getattr(self,'_bianfu_cleanup',[]));self._bianfu_cleanup=[]","        expired=list(getattr(self,'_bianfu_cleanup',[]));self._bianfu_cleanup=[]\n        from native_career_sequence import revoke_bound\n        expired.extend(revoke_bound(self,expired_only=True))")
 changed['native_entry_skills.py']=e
 for name in('native_entry_runtime.py','native_entry_world.py'):
  s=read(name)
  if "row=e.stage_row(key[0],phase['skill']);"in s:
   s=once(s,"row=e.stage_row(key[0],phase['skill']);","from native_career_sequence import resolve_phase_row\n    row=resolve_phase_row(e,phase,context);")
  if 'native_career_cast_bridge import prepare_commit'in s:
   changed[name]=s;continue # Parent's existing bridge owns validate/install.
  lines=[]
  for line in s.splitlines():
   indent=line[:len(line)-len(line.lstrip())]
   if 'mp,cd,recast=charge_metadata(e,proposal,mp,cd);'in line:
    left,right=line.split('mp,cd,recast=charge_metadata(e,proposal,mp,cd);',1)
    lines.extend([left+'mp,cd,recast=charge_metadata(e,proposal,mp,cd)',
      indent+'from native_career_sequence import charge_metadata as description_charge_metadata',
      indent+'mp,cd,description_recast=description_charge_metadata(e,proposal,mp,cd)',
      indent+'recast=recast or description_recast;'+right]);continue
   if line.strip()=="validate_bianfu(e,proposal,context['powers'])":
    lines.extend([indent+'from native_career_sequence import validate as validate_description_sequence',
                  indent+'validate_description_sequence(e,proposal,context)'])
   lines.append(line)
   if line.strip()=="committed_bianfu(e,proposal,context['powers'])":
    lines.extend([indent+'from native_career_sequence import committed as committed_description_sequence',
       indent+"proposal['packets'].extend(committed_description_sequence(e,proposal,merge_state=True))"])
  changed[name]='\n'.join(lines)+'\n'
 d=read('native_dungeon_runtime.py')
 if 'from native_career_sequence import allows_recast'not in d:
  d=once(d,"        owned_recast=allows_recast(entry,scope,req['spell_id'])","        from native_career_sequence import allows_recast as allows_description_recast\n        owned_recast=allows_recast(entry,scope,req['spell_id'])or allows_description_recast(entry,scope,req['spell_id'])")
 changed['native_dungeon_runtime.py']=d
 g=read('native_gameplay.py')
 if '_career_cast_owner'not in e:
  g=once(g,"        if self.entry_skills and self.entry_skills.handles(spell):","        if self.entry_skills and self.entry_skills.handles(spell):\n            if self.profile.get('_description_semantics_enabled')is True:self.entry_skills._description_movement_owner=self.movement")
 changed['native_gameplay.py']=g
 l=read('native_career_lifecycle.py')
 if 'revoke_sequence('not in l and 'revoke_bound('not in l:
  l=once(l,"    controller.state=state","    from native_career_sequence import revoke_bound\n    packets.extend(revoke_bound(controller))\n    controller.state=state")
 changed['native_career_lifecycle.py']=l
 out=''.join(''.join(difflib.unified_diff(originals[n].splitlines(True),s.splitlines(True),fromfile='a/'+n,tofile='b/'+n))for n,s in changed.items())
 dest=Path(__file__).with_name('career_sequence_integration_hunks.patch');dest.write_text(out,encoding='utf8')
 print(json.dumps(dict(path=str(dest),source_sha256={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest()for n in originals},
                 patch_sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),applied=False),ensure_ascii=False))
if __name__=='__main__':main()
