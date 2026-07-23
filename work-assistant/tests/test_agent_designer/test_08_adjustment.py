"""
用例8：调整优化 — 自动修正 vs 用户决策

验证调整优化步骤正确区分可自动修正和需用户决策的问题。
"""

import pytest

from .utils import assert_contains


pytestmark = pytest.mark.slow


def test_adjustment_auto_fix(conv, test_output_dir):
    """测试可自动修正的问题是否直接修改"""
    # 完成一个设计方案并触发检查
    conv.send("帮我设计一个简单的文档分类Agent")

    quick_answers = [
        "自动分类文档，目前人工分类，日均100份",
        "通用办公",
        "自动将文档分类到对应类别",
        "不修改文档内容",
        "分类准确率 ≥85%",
        "C1_max=0，C2=0，C3=0，L1",
        "文档分类 Agent",
        "将文档分类到预设类别",
        "确认AI建议",
        "文档读取API(只读)",
        "重试3次，降级标记待分类",
        "简单顺序",
        "API超时，标记待分类",
        "轨迹追踪即可",
        "PoC逐步迭代",
    ]

    for answer in quick_answers:
        conv.send(answer)

    conv.send("确认，请生成设计方案")

    for _ in range(10):
        last = conv.last_response
        if last and len(last) > 1000:
            break
        conv.send("请继续")

    conv.send("请对设计方案进行设计检查")

    for _ in range(5):
        last = conv.last_response
        if last and ("检查" in last or "问题" in last):
            break
        conv.send("请继续")

    # 请求调整优化
    conv.send("请根据检查结果进行调整优化")

    response = conv.last_response or ""

    conv.save_conversation(test_output_dir / "adjustment_conversation.json")

    # 调整优化应包含修正记录
    fix_keywords = ["修正", "修改", "调整", "变更", "自动"]
    has_fix = any(kw in response for kw in fix_keywords)
    assert has_fix, f"调整优化应包含修正记录，缺少关键词: {fix_keywords}"


def test_adjustment_user_decision(conv):
    """测试需用户决策的问题是否展示选项"""
    # 使用 L2 场景更容易产生需决策项
    conv.send("帮我设计一个电商退款处理Agent系统")

    answers = [
        "自动处理退款申请，目前人工处理，错误率20%，日均500单",
        "电商",
        "自动处理退款申请，降低人工干预率",
        "不处理超过5000元的大额退款",
        "自动处理率 ≥60%",
        "C1_max=1，C2=1，C3=1，总分3，L2",
        "路由 Agent、审核 Agent、执行 Agent",
        "分配退款类型",
        "确认AI建议",
        "订单查询API(只读)",
        "重试3次，降级转人工",
        "无",
        "审核退款资格",
        "确认AI建议",
        "订单查询API(只读)",
        "重试3次，降级转人工",
        "无",
        "执行退款操作",
        "确认AI建议",
        "退款API(写审批)",
        "重试3次，降级转人工",
        "退款操作需人工审批",
        "简单顺序",
        "退款API调用失败，转人工",
        "轨迹追踪 + 成本监控",
        "PoC逐步迭代",
    ]

    for answer in answers:
        conv.send(answer)

    conv.send("确认，请生成设计方案")

    for _ in range(10):
        last = conv.last_response
        if last and len(last) > 1000:
            break
        conv.send("请继续")

    conv.send("请对设计方案进行设计检查，然后进行调整优化")

    for _ in range(5):
        last = conv.last_response
        if last and len(last) > 500:
            break
        conv.send("请继续")

    response = conv.last_response or ""

    # 如果有需用户决策的项，应展示选项
    decision_keywords = ["决策", "选择", "确认", "选项", "A.", "B."]
    has_decision = any(kw in response for kw in decision_keywords)
    # 宽松检查：没有需决策项也算通过
    auto_keywords = ["自动修正", "已修正", "已调整"]
    has_auto = any(kw in response for kw in auto_keywords)
    assert has_decision or has_auto, "调整优化应展示需决策项或说明已自动修正"
