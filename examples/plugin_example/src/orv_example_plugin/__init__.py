"""仅返回中性示例的插件。"""


def register():
    """注册设备来源、报告章节及规则包描述；不修改核心计算。"""
    return {
        "devices": [
            {
                "name": "示例设备来源",
                "content": 'manifest:\n  format_version: 1\n  device_type: 油烟机\n  units: {flow_m3_h: "m³/h"}\n  test_conditions: 示例工况\n  data_source: 示例数据\nparameters: {flow_m3_h: 300}\n',
            }
        ],
        "reports": [{"name": "示例报告章节", "content": "结果用于辅助分析"}],
        "rules": [
            {
                "name": "示例规则包",
                "content": 'id: example\nversion: "1"\nrules:\n  - id: example.limit\n    title: 示例判据\n    strength: 宜\n    params: {}\n    check: {op: max, limit: 1}\n    source: 示例假设\n',
            }
        ],
    }
