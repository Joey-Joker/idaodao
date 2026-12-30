"""Build a reviewable next-batch source overlay without editing live sources.

Every replacement requires one exact occurrence. Test loader executes overlays
with their real source directory for read-only resources,never starts a game.
"""
from pathlib import Path
import hashlib,json

ROOT=Path(__file__).resolve().parents[2]
STAGE=Path(__file__).resolve().parent/'next_runtime'


def patches():
    return {
        'native_purchase_store.py':[
            ("SCHEMA='tianya-offline-purchases';VERSION=21;", "SCHEMA='tianya-offline-purchases';VERSION=22;"),
            ('from native_shenbing_advanced_qls import validate_runtime',
             'from native_shenbing_combat_runtime import validate_runtime'),
        ],
        'native_dungeon_runtime.py':[
            ('proposed=copy.deepcopy(self.store.state);proposed.powers[0]=tuple(plan[\'new_hp\'])',
             "proposed=god.replace_state(self.store.state,incoming)if god else copy.deepcopy(self.store.state);proposed.powers[0]=tuple(plan['new_hp'])"),
        ],
        'native_dungeon_damage.py':[
            ("node=_raw_node(row)\n            if node is None:continue",
             "from native_shenbing_entry import damage_row_overlay\n            node=_raw_node(damage_row_overlay(profile,row))\n            if node is None:continue"),
        ],
        'career_session.py':[
            ('self.role,self.uid=role,uid\n            from native_identity',
             'self.role,self.uid=role,uid\n            from native_shenbing_combat import bind as bind_shenbing_combat\n            from native_shenbing_passive_entry import bind as bind_shenbing_passives\n            bind_shenbing_combat(self)\n            bind_shenbing_passives(self.active[0].entry_skills,self.active[2].store,session_nonce=self.session_nonce)\n            from native_identity'),
        ],
        'native_growth_profile.py':[
            ("from native_shenbing_entry import profile_decorators\n    return profile_decorators(fusion_profile(learned,progress.get('fusion',{})),weapon)",
             "from native_shenbing_entry import profile_decorators\n    from native_shenbing_active import project as project_shenbing_active\n    return project_shenbing_active(profile_decorators(fusion_profile(learned,progress.get('fusion',{})),weapon),weapon)"),
        ],
        'native_entry_skills.py':[
            ("attach_bianfu(self)\n        self.entries=frozenset",
             "attach_bianfu(self)\n        from native_shenbing_entry import attach_active\n        attach_active(self)\n        self.entries=frozenset"),
            ("return runtime_row_overlay(self.profile,out,current)",
             "from native_shenbing_entry import row_overlay\n        return row_overlay(self.profile,runtime_row_overlay(self.profile,out,current))"),
            ("if len(set(overrides))>1:raise ValueError('Original mutually active behavior overrides')",
             "if len(set(overrides))>1:\n                from native_shenbing_advanced import entry_behavior_override\n                overrides=[entry_behavior_override(row,overrides)]"),
            ("meta=self.data['entries'][spell];packets=[]\n        from native_basic_attacks",
             "meta=self.data['entries'][spell];packets=[]\n        god_passives=getattr(self,'shenbing_passive_entry',None)\n        if god_passives is not None:\n            state,removed=god_passives.black_state(state,context['scope']);packets.extend(removed)\n        from native_basic_attacks"),
        ],
        'native_common_skills.py':[
            ("cooked=[];categories=event['words'][11:15]",
             "from native_shenbing_advanced import entry_categories\n    cooked=[];categories=entry_categories(event,fixed=True);all_categories=entry_categories(event)"),
            ("elif v[0]=='Category':value=int(v[1])in categories",
             "elif v[0]=='Category':value=int(v[1])in all_categories"),
        ],
        'native_entry_world.py':[
            ("    from native_wudu_xp_area import handles as xp_area,quote_phase",
             "    from native_wudu_xp_area import handles as xp_area,quote_phase\n    from native_shenbing_penetration_runtime import handles as penetration_handles,quote_phase as penetration_phase"),
            ("    packets=[build_unit_powers(e.actor,powers=changed)]if changed else[]",
             "    from native_shenbing_passive_entry import prepare as rose_prepare,validate_before_store as rose_validate,committed as rose_committed\n    rose=rose_prepare(e,proposal,context,w.store,proposed,changed)\n    if rose is not None:proposed,changed=rose.after_state,rose.changes\n    packets=[build_unit_powers(e.actor,powers=changed)]if changed else[]"),
            ("    if 'bianfu_transition'in proposal or any(i in(0,1,4)for i in changed):w.store._commit(proposed)",
             "    rose_validate(e,rose,proposal,context)\n    if rose is not None or 'bianfu_transition'in proposal or any(i in(0,1,4)for i in changed):w.store._commit(proposed)\n    rose_committed(e,rose)"),
            ("    elif reason is None and context['target']and damaging(row):",
             "    elif reason is None and penetration_handles(e,key[0]):\n        try:newstate,area_quotes,feedback=penetration_phase(w,e,cast,row,context,receipt,base_packet)\n        except (ValueError,DamageRejected,WorldCombatRejected)as exc:reason=str(exc);newstate=None;area_quotes=None;feedback=[base_packet]\n    elif reason is None and context['target']and damaging(row):"),
        ],
        'native_entry_runtime.py':[
            ("    packets=[build_unit_powers(r.mall.actor,powers=changes)]if changes else[]",
             "    from native_shenbing_passive_entry import prepare as rose_prepare,validate_before_store as rose_validate,committed as rose_committed\n    rose=rose_prepare(e,proposal,context,r.store,proposed,changes)\n    if rose is not None:proposed,changes=rose.after_state,rose.changes\n    packets=[build_unit_powers(r.mall.actor,powers=changes)]if changes else[]"),
            ("        if private or 'bianfu_transition'in proposal or any(index in(0,1,4)for index in changes):r._commit(proposed)",
             "        rose_validate(e,rose,proposal,context)\n        if rose is not None or private or 'bianfu_transition'in proposal or any(index in(0,1,4)for index in changes):r._commit(proposed)\n        rose_committed(e,rose)"),
        ],
    }


def build():
    STAGE.mkdir(exist_ok=True)
    report=dict(schema='offline-shenbing-staged-source-review-v1',production_changed=False,files={})
    for name,changes in patches().items():
        before=(ROOT/name).read_bytes();source=before.decode('utf8')
        for old,new in changes:
            if source.count(new)==1:continue
            if source.count(old)!=1:raise ValueError('Staged exact hunk mismatch: '+name+' '+old[:80])
            source=source.replace(old,new,1)
        compile(source,str(ROOT/name),'exec')
        after=source.encode('utf8');(STAGE/name).write_bytes(after)
        report['files'][name]=dict(base_sha256=hashlib.sha256(before).hexdigest(),
            staged_sha256=hashlib.sha256(after).hexdigest(),hunks=len(changes))
    from static.shenbing.active_build_dispatch_hunks import proposed_sources
    sources={name:(STAGE/name).read_text(encoding='utf8')for name in report['files']}
    for name,(_,source)in proposed_sources(sources=sources).items():
        before=(ROOT/name).read_bytes();after=source.encode('utf8')
        (STAGE/name).write_bytes(after)
        report['files'][name]=dict(base_sha256=hashlib.sha256(before).hexdigest(),
            staged_sha256=hashlib.sha256(after).hexdigest(),hunks='composed_with_active_dispatch')
    (STAGE/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    return report


def load_for_tests(names=None):
    """Explicit test-only overlay;preserve original __file__ resource paths."""
    import types,sys,importlib
    report=build();names=names or tuple(report['files'])
    for name in names:
        path=STAGE/name;module_name=path.stem
        if (ROOT/name).read_bytes()==path.read_bytes():
            importlib.import_module(module_name);continue
        module=types.ModuleType(module_name);module.__file__=str(ROOT/name)
        module.__package__='';sys.modules[module_name]=module
        exec(compile(path.read_text(encoding='utf8'),str(path),'exec'),module.__dict__)
    return report

if __name__=='__main__':print(json.dumps(build(),ensure_ascii=False,indent=2))
