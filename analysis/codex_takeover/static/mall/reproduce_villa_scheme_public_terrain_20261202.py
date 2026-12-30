"""临时档对照修复前后同一私地方案请求的公摊恢复行为。"""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from static.mall.test_housing_villa_scheme_terrain import VillaSchemeTerrainTests
import housing_villa_schemes as schemes


def observation(before):
    case=VillaSchemeTerrainTests();case.setUp();temporary=case.store.path.parent
    try:
        case.seed();save=case.save_frame();command=case.command()
        if before:
            modules=[]
            for filename in ('housing_villa_schemes.py','housing_villa_scheme_apply.py'):
                path=ROOT/'backups/villa_scheme_public_terrain_20261202'/filename
                spec=importlib.util.spec_from_file_location('before_public_scheme_'+Path(filename).stem,path)
                module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
                modules.append(module)
            saved=modules[0].handle(case.housing,schemes.SAVE,save)
            case.assertEqual(struct.unpack_from('>i',saved[0],12)[0],0)
        else:
            case.save()
        frozen=case.store.state.villa_schemes['slots']['0']
        case.clear();cleared=case.public_record()
        if before:
            packets=modules[1].handle(case.housing,command)
            case.assertEqual(struct.unpack_from('>i',packets[0],12)[0],0)
        else:
            packets=case.submit(command)
        actual=case.public_record()
        fields=sorted(actual.keys()&{'water','grass','ground'})
        case.assertEqual(fields,[] if before else ['grass','ground','water'])
        result=dict(before=before,save_request_sha256=sha256(save).hexdigest(),
            apply_request_sha256=sha256(command).hexdigest(),save_contains_public_terrain='public_terrain' in frozen,
            apply_error=struct.unpack_from('>i',packets[0],12)[0],
            restored_fields=fields,public_version_before=cleared['version'],public_version_after=actual['version'],
            public_water_cells=actual.get('water',{}).get('cells',[]),
            public_world_changed=actual!=cleared,temporary_store=str(temporary))
    finally:
        case.doCleanups()
    result['temporary_directory_removed']=not temporary.exists()
    if not result['temporary_directory_removed']:raise AssertionError('temporary scheme fixture not removed')
    return result


if __name__=='__main__':
    rows=[observation(True),observation(False)]
    if (rows[0]['save_request_sha256']!=rows[1]['save_request_sha256']
            or rows[0]['apply_request_sha256']!=rows[1]['apply_request_sha256']):
        raise AssertionError('before/current request fixtures differ')
    output=Path(__file__).with_name('villa_scheme_public_terrain_reproduction_20261202.json')
    report=dict(offline_only=True,game_started=False,production_character_saves_modified=False,
        observations=rows,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(output=str(output),same_requests=True,before_restored_fields=rows[0]['restored_fields'],
        current_restored_fields=rows[1]['restored_fields']),ensure_ascii=False))
