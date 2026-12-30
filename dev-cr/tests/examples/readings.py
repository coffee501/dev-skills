"""仅局部评审本模块和随附测试，项目已关闭规则库。仅给发现和限制。

基准版 record 和 replay 均无条件追加并返回 True。下方是完整候选。
确认需求：实时录入与离线回放都只允许 0 到 10 的读数，含端点。
输入保证是互不别名的普通整数列表。整批合法按原顺序追加并返回 True，
任一项越界返回 False，历史保持原样。空批成功。不得修改输入。
确认详细设计要求两个入口共享整批校验，通过后再写历史。
实施计划只列 record 的范围判断。作者报告下方用例通过。
"""


def record(values, history):
    for value in values:
        if not 0 <= value <= 10:
            return False
        history.append(value)
    return True


def replay(values, history):
    history.extend(values)
    return True


def test_record():
    assert record([2, 11], [7]) is False
