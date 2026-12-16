"""Assemble only the reviewed helper; never copies any shared runtime source."""
from pathlib import Path
CORE=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
def body(path):
    text=path.read_text(encoding='utf8');return text.split('"""',2)[2].lstrip()
def main():
    hit=body(HERE/'wudu_chuanfeng_hit_candidate.py')
    hit=hit.replace("Path(__file__).resolve().parents[1]/'advanced_skills/runtime_skills.json'", "Path(__file__).resolve().parent/'static/advanced_skills/runtime_skills.json'")
    fast=body(HERE/'wudu_chuanfeng_candidate.py');fast=fast[fast.index('BEHAVIORS='):]
    owner=body(HERE/'chuanfeng_owner_candidate.py');owner=owner[owner.index('def entry_effect'):]
    owner=owner.replace("    receipt=context.get('_chuanfeng_phase_receipt')", "    if not eligible(e,root):return\n    receipt=context.get('_chuanfeng_phase_receipt')")
    owner=owner.replace('    if e is None:return None','    if not eligible(e,root):return None')
    doc='"""User-confirmed offline Chuanfeng on eight original attack roots.\n\nOriginal171084/three seconds/cost consumer/four quick behaviors are retained.\nThe missing melee classification follows the human correction; it is not a\nrecovered official server classifier. Only trusted committed-hit owners may\ninstall proposed scene ledgers. No Store writer, resource grant, timer, input\nor packet sender is introduced. Entry serial allocation remains monotonic.\n"""\n'
    eligible="\ndef eligible(e,root):\n    return bool(e is not None and e.profile.get('id')==5 and PASSIVE in e.profile.get('skills',()) and root in ROOTS)\n\n"
    text=doc+hit+'\nfrom native_shared_buff_resources import definition\n\n'+fast+eligible+owner
    if 'static.combat' in text:raise ValueError('Candidate dependency in production helper')
    compile(text,'native_wudu_chuanfeng.py','exec')
    path=CORE/'native_wudu_chuanfeng.py';path.write_text(text,encoding='utf8');print(path)
if __name__=='__main__':main()
