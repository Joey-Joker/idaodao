"""Generate an isolated adapter candidate; never replaces production sources."""
from pathlib import Path
import hashlib

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]

def build():
    source=(CORE/'native_entry_world.py').read_text(encoding='utf8')
    if 'from native_wudu_xp_area import handles as xp_area,quote_phase' in source:
        # The reviewed candidate has been merged. Historical candidate tests
        # now read the production implementation without rewriting any file.
        return CORE/'native_entry_world.py',hashlib.sha256(source.encode()).hexdigest()
    text=source
    def change(old,new):
        nonlocal text
        if text.count(old)!=1:raise ValueError('Candidate source anchor changed: '+old[:80])
        text=text.replace(old,new,1)
    change("    mob=w.state['mobs'].get(target)if target else None", "    from static.combat.wudu_xp_area_candidate import handles as xp_area\n    if xp_area(e,request.get('spell')):target=0\n    mob=w.state['mobs'].get(target)if target else None")
    change("    newstate=None;quote=None;feedback=[base_packet]\n    if reason is None and context['target']and damaging(row):", "    newstate=None;quote=None;area_quotes=None;feedback=[base_packet]\n    from static.combat.wudu_xp_area_candidate import handles as xp_area,quote_phase\n    if reason is None and xp_area(e,key[0]):\n        try:newstate,area_quotes,feedback=quote_phase(w,e,cast,row,context,receipt,base_packet)\n        except (ValueError,DamageRejected,WorldCombatRejected)as exc:reason=str(exc);newstate=None;area_quotes=None;feedback=[base_packet]\n    elif reason is None and context['target']and damaging(row):")
    change("    if quote:\n        w._install_hit", "    if area_quotes is not None:\n        w._install_hit(newstate,area_quotes,key,cast,accepted_identity(packet))\n        cast['hit']=bool(phase['last'])\n    elif quote:\n        w._install_hit")
    out=HERE/'native_entry_world_wudu_candidate.py'
    out.write_text(text,encoding='utf8')
    return out,hashlib.sha256(source.encode()).hexdigest()

if __name__=='__main__':print(build())
