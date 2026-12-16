"""Derive original music permission sources; never create a playable save."""
from pathlib import Path
import sys,json,hashlib
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))
from identity_catalog import IdentityCatalog
import identity_performance as performance
import identity_tools
def main():
 c=IdentityCatalog();paths=[Path(performance.catalog()['source']['file']),identity_tools.PATH]
 for pattern in('Anonymous.IdentityTalentTable_*','Data.Table.IdentityTable.JHCareerTable_*'):
  choices=list(c.base.glob(pattern))
  if len(choices)!=1:raise ValueError('original music permission source ambiguous')
  paths.extend(choices)
 songs=performance.catalog()['songs'];permissions=[];instruments=[]
 for key,row in sorted(c.talents.items()):
  if key[0]not in(1,2):continue
  for effect in c.effects(row):
   if effect['type']=='ITE_LEARN_MUSIC':
    sid=effect['param1'];permissions.append(dict(identity_id=key[0],talent_id=key[1],talent_level=key[2],
      song_id=sid,song_name=songs[sid]['Name'],original_talent=row))
   elif effect['type']=='ITE_ADD_ITEM'and effect.get('param1')in(4023001,4024001):
    tid=effect['param1'];r=identity_tools.row(tid)
    instruments.append(dict(identity_id=key[0],talent_id=key[1],talent_level=key[2],item_id=tid,
      native_verified=True,raw_sha256=r['raw_sha256'],original_equipment=r['equipment']))
 output={'schema':'original-learned-music-permissions-v1','sources':[dict(file=str(p.relative_to(CORE)),sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in paths],
  'runtime_music_table_equivalence_verified':False,'permissions':permissions,'instruments':instruments,
  'table_songs_without_proven_learning_source':sorted(set(songs)-{r['song_id']for r in permissions}),
  'initial_paid_talent_paths':{'1':[80,1,3],'2':[70,11,12]},
  'authority':'Actually selected identity_state2 and persisted original talent key; no table-wide unlock',
  'flow':'original core learn transaction -> capability projection -> owned_music row ->4FAB; normal prelude4FA9 -> full duration ->4FAC',
  'buff_effects':'Not granted from descriptions; actual Buff/stat/lifetime evidence pending'}
 (HERE/'music_learned_sources.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf8')
 print('permissions',len(permissions),'instruments',len(instruments),'unproved',output['table_songs_without_proven_learning_source'])
if __name__=='__main__':main()
