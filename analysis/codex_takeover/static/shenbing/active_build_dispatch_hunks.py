"""Prepare reviewable exact production hunks; never edit shared modules."""
from pathlib import Path
import ast,difflib,hashlib,json
CORE=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent


def replace_once(text,old,new):
    already=text.count(new)
    if already==1:return text
    if already>1:raise ValueError('Integration hunk already duplicated: '+new[:100])
    if text.count(old)!=1:raise ValueError('Integration source anchor missing/ambiguous: '+old[:100])
    return text.replace(old,new,1)


def proposed_sources(sources=None):
    """Compose over caller's already-staged sources; never replace their hunks.

    Mapping values are UTF-8-decoded source strings. Missing paths use current
    production text. A complete already-applied hunk is retained exactly once;
    otherwise each exact insertion requires one unambiguous original anchor.
    """
    if sources is not None and type(sources)is not dict:raise ValueError('Staged source mapping required')
    sources={}if sources is None else sources
    def read(name):
        value=sources[name]if name in sources else(CORE/name).read_text(encoding='utf8')
        if type(value)is not str:raise ValueError('Decoded staged source required: '+name)
        return value
    results={}
    name='native_entry_motion.py';old=read(name);new=old
    new=replace_once(new,'def prepare(r,packet,phase,context):\n',
        'def prepare(r,packet,phase,context):\n    from native_shenbing_active_dispatch import prepare as prepare_shenbing\n'
        '    shenbing=prepare_shenbing(r,packet,phase,context)\n    if shenbing is not None:return shenbing\n')
    new=replace_once(new,'def committed(r,phase,result):\n',
        'def committed(r,phase,result,*,accepted=True):\n    from native_shenbing_active_dispatch import committed as committed_shenbing\n'
        '    if committed_shenbing(r,phase,result,accepted=accepted):return\n')
    new=replace_once(new,'    pending=jobs(r);packets=poll_landing(r);e=controller(r)\n',
        '    pending=jobs(r);packets=poll_landing(r);e=controller(r)\n'
        '    from native_shenbing_active_dispatch import poll as poll_shenbing\n    packets.extend(poll_shenbing(r))\n')
    results[name]=(old,new)
    for name,owner,world in(('native_entry_runtime.py','r',False),('native_entry_world.py','w',True)):
        old=read(name);new=old
        anchor='    base_packet=motion'if world else'    visual=motion'
        new=replace_once(new,anchor,
            "    if motion and motion.get('shenbing_context') is not None:context=motion['shenbing_context']\n"+anchor)
        anchor='    committed(w,phase,motion)'if world else'    if motion:committed_motion(r,phase,motion)'
        new=replace_once(new,anchor,anchor[:-1]+',accepted=reason is None)')
        anchor="    if context['scope']!=proposal['scope']:raise ValueError('Entry public scope changed before commit')\n"if world else"    if context['scope']!=proposal['scope']:raise ValueError('Entry scope changed before commit')\n"
        new=replace_once(new,anchor,anchor+
            '    from native_shenbing_active_dispatch import charge_prepare as prepare_shenbing_charge,charge_committed as committed_shenbing_charge\n'
            f'    shenbing_charge=prepare_shenbing_charge({owner},proposal,context)\n')
        anchor='    return scope,packets\n'if world else'    return dict(scope),packets\n'
        new=replace_once(new,anchor,
            f"    return {'scope'if world else'dict(scope)'},committed_shenbing_charge({owner},proposal,shenbing_charge,packets)\n")
        results[name]=(old,new)
    name='native_entry_skills.py';old=read(name);new=old
    anchor='    def plan(self,spell,flow,direction,context):\n'
    new=replace_once(new,anchor,anchor+
        '        from native_shenbing_active import before_plan as before_shenbing_plan\n'
        '        context=before_shenbing_plan(self,spell,context,air_motion_supported=True)\n')
    new=replace_once(new,'        return plan\n',
        '        from native_shenbing_active import prepare_plan as prepare_shenbing_plan\n'
        '        return prepare_shenbing_plan(self,plan,context)\n')
    anchor="            common_motion_operations=self.phase_motion(plan,s['skill'],ordinal))\n"
    new=replace_once(new,anchor,anchor+
        '        from native_shenbing_active import phase_annotation as shenbing_phase_annotation\n'
        "        self.issued[raw]['shenbing_active']=shenbing_phase_annotation(s)\n")
    anchor="            or tuple(p.get('deco_ids',()))!=tuple(self.profile.get('deco_ids',()))):\n"
    new=replace_once(new,anchor,
        "            or p.get('_shenbing_active')!=self.profile.get('_shenbing_active')\n"+anchor)
    results[name]=(old,new)
    for name,(_,new)in results.items():ast.parse(new,filename=name)
    return results


def build():
    results=proposed_sources();patch=[];guards=[]
    for name,(old,new)in results.items():
        patch.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile=name,tofile=name))
        guards.append(dict(path=name,raw_sha256=hashlib.sha256((CORE/name).read_bytes()).hexdigest(),
            decoded_lf_sha256=hashlib.sha256(old.encode()).hexdigest(),proposed_lf_sha256=hashlib.sha256(new.encode()).hexdigest()))
    (HERE/'active_dispatch_hunks.patch').write_text(''.join(patch),encoding='utf8')
    (HERE/'active_dispatch_hunks_guard.json').write_text(json.dumps(dict(schema='reviewable-shenbing-dispatch-hunks-v1',shared_files_written=False,
        requires=['Entry before_plan/prepare_plan/phase_annotation','Current learned-root active profile projection and attach_active'],sources=guards),indent=2)+'\n',encoding='utf8')
    return guards


if __name__=='__main__':print(json.dumps(build(),indent=2))
