"""Final frozen-release route audit; temporary Stores, no live operations.

Retains the existing 227-case audit/test schema while separately binding the
entire joint candidate before/after execution. Never writes release sources,
the active release manifest, user role files, or the running game.
"""
from pathlib import Path
import hashlib,json,sys,time,unittest

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(HERE)]
import audit_entry_conditions_and_delivery as audit

CANDIDATE=CORE/'static/learning/joint_repair_candidate_20261102.json'
EXPECTED='556d79acc739e0bb37ff7b12dacf3a2ae11965189556cb2a354842409615ac79'
ACTIVE=CORE/'static/learning/skills_release_freeze.json'
ACTIVE_EXPECTED='18c43324c7db76e0741989eb1d5c9202ffd49ca328a1c3722add3c82e17e1512'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def verify(manifest):
    if sha(CANDIDATE)!=EXPECTED or sha(ACTIVE)!=ACTIVE_EXPECTED:
        raise ValueError('Candidate or active release changed during final audit')
    bad={name:sha(CORE/name)for name,expected in manifest['sources'].items()if sha(CORE/name)!=expected}
    if bad:raise ValueError('Frozen joint source changed: '+json.dumps(bad))

def imported_core_modules():
    found={}
    for module in list(sys.modules.values()):
        filename=getattr(module,'__file__',None)
        if not filename:continue
        path=Path(filename).resolve()
        if path.parent==CORE and path.suffix=='.py':found[path.name]=sha(path)
    return found

def finalize(expanded_candidate_sha256):
    """Bind the completed run to an expanded source-only candidate, no replay.

    Only the release-manifest generator may differ from the original161.
    Every observed runtime module, including the22 omissions, must match the
    exact retained post-run digest. This never alters a production source.
    """
    if sha(CANDIDATE)!=expanded_candidate_sha256 or sha(ACTIVE)!=ACTIVE_EXPECTED:
        raise ValueError('Expanded candidate or preserved active release changed')
    manifest=json.loads(CANDIDATE.read_bytes())
    target=HERE/'normal_skill_delivery_audit.json';delivery=json.loads(target.read_bytes())
    gap=json.loads((HERE/'FINAL_JOINT_SOURCE_CLOSURE_GAP_20261102.json').read_bytes())
    original=delivery.get('original_execution_joint_release_validation',delivery['joint_release_validation'])
    if original['candidate_sha256']!=EXPECTED or gap['candidate_sha256']!=EXPECTED:
        raise ValueError('Expected single completed route run')
    if (gap['delivery_tests']['run'],gap['delivery_tests']['passed'],gap['delivery_tests']['command_exit_code'])!=(5,5,0):
        raise ValueError('Five completed delivery tests required')
    if not gap['additional_hashes_unchanged']or not gap['all_additional_files_predate_route_run_by_mtime']:
        raise ValueError('Supplemental source observations changed')
    differences={name:dict(executed=old,expanded=manifest['sources'].get(name))
        for name,old in original['sources'].items()if manifest['sources'].get(name)!=old}
    if set(differences)-{'freeze_skill_release.py'}:
        raise ValueError('Runtime source changed after route execution: '+json.dumps(differences))
    for name,value in original['imported_core_modules'].items():
        if manifest['sources'].get(name)!=value or sha(CORE/name)!=value:
            raise ValueError('Observed runtime module differs from completed audit: '+name)
    for name,value in manifest['sources'].items():
        if sha(CORE/name)!=value:raise ValueError('Expanded source changed: '+name)
    if delivery['sources']!=audit.a.stamps():raise ValueError('Route audit dependencies changed')
    summary=delivery['summary']
    if summary!=dict(references=227,prepared=10,unmatched_positive_visual=[],profile_mutations=0):
        raise ValueError('Expected successful227 route result')
    joint=dict(original,candidate_sha256=expanded_candidate_sha256,sources=manifest['sources'],
        imported_core_modules_outside_freeze={},
        rebind=dict(original_candidate_sha256=EXPECTED,route_run_repeated=False,
            manifest_generator_only_changes=differences,
            supplemental_runtime_modules=gap['missing_from_candidate'],
            additional_files_mtime_evidence=gap['additional_files_recheck']))
    # Do not relabel the original161 before/after guard as a185-source guard.
    joint.pop('sources_verified_before_and_after',None)
    joint['original_execution_source_count']=len(original['sources'])
    joint['original_execution_sources_verified_before_and_after']=True
    joint['expanded_candidate_source_count']=len(manifest['sources'])
    joint['expanded_candidate_sources_verified_at_finalize']=True
    delivery['original_execution_joint_release_validation']=original
    delivery['joint_release_validation']=joint
    target.write_text(json.dumps(delivery,ensure_ascii=False,indent=2),encoding='utf8')
    report=dict(schema='final-joint-basic-route-audit-20261102-v1',completed=time.time(),
        summary=summary,delivery_tests_run=5,delivery_tests_passed=True,
        joint_release_validation=joint,delivery_test_evidence=gap['delivery_tests'],
        delivery_report=dict(path=target.relative_to(CORE).as_posix(),sha256=sha(target)),
        original_conditions_definitions=json.loads((HERE/'entry_conditions_route_audit.json').read_bytes())['definitions'],
        live_render_acceptance=False,production_sources_changed=False,
        remaining=['Human-approved coordinated normal launch','Manual three-stage animations and rendered damage-number acceptance'])
    output=HERE/'FINAL_JOINT_BASIC_AUDIT_20261102.json'
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(output),candidate_sha256=expanded_candidate_sha256,
        frozen_sources=len(manifest['sources']),summary=summary,delivery_tests=5,passed=True,
        original_route_run_repeated=False,manifest_generator_only_changes=list(differences)),ensure_ascii=False))

def main():
    started=time.time();manifest=json.loads(CANDIDATE.read_bytes());verify(manifest)
    if len(manifest['sources'])!=161 or manifest['compiled']!=116:
        raise ValueError('Expected final joint source scope')
    source=audit.source_audit()
    (HERE/'entry_conditions_route_audit.json').write_text(json.dumps(source,ensure_ascii=False,indent=2),encoding='utf8')
    delivery=audit.delivery_audit();verify(manifest)
    closure=imported_core_modules()
    missing={name:value for name,value in closure.items()if manifest['sources'].get(name)!=value}
    joint=dict(candidate=CANDIDATE.relative_to(CORE).as_posix(),candidate_sha256=EXPECTED,
        sources=manifest['sources'],sources_verified_before_and_after=True,active_release_unchanged=True,
        active_release_sha256=ACTIVE_EXPECTED,imported_core_modules=closure,
        imported_core_modules_outside_freeze=missing,no_live_operations=True,temporary_stores_only=True)
    delivery['joint_release_validation']=joint
    target=HERE/'normal_skill_delivery_audit.json'
    target.write_text(json.dumps(delivery,ensure_ascii=False,indent=2),encoding='utf8')
    if missing:raise ValueError('Imported runtime core modules outside candidate: '+json.dumps(missing))
    summary=delivery['summary']
    if summary['references']!=227 or summary['prepared']!=10 or summary['unmatched_positive_visual']or summary['profile_mutations']:
        raise ValueError('Final actual-route audit failed: '+json.dumps(summary))
    suite=unittest.defaultTestLoader.loadTestsFromName('static.combat.test_entry_conditions_and_delivery')
    result=unittest.TextTestRunner(verbosity=1).run(suite);verify(manifest)
    report=dict(schema='final-joint-basic-route-audit-20261102-v1',completed=time.time(),
        elapsed_seconds=time.time()-started,summary=summary,delivery_tests_run=result.testsRun,
        delivery_tests_passed=result.wasSuccessful(),joint_release_validation=joint,
        delivery_report=dict(path=target.relative_to(CORE).as_posix(),sha256=sha(target)),
        original_conditions_definitions=source['definitions'],
        live_render_acceptance=False,production_sources_changed=False,
        remaining=['Human-approved coordinated normal launch','Manual three-stage animations and rendered damage-number acceptance'])
    output=HERE/'FINAL_JOINT_BASIC_AUDIT_20261102.json'
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(output),summary=summary,delivery_tests=result.testsRun,
        passed=result.wasSuccessful(),frozen_sources=len(manifest['sources']),
        imported_core_modules=len(closure),imported_outside_freeze=missing,elapsed_seconds=report['elapsed_seconds']),ensure_ascii=False))
    if not result.wasSuccessful():raise SystemExit(1)

if __name__=='__main__':main()
