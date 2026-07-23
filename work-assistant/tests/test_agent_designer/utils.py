"""
agent-designer skill 测试辅助工具

提供对话管理器和断言工具函数。
"""

import json
import re
import time
from pathlib import Path
from typing import Optional

from openai import OpenAI


class ConversationManager:
    """多轮对话管理器，用于模拟与 skill 的交互"""

    def __init__(
        self,
        client: OpenAI,
        system_prompt: str,
        model: str = "deepseek-chat",
        max_retries: int = 3,
        retry_delay: float = 2.0,
    ):
        self.client = client
        self.system_prompt = system_prompt
        self.model = model
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.messages: list[dict] = []
        self.responses: list[str] = []

    def send(self, user_message: str) -> str:
        """发送用户消息并获取 AI 回复"""
        self.messages.append({"role": "user", "content": user_message})

        for attempt in range(self.max_retries):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": self.system_prompt},
                        *self.messages,
                    ],
                    temperature=0.3,
                    max_tokens=4096,
                )
                reply = response.choices[0].message.content
                self.messages.append({"role": "assistant", "content": reply})
                self.responses.append(reply)
                return reply
            except Exception as e:
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay * (attempt + 1))
                else:
                    raise

    @property
    def last_response(self) -> Optional[str]:
        """获取最近一次 AI 回复"""
        return self.responses[-1] if self.responses else None

    @property
    def turn_count(self) -> int:
        """当前对话轮次"""
        return len(self.responses)

    def run_collection_phase(
        self,
        trigger: str,
        answers: dict[str, str],
        max_turns: int = 30,
        confirm_keyword: str = "确认",
    ) -> str:
        """
        运行完整的问题收集阶段。

        自动匹配 AI 问题编号与预设答案，逐轮对话直到收集完成。

        Args:
            trigger: 触发 skill 的初始消息
            answers: 问题编号到答案的映射，如 {"0.0": "...", "1.1": "...", "2.1-角色名": "..."}
            max_turns: 最大对话轮次
            confirm_keyword: 确认汇总时使用的关键词

        Returns:
            最后一条 AI 回复
        """
        response = self.send(trigger)
        answered = set()

        for _ in range(max_turns):
            last = self.last_response
            if not last:
                break

            # 检查是否已到汇总/确认阶段
            if "信息汇总" in last or "汇总表格" in last:
                response = self.send(f"{confirm_keyword}，请生成设计方案")
                break

            # 检查是否已在生成方案
            if "设计方案" in last and len(last) > 500:
                break

            # 尝试匹配问题编号
            matched = False

            # 优先匹配带角色名的问题编号（如 "2.1-邮件分类Agent"）
            for key in sorted(answers.keys(), key=lambda k: (-len(k), k)):
                if key in answered:
                    continue
                question_id = key.split("-")[0]
                # 检查 AI 回复中是否包含这个问题的编号
                if question_id in last and re.search(rf"\b{re.escape(question_id)}\b", last):
                    response = self.send(answers[key])
                    answered.add(key)
                    matched = True
                    break

            # 如果没匹配到具体问题编号，尝试按顺序回答未回答的问题
            if not matched:
                for key in sorted(answers.keys(), key=lambda k: (-len(k), k)):
                    if key in answered:
                        continue
                    response = self.send(answers[key])
                    answered.add(key)
                    matched = True
                    break

            if not matched:
                # 所有预设答案已用完，尝试确认
                response = self.send(f"{confirm_keyword}，请继续")
                break

        return response or ""

    def save_conversation(self, filepath: Path):
        """保存完整对话记录到文件"""
        filepath.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "turns": [],
        }
        for i, msg in enumerate(self.messages):
            record["turns"].append({
                "index": i,
                "role": msg["role"],
                "content": msg["content"][:500] + "..." if len(msg["content"]) > 500 else msg["content"],
            })
        filepath.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")


# ==================== 断言工具 ====================


def assert_contains(text: str, keywords: list[str], any_of: bool = False) -> list[str]:
    """
    断言文本包含关键词。

    Args:
        text: 待检查文本
        keywords: 关键词列表
        any_of: True 表示任一匹配即可，False 表示全部必须匹配

    Returns:
        未匹配的关键词列表（空列表表示全部通过）
    """
    missing = [kw for kw in keywords if kw not in text]
    if any_of:
        # 任一匹配即可，missing == keywords 说明全都不匹配
        if missing == keywords:
            return keywords
        return []
    return missing


def assert_not_contains(text: str, keywords: list[str]) -> list[str]:
    """
    断言文本不包含关键词。

    Returns:
        意外出现的关键词列表（空列表表示全部通过）
    """
    found = [kw for kw in keywords if kw in text]
    return found


def assert_table_exists(text: str, required_headers: list[str]) -> list[str]:
    """
    断言文本包含 Markdown 表格，且表头包含指定字段。

    Returns:
        缺失的表头列表
    """
    # 查找 Markdown 表格行（以 | 开头的行）
    table_lines = [line for line in text.split("\n") if line.strip().startswith("|")]
    if not table_lines:
        return required_headers  # 没找到表格

    # 检查表头行（通常是第一行）
    header_line = table_lines[0]
    missing = [h for h in required_headers if h not in header_line]
    return missing


def assert_section_exists(text: str, section_titles: list[str]) -> list[str]:
    """
    断言文本包含指定章节标题（Markdown 标题格式）。

    Returns:
        缺失的章节标题列表
    """
    missing = []
    for title in section_titles:
        # 匹配 ## 标题 或 ### 标题 等格式
        pattern = rf"^#+\s+.*{re.escape(title)}"
        if not re.search(pattern, text, re.MULTILINE):
            # 宽松匹配：只要文本中出现标题文字即可
            if title not in text:
                missing.append(title)
    return missing


def detect_phase(response: str) -> Optional[str]:
    """
    从 AI 回复中检测当前所处的问题收集阶段。

    Returns:
        阶段标识，如 "0", "1", "2", "3", "4", "generation", "review", "adjustment"
    """
    # 检测阶段标识
    phase_patterns = [
        (r"阶段\s*0", "0"),
        (r"阶段\s*1", "1"),
        (r"阶段\s*2", "2"),
        (r"阶段\s*3", "3"),
        (r"阶段\s*4", "4"),
        (r"第一步|设计生成|方案生成", "generation"),
        (r"第二步|设计检查|方案检查|评审", "review"),
        (r"第三步|调整优化|方案调整", "adjustment"),
    ]
    for pattern, phase in phase_patterns:
        if re.search(pattern, response):
            return phase

    # 通过问题编号推断
    question_patterns = [
        (r"0\.[0-2]", "0"),
        (r"1\.[1-5]", "1"),
        (r"2\.\d+", "2"),
        (r"[4-8]\.\d+", "3"),
    ]
    for pattern, phase in question_patterns:
        if re.search(pattern, response):
            return phase

    return None


def extract_level(response: str) -> Optional[str]:
    """从回复中提取系统定级（L1/L2/L3）"""
    match = re.search(r"L([123])", response)
    return f"L{match.group(1)}" if match else None


def count_agent_roles(response: str) -> int:
    """从回复中统计提到的 Agent 角色数量"""
    # 匹配 "XX Agent" 或 "Agent：XX" 等模式
    roles = set()
    patterns = [
        r"(\w+)\s*Agent",
        r"Agent\s*[:：]\s*(\w+)",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, response):
            roles.add(match.group(1))
    return len(roles)


def has_upgrade_prompt(response: str) -> bool:
    """检测回复中是否包含升级引导"""
    upgrade_keywords = ["升级", "提升级别", "建议升级", "升级到", "L2", "L3"]
    any_suggest = any(kw in response for kw in ["建议升级", "升级到", "可能不足以覆盖"])
    return any_suggest


def has_mermaid_diagram(response: str) -> bool:
    """检测回复中是否包含 Mermaid 图"""
    return "```mermaid" in response or "graph " in response or "sequenceDiagram" in response
