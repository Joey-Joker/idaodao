from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from build_create_role_probe import records_from_file
from deco_protocol import decode_deco_sync
from career_profiles import load_profiles
for mid,direction,packet in records_from_file(ROOT/'player_speed_candidate.dat'):
    if mid==0x1b8:print('candidate_deco',direction,decode_deco_sync(packet))
for career,profile in load_profiles(130).items():
    print('profile_deco_keys',career,[k for k in profile if 'deco' in k.lower()])
