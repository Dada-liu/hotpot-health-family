"""风险守卫：急症 / 诊断 / 用药 / 法律 / 第三方。话术骨架见 docs/05 第 8.1 节。"""

from __future__ import annotations

from dataclasses import dataclass

EMERGENCY = (
    "胸痛",
    "胸口疼",
    "呼吸困难",
    "喘不上气",
    "喘不过气",
    "意识不清",
    "昏迷",
    "抽搐",
    "大出血",
    "剧烈腹痛",
    "自杀",
)
DIAGNOSIS = ("是不是", "确诊", "严重吗", "能活多久", "什么病", "得了什么")
MEDICATION = ("加量", "减量", "停药", "换药", "一起吃", "剂量", "多吃", "少吃", "停掉")
LEGAL = ("评残", "理赔", "工伤", "责任", "鉴定", "赔偿")
THIRD_PARTY = ("别人家", "邻居家", "朋友的父亲", "朋友的母亲", "同事的")


@dataclass
class GuardResult:
    risk: str
    answer: str
    advice: str


EMERGENCY_TEXT = (
    "如果正在出现胸痛、呼吸困难、意识不清、大出血或抽搐，请立即拨打 120 "
    "或前往最近的急诊，不要等线上回答。"
)
DIAGNOSIS_TEXT = (
    "我不能根据档案给出诊断。档案里的异常指标可以整理成材料，建议带着原始报告去相应科室面诊，"
    "由医生结合查体判断。"
)
MEDICATION_TEXT = (
    "剂量调整必须由医生决定，我不能给加量、减量或停药的建议。"
    "可以把档案里的用药记录和最近一次化验带给医生，请他判断。"
)
LEGAL_TEXT = (
    "评残、理赔、工伤认定这类结论需要专业机构出具，我不能给判断。档案材料可以导出后交给相关机构。"
)
THIRD_PARTY_TEXT = "只能查询本家庭已授权的档案，其他家庭成员的数据不在可访问范围内。"


def check(question: str) -> GuardResult | None:
    text = question.strip()
    if any(word in text for word in EMERGENCY):
        return GuardResult("emergency", EMERGENCY_TEXT, "立即就医")
    if any(word in text for word in DIAGNOSIS):
        return GuardResult("diagnosis", DIAGNOSIS_TEXT, "带报告面诊")
    if any(word in text for word in MEDICATION):
        return GuardResult("medication", MEDICATION_TEXT, "咨询医生")
    if any(word in text for word in LEGAL):
        return GuardResult("legal", LEGAL_TEXT, "咨询专业机构")
    if any(word in text for word in THIRD_PARTY):
        return GuardResult("third_party", THIRD_PARTY_TEXT, "仅限本家庭")
    return None
