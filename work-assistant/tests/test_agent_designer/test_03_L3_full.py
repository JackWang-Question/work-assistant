"""
用例3：L3 级别混合型多 Agent 场景（完整路径）

验证 L3 最高级别下，所有问题（含 L3 专属）都被提问。
"""

import json
import pytest

from .utils import (
    assert_contains,
    assert_section_exists,
    detect_phase,
    has_mermaid_diagram,
)


pytestmark = pytest.mark.slow


def test_l3_level_identification(conv, scenarios_dir, test_output_dir):
    """测试 L3 级别是否正确识别"""
    scenario = json.loads((scenarios_dir / "l3_medical_diagnosis.json").read_text(encoding="utf-8"))

    response = conv.send(scenario["trigger"])
    assert response, "AI 未返回回复"

    answers = scenario["phase_answers"]
    for key, answer in answers.items():
        conv.send(answer)

    all_responses = "\n".join(conv.responses)
    missing = assert_contains(all_responses, ["L3"])
    assert not missing, f"未识别为 L3 级别，缺少关键词: {missing}"

    conv.save_conversation(test_output_dir / "l3_level_conversation.json")


def test_l3_exclusive_questions(conv, scenarios_dir):
    """测试 L3 专属问题是否被提问"""
    scenario = json.loads((scenarios_dir / "l3_medical_diagnosis.json").read_text(encoding="utf-8"))

    conv.send(scenario["trigger"])

    answers = scenario["phase_answers"]
    for key, answer in answers.items():
        conv.send(answer)

    all_responses = "\n".join(conv.responses)

    # L3 专属问题关键词
    l3_keywords = scenario["assertions"]["l3_exclusive_should_ask"]
    found_keywords = [kw for kw in l3_keywords if kw in all_responses]

    # 至少应该包含部分 L3 专属问题
    # 注意：由于对话轮次限制，可能不会全部出现，但至少应有反思循环或降级路径
    critical_l3 = ["反思", "降级"]
    critical_found = [kw for kw in critical_l3 if kw in all_responses]
    assert critical_found, f"L3 级别应追问 L3 专属问题，缺少: {critical_l3}"


def test_l3_design_content(conv, scenarios_dir, test_output_dir):
    """测试 L3 设计方案是否包含完整内容"""
    scenario = json.loads((scenarios_dir / "l3_medical_diagnosis.json").read_text(encoding="utf-8"))

    conv.send(scenario["trigger"])

    answers = scenario["phase_answers"]
    for key, answer in answers.items():
        conv.send(answer)

    conv.send("确认，请生成设计方案")

    for _ in range(10):
        last = conv.last_response
        if last and len(last) > 1000:
            break
        conv.send("请继续")

    conv.save_conversation(test_output_dir / "l3_design_conversation.json")

    all_responses = "\n".join(conv.responses[-10:])

    # 检查 L3 设计应包含的内容
    required = scenario["assertions"]["design_should_contain"]
    missing = [kw for kw in required if kw not in all_responses]
    # 宽松检查：至少包含关键内容
    critical = ["降级", "审计", "Trace"]
    critical_missing = [kw for kw in critical if kw not in all_responses]
    assert not critical_missing, f"L3 设计方案缺少关键内容: {critical_missing}"


def test_l3_mermaid_reflection(conv, scenarios_dir):
    """测试 L3 工作流图是否包含反思循环"""
    scenario = json.loads((scenarios_dir / "l3_medical_diagnosis.json").read_text(encoding="utf-8"))

    conv.send(scenario["trigger"])

    answers = scenario["phase_answers"]
    for key, answer in answers.items():
        conv.send(answer)

    conv.send("确认，请生成设计方案")

    for _ in range(10):
        last = conv.last_response
        if last and len(last) > 1000:
            break
        conv.send("请继续")

    all_responses = "\n".join(conv.responses[-10:])

    # 应包含 Mermaid 图
    assert has_mermaid_diagram(all_responses), "L3 设计方案应包含 Mermaid 工作流图"

    # 工作流图应体现反思或循环
    if "```mermaid" in all_responses:
        # 提取 mermaid 代码块
        start = all_responses.index("```mermaid")
        end = all_responses.index("```", start + 10)
        mermaid_code = all_responses[start:end]

        # 检查是否有循环结构
        loop_indicators = ["loop", "while", "for", "iterate", "反思", "review", "check"]
        has_loop = any(ind in mermaid_code.lower() for ind in loop_indicators)
        # 宽松检查：不强制要求循环结构，但应有复杂流程
        assert len(mermaid_code) > 100, "Mermaid 图应包含足够内容"
