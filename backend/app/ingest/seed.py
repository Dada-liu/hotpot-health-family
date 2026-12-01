"""指标字典种子数据。迁移与测试共用，避免两处漂移。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.store.models import Analyte

# code, name_cn, aliases, unit, ref_low, ref_high, category
ANALYTES: list[tuple[str, str, list[str], str, float | None, float | None, str]] = [
    ("tc", "总胆固醇", ["总胆固醇", "胆固醇", "TC", "CHOL"], "mmol/L", 3.1, 5.2, "lipid"),
    ("tg", "甘油三酯", ["甘油三酯", "TG"], "mmol/L", 0.4, 1.7, "lipid"),
    (
        "hdl",
        "高密度脂蛋白胆固醇",
        ["高密度脂蛋白胆固醇", "高密度脂蛋白", "HDL-C", "HDL"],
        "mmol/L",
        1.0,
        1.9,
        "lipid",
    ),
    (
        "ldl",
        "低密度脂蛋白胆固醇",
        ["低密度脂蛋白胆固醇", "低密度脂蛋白", "LDL-C", "LDL"],
        "mmol/L",
        0.0,
        3.4,
        "lipid",
    ),
    ("glu", "空腹血糖", ["空腹血糖", "血糖", "葡萄糖", "GLU"], "mmol/L", 3.9, 6.1, "metabolic"),
    ("hba1c", "糖化血红蛋白", ["糖化血红蛋白", "HbA1c", "HBA1C"], "%", 4.0, 6.0, "metabolic"),
    ("cr", "肌酐", ["肌酐", "血肌酐", "CREA", "Cr"], "μmol/L", 57.0, 97.0, "renal"),
    ("bun", "尿素", ["尿素", "尿素氮", "BUN"], "mmol/L", 3.1, 8.0, "renal"),
    ("ua", "尿酸", ["尿酸", "血尿酸", "UA"], "μmol/L", 208.0, 428.0, "renal"),
    ("alt", "谷丙转氨酶", ["谷丙转氨酶", "丙氨酸氨基转移酶", "ALT"], "U/L", 7.0, 40.0, "liver"),
    (
        "ast",
        "谷草转氨酶",
        ["谷草转氨酶", "天门冬氨酸氨基转移酶", "AST"],
        "U/L",
        13.0,
        35.0,
        "liver",
    ),
    ("tbil", "总胆红素", ["总胆红素", "TBIL"], "μmol/L", 5.0, 21.0, "liver"),
    ("hgb", "血红蛋白", ["血红蛋白", "HGB", "Hb"], "g/L", 130.0, 175.0, "blood"),
    ("wbc", "白细胞计数", ["白细胞计数", "白细胞", "WBC"], "10^9/L", 3.5, 9.5, "blood"),
    ("plt", "血小板计数", ["血小板计数", "血小板", "PLT"], "10^9/L", 125.0, 350.0, "blood"),
    ("rbc", "红细胞计数", ["红细胞计数", "红细胞", "RBC"], "10^12/L", 4.3, 5.8, "blood"),
    ("tp", "总蛋白", ["总蛋白", "TP"], "g/L", 65.0, 85.0, "liver"),
    ("alb", "白蛋白", ["白蛋白", "ALB"], "g/L", 40.0, 55.0, "liver"),
    ("tsh", "促甲状腺激素", ["促甲状腺激素", "TSH"], "mIU/L", 0.27, 4.2, "thyroid"),
    ("ft4", "游离甲状腺素", ["游离甲状腺素", "FT4"], "pmol/L", 12.0, 22.0, "thyroid"),
]


def seed_analytes(db: Session) -> int:
    existing = set(db.scalars(select(Analyte.code)))
    added = 0
    for code, name, aliases, unit, low, high, category in ANALYTES:
        if code in existing:
            continue
        db.add(
            Analyte(
                id=f"ana_{code}",
                code=code,
                name_cn=name,
                aliases=aliases,
                default_unit=unit,
                ref_low=low,
                ref_high=high,
                category=category,
            )
        )
        added += 1
    if added:
        db.commit()
    return added
