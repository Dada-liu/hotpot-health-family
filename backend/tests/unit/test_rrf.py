"""RRF 融合纯函数测试：不依赖数据库与模型。"""

from __future__ import annotations

from app.retrieve.search import ChunkHit, rrf_fuse
from app.store.models import Chunk


def _hit(chunk_id: str, source: str = "lexical") -> ChunkHit:
    chunk = Chunk(id=chunk_id, text="t")
    return ChunkHit(chunk=chunk, score=0.5, matched_terms=[], source=source)


def _ids(hits: list[ChunkHit]) -> list[str]:
    return [h.chunk.id for h in hits]


def test_candidate_in_two_lists_outranks_single_list() -> None:
    lexical = [_hit("a"), _hit("b"), _hit("c")]
    dense = [_hit("c", "dense"), _hit("b", "dense"), _hit("d", "dense")]
    fused = rrf_fuse([(lexical, 0.7), (dense, 1.0)])
    # b、c 两路都在且 dense 权重更高：c 在 dense 里排第 1，总分最高
    assert _ids(fused)[0] == "c"
    assert set(_ids(fused)) == {"a", "b", "c", "d"}


def test_single_list_rank_beyond_10_dropped() -> None:
    lexical = [_hit(f"lx{i}") for i in range(20)]
    dense = [_hit(f"dx{i}", "dense") for i in range(20)]
    fused = rrf_fuse([(lexical, 0.7), (dense, 1.0)])
    # 两路无交集：各自只保留前 10
    assert len(fused) == 20
    assert "lx10" not in _ids(fused)
    assert "dx10" not in _ids(fused)


def test_higher_weight_wins_tie() -> None:
    first = [_hit("x"), _hit("y")]
    second = [_hit("y", "dense"), _hit("x", "dense")]
    fused = rrf_fuse([(first, 0.7), (second, 1.0)])
    # 名次互补、权重不同：dense 权重高，y 在 dense 里第 1，得分更高
    assert _ids(fused)[0] == "y"
