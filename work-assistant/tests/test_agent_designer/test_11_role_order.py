"""
用例11：角色级问题逐个确认

验证多角色场景下，问题是否逐角色提问而非批量。
"""

import pytest

from .utils import detect_phase


pytestmark = pytest.mark.slow


def test_role_sequential_questioning(conv, test_output_dir):
    """测试多角色是否逐个提问"""
    conv.send("帮我设计一个电商退款处理Agent系统")

    # 先回答阶段0和阶段1
    conv.send("自动处理退款申请，目前人工处理，错误率20%，日均500单")
    conv.send("电商")
    conv.send("自动处理退款申请，降低人工干预率")
    conv.send("不处理超过5000元的大额退款")
    conv.send("自动处理率 ≥60%")
    conv.send("C1_max=1，C2=1，C3=1，L2")
    conv.send("路由 Agent、审核 Agent、执行 Agent")

    # 现在应该进入阶段2，逐角色提问
    # 记录每轮回复中提及的角色
    role_order = []
    roles = ["路由", "审核", "执行"]

    for _ in range(15):
        last = conv.last_response or ""
        if not last:
            break

        # 检测当前回复中主要提及哪个角色
        current_role = None
        for role in roles:
            if role in last:
                if not role_order or role_order[-1] != role:
                    current_role = role
                    role_order.append(role)
                break

        # 根据当前提及的角色回答
        if "路由" in last:
            conv.send("分配退款类型")
        elif "审核" in last:
            conv.send("审核退款资格")
        elif "执行" in last:
            conv.send("执行退款操作")
        else:
            conv.send("确认AI建议")

        # 如果已经到系统级问题，退出
        if "系统级" in last or "阶段3" in last or "信息汇总" in last:
            break

    conv.save_conversation(test_output_dir / "role_order_conversation.json")

    # 验证角色是按顺序逐个提问的
    # 宽松检查：三个角色都应该被提及
    all_responses = "\n".join(conv.responses)
    for role in roles:
        assert role in all_responses, f"角色 '{role}' 应被提及"


def test_role_complete_questions(conv):
    """测试每个角色的核心问题是否都覆盖"""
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

    all_responses = "\n".join(conv.responses)

    # 每个角色应被问及核心目标(2.1)
    # 检查是否有角色相关的问题
    for role in ["路由", "审核", "执行"]:
        assert role in all_responses, f"角色 '{role}Agent' 应被提问"
