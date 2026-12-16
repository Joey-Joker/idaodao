"""原自身动作的固定空间谓词；必须有同次原生观测才可进入Entry。"""
from literal_skill_books import material
import fashion_feihua as feihua
from functools import lru_cache
from pathlib import Path
import hashlib,json,struct

SPECS={20200709:('展裳',('300','0','0.4','0')),
       20200714:('司命舞',('300','0','0.4','0')),
       20162407:('揽月',('350','1506','0.4','0')),
       20182872:('独舞',('240','500','0.2','0')),
       20200902:('执今世',('150','500','0.2','0')),
       20200914:('千家愿',('150','500','0.2','0')),
       20201591:('日积一德',('120','0','0.1','0')),
       20201621:('冰淇淋',('120','0','0.1','0')),
       20201813:('茶戏',('150','150','0.3','0')),
       20201731:('竹竿舞',('350','200','0.2','0')),
       20201736:('凤引',('350','200','0.2','0')),
       20201758:('虬火',('100','100','0.3','0')),
       20201759:('种田萝',('300','200','0.2','0')),
       20201760:('蹴鞠',('700','200','0.2','0')),
       20201761:('切水果',('500','200','0.2','0')),
       20201762:('练功萝',('150','200','0.2','0')),
       20182662:('剑歌',('240','200','0.2','0')),
       20182813:('刀说',('800','200','0.2','0')),
       20182800:('鸣幽',('350','0','0.3','0')),
       feihua.ROOT:('飞花',('350','3000','0.4','0'))}

ACTION_GRAPHS={
    20182662:(20182772,'0c91c93aaaefd23e1840bc91f3e39b3b6ebda471fa3d8b85e1c770198a86ab13'),
    20182813:(20182830,'b8948950c079c950d85ec4f88798b8ea3caae586a9bc5c9cbd82e1ba989f3026'),
    20182800:(20182817,'d84cb9c041194fed964f22aa9bf44c07339ec2f778e65b87d7cee05d2ab580dd'),
    20201591:(0,'c48dba78a2bf0071a0c9f738fd9b4a963f350b3362557913b12dfdabafa24fcc'),
    20201621:(0,'f108ea44308dfba7159b0747f982b8b0e5ac9bce6a17c416c53e9aaa1e2c98b7'),
    20201731:(20201731,'eb2414902aa5aea22c4122d6c0bad10b193defe12b71cb96a80a2c68ef5ff99c'),
    20201736:(20201736,'b5a655c452c82223724821849617a625cc8d658bb7d70ce5dcd8bbff2486e728'),
    20201758:(20201758,'d20dad9a5fd3e3a8a56cb0706fecd4ae5ff24fc18e96ca67234ace59e505791c'),
    20201759:(20201759,'d995191e35f6f07f540a2c7f0fb4b8f708c3cab971d2d2c6159aefacb13512d8'),
    20201760:(20201760,'1eb56349cd99926c09a9968a308598249171b826d074e581e8d2abc664a4926b'),
    20201761:(20201761,'f3f407d3a4b904ff0053784ed7eaf1fbeb1f4acfca03043848ca502515d994a0'),
    20201762:(0,'1afbd160bdb9ab5f5522876af04cb8164322fa60020de8b4ddb23b40f728f1b0'),
}

@lru_cache(maxsize=1)
def sources():
    folder=Path(__file__).resolve().parent/'static/mall/fashion_resources';data={}
    for name,want in(('cylinder_self_action_closures_20261112_v2.json','9d4af3b6050baddc820ed731b5c80fc12f3b5e3ecd657c912c9f416d7bea174a'),
        ('self_cylinder_native_contract_20261112.json','604153bf12814081c5c81c5abc5a40e7f6052f1f251ceb1e371bb5c710ed29d0'),
        ('cylinder_original_behavior_facts_20261112.json','d05e34bb5136a465973dc465d9f97c28ccc2b9db1a957283ea0a57f20690e409')):
        raw=(folder/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=want:raise ValueError('Original self cylinder source changed: '+name)
        data[name]=json.loads(raw)
    behaviors=data['cylinder_original_behavior_facts_20261112.json']['skill_behaviors']
    if({r['id']for r in behaviors}!={20200709,20200714,20200717,20200718,20162021,20182871,20200861,20200915}
       or any([e['mElementUsage']for e in r['row']['mBehaviorElements']]!=[1]for r in behaviors)):
        raise ValueError('Original self action DEFAULT inventory changed')
    return data['cylinder_self_action_closures_20261112_v2.json']['raw_rows']


def supported(row):
    spell=row['id']
    if spell not in SPECS:return False
    if spell==feihua.ROOT:
        original=feihua.sources()[spell]
        if row['functions']!=original['functions'] or row['behaviorID']!=original['behaviorID']:
            raise ValueError('Original Feihua spatial graph changed')
    elif spell in ACTION_GRAPHS:
        behavior,expected=ACTION_GRAPHS[spell]
        graph=json.dumps(row['functions'],sort_keys=True,separators=(',',':')).encode()
        if row['behaviorID']!=behavior or hashlib.sha256(graph).hexdigest()!=expected:
            raise ValueError('Original action graph changed: '+str(spell))
    elif row['functions']!=sources()[str(spell)]['functions']:raise ValueError('Original self cylinder graph changed')
    fn=row['functions']['SelectPositionFunc'];want=SPECS[spell][1]
    max_distance=1 if spell==20182800 else 0
    return(row['selection']['method']==5 and row['selection']['identity']==4 and row['selection']['modelType']==0 and row['selection']['distanceMax']==max_distance
        and row['words'][21]==0 and len(fn['frames'])==1
        and[(o['operation_name'],tuple(a['value']for a in o['arguments']))for o in fn['frames'][0]['conditions']]
            ==[('CheckBoundingCylinder',want),('Not',())]
        and[(o['operation_name'],[a['value']for a in o['arguments']])for o in fn['frames'][0]['operations']]
            ==[('BlockEvent',['All'])])


def check(spell,values,context):
    if spell not in SPECS or tuple(values)!=SPECS[spell][1]or not supported(material()['rows'][spell]):
        raise ValueError('Original cosmetic cylinder source changed')
    proof=context.get('fashion_spatial')
    if(proof is None or proof['skill_id']!=spell or tuple(proof['scope'])!=tuple(context['scope'])
       or proof['known']is not True or type(proof['cylinder_ok'])is not bool):
        raise ValueError('Original cosmetic cylinder observation unavailable')
    position=list(struct.unpack('<3f',struct.pack('<3f',*context['position'][:3])))
    if proof['position']!=position:raise ValueError('Original cosmetic cylinder anchor changed')
    if context.get('native_position_sequence',0)<proof['sample_sequence']:
        raise ValueError('Original cosmetic cylinder position sequence unavailable')
    return proof['cylinder_ok']


def validate_commit(controller,proposal,context):
    if 'fashion_spatial'not in proposal:return
    spell=proposal['spell'];proof=proposal['fashion_spatial'];context=dict(context,fashion_spatial=proof)
    if not check(spell,SPECS[spell][1],context):raise ValueError('Original cosmetic cylinder blocked')
    battle=context.get('native_status',{}).get('battle',{})
    if proof['battle']is not None and battle.get('known')is not True:raise ValueError('Original cosmetic battle fact unavailable')
    if battle.get('known')is True:context['battle']=battle['value']
    context['literal_book_root']=spell
    controller.check(controller.row(spell),controller.fresh_state(context['scope']),context)
