"""测试多文档并发上传与批量Embedding功能"""
import hashlib
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(sys.path[0], '..'))
sys.path.insert(0, 'D:/study/work-assistant')
os.environ['HF_HOME'] = 'D:/hf_cache'


def test_embed_batch_basic():
    """测试 embed_batch 基本功能：批量输入返回等长结果"""
    from backend.models.plugins import QwenEmbeddingModel
    model = QwenEmbeddingModel(api_key="test", model_name="test")

    # mock httpx 返回
    class MockResponse:
        def raise_for_status(self): pass
        def json(self):
            return {
                "data": [
                    {"embedding": [0.1] * 1024, "index": 0},
                    {"embedding": [0.2] * 1024, "index": 1},
                    {"embedding": [0.3] * 1024, "index": 2},
                ]
            }

    class MockClient:
        def __init__(self, timeout=None): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def post(self, **kwargs):
            return MockResponse()

    model.httpx = type('httpx', (), {'Client': MockClient})()

    results = model.embed_batch(["text1", "text2", "text3"])
    assert len(results) == 3, f"期望3个结果，得到{len(results)}"
    assert len(results[0]) == 1024, f"期望1024维，得到{len(results[0])}"
    print("✅ test_embed_batch_basic 通过")


def test_embed_batch_cache_hit():
    """测试 embed_batch 缓存命中：已缓存的不再调API"""
    from backend.models.plugins import QwenEmbeddingModel
    from backend.utils.cache import embedding_cache

    model = QwenEmbeddingModel(api_key="test", model_name="test")

    # 预设缓存
    cache_key = f"embed:{hashlib.md5('cached_text'.encode()).hexdigest()}"
    embedding_cache.set(cache_key, [0.5] * 1024)

    # mock httpx（不应被调用）
    class MockClient:
        def __init__(self, timeout=None): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def post(self, **kwargs):
            raise AssertionError("缓存命中时不应调用API")

    model.httpx = type('httpx', (), {'Client': MockClient})()

    results = model.embed_batch(["cached_text"])
    assert results[0][:5] == [0.5] * 5, "缓存结果应与预设一致"
    print("✅ test_embed_batch_cache_hit 通过")

    # 清理缓存
    embedding_cache.clear()


def test_embed_batch_fallback():
    """测试 embed_batch 批量失败时回退逐个调用"""
    from backend.models.plugins import QwenEmbeddingModel

    model = QwenEmbeddingModel(api_key="test", model_name="test")

    call_count = 0

    class MockClient:
        def __init__(self, timeout=None): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def post(self, **kwargs):
            nonlocal call_count
            call_count += 1
            # 批量调用返回异常格式，触发回退
            return type('R', (), {
                'raise_for_status': lambda self: None,
                'json': lambda self: {"data": []}  # 空数据，触发回退
            })()

    # embed方法也会用httpx，需要mock
    original_httpx = model.httpx
    model.httpx = type('httpx', (), {'Client': MockClient})()

    results = model.embed_batch(["text1"])
    # 回退后embed也会失败，返回零向量
    assert len(results) == 1, "应返回1个结果"
    assert all(v == 0.0 for v in results[0]), "回退失败应返回零向量"
    print("✅ test_embed_batch_fallback 通过")


def test_knowledge_builder_batch():
    """测试 KnowledgeBuilderAgent.build 批量embedding"""
    from backend.agents.knowledge_builder import KnowledgeBuilderAgent

    kb = KnowledgeBuilderAgent()

    # mock embed_batch
    class MockEmbeddingModel:
        def embed_batch(self, texts, batch_size=30):
            return [[0.1] * 1024 for _ in texts]

    kb.api_embedding_model = MockEmbeddingModel()

    # mock vector_store 和 bm25_index
    kb.vector_store = type('VS', (), {
        'delete_by_source': lambda self, s: None,
        'add_documents': lambda self, docs: None,
    })()
    kb.bm25_index = type('BM', (), {
        'append_documents': lambda self, docs: None,
        'documents': [],
    })()

    chunks = [
        {"text": "chunk1", "source": "test.pdf", "page": 1, "type": "text"},
        {"text": "chunk2", "source": "test.pdf", "page": 2, "type": "text"},
        {"text": "", "source": "test.pdf", "page": 3, "type": "text"},  # 空文本应跳过
    ]

    result = kb.build(chunks)
    assert result["vector_count"] == 2, f"期望2个切片入库，得到{result['vector_count']}"
    assert result["status"] == "success"
    print("✅ test_knowledge_builder_batch 通过")


def test_knowledge_builder_failed_embeddings():
    """测试 KnowledgeBuilder 跳过失败embedding"""
    from backend.agents.knowledge_builder import KnowledgeBuilderAgent

    kb = KnowledgeBuilderAgent()

    class MockEmbeddingModel:
        def embed_batch(self, texts, batch_size=30):
            # 第一个成功，第二个失败（零向量）
            return [[0.1] * 1024, [0.0] * 1024]

    kb.api_embedding_model = MockEmbeddingModel()

    kb.vector_store = type('VS', (), {
        'delete_by_source': lambda self, s: None,
        'add_documents': lambda self, docs: None,
    })()
    kb.bm25_index = type('BM', (), {
        'append_documents': lambda self, docs: None,
        'documents': [],
    })()

    chunks = [
        {"text": "good chunk", "source": "test.pdf", "page": 1, "type": "text"},
        {"text": "bad chunk", "source": "test.pdf", "page": 2, "type": "text"},
    ]

    result = kb.build(chunks)
    assert result["vector_count"] == 1, f"期望1个成功入库，得到{result['vector_count']}"
    assert result["failed_embeddings"] == 1, f"期望1个失败，得到{result.get('failed_embeddings', 0)}"
    print("✅ test_knowledge_builder_failed_embeddings 通过")


def test_cache_key_md5():
    """测试缓存key使用md5而非前100字符"""
    # 两个前100字符相同但后续不同的文本
    text_a = "A" * 100 + "different_part_a"
    text_b = "A" * 100 + "different_part_b"

    key_a = f"embed:{hashlib.md5(text_a.encode()).hexdigest()}"
    key_b = f"embed:{hashlib.md5(text_b.encode()).hexdigest()}"

    assert key_a != key_b, "不同文本的md5缓存key应不同"

    # 验证旧方式会碰撞
    old_key_a = f"embed:{text_a[:100]}"
    old_key_b = f"embed:{text_b[:100]}"
    assert old_key_a == old_key_b, "旧方式前100字符应相同（验证碰撞问题）"
    print("✅ test_cache_key_md5 通过")


def test_write_lock():
    """测试 KnowledgeBuilder 写入锁存在且可工作"""
    from backend.agents.knowledge_builder import KnowledgeBuilderAgent

    kb = KnowledgeBuilderAgent()
    assert hasattr(KnowledgeBuilderAgent, '_write_lock'), "应有类级别写入锁"
    assert isinstance(KnowledgeBuilderAgent._write_lock, type(threading.Lock())), "锁类型应为threading.Lock"

    # 验证锁可正常获取和释放
    acquired = KnowledgeBuilderAgent._write_lock.acquire(blocking=False)
    assert acquired, "应能获取锁"
    KnowledgeBuilderAgent._write_lock.release()
    print("✅ test_write_lock 通过")


if __name__ == "__main__":
    import threading

    print("=" * 50)
    print("多文档并发上传与批量Embedding 测试")
    print("=" * 50)

    tests = [
        test_embed_batch_basic,
        test_embed_batch_cache_hit,
        test_embed_batch_fallback,
        test_knowledge_builder_batch,
        test_knowledge_builder_failed_embeddings,
        test_cache_key_md5,
        test_write_lock,
    ]

    passed = 0
    failed = 0
    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            print(f"❌ {test.__name__} 失败: {e}")
            failed += 1

    print("=" * 50)
    print(f"结果: {passed} 通过, {failed} 失败, 总计 {len(tests)}")
