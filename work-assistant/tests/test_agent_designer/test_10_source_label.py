"""
用例10：来源标记准确性

验证信息汇总表中每条答案的来源标记是否准确。
"""

import pytest

from .utils import assert_contains, assert_table_exists


pytestmark = pytest.mark.slow


def test_source_labels_in_summary(conv, test_output_dir):
    """测试信息汇总表中来源标记是否正确"""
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

    conv.save_conversation(test_output_dir / "source_label_conversation.json")

    all_responses = "\n".join(conv.responses)

    # 信息汇总表应包含来源标记
    source_labels = ["用户输入", "AI建议确认", "AI自动填充", "自动填充"]
    found_labels = [label for label in source_labels if label in all_responses]
    assert found_labels, f"信息汇总表应包含来源标记，缺少: {source_labels}"


def test_user_input_label(conv):
    """测试用户直接回答的必问题标记为'用户输入'"""
    conv.send("帮我设计一个简单的文档分类Agent")

    conv.send("自动分类文档，目前人工分类，日均100份")
    conv.send("通用办公")
    conv.send("自动将文档分类到对应类别")

    all_responses = "\n".join(conv.responses)

    # 应有"用户输入"标记
    assert "用户输入" in all_responses, "用户直接回答的必问题应标记为'用户输入'"


def test_auto_fill_label(conv):
    """测试自动推导的内容标记为'AI自动填充'"""
    conv.send("帮我设计一个简单的文档分类Agent")

    answers = [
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

    for answer in answers:
        conv.send(answer)

    all_responses = "\n".join(conv.responses)

    # 应有自动填充标记
    auto_labels = ["AI自动填充", "自动填充", "自动配置"]
    has_auto = any(label in all_responses for label in auto_labels)
    assert has_auto, f"自动推导的内容应标记来源，缺少: {auto_labels}"
