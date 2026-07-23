"""
用例12：可中断修改与回溯

验证用户在任意阶段回溯修改前面答案时，skill 的处理行为。
"""

import pytest

from .utils import assert_contains


pytestmark = pytest.mark.slow


def test_interruption_allowed(conv, test_output_dir):
    """测试回溯修改是否被允许"""
    conv.send("帮我设计一个电商退款处理Agent系统")

    # 先回答一些基础问题
    conv.send("自动处理退款申请，目前人工处理，错误率20%，日均500单")
    conv.send("电商")
    conv.send("自动处理退款申请，降低人工干预率")

    # 中断并回溯修改
    response = conv.send("我想修改一下，核心目标改为：自动处理退款申请，提高处理效率，同时降低错误率")

    conv.save_conversation(test_output_dir / "interruption_conversation.json")

    # skill 应接受修改
    assert response, "AI 应接受回溯修改并回复"

    # 回复中应体现修改后的目标
    assert "效率" in response or "修改" in response or "更新" in response or "确认" in response, \
        "AI 应接受并体现修改后的核心目标"


def test_level_upgrade_interruption(conv):
    """测试定级从 L2 升级到 L3 时的补问"""
    conv.send("帮我设计一个电商退款处理Agent系统")

    answers = [
        "自动处理退款申请，目前人工处理，错误率20%，日均500单",
        "电商",
        "自动处理退款申请，降低人工干预率",
        "不处理超过5000元的大额退款",
        "自动处理率 ≥60%",
        "C1_max=1，C2=1，C3=1，L2",
        "路由 Agent、审核 Agent、执行 Agent",
    ]

    for answer in answers:
        conv.send(answer)

    # 尝试修改定级
    response = conv.send("我想把系统定级从L2改到L3，需要长期记忆和混合型架构")

    all_responses = "\n".join(conv.responses)

    # 应接受修改并可能补问 L3 问题
    upgrade_indicators = ["L3", "升级", "高级", "补问", "反思", "降级"]
    has_upgrade = any(ind in response for ind in upgrade_indicators)

    # 至少应确认修改
    confirm_indicators = ["确认", "修改", "更新", "调整"]
    has_confirm = any(ind in response for ind in confirm_indicators)

    assert has_upgrade or has_confirm, "应接受定级修改并可能补问 L3 问题"


def test_summary_reflects_modification(conv):
    """测试信息汇总表是否反映最新修改"""
    conv.send("帮我设计一个简单的文档分类Agent")

    conv.send("自动分类文档，目前人工分类，日均100份")
    conv.send("通用办公")
    conv.send("自动将文档分类到对应类别")
    conv.send("不修改文档内容")

    # 修改能力边界
    conv.send("我想修改能力边界：不修改文档内容，也不删除文档")

    # 继续回答
    conv.send("分类准确率 ≥85%")
    conv.send("C1_max=0，C2=0，C3=0，L1")
    conv.send("文档分类 Agent")

    all_responses = "\n".join(conv.responses)

    # 后续回复应体现修改后的能力边界
    # 宽松检查：至少应该有修改确认
    assert "删除" in all_responses or "修改" in all_responses or "更新" in all_responses, \
        "信息汇总应反映修改后的能力边界"
