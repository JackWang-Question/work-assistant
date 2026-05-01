"""
插件模型管理器
负责管理和加载不同类型的AI模型插件

本模块实现了一个轻量级的插件化模型管理框架，核心功能包括：
1. 模型工厂注册：将模型名称与具体的模型类关联起来。
2. 模型实例缓存：避免重复加载同一模型，节省内存和初始化时间。
3. 配置管理：支持为每个模型类型预设默认配置，也可在加载时动态覆盖。

使用场景：
- 在 RAG 系统中，需要灵活切换嵌入模型（Embedding）和生成模型（LLM）。
- 支持多种后端（OpenAI、HuggingFace、本地模型等）的统一加载接口。
"""
from typing import Dict, Any, Type
from backend.models.model_interface import AIModel
import importlib.util
import os


class PluginModelManager:
    """
    插件模型管理器

    采用“工厂模式 + 单例缓存”的设计：
    - 工厂模式：通过注册的模型类（工厂）来创建具体模型实例，解耦使用方和实现方。
    - 单例缓存：同一个模型名称在整个应用生命周期中只加载一次，后续请求直接返回已加载实例。

    属性：
        loaded_models (Dict[str, AIModel]): 缓存已加载的模型实例，键为模型名称。
        model_factories (Dict[str, Type[AIModel]]): 存储模型名称到对应类（工厂）的映射。
        model_configs (Dict[str, Dict[str, Any]]): 存储各模型类型的默认配置，可在注册时指定。
    """

    def __init__(self):
        """初始化插件模型管理器

        功能：
            创建三个核心字典，用于后续的模型注册、缓存和配置管理。
        """
        # 缓存已加载的模型实例，键为模型名称（如 "openai", "huggingface"）
        self.loaded_models: Dict[str, AIModel] = {}
        # 存储模型名称到具体实现类的映射（工厂注册表）
        self.model_factories: Dict[str, Type[AIModel]] = {}
        # 存储各模型类型的默认配置（如 API 密钥、模型路径等）
        self.model_configs: Dict[str, Dict[str, Any]] = {}

    def register_model_factory(
            self,
            model_name: str,
            model_class: Type[AIModel],
            config: Dict[str, Any] = None
    ):
        """
        注册模型工厂

        将一个模型名称与对应的实现类关联起来，并可附带默认配置。
        后续通过 load_model 即可使用该名称来创建模型实例。

        参数：
            model_name (str): 模型标识名称，如 "openai"、"local"。
            model_class (Type[AIModel]): 实现了 AIModel 接口的具体模型类。
            config (Dict[str, Any], optional): 该模型的默认配置字典。
                例如对于 OpenAI 模型可包含 {"api_key": "sk-xxx", "model": "gpt-4"}。

        功能：
            1. 将 model_class 存入 model_factories 映射表。
            2. 若提供了 config，则将其存入 model_configs，供加载时使用。
        """
        # 将模型类注册到工厂字典中
        self.model_factories[model_name] = model_class
        # 如果提供了配置，则保存为默认配置
        if config:
            self.model_configs[model_name] = config

    def load_model(self, model_name: str, config: Dict[str, Any] = None) -> AIModel:
        """
        加载模型实例

        这是管理器的核心方法。它根据模型名称返回一个可用的模型实例。
        采用“缓存优先”策略：若模型已加载，则直接返回缓存实例；
        否则根据注册的工厂类和配置创建新实例，并缓存起来。

        参数：
            model_name (str): 要加载的模型名称，必须已通过 register_model_factory 注册。
            config (Dict[str, Any], optional): 加载时动态指定的配置。
                若提供，将覆盖注册时的默认配置。允许同一模型类型使用不同参数创建多个实例吗？
                注意：当前实现中，一旦模型被缓存，后续用不同 config 调用 load_model
                仍会返回首次创建的实例（缓存优先）。若需要支持多实例，可修改策略。

        返回：
            AIModel: 实现了 AIModel 接口的模型实例。

        异常：
            ValueError: 如果 model_name 未在工厂中注册。

        功能：
            1. 检查 loaded_models 缓存，若命中则直接返回。
            2. 验证 model_name 是否已注册，未注册则抛出异常。
            3. 获取对应的模型类，并确定最终配置（动态配置优先，否则使用默认配置）。
            4. 使用配置字典实例化模型对象（**model_config）。
            5. 将新实例存入缓存，并返回。
        """
        # 缓存命中：直接返回已加载的实例，避免重复初始化开销
        if model_name in self.loaded_models:
            return self.loaded_models[model_name]

        # 验证模型是否已注册
        if model_name not in self.model_factories:
            raise ValueError(f"未知的模型类型: {model_name}")

        # 获取对应的模型类（工厂）
        model_class = self.model_factories[model_name]
        # 确定最终使用的配置：优先使用本次传入的 config，若未提供则使用注册时的默认配置
        model_config = config or self.model_configs.get(model_name, {})

        # 实例化模型对象，使用 **model_config 将字典展开为关键字参数
        model_instance = model_class(**model_config)
        # 将新创建的实例缓存起来
        self.loaded_models[model_name] = model_instance

        return model_instance

    def unload_model(self, model_name: str):
        """
        卸载模型

        从缓存中移除指定名称的模型实例，释放其占用的资源（如 GPU 显存、内存）。
        注意：该方法仅删除管理器的引用，模型对象自身的资源释放依赖于其析构函数
        或显式的 cleanup 方法（应在 AIModel 接口中定义）。

        参数：
            model_name (str): 要卸载的模型名称。

        功能：
            若模型存在于 loaded_models 缓存中，则将其删除。
            若模型不存在，则静默忽略（无异常）。
        """
        if model_name in self.loaded_models:
            del self.loaded_models[model_name]