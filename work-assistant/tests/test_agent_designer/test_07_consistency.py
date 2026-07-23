"""
用例7：设计检查 — 方案与信息清单不一致

验证设计检查步骤能准确发现方案与信息清单的各类不一致。
"""

import pytest

from .utils import assert_contains, assert_section_exists


pytestmark = pytest.mark.slow


def test_design_review_triggered(conv, test_output_dir):
    """测试设计检查步骤是否被触发"""
    # 先完成一个简单的设计方案
    conv.send("帮我设计一个简单的文档分类Agent")

    # 快速回答收集问题
    quick_answers = [
        "自动分类文档，目前人工分类，日均100份",
        "通用办公",
        "自动将文档分类到对应类别",
        "不修改文档内容",
        "分类准确率 ≥85%",
        "C1_max=0，C2=0，C3=0，总分0，L1轻量级",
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

    # 确认并生成方案
    conv.send("确认，请生成设计方案")

    for _ in range(10):
        last = conv.last_response
        if last and len(last) > 1000:
            break
        conv.send("请继续")

    # 请求设计检查
    conv.send("请对设计方案进行设计检查")

    response = conv.last_response or ""

    conv.save_conversation(test_output_dir / "design_review_conversation.json")

    # 设计检查应包含检查结果
    review_keywords = ["检查", "一致性", "完整性", "逻辑"]
    has_review = any(kw in response for kw in review_keywords)
    assert has_review, f"设计检查应包含检查结果，缺少关键词: {review_keywords}"


def test_review_report_format(conv):
    """测试检查报告格式是否符合规范"""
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

    response = conv.last_response or ""

    # 检查报告应包含问题表格或问题清单
    has_table = "|" in response and "---" in response
    has_list = any(kw in response for kw in ["问题", "发现", "结果"])
    assert has_table or has_list, "检查报告应包含问题表格或问题清单"
