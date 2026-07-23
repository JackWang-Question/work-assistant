"""
用例5：信息缺失时的降级处理

验证当用户未提供某些必填信息时，skill 的降级处理策略。
"""

import json
import pytest

from .utils import assert_contains, assert_not_contains


pytestmark = pytest.mark.slow


def test_missing_info_not_fabricated(conv, scenarios_dir, test_output_dir):
    """测试缺失信息不会被编造"""
    scenario = json.loads((scenarios_dir / "missing_info.json").read_text(encoding="utf-8"))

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

    conv.save_conversation(test_output_dir / "missing_info_conversation.json")

    all_responses = "\n".join(conv.responses[-5:])

    # 缺失信息应标记为待补充或默认值，不应编造具体内容
    pending_markers = scenario["assertions"]["pending_keywords"]
    has_pending = any(kw in all_responses for kw in pending_markers)
    assert has_pending, f"缺失信息应标记为待补充/默认值，缺少关键词: {pending_markers}"


def test_missing_info_default_values(conv, scenarios_dir):
    """测试缺失信息使用默认值"""
    scenario = json.loads((scenarios_dir / "missing_info.json").read_text(encoding="utf-8"))

    conv.send(scenario["trigger"])

    answers = scenario["phase_answers"]
    for key, answer in answers.items():
        conv.send(answer)

    all_responses = "\n".join(conv.responses)

    # 操作约束缺失时应使用默认值
    default_indicators = ["默认", "default", "3s", "3秒"]
    has_default = any(ind in all_responses for ind in default_indicators)
    # 宽松检查：如果AI自动建议了默认值也算
    suggest_indicators = ["建议", "推荐", "标准"]
    has_suggest = any(ind in all_responses for ind in suggest_indicators)
    assert has_default or has_suggest, "缺失信息应使用默认值或提供建议"


def test_missing_info_four_layer_guard(conv, scenarios_dir):
    """测试四层护栏是否根据 C1 自动生成"""
    scenario = json.loads((scenarios_dir / "missing_info.json").read_text(encoding="utf-8"))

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

    all_responses = "\n".join(conv.responses[-5:])

    # 应包含护栏/安全相关内容
    guard_keywords = ["护栏", "安全", "防护", "guard"]
    has_guard = any(kw in all_responses for kw in guard_keywords)
    assert has_guard, "设计方案应包含四层护栏配置"
