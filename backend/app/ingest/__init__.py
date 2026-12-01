"""M1 文档解析流水线：PDF → 页面/块 → 指标 → 分块 → 索引。

M1.1 只用文本层（PyMuPDF），扫描件标记 needs_review/need_ocr，等 OCR 服务接入。
契约见 docs/04-document-pipeline.md。
"""

from __future__ import annotations
