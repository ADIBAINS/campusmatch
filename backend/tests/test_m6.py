from campusmatch.search.reranker import rerank_candidates


def test_reranker_only_reorders_top_twenty_with_stable_ties():
    rows = [{"id": str(index).zfill(2)} for index in range(23)]

    class Scorer:
        def score(self, query, candidates):
            assert query == "backend" and len(candidates) == 20
            return [0] * 19 + [2]

    reranked, scored = rerank_candidates("backend", rows, Scorer())
    assert reranked[0]["id"] == "19"
    assert reranked[1:20] == rows[:19]
    assert reranked[20:] == rows[20:]
    assert len(scored) == 20
