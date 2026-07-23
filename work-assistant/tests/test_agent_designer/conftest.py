"""
agent-designer skill 测试公共配置

提供 API client、skill prompt 加载、对话管理器等公共设施。
"""

import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from openai import OpenAI

from .utils import ConversationManager

# 加载项目 .env
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# skill 文件路径
SKILL_DIR = PROJECT_ROOT / ".claude" / "skills" / "agent-designer"


def load_skill_prompt() -> str:
    """加载 skill 的完整 prompt（SKILL.md + 所有 references）"""
    parts = []

    # 加载主文件
    skill_md = SKILL_DIR / "SKILL.md"
    if skill_md.exists():
        parts.append(skill_md.read_text(encoding="utf-8"))

    # 加载所有 references
    ref_dir = SKILL_DIR / "references"
    if ref_dir.exists():
        for ref_file in sorted(ref_dir.glob("*.md")):
            parts.append(f"\n\n---\n\n# Reference: {ref_file.name}\n\n")
            parts.append(ref_file.read_text(encoding="utf-8"))

    return "".join(parts)


@pytest.fixture(scope="session")
def skill_prompt():
    """skill 的完整 system prompt"""
    return load_skill_prompt()


@pytest.fixture(scope="session")
def api_client():
    """OpenAI 兼容 API client"""
    api_key = os.getenv("DEEPSEEK_API_KEY")
    api_base = os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1")

    if not api_key:
        pytest.skip("DEEPSEEK_API_KEY not set in .env")

    return OpenAI(api_key=api_key, base_url=api_base)


@pytest.fixture
def model_name():
    """模型名称"""
    return os.getenv("LLM_MODEL", "deepseek-chat")


@pytest.fixture
def conv(api_client, skill_prompt, model_name):
    """创建一个对话管理器实例"""
    return ConversationManager(api_client, skill_prompt, model_name)


@pytest.fixture
def scenarios_dir():
    """测试场景数据目录"""
    return Path(__file__).parent / "scenarios"


@pytest.fixture
def test_output_dir():
    """测试输出目录，用于保存完整对话记录"""
    output_dir = Path(__file__).parent / "output"
    output_dir.mkdir(exist_ok=True)
    return output_dir
