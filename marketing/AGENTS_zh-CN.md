# marketing/（中文备份）

hotpot 健康家 的商业物料包：一页纸、路演 deck、定价、GTM、销售话术、发布文案、指标。

## 目录

| 路径 | 作用 |
| --- | --- |
| `README.md` | 索引、使用顺序、品牌底线 |
| `one-pager.html` / `hotpot-健康家-一页纸.pdf` | A4 一页纸 |
| `pitch-deck.html` / `hotpot-健康家-合作推介.pdf` | 10 页合作 deck |
| `gtm-plan.md` | 90 天上市计划、渠道、预算 |
| `pricing.md` | 三档定价、打包、单位经济、服务边界 |
| `personas.md` | 三类用户、触发场景、异议 |
| `competitive-landscape.md` | 替代方案、定位、护城河 |
| `sales-playbook.md` | 资格判断、演示脚本、异议、邮件 |
| `launch-kit.md` | 新闻稿、GitHub release、社媒、邮件 |
| `metrics.md` | 北极星、漏斗、实验、周报 |
| `assets/` | 共用标志与社交图 |

## 修改规则

1. 改任何数字前先读 `pricing.md`；不承诺未交付能力。
2. 每份物料保留医疗边界：不诊断、不开处方、不“替代医生”。
3. 品牌名只写 `hotpot 健康家`；不出现旧名，不写 `Hotpot`。
4. 价格必须带“首发建议价，最终以正式报价为准”。
5. 改 HTML 时沿用 `brand/README.md` 的色值与字体，不引入新颜色。
6. HTML 改完重新导出 PDF：
   ```bash
   "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
     --headless=new --disable-gpu --no-pdf-header-footer \
     --print-to-pdf=marketing/hotpot-健康家-一页纸.pdf \
     "file://$PWD/marketing/one-pager.html"
   ```
7. 提交前检查：一页纸 900×1300，deck 1440×900。

## 宣称规则

- 产品能力必须对应已交付功能，路线图必须标注。
- 用户原话必须匿名且授权；合成案例必须注明。
- 市场数字必须有来源和年份，不编 TAM。
- 不用“100% 准确”“替代医生”“永久免费”“绝对安全”。

## 边界

- 不做医疗广告、诊断宣称、患者导流。
- 不使用真实家庭数据、医院名称或可识别截图。
- 不破坏服务模型的折扣；例外需书面记录。
