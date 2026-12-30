"""Actual owned Music rows and driver-only Buff classification, never stat prose."""
import copy,json,hashlib,struct
from pathlib import Path
from functools import lru_cache
ROOT=Path(__file__).resolve().parent
PATH=ROOT/'static/identity/music_runtime_resources.json'

@lru_cache(maxsize=1)
def _load():
 raw=PATH.read_bytes();data=json.loads(raw)
 if data.get('schema')!='original-music-runtime-driver-audit-v1':raise ValueError('original runtime music audit missing')
 if set(data['songs'])!={str(i)for i in range(1,18)}or set(data['drivers'])!={str(i)for i in range(340001,340016)}:raise ValueError('original music resource domains')
 source=data['source'];capture_raw=(ROOT/source['file']).read_bytes()
 if hashlib.sha256(capture_raw).hexdigest()!=source['sha256']:raise ValueError('original music capture SHA changed')
 capture=json.loads(capture_raw)
 if capture['read_only']is not True or capture['method']!='ReadProcessMemory'or capture['session']!=source['session']or capture['exe_sha256']!=source['exe_sha256']:raise ValueError('original music capture provenance changed')
 actual={r['id']:r for r in capture['snapshot']['music']['music_rows']}
 buff_actual={r['id']:r for r in capture['snapshot']['music']['buff_rows']}
 for key,row in data['songs'].items():
  raw_row=bytes.fromhex(row['raw']);sid=int(key)
  if(len(raw_row)!=0xc8 or struct.unpack_from('<I',raw_row,0x20)[0]!=sid or
     hashlib.sha256(raw_row).hexdigest()!=row['raw_sha256']or actual[sid]['raw']!=row['raw']):raise ValueError('original music raw/source mismatch')
  fields={name:struct.unpack_from('<i',raw_row,offset)[0]for name,offset in
   {'Rhythm_buff':0x54,'Rhythm_partner_buff':0x58,'Qin_num':0x5c,'Xiao_num':0x60,
    'Max_proficiency':0x64,'Add_proficiency':0x68,'Cd_sec':0x6c,'Quyi_cost':0x70}.items()}
  fields['Rhythm_time']=struct.unpack_from('<f',raw_row,0x50)[0]
  if row['fields']!=fields or row['prelude_enums']!=actual[sid]['prelude_enums']:raise ValueError('original music derived fields disagree with raw capture')
  if row['runtime_equivalence_verified']is not True:raise ValueError('music equivalence not verified')
 for key,row in data['drivers'].items():
  raw_row=bytes.fromhex(row['raw']);bid=int(key)
  if(len(raw_row)!=0xc0 or struct.unpack_from('<I',raw_row)[0]!=bid or hashlib.sha256(raw_row).hexdigest()!=row['raw_sha256']or
     buff_actual[bid]['raw']!=row['raw']or row['classification']!='driver_skill_event_filter_only'or row['benefit_stat_source']is not None):raise ValueError('original music driver cannot be a benefit source')
 if data['status']['original_gain_formula_recovered']is not False or data['status']['driver_buff_is_stat_buff']is not False:raise ValueError('unrecovered music gain cannot be claimed')
 return data,hashlib.sha256(raw).hexdigest()

def source_sha():
 """Check the actual immutable capture and normalized audit, not cache alone."""
 data,sha=_load()
 if hashlib.sha256(PATH.read_bytes()).hexdigest()!=sha:raise ValueError('original music audit changed')
 source=data['source']
 if hashlib.sha256((ROOT/source['file']).read_bytes()).hexdigest()!=source['sha256']:raise ValueError('original music capture changed')
 return hashlib.sha256((sha+source['sha256']).encode()).hexdigest()

def verify_song(song_id,original):
 source_sha();data,_=_load();row=data['songs'].get(str(song_id))
 if row is None:raise ValueError('song absent from actual owned music table')
 for key,value in row['fields'].items():
  if float(original.get(key,'0'))!=value:raise ValueError('original/runtime music field mismatch')
 notes={'MST_GONG':0,'MST_SHANG':1,'MST_JUE':2,'MST_ZHI':3,'MST_YU':4,'MST_JIA':5,'MST_LIA':6}
 if [[notes[n]for n in phrase]for phrase in original['prelude']]!=row['prelude_enums']:raise ValueError('original/runtime music prelude mismatch')
 return copy.deepcopy(row)

def catalog():source_sha();return copy.deepcopy(_load()[0])
