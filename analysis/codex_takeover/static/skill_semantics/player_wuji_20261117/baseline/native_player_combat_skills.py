"""已接收的原真人主击形状；逐段身份不从客户端隐藏技能编号推断。"""
HEGUANG=18108001
WEIMING=18103001
DRIVER=18102001
DAOSHENG=18105001
LEAVES={HEGUANG:(HEGUANG,),WEIMING:(18103101,18103201,18103301,18103401,18103501),DAOSHENG:(DAOSHENG,)}


def check(root,skill):
    if skill not in ((*LEAVES[WEIMING],DAOSHENG) if root==DRIVER else LEAVES.get(root,())):
        raise ValueError('真人主击不属于已接入的原根技能及子段')


def attack_facts(root):
    if root not in (*LEAVES,DRIVER):raise ValueError('真人主击没有已接入的招式事实')
    facts=dict(counterable=True,attack_is_ranged=root==HEGUANG,pierces_immunity=False,
        pierces_control_immunity=False,attack_has_control=root==DAOSHENG,incoming_unblockable=False)
    if root==DAOSHENG:facts['incoming_control_ordinary']=True
    return facts
