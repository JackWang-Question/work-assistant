from abc import ABC, abstractmethod
from typing import List, Dict, Any, Union


class AIModel(ABC):
    """
    AI 模型接口抽象基类

    定义了所有 AI 模型插件必须遵循的统一契约。
    本类采用抽象基类（ABC）设计，强制子类实现核心方法，从而保证
    PluginModelManager 可以无差别地调用不同类型的模型。

    设计目的：
        1. 接口统一：无论是 LLM、嵌入模型还是重排序模型，都通过相同的
           inference 方法进行调用，降低了上层业务代码的复杂度。
        2. 可替换性：具体模型实现可以自由替换，只要继承本类并实现抽象方法，
           系统的其他部分无需任何修改。
        3. 元信息获取：通过 get_model_info 提供模型自描述能力，便于日志、
           监控和动态决策。

    子类必须实现的方法：
        - inference: 执行推理任务的核心入口。
        - get_model_info: 返回模型元信息的字典。
    """

    @abstractmethod
    def inference(self, prompt: str, context: str = "", **kwargs) -> str:
        """
        执行推理任务

        这是模型调用的统一入口。所有子类都必须实现此方法，以处理用户请求
        并返回模型生成的响应。

        参数：
            prompt (str): 用户输入的提示词或问题。
            context (str, optional): 可选的上下文信息，例如检索到的相关文档片段。
                                     默认为空字符串。
            **kwargs: 其他扩展参数，具体由子类解释（如温度、最大长度等）。

        返回：
            str: 模型推理的结果字符串。

        注意：
            - 对于 LLM，此方法通常调用其内部的 generate 方法。
            - 对于嵌入模型，此方法可能返回向量列表的字符串表示（用于调试）
              或空字符串，实际嵌入操作应使用专用的 embed 方法。
        """
        pass

    @abstractmethod
    def get_model_info(self) -> Dict[str, Any]:
        """
        获取模型信息

        返回一个包含模型元数据的字典，用于日志记录、监控或前端展示。

        返回：
            Dict[str, Any]: 包含模型关键信息的字典，建议至少包含以下字段：
                - type (str): 模型类型，如 "llm", "embedding", "reranker"。
                - name (str): 模型的具体名称，如 "gpt-4"。
                - provider (str): 模型提供商，如 "openai", "huggingface"。

        注意：
            具体子类可根据需要扩展更多字段（如版本号、最大上下文长度等）。
        """
        pass


class EmbeddingModel(AIModel):
    """
    嵌入模型接口

    继承自 AIModel，专门用于文本向量化任务。
    与普通 LLM 不同，嵌入模型的核心输出是高维向量而非自然语言文本。

    子类必须额外实现：
        - embed: 将文本转换为向量表示。

    继承的抽象方法：
        - inference: 可通过调用 embed 并返回其字符串形式实现。
        - get_model_info: 应返回 type="embedding" 的元信息。
    """

    @abstractmethod
    def embed(self, text: Union[str, List[str]]) -> Union[List[float], List[List[float]]]:
        """
        生成文本的向量表示

        将单个文本或一批文本映射为固定维度的浮点数向量。

        参数：
            text (Union[str, List[str]]): 单个文本字符串，或多个文本组成的列表。

        返回：
            Union[List[float], List[List[float]]]:
                - 若输入为 str，返回单个向量（List[float]）。
                - 若输入为 List[str]，返回向量列表（List[List[float]]）。

        使用场景：
            - 语义检索：将查询和文档分别向量化后计算相似度。
            - 聚类、分类：作为下游机器学习模型的输入特征。

        注意：
            - 向量的维度由具体模型决定（例如 all-MiniLM-L6-v2 是 384 维）。
            - 实现时应考虑批处理优化，以提高处理多条文本的效率。
        """
        pass


class LLMModel(AIModel):
    """
    大语言模型接口

    继承自 AIModel，专门用于自然语言生成任务（如问答、摘要、对话等）。

    子类必须额外实现：
        - generate: 核心文本生成方法。

    继承的抽象方法：
        - inference: 通常实现为拼接上下文后调用 generate。
        - get_model_info: 应返回 type="llm" 的元信息。
    """

    @abstractmethod
    def generate(self, prompt: str, max_tokens: int = 512, **kwargs) -> str:
        """
        生成文本

        根据输入的提示词，生成一段连贯的自然语言文本。

        参数：
            prompt (str): 输入提示词，可以是问题、对话历史或指令。
            max_tokens (int): 期望生成的最大 token 数量，默认 512。
                             实际生成长度可能受模型限制。
            **kwargs: 其他生成控制参数，常见的有：
                - temperature (float): 采样温度，控制随机性。
                - top_p (float): 核采样概率阈值。
                - stop (List[str]): 停止词列表。

        返回：
            str: 生成的文本内容。

        使用场景：
            - 基于检索到的上下文生成答案。
            - 完成代码、翻译、总结等任务。

        注意：
            - 实现时应处理 API 调用异常，并返回友好的错误信息而非抛出异常，
              以保证上层服务的鲁棒性。
        """
        pass