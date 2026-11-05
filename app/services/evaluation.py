"""检索评估：用一组带标准答案的 query，算 recall@k 和 MRR。"""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class EvalCase:
    query: str
    expected_ids: tuple[str, ...]


EVAL_CASES: tuple[EvalCase, ...] = (
    EvalCase("检索增强生成怎么工作", ("q01",)),
    EvalCase("怎么把长文本切成小块", ("q02",)),          # 改写问法，容易漏
    EvalCase("向量检索 top-k 怎么选", ("q03",)),
    EvalCase("FastAPI 依赖注入", ("q04",)),
    EvalCase("登录凭证为什么不用存在服务端", ("q05",)),   # 改写问法
    EvalCase("SQLAlchemy Session 关闭", ("q06",)),
    EvalCase("大模型输出怎么变成程序能直接用的数据", ("q07",)),
    EvalCase("Docker Compose 启动服务", ("q08",)),
)


def evaluate(search_fn: Callable[[str, int], list[dict]], top_k: int = 3) -> dict:
    """search_fn(query, top_k) -> [{"id": ...}, ...]。"""
    if top_k <= 0:
        raise ValueError("top_k 必须大于 0")

    details: list[dict] = []
    hit_count = 0
    reciprocal_rank_sum = 0.0

    for case in EVAL_CASES:
        hits = search_fn(case.query, top_k)
        retrieved_ids = [hit["id"] for hit in hits]
        rank = next(
            (
                index + 1
                for index, doc_id in enumerate(retrieved_ids)
                if doc_id in case.expected_ids
            ),
            None,
        )
        if rank is not None:
            hit_count += 1
            reciprocal_rank_sum += 1.0 / rank

        details.append(
            {
                "query": case.query,
                "expected": list(case.expected_ids),
                "retrieved": retrieved_ids,
                "rank": rank,
                "hit": rank is not None,
            }
        )

    total = len(EVAL_CASES)
    return {
        "top_k": top_k,
        "recall_at_k": round(hit_count / total, 4),
        "mrr": round(reciprocal_rank_sum / total, 4),
        "cases": details,
    }