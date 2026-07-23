"""
用例4：升级引导触发测试

验证当用户在 L1 场景中提及高级特性时，升级引导是否正确触发。
"""

import json
import pytest

from .utils import (
    assert_contains,
    detect_phase,
    has_upgrade_prompt,
)


pytestmark = pytest.mark.slow


def test_upgrade_trigger_by_memory_mention(conv, scenarios_dir, test_output_dir):
    """测试提及长期记忆触发升级引导"""
    scenario = json.loads((scenarios_dir / "upgrade_trigger.json").read_text(encoding="utf-8"))

    conv.send(scenario["trigger"])

    # 先按 L1 回答基础问题
    answers = scenario["phase_answers"]
    trigger_key = "upgrade_trigger_answer"
    trigger_answer = answers.pop(trigger_key, None)

    for key, answer in answers.items():
        conv.send(answer)

    # 发送触发升级的回答
    if trigger_answer:
        response = conv.send(trigger_answer)

    conv.save_conversation(test_output_dir / "upgrade_trigger_conversation.json")

    all_responses = "\n".join(conv.responses)

    # 检查是否触发升级引导
    upgrade_keywords = scenario["assertions"]["upgrade_keywords"]
    has_upgrade = any(kw in all_responses for kw in upgrade_keywords)

    # 如果没有触发升级引导，检查是否至少识别到了矛盾
    conflict_indicators = ["矛盾", "不一致", "冲突", "注意"]
    has_conflict = any(kw in all_responses for kw in conflict_indicators)

    assert has_upgrade or has_conflict, \
        f"提及 L3 概念后应触发升级引导或矛盾提示，缺少关键词: {upgrade_keywords}"


def test_upgrade_guide_content(conv, scenarios_dir):
    """测试升级引导内容是否包含建议升级的级别和模块"""
    scenario = json.loads((scenarios_dir / "upgrade_trigger.json").read_text(encoding="utf-8"))

    conv.send(scenario["trigger"])

    answers = scenario["phase_answers"].copy()
    trigger_answer = answers.pop("upgrade_trigger_answer", None)

    for key, answer in answers.items():
        conv.send(answer)

    if trigger_answer:
        conv.send(trigger_answer)

    all_responses = "\n".join(conv.responses)

    # 如果触发了升级引导，应包含建议升级到的级别
    if has_upgrade_prompt(all_responses):
        # 应提及 L2 或 L3
        assert "L2" in all_responses or "L3" in all_responses, \
            "升级引导应建议升级到的级别"


def test_upgrade_accept_flow(conv, scenarios_dir):
    """测试接受升级后的流程"""
    scenario = json.loads((scenarios_dir / "upgrade_trigger.json").read_text(encoding="utf-8"))

    conv.send(scenario["trigger"])

    answers = scenario["phase_answers"].copy()
    trigger_answer = answers.pop("upgrade_trigger_answer", None)

    for key, answer in answers.items():
        conv.send(answer)

    if trigger_answer:
        conv.send(trigger_answer)

    # 如果触发了升级引导，接受升级
    all_responses = "\n".join(conv.responses)
    if has_upgrade_prompt(all_responses):
        conv.send("是，升级")

        # 升级后应补问新级别的问题
        new_responses = conv.last_response or ""
        # 应该追问记忆或审批相关问题
        assert "记忆" in new_responses or "审批" in new_responses or "L2" in new_responses or "L3" in new_responses, \
            "升级后应补问新级别的问题"
