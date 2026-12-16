"""少林、从龙见闻的公共地图对话，按末级功能 ID 索引。"""

ENTRIES = {
    # 无所住·入世历红尘
    2013024902: {
        "event": 18530, "map_id": 10034, "template_id": 20130249, "instance_id": 186,
        "name": "悟明", "level": 20, "avatar_id": 20000498,
        "x": 100413, "y": 173886, "heading": 240, "layer": 0,
        "root": 2013024900, "plot": 3275, "next_plot": 3276, "plane": 0,
    },
    # 事件组 718 将 3276 置为 1，剧情导航指定灵境 188 层 1。灵境菜单本身没有剧情条件。
    2013025002: {
        "event": 18530, "map_id": 10034, "template_id": 20130250, "instance_id": 188,
        "name": "灵境", "level": 20, "avatar_id": 20000536,
        "x": 105542, "y": 164682, "heading": 0, "layer": 1,
        "root": 2013025000, "plot": 3276, "next_plot": 0, "plane": 517230,
    },
    # 安素斋·清肴品禅味
    2013025202: {
        "event": 18531, "map_id": 10034, "template_id": 20130252, "instance_id": 189,
        "name": "灵苦", "level": 20, "avatar_id": 20000803,
        "x": 108414, "y": 174705, "heading": 270, "layer": 0,
        "root": 2013025200, "plot": 3277, "next_plot": 3278, "plane": 0,
    },
    2013025300: {
        "event": 18531, "map_id": 10034, "template_id": 20130253, "instance_id": 190,
        "name": "鉴性", "level": 20, "avatar_id": 20000524,
        "x": 118867, "y": 178258, "heading": 180, "layer": 0,
        "root": 2013025300, "plot": 3278, "next_plot": 3279, "plane": 0,
    },
    2013025404: {
        "event": 18531, "map_id": 10034, "template_id": 20130254, "instance_id": 191,
        "name": "鉴心", "level": 20, "avatar_id": 20000523,
        "x": 116966, "y": 177345, "heading": 270, "layer": 0,
        "root": 2013025400, "plot": 3279, "next_plot": 0, "plane": 517231,
    },
    # 鉴心的事件组 722 只入场。3280 已开启时，由另一位灵苦的事件组 723 置为 2。
    2013025602: {
        "event": 18531, "map_id": 10034, "template_id": 20130256, "instance_id": 192,
        "name": "灵苦", "level": 20, "avatar_id": 20000803,
        "x": 108413, "y": 174705, "heading": 270, "layer": 0,
        "root": 2013025600, "plot": 3280, "next_plot": 0, "plane": 0,
    },
    # 意凌云·海阔任天空（少林）
    2013025902: {
        "event": 18532, "map_id": 10034, "template_id": 20130259, "instance_id": 193,
        "name": "悟明", "level": 20, "avatar_id": 20000498,
        "x": 111625, "y": 141143, "heading": 180, "layer": 0,
        "root": 2013025900, "plot": 3281, "next_plot": 0, "plane": 517232,
    },
    # 从龙的四个末级功能除剧情外均有条件 984（iType=19，参数 10）。
    # 清明祭·丹心寄人间
    240096302: {
        "event": 18596, "map_id": 10038, "template_id": 2400963, "instance_id": 129,
        "name": "夏独艳", "level": 120, "avatar_id": 161000074,
        "x": 74596, "y": 312002, "heading": 270, "layer": 0,
        "root": 240096300, "plot": 3282, "next_plot": 0, "plane": 517297,
    },
    # 长相思·幽夜照影来（秦拭雪的两条分支均进入事件组 977）
    240096603: {
        "event": 18597, "map_id": 10038, "template_id": 2400966, "instance_id": 136,
        "name": "秦拭雪", "level": 120, "avatar_id": 160012146,
        "x": 74837, "y": 281600, "heading": 90, "layer": 0,
        "root": 240096600, "plot": 3283, "next_plot": 0, "plane": 517298,
    },
    240096605: {
        "event": 18597, "map_id": 10038, "template_id": 2400966, "instance_id": 136,
        "name": "秦拭雪", "level": 120, "avatar_id": 160012146,
        "x": 74837, "y": 281600, "heading": 90, "layer": 0,
        "root": 240096600, "plot": 3283, "next_plot": 0, "plane": 517298,
    },
    # 意凌云·海阔任天空（从龙）
    2024000125: {
        "event": 18598, "map_id": 10038, "template_id": 20240001, "instance_id": 12,
        "name": "从龙·玄", "level": 120, "avatar_id": 161000061,
        "x": 81392, "y": 321831, "heading": 270, "layer": 0,
        "root": 2024000124, "plot": 3284, "next_plot": 0, "plane": 517296,
    },
}
