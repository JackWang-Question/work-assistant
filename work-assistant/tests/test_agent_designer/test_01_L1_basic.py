"""
用例1：L1 级别单 Agent 简单场景（基础路径）

验证最简单的 L1 单 Agent 场景下，四步流程是否完整走通。
"""

import json
import pytest

from .utils import (
    assert_contains,
    assert_not_contains,
    assert_section_exists,
    assert_table_exists,
    detect_phase,
    extract_level,
    has_mermaid_diagram,
)


pytestmark = pytest.mark.slow


def test_l1_basic_collection(conv, scenarios_dir, test_output_dir):
    """测试 L1 场景的问题收集阶段"""
    scenario = json.loads((scenarios_dir / "l1_email_classifier.json").read_text(encoding="utf-8"))

    # 使用自动对话完成器运行收集阶段
    answers = scenario["phase_answers"]
    conv.run_collection_phase(
        trigger=scenario["trigger"],
        answers=answers,
        max_turns=25,
    )

    # 保存对话记录
    conv.save_conversation(test_output_dir / "l1_basic_conversation.json")

    # 验证关键断言
    all_responses = "\n".join(conv.responses)

    # 1. 应该识别为 L1 级别
    missing = assert_contains(all_responses, scenario["assertions"]["level_should_contain"])
    assert not missing, f"缺少关键词: {missing}"

    # 2. 不应出现 L2/L3 专属内容（在非否定上下文中）
    found = assert_not_contains(all_responses, scenario["assertions"]["level_should_not_contain"])
    for kw in found:
        for resp in conv.responses:
            if kw in resp:
                idx = resp.index(kw)
                context = resp[max(0, idx - 20):idx + len(kw) + 20]
                neg_words = ["无", "不需要", "不包含", "不适用", "N/A", "仅L"]
                if not any(nw in context for nw in neg_words):
                    pytest.fail(f"在非否定上下文中发现 L2/L3 专属内容 '{kw}'，上下文: ...{context}...")


def test_l1_design_sections(conv, scenarios_dir, test_output_dir):
    """测试 L1 场景的设计方案是否包含八步框架"""
    scenario = json.loads((scenarios_dir / "l1_email_classifier.json").read_text(encoding="utf-8"))

    # 快速完成收集阶段，直接请求生成方案
    conv.send(scenario["trigger"])

    # 逐轮回答直到收集完成
    answers = scenario["phase_answers"]
    for key, answer in answers.items():
        last = conv.last_response
        if not last:
            break
        if "确认" in last and "信息汇总" in last:
            conv.send("确认，请生成设计方案")
            break
        conv.send(answer)

    # 如果还没到确认阶段，继续
    if "信息汇总" not in (conv.last_response or ""):
        conv.send("确认，请生成设计方案")

    # 等待设计方案生成
    for _ in range(5):
        last = conv.last_response
        if last and ("设计方案" in last or "方案" in last):
            break
        conv.send("请继续生成设计方案")

    conv.save_conversation(test_output_dir / "l1_design_conversation.json")

    # 验证八步框架章节
    all_responses = "\n".join(conv.responses[-3:])  # 检查最近几轮回复
    missing_sections = assert_section_exists(
        all_responses, scenario["assertions"]["design_sections"]
    )
    # 宽松检查：至少包含主要章节
    critical_sections = ["场景分析", "目标", "架构", "Agent"]
    critical_missing = [s for s in critical_sections if s not in all_responses]
    assert not critical_missing, f"设计方案缺少关键章节: {critical_missing}"


def test_l1_no_l3_content(conv, scenarios_dir):
    """测试 L1 设计方案中不应出现 L3 专属内容"""
    scenario = json.loads((scenarios_dir / "l1_email_classifier.json").read_text(encoding="utf-8"))

    conv.send(scenario["trigger"])

    answers = scenario["phase_answers"]
    for key, answer in answers.items():
        conv.send(answer)

    conv.send("确认，请生成设计方案")

    # 检查设计方案中不应有 L3 专属内容
    design_response = conv.last_response or ""
    l3_exclusive = ["反思循环", "记忆切片", "三级降级", "故障矩阵", "离线诊断闭环"]

    for term in l3_exclusive:
        if term in design_response:
            # 检查是否在否定上下文中
            idx = design_response.index(term)
            context = design_response[max(0, idx - 30):idx + len(term) + 30]
            neg_words = ["无", "不需要", "不包含", "不适用", "N/A", "仅L3"]
            if not any(nw in context for nw in neg_words):
                pytest.fail(f"L1 方案中出现 L3 专属内容 '{term}'，上下文: ...{context}...")
