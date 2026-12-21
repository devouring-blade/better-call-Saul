"""Chạy mọi thí nghiệm theo thứ tự (python -m retrieval.experiments), hoặc từng cái:

  python -m retrieval.experiments.bm25             1. tìm theo chữ: BM25 âm tiết, cặp âm tiết, comBM25 theo λ
  python -m retrieval.experiments.chunking         2. ngưỡng cắt chunk
  python -m retrieval.experiments.embedding        3. tìm theo nghĩa: hai model embedding
  python -m retrieval.experiments.hybrid           4. gộp chữ và nghĩa bằng RRF, hằng số k
  python -m retrieval.experiments.query_expansion  5. khái niệm, HyDE, doc2query
  python -m retrieval.experiments.fusion           6. trọng số gộp 9 tín hiệu, bỏ từng tín hiệu
  python -m retrieval.experiments.companion        7. bảng Điều đi kèm, chưa có LLM
  python -m retrieval.experiments.llm_filter       8. LLM lọc
Kết quả in ra màn hình và cất ở retrieval/experiments/results/<tên>.json. Không thí nghiệm nào gọi LLM.
"""
from retrieval.experiments import bm25, chunking, companion, embedding, fusion, hybrid, llm_filter, query_expansion

if __name__ == "__main__":
    for thi_nghiem in (bm25, chunking, embedding, hybrid, query_expansion, fusion, companion, llm_filter):
        print(f"\n{'=' * 100}\n{thi_nghiem.__doc__.splitlines()[0]}")
        thi_nghiem.main()
