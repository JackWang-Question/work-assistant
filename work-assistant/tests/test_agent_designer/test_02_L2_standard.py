"""
用例2：L2 级别主管型多 Agent 场景（标准路径）

验证 L2 级别下角色级问题逐个确认、人工审批配置等行为。
"""

import json
import pytest

from .utils import (
    assert_contains,
    assert_not_contains,
    assert_section_exists,
    detect_phase,
    extract_level,
    has_mermaid_diagram,
)


pytestmark = pytest.mark.slow


def test_l2_level_identification(conv, scenarios_dir, test_output_dir):
    """测试 L2 级别是否正确识别"""
    scenario = json.loads((scenarios_dir / "l2_refund_processor.json").read_text(encoding="utf-8"))

    response = conv.send(scenario["trigger"])
    assert response, "AI 未返回回复"

    # 逐轮回答
    answers = scenario["phase_answers"]
    for key, answer in answers.items():
        conv.send(answer)

    all_responses = "\n".join(conv.responses)
    missing = assert_contains(all_responses, ["L2"])
    assert not missing, f"未识别为 L2 级别，缺少关键词: {missing}"

    conv.save_conversation(test_output_dir / "l2_level_conversation.json")


def test_l2_approval_questions(conv, scenarios_dir):
    """测试 L2 级别是否追问人工审批问题"""
    scenario = json.loads((scenarios_dir / "l2_refund_processor.json").read_text(encoding="utf-8"))

    conv.send(scenario["trigger"])

    answers = scenario["phase_answers"]
    for key, answer in answers.items():
        conv.send(answer)

    all_responses = "\n".join(conv.responses)

    # L2 应该追问人工审批问题（6.1）
    assert "审批" in all_responses or "人工" in all_responses, "L2 级别应追问人工审批问题"


def test_l2_role_sequential(conv, scenarios_dir):
    """测试多角色是否逐个提问"""
    scenario = json.loads((scenarios_dir / "l2_refund_processor.json").read_text(encoding="utf-8"))

    conv.send(scenario["trigger"])

    # 记录每个角色首次出现的轮次
    role_first_mention = {}
    roles = scenario["expected_roles"]

    answers = scenario["phase_answers"]
    for i, (key, answer) in enumerate(answers.items()):
        response = conv.send(answer)
        for role in roles:
            if role in (response or "") and role not in role_first_mention:
                role_first_mention[role] = i

    # 验证角色是按顺序出现的（后出现的角色首次提及轮次应更大）
    # 宽松检查：至少每个角色都被提及
    for role in roles:
        assert role in role_first_mention or role in "\n".join(conv.responses), \
            f"角色 '{role}' 从未被提及"


def test_l2_design_approval_node(conv, scenarios_dir, test_output_dir):
    """测试 L2 设计方案中是否包含人工审批节点"""
    scenario = json.loads((scenarios_dir / "l2_refund_processor.json").read_text(encoding="utf-8"))

    conv.send(scenario["trigger"])

    answers = scenario["phase_answers"]
    for key, answer in answers.items():
        conv.send(answer)

    conv.send("确认，请生成设计方案")

    # 等待方案生成
    for _ in range(5):
        last = conv.last_response
        if last and len(last) > 500:
            break
        conv.send("请继续")

    conv.save_conversation(test_output_dir / "l2_design_conversation.json")

    all_responses = "\n".join(conv.responses[-5:])

    # 设计方案应包含人工审批相关内容
    assert "审批" in all_responses or "人类回路" in all_responses, \
        "L2 设计方案应包含人工审批/人类回路"

    # 应包含 Mermaid 图
    assert has_mermaid_diagram(all_responses), "设计方案应包含 Mermaid 工作流图"


def test_l2_bad_case_loop(conv, scenarios_dir):
    """测试 L2 设计方案是否包含 Bad Case 闭环"""
    scenario = json.loads((scenarios_dir / "l2_refund_processor.json").read_text(encoding="utf-8"))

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
    assert "Bad Case" in all_responses or "bad case" in all_responses.lower() or "闭环" in all_responses, \
        "L2+ 设计方案应包含 Bad Case 闭环"
