"""Chạy mọi thí nghiệm theo thứ tự (python -m retrieval.experiments), hoặc từng cái:

  python -m retrieval.experiments.bm25             1. khớp chữ: BM25 âm tiết, cặp âm tiết, comBM25 theo λ
  python -m retrieval.experiments.chunking         2. ngưỡng cắt chunk
  python -m retrieval.experiments.embedding        3. khớp nghĩa: hai model embedding
  python -m retrieval.experiments.hybrid           4. gộp chữ và nghĩa bằng RRF, hằng số k
  python -m retrieval.experiments.query_expansion  5. khái niệm, HyDE, doc2query
  python -m retrieval.experiments.fusion           6. trọng số gộp 9 tín hiệu, bỏ từng tín hiệu
  python -m retrieval.experiments.companion        7. bảng Điều đi kèm, chưa có LLM
  python -m retrieval.experiments.llm_filter       8. LLM lọc
  python -m retrieval.experiments.granularity      9. chỉ mục có khoản, điểm hay chỉ tên Điều
  python -m retrieval.experiments.signal_pruning  10. bỏ bớt tín hiệu, từ 9 xuống 5
Kết quả in ra màn hình và cất ở retrieval/experiments/results/<tên>.json. Không thí nghiệm nào gọi LLM, trừ llm_filter
và signal_pruning khi chạy với --goi. Thí nghiệm 1-9 đo trên bộ tìm 9 tín hiệu (extra_signals.py).
"""
from retrieval.experiments import (bm25, chunking, companion, embedding, fusion, granularity, hybrid, llm_filter,
                                   query_expansion, signal_pruning)

if __name__ == "__main__":
    for thi_nghiem in (bm25, chunking, embedding, hybrid, query_expansion, fusion, companion, llm_filter, granularity,
                       signal_pruning):
        print(f"\n{'=' * 100}\n{thi_nghiem.__doc__.splitlines()[0]}")
        thi_nghiem.main()
