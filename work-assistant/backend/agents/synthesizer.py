from typing import List, Dict, Any
from backend.models.plugin_manager import PluginModelManager


class SynthesizerAgent:
    """
    合成器 Agent - 负责基于相关切片生成答案（草稿/最终）

    在 RAG（检索增强生成）流程中，本 Agent 处于“生成”环节。
    它接收上游检索和过滤后的相关文本切片（relevant_chunks），
    利用大语言模型（LLM）将这些碎片化的信息组织成连贯、准确的回答。

    核心能力：
        1. 插件化 LLM 管理：支持动态切换 OpenAI、本地模型、Cohere 等多种后端。
        2. 答案合成：将多个文档片段拼接为上下文，调用 LLM 生成流畅答案。
        3. 降级策略：当 LLM 未配置时，提供基于模板的简单回答兜底。
        4. 引用追踪：在生成草稿时同时返回引用来源，增强答案可信度。

    依赖：
        - PluginModelManager：负责加载和管理各类模型插件。
        - LLM 插件（如 OpenAIModel、LocalLLMModel）：实现具体的文本生成能力。
    """

    def __init__(self):
        """初始化合成器 Agent

        功能：
            1. 设置 Agent 的名称标识符。
            2. 实例化插件模型管理器（PluginModelManager）。
            3. 将 LLM 模型实例初始化为 None（需外部调用 set_llm_model 进行配置）。
        """
        self.name = "SynthesizerAgent"
        self.model_manager = PluginModelManager()
        self.llm_model = None

    def set_llm_model(self, model_name: str, config: Dict[str, Any] = None):
        """
        设置 LLM（大语言模型）

        该方法负责加载指定的文本生成模型，使 Agent 具备基于上下文回答问题、总结、推断的能力。
        模型采用插件化架构，可根据配置灵活切换云端 API 或本地模型。

        参数：
            model_name (str): 模型名称标识，例如 "openai"、"local" 或 "cohere"。
            config (Dict[str, Any], optional): 模型配置字典，可包含 API 密钥、模型路径、
                                              温度参数、最大 Token 数等。默认为空字典。

        功能：
            1. 若未提供配置，初始化为空字典。
            2. 向插件管理器注册支持的 LLM 模型工厂：
                - OpenAIModel：调用 OpenAI API（如 GPT-4、GPT-3.5）。
                - LocalLLMModel：加载本地模型（如 Llama.cpp、Ollama）。
                - CohereModel：调用 Cohere 的生成 API。
            3. 通过插件管理器加载指定模型，并赋值给 self.llm_model。

        注意：
            实际生产环境中，模型工厂注册通常通过自动扫描插件目录完成，
            此处为保持示例清晰采用显式注册方式。
        """
        if config is None:
            config = {}

        # 注册模型工厂（实际使用时应该从插件目录加载）
        from backend.models.plugins import OpenAIModel, LocalLLMModel, CohereModel, DeepSeekModel
        self.model_manager.register_model_factory("deepseek-chat", DeepSeekModel)
        self.model_manager.register_model_factory("local", LocalLLMModel)
        self.model_manager.register_model_factory("cohere", CohereModel)

        # 加载并设置 LLM 模型实例
        self.llm_model = self.model_manager.load_model(model_name, config)

    def synthesize(self, question: str, relevant_chunks: List[Dict[str, Any]], is_final: bool = False) -> str:
        """
        基于相关切片生成答案（草稿或最终答案）

        这是合成器的主入口方法。它将多个相关文本片段合并为上下文，
        调用 LLM 生成自然语言答案。同时提供降级方案以确保服务可用性。

        参数：
            question (str): 用户输入的原始问题。
            relevant_chunks (List[Dict[str, Any]]): 经过相关性过滤的文档切片列表，
                                                    每个切片至少包含 "text" 字段。
            is_final (bool): 标识是否为最终答案（预留参数，可用于调整生成策略，
                             例如最终答案可要求更严谨、带引用等）。默认为 False。

        返回：
            str: 生成的答案文本。若未找到相关切片，返回统一的抱歉信息。

        功能：
            1. 检查 relevant_chunks 是否为空，若为空直接返回预设提示。
            2. 提取所有切片的 "text" 字段，用双换行符拼接为完整上下文。
            3. 若 LLM 模型已设置：
                - 构建包含上下文和问题的提示词（Prompt）。
                - 调用 LLM 的 inference 方法生成答案（限制最大输出 1024 Token）。
            4. 若 LLM 模型未设置（降级场景）：
                - 调用内部方法 _generate_answer，使用基于规则的模板生成简单回复。
            5. 返回生成的答案字符串。
        """
        # 无相关文档时返回友好提示
        if not relevant_chunks:
            return "抱歉，未找到相关的文档内容来回答您的问题。"

        # 合并相关切片内容为单一上下文字符串
        context = "\n\n".join([chunk.get("text", "") for chunk in relevant_chunks])

        # 使用插件式 LLM 模型生成答案
        if self.llm_model is not None:
            # 使用实际的 LLM 模型
            prompt = f"基于以下文档内容回答问题:\n\n{context}\n\n问题: {question}"
            answer = self.llm_model.inference(prompt, max_tokens=1024)
        else:
            # 降级到简单生成逻辑（保持向后兼容，且保证服务不中断）
            answer = self._generate_answer(question, context)

        return answer

    def _generate_answer(self, question: str, context: str) -> str:
        """
        生成答案（降级方案）

        当未配置任何 LLM 模型时，此方法作为后备答案生成器。
        它基于简单的关键词匹配和模板，返回截断后的上下文片段，提供基本的回答能力。

        注意：此方法仅为演示和兜底，生成的答案质量远低于真实 LLM。

        参数：
            question (str): 用户问题。
            context (str): 已拼接好的上下文文本。

        返回：
            str: 基于模板生成的简单答案。

        功能：
            1. 将问题转为小写以便关键词匹配。
            2. 根据问题中包含的特定关键词选择不同的回答模板：
                - 包含“总结”或“概括”：返回上下文前 200 字符的摘要式回答。
                - 包含“计算”或“统计”：返回上下文前 300 字符的说明。
                - 其他情况：返回上下文前 250 字符作为通用回答。
        """
        # 将问题转为小写，便于关键词匹配
        question_lower = question.lower()

        if "总结" in question or "概括" in question:
            return f"根据提供的文档内容，关于问题“{question}”的总结如下：\n\n{context[:200]}..."
        elif "计算" in question or "统计" in question:
            return f"关于您的问题“{question}”，根据文档内容可以得出：\n\n{context[:300]}..."
        else:
            # 通用回答生成
            return f"根据文档内容回答您的问题“{question}”：\n\n{context[:250]}..."

    def generate_draft(self, question: str, relevant_chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        生成答案草稿（含引用信息）

        与 synthesize 方法不同，本方法不仅生成答案文本，还同步提取并结构化返回
        所有引用来源，便于前端展示引用标注或进行事实核查。

        参数：
            question (str): 用户问题。
            relevant_chunks (List[Dict[str, Any]]): 相关切片列表。

        返回：
            Dict[str, Any]: 包含以下键的字典：
                - "draft": 生成的答案草稿文本。
                - "references": 引用信息列表，每个元素包含 source（来源）、
                                page（页码）、type（类型）。

        功能：
            1. 调用 synthesize 方法生成答案草稿（is_final=False 表示非最终版）。
            2. 遍历 relevant_chunks，从每个切片的 metadata 字段提取引用信息。
            3. 构建并返回包含草稿和引用的字典。
        """
        # 生成答案草稿
        answer = self.synthesize(question, relevant_chunks, is_final=False)

        # 收集引用信息
        references = []
        for chunk in relevant_chunks:
            metadata = chunk.get("metadata", {})
            references.append({
                "source": metadata.get("source", "未知"),   # 文档来源（文件名/URL）
                "page": metadata.get("page", 0),           # 页码（若适用）
                "type": metadata.get("type", "text")       # 文档类型（如 text、pdf、code）
            })

        return {
            "draft": answer,
            "references": references
        }