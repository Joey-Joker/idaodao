"""Actual learned-score solo playback rules, separate from free input frames.

Completion timing is the approved local solo policy. Song costs, notes, times,
proficiency increments/caps and cooldowns come from the shipped 17-song table.
This module never treats a tooltip as a Buff formula or grants unlearned music.
"""
import copy,math,hashlib
from pathlib import Path
import identity_performance as performance
import identity_performance_protocol as wire
import identity_music_resources as native_resources
POLICY='offline-original-score-solo-completion-v1'
SYLLABLE_ENUM={'MST_GONG':0,'MST_SHANG':1,'MST_JUE':2,'MST_ZHI':3,
 'MST_YU':4,'MST_JIA':5,'MST_LIA':6}

class MusicRuleError(ValueError):pass

def source_sha():
 source=performance.catalog()['source'];current=hashlib.sha256(Path(source['file']).read_bytes()).hexdigest()
 if current!=source['sha256']:raise MusicRuleError('original music source changed')
 return current

def _integer(v,lo=0,hi=2**31):
 if type(v)is not int or not lo<=v<hi:raise MusicRuleError('music integer bounds')
 return v

def prelude_masks(song):
 """Native24C4D30..3F emits1<<(normal key ID-1), not note enum bytes."""
 phrases=song['prelude'];out=[]
 for phrase in phrases:
  if not phrase:raise MusicRuleError('empty original music phrase')
  mask=0
  for name in phrase:
   if name not in SYLLABLE_ENUM:raise MusicRuleError('unknown original music note')
   mask|=1<<SYLLABLE_ENUM[name]
  out.append(mask)
 if not 0<len(out)<=16:raise MusicRuleError('original music prelude bounds')
 return bytes(out)

def _rows(context,rows):
 original=performance.owned_music(context['core'],rows)['rows']
 if original!=rows:raise MusicRuleError('music learned progress must first be reconciled')
 if any(r['proficiency']>int(performance.original_song(r['id'])['Max_proficiency'])for r in rows):raise MusicRuleError('music proficiency exceeds original maximum')
 return copy.deepcopy(original)

def _solo(context):
 scope,instrument,ability,_=performance._context(context)
 members=context.get('party_members',[])
 if type(members)is not list or len(members)>1 or any(type(v)is not int or v!=scope['actor']for v in members):raise MusicRuleError('offline music solo party required')
 return scope,instrument,ability

def select_song(context,rows,command,now):
 scope,instrument,ability=_solo(context);rows=_rows(context,rows);_integer(now)
 eligible={r['id']:r for r in rows};action=command.get('action')
 if action=='music_play':
  sid=_integer(command.get('music_id'),1);progress=eligible.get(sid)
  if progress is None:raise MusicRuleError('music score not actually learned')
  song=performance.original_song(sid)
  if progress['proficiency']<int(song['Max_proficiency']):raise MusicRuleError('original automatic play proficiency gate')
 elif action=='music_prelude':
  count=command.get('count');inputs=command.get('inputs')
  if type(count)is not int or not 1<=count<=16 or not isinstance(inputs,bytes)or len(inputs)!=16:raise MusicRuleError('original music prelude length')
  played=inputs[:count]
  # Fixed16 native scratch array may contain uninitialized trailing bytes;
  # only the original bCount inputs participate in score matching.
  matches=[sid for sid in eligible if prelude_masks(performance.original_song(sid))==played]
  matches=[sid for sid in matches if int(performance.original_song(sid)['Qin_num'if instrument==1 else'Xiao_num'])==1]
  if len(matches)!=1:raise MusicRuleError('prelude must uniquely match an actually learned original score')
  sid=matches[0];song=performance.original_song(sid);progress=eligible[sid]
 else:raise MusicRuleError('not original music score request')
 if int(song['Qin_num'if instrument==1 else'Xiao_num'])!=1 or int(song['Qin_num'])+int(song['Xiao_num'])!=1:raise MusicRuleError('original score requires another instrument or ensemble')
 if int(song['Quyi_cost'])!=0:raise MusicRuleError('original music cost domain not restored')
 if progress['next_play_time']and now<=progress['next_play_time']:raise MusicRuleError('original music cooldown')
 duration=int(song['Rhythm_time']);cd=int(song['Cd_sec'])
 if not 0<duration<=3600 or cd<0:raise MusicRuleError('original music timing bounds')
 native_resources.verify_song(sid,song)
 return {'scope':scope,'instrument':instrument,'song':song,'row':progress,
         'duration_sec':duration,'cooldown_sec':cd,'policy':POLICY}

def quote_start(context,rows,command,now):
 selected=select_song(context,rows,command,now);after=copy.deepcopy(rows);song=selected['song'];sid=int(song['ID'])
 row=next(r for r in after if r['id']==sid);row['last_played_time']=now
 row['next_play_time']=now+selected['cooldown_sec']if selected['cooldown_sec']else 0
 wire.sync_music(row)
 source=source_sha()
 return {**selected,'expected_rows':copy.deepcopy(rows),'rows_after':after,
         'song_source_sha256':source,'started_at':now,
         'runtime_source_sha256':native_resources.source_sha(),'runtime_equivalence_verified':True,
         'packets':[wire.group_sync(selected['scope']['actor'],sid,[(selected['instrument'],selected['scope']['actor'])]),
                    wire.play_result(selected['scope']['actor'],sid,selected['scope']['actor']),wire.sync_music(row)],
         'vitality_cost':0,'costs':{},'grants':[],
         'buff_id':int(song['Rhythm_buff']),'buff_is_applied':False,
         'driver_classification':'driver_skill_event_filter_only','benefit_support':'unrecovered_effect_definitions',
         'original_server_completion_formula_recovered':False}

def quote_complete(context,rows,start,now,elapsed_sec):
 """Completion awards once only when caller atomically consumes its session.

Elapsed monotonic duration is coordinator-owned, never a client completion flag.
The caller performs CAS against expected_rows and marks its unique session
receipt in the same durable transaction. Cancellation never calls this method.
"""
 _integer(now);scope,instrument,ability=_solo(context);after=_rows(context,rows)
 if scope!=start['scope']or instrument!=start['instrument']:raise MusicRuleError('music playback context changed')
 if source_sha()!=start['song_source_sha256']:raise MusicRuleError('original music source changed')
 if native_resources.source_sha()!=start['runtime_source_sha256']:raise MusicRuleError('original runtime music source changed')
 if rows!=start['rows_after']:raise MusicRuleError('music progress changed while playing')
 if not isinstance(elapsed_sec,(int,float))or isinstance(elapsed_sec,bool)or not math.isfinite(elapsed_sec)or elapsed_sec<start['duration_sec']:raise MusicRuleError('music not completed')
 if now<start['started_at']:raise MusicRuleError('music completion clock reversed')
 sid=int(start['song']['ID']);original=performance.original_song(sid)
 if original!=start['song']or sid not in ability['music_ids']:raise MusicRuleError('original music score ownership changed')
 row=next(r for r in after if r['id']==sid);gain=int(original['Add_proficiency']);maximum=int(original['Max_proficiency'])
 if not 0<=gain<=maximum:raise MusicRuleError('original music proficiency bounds')
 row['proficiency']=min(maximum,row['proficiency']+gain)
 return {'expected_rows':copy.deepcopy(rows),'rows_after':after,'policy':POLICY,
  'packets':[wire.sync_music(row)],'proficiency_gain':row['proficiency']-next(r['proficiency']for r in rows if r['id']==sid),
  'original_server_completion_formula_recovered':False,'costs':{},'grants':[]}
