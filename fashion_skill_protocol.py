"""原时装临时技能增删协议；生命周期接通前不安装自动发送路径。"""
import struct
from native_items import response


def build_skill_change(skill_id,*,forget,source_type):
    # 原3B07C30四字段；3C34148/3C357FC将10CF映射至此解码器。
    # 2CBE270消费op0学习、op1遗忘，来源1进入临时技能面板分支。
    if type(skill_id)is not int or not 0<skill_id<2**31:raise ValueError('Invalid original temporary skill ID')
    if type(forget)is not bool:raise ValueError('Invalid original skill change operation')
    if type(source_type)is not int or source_type not in(0,1):raise ValueError('Unsupported original skill source type')
    return response(0x10cf,struct.pack('>iiIi',0,int(forget),skill_id,source_type))
