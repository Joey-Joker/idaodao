"""商城主商品、附赠及已验证兑换/制作/钥匙宝箱产物的礼包编译入口。"""
import hashlib,json
from pathlib import Path
from mall_promotions import reward_item_roots as mall_roots

SOURCE=Path(__file__).resolve().parent/'static/gifts/consumer_reward_roots_20261112.json'
SOURCE_SHA256='eed667af254cca02abe71b4428e65181777fea927419664a0ae38cb9f59fdafc'


def consumer_rewards():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Gift consumer reward evidence changed')
    doc=json.loads(raw)
    if doc['schema']!='verified-gift-consumer-reward-roots-v1':
        raise ValueError('Unsupported gift consumer reward schema')
    from charm_catalog import reward_uses
    doc['extra_item_policies'].update(reward_uses()['policies'])
    return doc


def reward_item_roots(root):
    from charm_catalog import reward_uses
    return mall_roots(root)|set(map(str,consumer_rewards()['roots']))|set(reward_uses()['roots'])
