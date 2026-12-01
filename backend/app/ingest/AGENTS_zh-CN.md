# app/ingest

把一份 PDF 变成可引用的文本块与可核对的指标行。M3 同时处理文本层 PDF 与扫描件（逐页 OCR 路由）。

- `pdf.py` 抽页面、块、bbox 与文档元数据启发式；`is_thin()` 逐页判定文本层是否可用；`render_pages()` 渲染页面供 OCR。
- `analyte.py` 匹配指标名/别名，把一行解析成 名称/数值/区间/单位/高低标记。
- `seed.py` 持有 20 项指标词典；迁移与测试从这里导入。
- `chunker.py` 按 ~320 字（上限 640）分组块。
- `pipeline.py` 持有状态机与持久化：解析 → 逐页 OCR 路由（`_ocr_thin_pages()`，OCR 行按纵坐标聚类回表格行）→ 结构化 → 分块 → 批量嵌入（`dense` + `model_rev`，失败只跳过向量，绝不让文档失败）→ 索引。

## 约定

- OCR 走 `app/models/ocr.py`（RapidOCR）。OCR 输出要做后清洗（NFKC + 数字组拼接），因为识别器会把数字串拆开。
- 文本层不可用且 OCR 也没产出的页保持"薄"；整份都薄则落 `needs_review / need_ocr`——扫描件绝不产出空指标，也绝不因 OCR 原因标 `failed`。
- 旗标不得匹配单个 `L`；`mmol/L` 会把正常值标低。
- 任何失败都要写 `error_code`；不许静默吞异常。
- 不要复制指标清单。扩展 `seed.py`，迁移从它导入。
- 分块大小是引用粒度的决定；改之前读 `docs/04`。
