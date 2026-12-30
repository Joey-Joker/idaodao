"""Create an isolated Common-roll motion adapter; never edits production."""
from pathlib import Path
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
def build():
    text=(CORE/'native_entry_motion.py').read_text(encoding='utf8')
    if "elif phase['root']in ROLLS:reply=append_events" in text:
        return CORE/'native_entry_motion.py'
    changes={
        "            else:reply=build(packet,points,job['direction'],job['behavior'])":
        "            elif phase['root']in ROLLS:reply=append_events(packet,[build_move_event(points,job['direction'])])\n            else:reply=build(packet,points,job['direction'],job['behavior'])",
        "        points=[];reply=packet if geometry else build(packet,[],job['direction'],job['behavior'])":
        "        points=[];reply=packet if geometry or phase['root']in ROLLS else build(packet,[],job['direction'],job['behavior'])"}
    for old,new in changes.items():
        if text.count(old)!=1:raise ValueError('Motion source anchor changed')
        text=text.replace(old,new,1)
    path=HERE/'native_entry_motion_roll_candidate.py';path.write_text(text,encoding='utf8');return path
if __name__=='__main__':print(build())
