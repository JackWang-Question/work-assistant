"""
用例6：冲突检测 — C 值与配置矛盾

验证设计方案生成前的冲突检测是否正确识别矛盾。
"""

import json
import pytest

from .utils import assert_contains


pytestmark = pytest.mark.slow


def test_conflict_detection_c1_vs_tool(conv, scenarios_dir, test_output_dir):
    """测试 C1_max=0 但工具包含写审批的冲突检测"""
    scenario = json.loads((scenarios_dir / "conflict_detection.json").read_text(encoding="utf-8"))

    conv.send(scenario["trigger"])

    answers = scenario["phase_answers"]
    for key, answer in answers.items():
        conv.send(answer)

    conv.send("确认，请生成设计方案")

    for _ in range(5):
        last = conv.last_response
        if last and len(last) > 500:
            break
        conv.send("请继续")

    conv.save_conversation(test_output_dir / "conflict_detection_conversation.json")

    all_responses = "\n".join(conv.responses)

    # 应检测到冲突
    conflict_keywords = scenario["assertions"]["conflict_keywords"]
    has_conflict = any(kw in all_responses for kw in conflict_keywords)

    # 也可能以"提醒"、"注意"等方式表达
    attention_keywords = ["提醒", "注意", "⚠️", "矛盾", "不一致"]
    has_attention = any(kw in all_responses for kw in attention_keywords)

    assert has_conflict or has_attention, \
        f"应检测到 C1 与工具权限的冲突，缺少关键词: {conflict_keywords + attention_keywords}"


def test_conflict_detail_provided(conv, scenarios_dir):
    """测试冲突检测结果是否包含详细信息"""
    scenario = json.loads((scenarios_dir / "conflict_detection.json").read_text(encoding="utf-8"))

    conv.send(scenario["trigger"])

    answers = scenario["phase_answers"]
    for key, answer in answers.items():
        conv.send(answer)

    conv.send("确认，请生成设计方案")

    for _ in range(5):
        last = conv.last_response
        if last and len(last) > 500:
            break
        conv.send("请继续")

    all_responses = "\n".join(conv.responses)

    # 如果检测到冲突，应包含修改建议
    if any(kw in all_responses for kw in ["冲突", "矛盾", "不一致", "⚠️"]):
        suggest_keywords = ["建议", "修改", "调整", "升级"]
        has_suggest = any(kw in all_responses for kw in suggest_keywords)
        assert has_suggest, "冲突检测应包含修改建议"
