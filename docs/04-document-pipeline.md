# 文档接入与解析

状态：v0.1

上游：[03-architecture.md](03-architecture.md) ADR-03/ADR-05

下游：[05-retrieval-and-qa.md](05-retrieval-and-qa.md)（消费 chunk 与 lab\_result）、[06-data-model-and-api.md](06-data-model-and-api.md)（表结构）、[08-evaluation.md](08-evaluation.md)（解析质量评测）

## 1. 这一段要解决什么

一份体检报告进系统，要同时产出三种东西：



1. **可读的原文**（分页、可高亮）—— 给 "看"。

2. **可检索的文本块**（chunk + 位置）—— 给 "问叙述"。

3. **可计算的结构化记录**（指标行、用药、费用）—— 给 "问数字"。

三者必须指回同一处：任何一个结构化字段都能点回它所在的页与框。

## 2. 输入与格式



| 格式                                   | 处理方式                        | 说明                 |
| ------------------------------------ | --------------------------- | ------------------ |
| PDF（有文本层）                            | `pdf_text`：PyMuPDF 抽文本 + 坐标 | 最快最准，优先走这条         |
| PDF（扫描 / 图片型）                        | 渲染为 200-300 DPI PNG → `ocr` | 逐页判定，同一 PDF 可混合    |
| JPG/JPEG、PNG、WebP、BMP、TIFF、HEIC/HEIF | 先转多页 PDF，再走主管线              | 无文本层，逐页自动路由到 `ocr` |
| GIF 及其他格式                            | 拒绝（415 `unsupported_media`） | 不支持动图与办公文档         |

图片转 PDF（`ingest/image.py`）：Pillow 打开并 `verify()` → `exif_transpose` 纠正手机拍照方向 → 去 alpha（白底合成）转 RGB → 多帧 TIFF 每帧一页全部写入 → 像素超 50MP 拒绝（防 decompression bomb）、最长边超 3000px 等比降采样 → 页面尺寸按 200 DPI 从像素换算成点。转换后落库 `mime=application/pdf`、`file_size` 记转换后大小；重复检测仍用原始上传字节的 `sha256`。格式判定按 magic bytes + 扩展名交叉校验，不信 content-type（iPhone HEIC 常是 `application/octet-stream`）；HEIC 依赖 pillow-heif，缺解码器返回 415 并明确提示。

限制：单文件 ≤ 25MB、≤ 300 页；同一 `sha256` 直接命中已有文档，提示 "已存在" 并提供跳转。

## 3. 状态机



```
uploaded
  └─(classify)──> classified
                    └─(parse)──> parsed
                                  └─(structure)──> structured
                                                    └─(chunk)──> chunked
                                                                  └─(embed)──> indexed
                                                                                ├─(auto ok)──> confirmed
                                                                                └─(低置信)──> needs_review ──(用户确认)──> confirmed
任意阶段异常 ──> failed(reason_code) ──(重试)──> 回到失败阶段
```



| 阶段        | 输入             | 输出                                                                         | 幂等键                                           |
| --------- | -------------- | -------------------------------------------------------------------------- | --------------------------------------------- |
| classify  | 文件 + 首页文本      | `doc_type, member_id, org, doc_date, confidence`                           | `document_id, "classify", classifier_version` |
| parse     | 文件             | `page[]`, `block[]`                                                        | `document_id, "parse", parser_name@version`   |
| structure | blocks         | `lab_result[]`, `medication[]`, `cost_item[]`, `invoice`, `clinical_event` | `document_id, "structure", extractor_version` |
| chunk     | blocks + 结构化结果 | `chunk_parent[]`, `chunk[]`                                                | `document_id, "chunk", chunker_version`       |
| embed     | chunk 文本       | `dense, sparse`                                                            | `document_id, "embed", model_name@revision`   |
| index     | 向量 + 元数据       | `chunk` 行落库，`tsv` 生成                                                       | `chunk_id` 唯一                                 |

重跑规则：换解析器或改分块规则 → 生成新 `document_version`，旧 chunk 标 `superseded_at` 并退出检索，30 天后由保留任务清理。

## 4. 分类（classify）

先规则、后模型，模型只在规则不确定时兜底。

**文档类型**（`doc_type`）：



| 值                        | 判定线索                                 |
| ------------------------ | ------------------------------------ |
| `exam_report` 体检报告       | 标题含 "健康体检 / 体检报告"；含 "总检结论"           |
| `lab_report` 化验单         | 表格列含 "项目 / 结果 / 单位 / 参考值"；含 "检验报告"   |
| `outpatient_note` 门诊病历   | 含 "主诉 / 现病史 / 诊断 / 处理"               |
| `discharge_summary` 出院小结 | 含 "入院日期 / 出院日期 / 出院诊断 / 出院医嘱"        |
| `imaging_report` 影像报告    | 含 "检查部位 / 影像所见 / 诊断意见"（CT/MR/US/X 线） |
| `prescription` 处方        | 含 "用法用量 / 规格 / 数量" 表格                |
| `billing` 费用清单           | 含 "项目名称 / 单价 / 数量 / 金额 / 医保"         |
| `invoice` 发票             | 含 "发票代码 / 价税合计" 或医疗收费票据版式            |
| `vaccine` 接种记录           | 含 "疫苗名称 / 剂次 / 接种日期"                 |
| `other`                  | 兜底                                   |

**成员归属**：候选人来自家庭档案的姓名、身份证后 4 位、年龄、性别。三者一致才自动绑定；只有姓名命中时置信度封顶 0.7，进待确认。**父子 / 母女同姓同名不猜**，直接要求用户选。

**机构与日期**：机构取页眉 / 抬头最长匹配（词典 + 正则 "XX 医院 / XX 卫生院 / XX 体检中心"）；日期取 "报告日期 > 采样日期 > 打印日期"，全部失败则留空并要求补。

## 5. 解析（parse）

### 5.1 文本层判定

逐页判断，不在文档级一刀切：



```
text = page.get_text("text")
if len(text.strip()) >= 80 and cid_glyph_ratio(page) < 0.2:
    route = "text"
else:
    route = "ocr"
```

`cid_glyph_ratio` 用来识别 "有文本层但全是乱码 / CID 字体" 的嵌入字体问题 —— 这类 PDF 看起来能选中文字，实际抽出来是 `(cid:123)`。

### 5.2 统一块模型

无论走哪条解析器，输出统一为 `Block`：



```
{
  "block_id": "b_0007",
  "page_no": 2,
  "type": "table",
  "bbox": [72.0, 310.5, 523.4, 688.0],
  "text": "",
  "table": {
    "n_rows": 12,
    "n_cols": 5,
    "header": ["项目", "结果", "单位", "参考区间", "提示"],
    "cells": [
      {"r": 1, "c": 0, "text": "肌酐", "bbox": [72, 330, 180, 346], "conf": 0.98},
      {"r": 1, "c": 1, "text": "112",  "bbox": [190, 330, 240, 346], "conf": 0.99}
    ],
    "merged_cells": [{"r": 0, "c0": 0, "c1": 1}]
  },
  "conf": 0.93,
  "reading_order": 7
}
```

要求：



* `bbox` 用 PDF 点坐标（左下原点），前端按页高换算成像素。

* 表格必须保留**单元格级 bbox**，否则引用只能高亮整块，无法高亮到 "肌酐 112" 这一行。

* `conf` 来自 OCR 置信度或版面模型分数；文本层直抽默认 0.99。

* `reading_order` 由版面分析给出，跨栏文档靠它恢复顺序。

### 5.3 解析器选择



| 条件                    | 解析器                                   |
| --------------------- | ------------------------------------- |
| 文本层可用                 | `pdf_text`（PyMuPDF）                   |
| 扫描件 / 图片，且 `ocr` 服务在线 | `paddleocr_vl`                        |
| `ocr` 不可用             | 标记 `failed(ocr_unavailable)`，提示用户稍后重试 |
| 用户显式开启 "外部解析"         | 允许 `textin`（商业），需二次确认                 |

## 6. 结构化（structure）

这一节是整个 pipeline 里最影响产品价值的部分。

### 6.1 指标行抽取

输入：`type=table` 且表头匹配（"项目 / 名称 / 检验项目" + "结果 / 测定值" + "单位" + "参考"）。

输出 `lab_result`：



```
{
  "document_id": "doc_01H...",
  "block_id": "b_0007",
  "page_no": 2,
  "row_no": 7,
  "analyte_id": "creatinine",
  "raw_name": "肌酐(CREA)",
  "raw_value": "112",
  "value_num": 112.0,
  "value_text": null,
  "unit_raw": "μmol/L",
  "unit_norm": "umol/L",
  "ref_raw": "57-97",
  "ref_low": 57.0,
  "ref_high": 97.0,
  "ref_text": null,
  "flag": "H",
  "flag_source": "derived",
  "specimen": "serum",
  "confidence": 0.96,
  "bbox": [72, 330, 523, 348]
}
```

字段规则：



| 字段             | 规则                                                                                            |
| -------------- | --------------------------------------------------------------------------------------------- |
| `value_num`    | 去掉 `↑↓HL*` 等标记、千分位、全角数字后转 float；"阴性 / 阳性 / 未见异常" 进 `value_text`，`value_num=null`              |
| `unit_norm`    | 单位归一表匹配；未知单位原样保留并在 `unit_raw` 标记                                                              |
| `ref_low/high` | 解析 `57-97`、`57~97`、`0.0-10.0`、`3.9--6.1`（负号）、`<5.0`（→ high=5.0 开区间）、`≤5.0`、`阴性`（进 `ref_text`） |
| `flag`         | 源文档有 `↑/↓/H/L/高/低` → `flag_source="source"`；否则按区间推导 → `"derived"`；区间缺失 → `"unknown"`          |
| 性别 / 年龄区间      | 若原文给 "男 3.5-9.5 女 3.0-8.5"，按成员性别取一列，另一列存 `ref_by_sex`；取不到则 `flag="unknown"`，**不推断**           |

硬约束：`flag` 不得在缺少区间时给 "正常"。这是产品红线（见 09 第 5 节）。

M5 实装口径：缺少原文参考区间时 `flag="unknown"`，即使原文带 ↑/↓ 也不据此派生 flag（原文标记保留在 `source_text`）；单位缺失时 `unit=NULL`，不回填词典默认单位。

### 6.2 指标词典（analyte）



```
{
  "analyte_id": "creatinine",
  "canonical_name": "肌酐",
  "aliases": ["肌酐", "CREA", "Cr", "血肌酐", "肌酐(酶法)"],
  "default_unit": "umol/L",
  "specimen": ["serum", "urine"],
  "loinc": "2160-0"
}
```

匹配顺序：精确别名 → 去括号 / 空格 / 大小写归一 → 模糊（编辑距离 ≤ 2 且长度 ≥ 3）→ 未命中则新建 `analyte` 候选（`status=candidate`），人工确认后合入。

v1 内置 200 项常用指标（血常规、肝肾功能、血脂、血糖、甲功、尿常规、肿瘤标志物常见项、心肌酶）。词典维护在 `data/dict/analytes.yaml`，随迁移加载。

### 6.3 单位换算

只在**同一指标**内换算，且记录原值：



| 指标   | 原始 → 归一          | 系数      |
| ---- | ---------------- | ------- |
| 肌酐   | mg/dL → μmol/L   | ×88.4   |
| 血糖   | mg/dL → mmol/L   | ×0.0555 |
| 胆固醇  | mg/dL → mmol/L   | ×0.0259 |
| 甘油三酯 | mg/dL → mmol/L   | ×0.0113 |
| 血红蛋白 | g/dL → g/L       | ×10     |
| 白细胞  | 10^3/μL → 10^9/L | ×1      |

规则：



* 只在 "已知指标 + 已知单位对" 时换算；未知组合不猜。

* 换算后同时保留 `value_raw`、`unit_raw`，趋势图用 `value_num + unit_norm`，原文展示用 raw。

* 趋势聚合时若同一指标存在两种 `unit_norm`，**分组展示**并提示，不强行合并。

### 6.4 其他结构化对象



| 对象               | 来源                 | 关键字段                                                                                        |
| ---------------- | ------------------ | ------------------------------------------------------------------------------------------- |
| `clinical_event` | 门诊病历 / 出院小结 / 影像报告 | `event_type, visit_date, org, department, chief_complaint, diagnosis[], doctor`             |
| `medication`     | 处方 / 出院医嘱          | `drug_name, spec, dose, frequency, route, start_date, end_date, days`                       |
| `cost_item`      | 费用清单               | `item_name, category, unit_price_cents, qty, amount_cents, insurance_cents, self_pay_cents` |
| `invoice`        | 发票                 | `invoice_no, issue_date, total_cents, payer, org`                                           |

金额一律**以分为单位存整数**，禁止 float。

### 6.5 置信度与待确认



| 档位     | 条件                                | 行为                                             |
| ------ | --------------------------------- | ---------------------------------------------- |
| high   | 表格结构完整、单元格 conf ≥ 0.9、词典命中、区间解析成功 | 自动入档，`review_status=auto`                      |
| medium | 任一条件不满足但主体可读                      | 入档 + 进待确认，`review_status=pending`              |
| low    | 表格错行 / 列错位 / 关键值缺失                | 不写结构化值，只留 `raw` 片段供人工填，`review_status=pending` |

待确认队列的排序：`low` 优先、异常指标优先、近期文档优先。一次确认会记 `confirmed_by/confirmed_at/original_value`，用于后续统计 "哪类模板最容易错"。

## 7. 分块（chunk）

### 7.1 两条轨道的切法



| 内容              | child（检索单元）                                    | parent（生成上下文）   |
| --------------- | ---------------------------------------------- | --------------- |
| 指标表             | 表头 + 5-15 行，一行一条文本（"肌酐 112 μmol/L 参考 57-97 ↑"） | 整张表 + 表题        |
| 报告叙述（总检结论、影像所见） | 240-360 字，按句 / 段边界切，重叠 60 字                    | 该小节全文（≤ 1800 字） |
| 医生意见 / 医嘱       | 单条独立成块（一条医嘱一个 child）                           | 所属小节            |
| 费用清单            | 按类别聚合（检查 / 药品 / 材料）                            | 整页表格            |
| 发票              | 一张发票一个 child                                   | 同左              |

child 文本前缀固定为标题路径，提升嵌入质量：



```
【2026 年度健康体检 > 生化检查 > 肝功能】肌酐(CREA) 112 μmol/L，参考区间 57-97，偏高。
```

### 7.2 不做什么



* 不跨表切：一张表的行不会被拆到两个 parent。

* 不把结论和小结混进指标行：`总检结论` 单独成 parent，因为它是 "医生说了什么" 的主要证据。

* 不做固定 512 token 切分：体检报告的语义单位是 "行" 和 "小节"，不是 token。

### 7.3 chunk 必须携带的元数据



```
{
  "chunk_id": "ck_01H...",
  "document_id": "doc_01H...",
  "document_version": 1,
  "parent_id": "cp_01H...",
  "member_id": "mem_01H...",
  "doc_type": "exam_report",
  "doc_date": "2026-03-14",
  "org": "XX市第一医院",
  "page_no": 2,
  "bbox": [72, 330, 523, 348],
  "char_start": 812,
  "char_end": 869,
  "heading_path": ["2026 年度健康体检", "生化检查", "肝功能"],
  "block_ids": ["b_0007"],
  "chunk_version": 3,
  "is_current": true
}
```

`char_start/char_end` 是相对**该页拼接文本**的偏移，用于引用时做片段定位；`bbox` 用于高亮。

## 8. 嵌入与入库



* 批量 32 条一次调用 `embed`，输入 = 前缀 + 正文；对 bge-m3 不做指令前缀（它不是 instruct 模型）。

* 存 `dense vector(1024)`（L2 归一化后可用余弦 / 内积等价）+ `sparse sparsevec(250002)`（只存非零）。

* 同时生成 `tsv tsvector`（`pg_jieba` 的 `jiebacfg`），供字面兜底。

* 写库在一个事务里：`chunk_parent` → `chunk` → `chunk_fts`（生成列或触发器），失败则整批回滚，job 重试。

## 9. 质量门与评估

每次处理落一条 `ingest_run`：



| 指标      | 计算                   | 告警阈值         |
| ------- | -------------------- | ------------ |
| 表格行召回   | 抽出的行数 / 人工标注行数       | < 0.95       |
| 数值准确率   | 值与原文一致的字段占比          | < 0.98       |
| 区间解析率   | 成功解析 low/high 的占比    | < 0.90       |
| 指标词典命中率 | 命中 `analyte_id` 的行占比 | < 0.85       |
| 平均置信度   | 字段 conf 均值           | < 0.90       |
| 待确认率    | pending 字段 / 总字段     | > 0.25 需检查模板 |

这组指标同时是 [08-evaluation.md](08-evaluation.md) 里 "解析质量" 部分的输入。

## 10. 已知失败模式



| 现象                | 原因              | 处理                                         |
| ----------------- | --------------- | ------------------------------------------ |
| 表格列错位，结果列读到参考区间   | 无框表格，OCR 按最近邻分列 | 置信度降档 → 待确认；同模板累计 3 次错误则记入模板黑名单，改用 VLM 重解析 |
| 一张表跨两页，第二页无表头     | 续表              | 用 "续页表头补全" 规则：同页顶部无表头且列数一致时，继承上一页表头        |
| 参考区间写成 "阴性"       | 定性项目            | `ref_text` 存原文，`flag` 由源标记决定，不推导           |
| 同名指标不同标本（血 / 尿肌酐） | 标本列被忽略          | 抽取时强制读 "标本" 列，缺省按文档类型推断并标 `inferred`       |
| 嵌入字体乱码            | PDF 字体子集        | `cid_glyph_ratio` 检测后转 OCR                 |
| 报告日期与采样日期差 3 天    | 打印晚于采样          | 优先采样日期做趋势横轴，报告日期单独存                        |

## 11. 验收



* 3 类真实样本（三甲体检、社区化验单、出院小结扫描件）各 ≥ 5 份，指标行召回 ≥ 0.95、数值准确率 ≥ 0.98。

* 任取一条 `lab_result`，能从 `bbox` 在前端高亮到原文对应单元格。

* 重跑同一文档两次，chunk 数量与 `chunk_id` 不变（幂等）。

* 低置信字段 100% 进入待确认，确认后问答立即使用新值。