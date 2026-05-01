"""
实际的模型插件实现示例

本模块提供了多种符合 AIModel 接口的具体模型实现，包括：
1. LLM（大语言模型）实现：OpenAI、本地模型、Cohere、DeepSeek、千问重排序。
2. Embedding（嵌入模型）实现：HuggingFace、千问嵌入。

所有模型类均继承自 backend.models.model_interface 中定义的抽象接口
（LLMModel 或 EmbeddingModel），确保了统一的调用方式，便于 PluginModelManager 进行管理。

设计特点：
- 统一的接口约定：每个模型都实现 generate/inference/embed/get_model_info 等方法。
- 优雅降级：当依赖库未安装或 API 不可用时，提供占位返回或错误提示，避免系统崩溃。
- 配置灵活性：支持通过构造函数传入 API 密钥、模型名称等参数，与 PluginModelManager 配合使用。
- 易于扩展：新增模型只需实现对应接口，无需修改管理器和其他业务代码。
"""

from typing import List, Dict, Any
from backend.models.model_interface import LLMModel, EmbeddingModel
from backend.utils.retry import retry, circuit_protected, llm_breaker, embedding_breaker
import os
import logging

logger = logging.getLogger(__name__)


# ==================== LLM 模型实现 ====================

class OpenAIModel(LLMModel):
    """
    OpenAI 模型实现

    通过 OpenAI 官方 Python SDK 调用 ChatGPT 等模型。
    实现了 LLMModel 接口，可作为插件被 PluginModelManager 加载。

    属性：
        api_key (str): OpenAI API 密钥。
        model_name (str): 使用的模型名称，如 "gpt-4"、"gpt-3.5-turbo"。
        kwargs (dict): 其他可选参数（如 temperature、top_p 等）。
        openai: OpenAI 模块的引用，若导入失败则为 None。
    """

    def __init__(self, api_key: str, model_name: str = "gpt-4", **kwargs):
        """
        初始化 OpenAI 模型实例

        参数：
            api_key (str): OpenAI API 密钥。
            model_name (str): 模型名称，默认为 "gpt-4"。
            **kwargs: 其他传递给 OpenAI API 的默认参数。
        """
        self.api_key = api_key
        self.model_name = model_name
        self.kwargs = kwargs

        # 尝试导入 OpenAI 库并设置 API 密钥
        try:
            import openai
            self.openai = openai
            self.openai.api_key = api_key
        except ImportError:
            # 如果未安装 openai 库，标记为不可用，后续调用会返回错误提示
            self.openai = None

    def generate(self, prompt: str, max_tokens: int = 512, **kwargs) -> str:
        """
        生成文本（核心方法）

        调用 OpenAI ChatCompletion API 根据提示词生成回复。

        参数：
            prompt (str): 输入提示词。
            max_tokens (int): 生成的最大 token 数，默认 512。
            **kwargs: 其他传递给 API 的参数（会覆盖初始化时的默认值）。

        返回：
            str: 生成的文本。若 API 不可用或调用失败，返回错误描述字符串。
        """
        # 若 OpenAI 库未安装，返回友好提示
        if not self.openai:
            return f"OpenAI API未配置: {prompt}"

        try:
            # 调用 OpenAI ChatCompletion API
            response = self.openai.ChatCompletion.create(
                model=self.model_name,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_tokens,
                **kwargs
            )
            # 提取并返回生成的文本内容
            return response.choices[0].message.content
        except Exception as e:
            # 捕获所有异常并返回错误信息，确保上层调用不会崩溃
            return f"OpenAI调用错误: {str(e)}"

    def inference(self, prompt: str, context: str = "", **kwargs) -> str:
        """
        通用推理接口（符合 LLMModel 规范）

        支持传入上下文信息，将其与提示词拼接后调用 generate 方法。

        参数：
            prompt (str): 主要提示词/问题。
            context (str): 可选的上下文信息（如检索到的文档片段）。
            **kwargs: 传递给 generate 的其他参数。

        返回：
            str: 模型生成的回复。
        """
        # 如果有上下文，将其拼接在提示词之前
        full_prompt = f"{context}\n\n{prompt}" if context else prompt
        return self.generate(full_prompt, **kwargs)

    def get_model_info(self) -> Dict[str, Any]:
        """
        获取模型元信息

        返回：
            Dict[str, Any]: 包含模型类型、名称和提供商的字典。
        """
        return {
            "type": "llm",
            "name": self.model_name,
            "provider": "openai"
        }


class LocalLLMModel(LLMModel):
    """
    本地 LLM 模型实现（示例）

    用于演示如何接入本地部署的大语言模型（如 Llama.cpp、Ollama 等）。
    当前为简化示例，实际使用时需补充模型加载和推理逻辑。
    """

    def __init__(self, model_path: str, **kwargs):
        """
        初始化本地 LLM 模型

        参数：
            model_path (str): 本地模型文件路径。
            **kwargs: 其他配置参数。
        """
        self.model_path = model_path
        self.kwargs = kwargs

        # 这里应该加载本地模型，示例中留空
        # 实际实现时，可使用 transformers、llama-cpp-python 等库加载模型
        self.model = None

    def generate(self, prompt: str, max_tokens: int = 512, **kwargs) -> str:
        """
        生成文本（示例实现）

        实际应用中应调用本地模型进行推理，此处返回占位文本。
        """
        # 本地模型生成逻辑（示例）
        return f"本地模型处理: {prompt}"

    def inference(self, prompt: str, context: str = "", **kwargs) -> str:
        """通用推理接口"""
        full_prompt = f"{context}\n\n{prompt}" if context else prompt
        return self.generate(full_prompt, **kwargs)

    def get_model_info(self) -> Dict[str, Any]:
        """获取模型元信息"""
        return {
            "type": "llm",
            "name": "local-llm",
            "provider": "local"
        }


class CohereModel(LLMModel):
    """
    Cohere 模型实现

    通过 Cohere 官方 Python SDK 调用其文本生成 API。
    """

    def __init__(self, api_key: str, model_name: str = "command", **kwargs):
        """
        初始化 Cohere 模型

        参数：
            api_key (str): Cohere API 密钥。
            model_name (str): 模型名称，如 "command"、"command-light"。
            **kwargs: 其他 API 参数。
        """
        self.api_key = api_key
        self.model_name = model_name
        self.kwargs = kwargs

        # 尝试导入 Cohere 库并初始化客户端
        try:
            import cohere
            self.cohere = cohere
            self.api = cohere.Client(api_key)
        except ImportError:
            self.cohere = None
            self.api = None

    def generate(self, prompt: str, max_tokens: int = 512, **kwargs) -> str:
        """生成文本（调用 Cohere Generate API）"""
        if not self.cohere:
            return f"Cohere API未配置: {prompt}"

        try:
            response = self.api.generate(
                model=self.model_name,
                prompt=prompt,
                max_tokens=max_tokens,
                **kwargs
            )
            # Cohere 的响应结构与 OpenAI 略有不同
            return response.generations[0].text
        except Exception as e:
            return f"Cohere调用错误: {str(e)}"

    def inference(self, prompt: str, context: str = "", **kwargs) -> str:
        """通用推理接口"""
        full_prompt = f"{context}\n\n{prompt}" if context else prompt
        return self.generate(full_prompt, **kwargs)

    def get_model_info(self) -> Dict[str, Any]:
        """获取模型元信息"""
        return {
            "type": "llm",
            "name": self.model_name,
            "provider": "cohere"
        }


class DeepSeekModel(LLMModel):
    """
    DeepSeek 模型实现（使用新版 OpenAI SDK）
    """

    def __init__(self, api_key: str, model_name: str = "deepseek-chat", api_base: str = None, **kwargs):
        """
        初始化 DeepSeek 模型
        """
        self.api_key = api_key
        self.model_name = model_name
        self.api_base = api_base or "https://api.deepseek.com/v1"
        self.kwargs = kwargs
        self.client = None

        try:
            from openai import OpenAI
            self.client = OpenAI(
                api_key=api_key,
                base_url=self.api_base
            )
            logger.info(f"DeepSeek 客户端初始化成功: {self.api_base}")
        except ImportError:
            logger.error("openai 库未安装")
        except Exception as e:
            logger.error(f"DeepSeek 客户端初始化失败: {e}")

    @retry(max_attempts=3, exceptions=(Exception,))
    @circuit_protected(llm_breaker, fallback=lambda prompt, **kwargs: "DeepSeek服务暂时不可用，请稍后重试")
    def generate(self, prompt: str, max_tokens: int = 512, **kwargs) -> str:
        """生成文本"""
        if not self.client:
            return f"DeepSeek API未配置: {prompt}"

        try:
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_tokens,
                **kwargs
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"DeepSeek调用错误: {str(e)}")
            return f"DeepSeek调用错误: {str(e)}"

    def inference(self, prompt: str, context: str = "", max_tokens: int = 512, **kwargs) -> str:
        """通用推理接口"""
        return self.generate(prompt, max_tokens=max_tokens, **kwargs)

    def get_model_info(self) -> Dict[str, Any]:
        """获取模型元信息"""
        return {
            "type": "llm",
            "name": self.model_name,
            "provider": "deepseek"
        }


# ==================== 嵌入模型实现 ====================

class HuggingFaceEmbeddingModel(EmbeddingModel):
    """
    HuggingFace 嵌入模型实现

    使用 sentence-transformers 库加载预训练模型，将文本转换为向量。
    适用于本地运行，无需网络 API 调用。
    """

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2", **kwargs):
        """
        初始化 HuggingFace 嵌入模型

        参数：
            model_name (str): HuggingFace 模型名称，默认为轻量级的 all-MiniLM-L6-v2。
            **kwargs: 其他参数（如 device 等）。
        """
        self.model_name = model_name
        self.kwargs = kwargs
        self.model = None

        # 尝试加载 sentence-transformers 模型
        try:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(model_name)
        except ImportError:
            # 如果库未安装，模型置为 None，后续调用会返回占位向量
            self.model = None

    def embed(self, text: str) -> List[float]:
        """
        将文本转换为向量嵌入

        参数：
            text (str): 待向量化的文本。

        返回：
            List[float]: 向量表示（维度取决于模型）。若模型未加载，返回 384 维的零向量占位。
        """
        # 模型未加载时返回固定长度的占位向量（384 维）
        if not self.model:
            return [0.0] * 384

        # 使用 sentence-transformers 编码文本并转换为 Python 列表
        if isinstance(text, str):
            return self.model.encode(text).tolist()
        else:
            # 如果传入的是字符串列表，同样处理
            return self.model.encode(text).tolist()

    def inference(self, prompt: str, context: str = "", **kwargs) -> str:
        """
        嵌入模型的推理接口（为保持接口统一）
        实际使用中通常直接调用 embed 方法，此方法用于兼容统一接口。
        """
        # 返回向量的字符串表示，便于调试或传递
        return str(self.embed(prompt))

    def get_model_info(self) -> Dict[str, Any]:
        """获取模型元信息"""
        return {
            "type": "embedding",
            "name": self.model_name,
            "provider": "huggingface"
        }


class QwenEmbeddingModel(EmbeddingModel):
    """
    千问嵌入模型实现（通过 SiliconFlow API）

    调用 SiliconFlow 的 Embedding API 将文本转换为向量。
    """

    def __init__(self, api_key: str, model_name: str = "Qwen/Qwen3-Embedding-4B",
                 api_base: str = "https://api.siliconflow.cn/v1", **kwargs):
        """
        初始化千问嵌入模型

        参数：
            api_key (str): SiliconFlow API 密钥。
            model_name (str): 模型名称。
            api_base (str): API 基础 URL。
            **kwargs: 其他参数。
        """
        self.api_key = api_key
        self.model_name = model_name
        self.api_base = api_base.rstrip('/')
        self.kwargs = kwargs

        # 尝试导入 httpx 用于 API 调用
        try:
            import httpx
            self.httpx = httpx
        except ImportError:
            self.httpx = None
            logger.warning("httpx 未安装，embedding API 调用将不可用")

    @retry(max_attempts=3, exceptions=(Exception,))
    @circuit_protected(embedding_breaker, fallback=lambda text: [0.0] * 1024)
    def embed(self, text: str) -> List[float]:
        """生成文本嵌入向量（调用 SiliconFlow API）"""
        if not self.httpx:
            logger.warning("httpx 未安装，返回占位向量")
            return [0.0] * 1024

        try:
            with self.httpx.Client(timeout=30.0) as client:
                response = client.post(
                    f"{self.api_base}/embeddings",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json"
                    },
                    json={
                        "model": self.model_name,
                        "input": text,
                        "encoding_format": "float"
                    }
                )
                response.raise_for_status()
                result = response.json()

                # 提取 embedding 向量
                if "data" in result and len(result["data"]) > 0:
                    return result["data"][0]["embedding"]
                else:
                    logger.error(f"API 响应格式异常: {result}")
                    return [0.0] * 1024

        except Exception as e:
            logger.error(f"Embedding API 调用失败: {e}")
            return [0.0] * 1024

    def inference(self, prompt: str, context: str = "", **kwargs) -> str:
        """兼容接口"""
        return str(self.embed(prompt))

    def get_model_info(self) -> Dict[str, Any]:
        """获取模型元信息"""
        return {
            "type": "embedding",
            "name": self.model_name,
            "provider": "siliconflow"
        }


# ==================== 重排序模型实现 ====================

class QwenRerankerModel(LLMModel):
    """
    千问重排序模型实现

    重排序模型用于对检索到的候选文档进行精细排序，提高最终答案的准确性。
    本类继承自 LLMModel（因为接口相似），实际重排序通常有专门的 API。
    当前为模拟实现。
    """

    def __init__(self, api_key: str, model_name: str = "Qwen/Qwen3-Reranker-4B", **kwargs):
        """
        初始化千问重排序模型

        参数：
            api_key (str): API 密钥。
            model_name (str): 模型名称。
            **kwargs: 其他参数。
        """
        self.api_key = api_key
        self.model_name = model_name
        self.kwargs = kwargs

        self.model = None

    def generate(self, prompt: str, max_tokens: int = 512, **kwargs) -> str:
        """
        重排序处理（模拟实现）

        实际应调用重排序 API，传入查询和文档列表，返回排序后的结果。
        """
        print(f"使用千问重排序模型: {self.model_name} 处理: {prompt[:50]}...")
        return "重排序处理完成"

    def inference(self, prompt: str, context: str = "", **kwargs) -> str:
        """兼容接口"""
        return self.generate(prompt, **kwargs)

    def get_model_info(self) -> Dict[str, Any]:
        """获取模型元信息"""
        return {
            "type": "reranker",
            "name": self.model_name,
            "provider": "qwen"
        }