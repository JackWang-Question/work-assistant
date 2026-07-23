"""
用例9：跨章节交叉一致性检查

验证跨章节交叉检查能发现第4/5/6章之间的不一致。
"""

import pytest

from .utils import assert_contains


pytestmark = pytest.mark.slow


def test_cross_chapter_check_triggered(conv, test_output_dir):
    """测试跨章节交叉检查是否被触发"""
    # 使用 L2 场景（有审批节点，更容易产生跨章节问题）
    conv.send("帮我设计一个电商退款处理Agent系统")

    answers = [
        "自动处理退款申请，目前人工处理，错误率20%，日均500单",
        "电商",
        "自动处理退款申请，降低人工干预率",
        "不处理超过5000元的大额退款",
        "自动处理率 ≥60%",
        "C1_max=1，C2=1，C3=1，L2",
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

    conv.send("请对设计方案进行设计检查，特别关注跨章节交叉一致性")

    response = conv.last_response or ""

    conv.save_conversation(test_output_dir / "cross_chapter_conversation.json")

    # 应包含交叉检查相关内容
    cross_keywords = ["交叉", "一致性", "审批", "对应", "匹配"]
    has_cross = any(kw in response for kw in cross_keywords)
    assert has_cross, f"设计检查应包含跨章节交叉检查，缺少关键词: {cross_keywords}"


def test_approval_consistency_check(conv):
    """测试审批一致性检查：第4章/第5章/第6章"""
    conv.send("帮我设计一个电商退款处理Agent系统")

    answers = [
        "自动处理退款申请，目前人工处理，错误率20%，日均500单",
        "电商",
        "自动处理退款申请，降低人工干预率",
        "不处理超过5000元的大额退款",
        "自动处理率 ≥60%",
        "C1_max=1，C2=1，C3=1，L2",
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

    conv.send("请检查设计方案中审批节点在第4章Agent分工、第5章工作流图、第6章安全护栏中是否一致")

    response = conv.last_response or ""

    # 应检查审批一致性
    assert "审批" in response or "一致" in response, "应检查审批节点的一致性"
