"""Explicit offline level change; uses the same ownership lock as the game."""
import argparse,json,os,time,uuid
from pathlib import Path
from career_profiles import load_profiles
from native_role_store import load_roles,save_roles
from offline_owner_lock import offline_lock

HERE=Path(__file__).resolve().parent

def change_level(root,actor,level):
    profile_map=load_profiles(level)
    root=Path(root)
    with offline_lock(root) as free:
        if not free:raise ValueError('Exit the owned game before changing a saved level')
        path=root/'offline_roles.json';roles=load_roles(path)
        role=next((r for r in roles or [] if r['actor_id']==actor),None)
        if role is None:raise ValueError('Character not found')
        profile=profile_map[role['career']];previous=role['level']
        if previous!=level:
            folder=root/'progression_backups';folder.mkdir(exist_ok=True)
            backup=folder/f'roles_{int(time.time())}_{uuid.uuid4().hex}.json'
            with backup.open('xb') as stream:
                stream.write(path.read_bytes());stream.flush();os.fsync(stream.fileno())
            proposed=[dict(r,level=level) if r['actor_id']==actor else r for r in roles]
            save_roles(path,proposed)
        return dict(actor=str(actor),name=role['name'],career=profile['name'],previous_level=previous,level=level,
                    maxima={'hp':profile['powers'][0],'mp':profile['powers'][1],'dingli':profile['powers'][3]},
                    state_alignment='HP/MP proportions align atomically on next native role activation; other state is preserved')

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--actor',type=int,required=True)
    parser.add_argument('--level',type=int,required=True);args=parser.parse_args()
    print(json.dumps(change_level(HERE,args.actor,args.level),ensure_ascii=False))

if __name__=='__main__':main()
