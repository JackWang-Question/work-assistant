"""评估模块 - 规则评估 + RAGAS 语义评估"""

__all__ = ["RagasEvaluator"]


def __getattr__(name):
    if name == "RagasEvaluator":
        from backend.evaluation.ragas_evaluator import RagasEvaluator
        return RagasEvaluator
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
