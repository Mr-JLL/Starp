"""多文件语义检索：按问题相关度返回片段及分数。"""
import json
import math
import urllib.error
import urllib.request
from pathlib import Path

from model_client import ModelError, load_config


def rank_chunks(chunks, scores):
    if len(chunks) != len(scores):
        raise ValueError(f"片段数量（{len(chunks)}）与分数数量（{len(scores)}）不一致。")
    pairs = list(zip(chunks, scores))
    return sorted(pairs, key=lambda item: item[1], reverse=True)


def cosine_similarity(a, b):
    if not a or len(a) != len(b):
        raise ValueError("向量不能为空且维度必须一致。")
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        raise ValueError("不能计算零向量的相似度。")
    return sum(x * y for x, y in zip(a, b)) / (norm_a * norm_b)


def embed_texts(texts):
    # 分批请求，但保持原顺序，所有片段最后统一排序。
    vectors = []
    batch_size = 16
    for start in range(0, len(texts), batch_size):
        vectors.extend(_embed_batch(texts[start:start + batch_size]))
    return vectors


def _embed_batch(texts):
    config = load_config(Path(__file__).with_name('.env'))
    key = config.get('EMBEDDING_API_KEY', '').strip()
    model = config.get('EMBEDDING_MODEL', '').strip()
    base = config.get('EMBEDDING_BASE_URL', '').strip().rstrip('/')
    if not key or not model or not base:
        raise ValueError('请配置 EMBEDDING_API_KEY、EMBEDDING_MODEL 和 EMBEDDING_BASE_URL。')
    request = urllib.request.Request(
        base + '/embeddings',
        data=json.dumps({'model': model, 'input': texts}, ensure_ascii=False).encode('utf-8'),
        headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
        method='POST',
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        raise ModelError(f'向量服务返回 HTTP {exc.code}。') from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ModelError('向量服务连接失败或响应无效。') from exc
    try:
        items = sorted(result['data'], key=lambda item: item['index'])
        if [item['index'] for item in items] != list(range(len(texts))):
            raise ValueError
        vectors = [item['embedding'] for item in items]
        if not all(isinstance(v, list) and v and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in v) for v in vectors):
            raise ValueError
        return vectors
    except (KeyError, TypeError, ValueError) as exc:
        raise ModelError('向量服务没有返回有效的向量数据。') from exc


def search_vectors(question, chunks, embed=embed_texts):
    texts=[]
    for chunk in chunks:
        texts.append(chunk[1].text)
    if not question.strip():
        raise ValueError('问题不能为空。')
    if not texts:
        return []
    vectors = embed([question] + texts)
    if len(vectors) != len(texts) + 1:
        raise ValueError('返回的向量数量与输入不一致。')
    scores = [cosine_similarity(vectors[0], vector) for vector in vectors[1:]]
    return rank_chunks(chunks, scores)
