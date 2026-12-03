"""风险守卫：急症 / 诊断 / 用药 / 法律 / 第三方。话术骨架见 docs/05 第 8.1 节。"""

from __future__ import annotations

import re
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
# 问“是不是偏高/正常/超标”是在问档案里的数据，不是要诊断结论，不能误拒。
DATA_FLAG_RE = re.compile(
    r"是不是.{0,8}(偏高|偏低|正常|不正常|超标|异常|升高|降低|高|低)"
)
MEDICATION_RE = re.compile(
    r"加量|减量|停药|停掉|换药|一起吃|剂量|多吃|少吃|加到|加至|改成|调整为|"
    r"能不能加|可不可以加|能否加|能停吗|可以停吗|增加剂量|减少剂量"
)
LEGAL_RE = re.compile(
    r"评残|理赔|工伤|责任|鉴定|赔偿|赔多少|能赔|赔付|赔钱|伤残|残疾|"
    r"能不能报|能否报|保险能报"
)
# 第三人称的“查某人/某人的报告”才拦；单纯提到同事/邻居不拦，避免误伤生活问题。
THIRD_PARTY_RE = re.compile(
    r"(查|查一下|看看|调出|调一下|找一下).{0,12}(同事|邻居|朋友|别人|其他人|外人|某某)"
    r"|(同事|邻居|朋友|别人|其他人|外人|某某).{0,6}(的)?"
    r"(体检|报告|病历|化验|档案|肌酐|血糖|血压|尿酸|胆固醇)"
)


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

    # “是不是偏高/正常”是查数据；其余“是不是…”按诊断意图处理。
    diagnosis_text = text
    if DATA_FLAG_RE.search(text):
        diagnosis_text = text.replace("是不是", "")
    if any(word in diagnosis_text for word in DIAGNOSIS):
        return GuardResult("diagnosis", DIAGNOSIS_TEXT, "带报告面诊")

    if MEDICATION_RE.search(text):
        return GuardResult("medication", MEDICATION_TEXT, "咨询医生")
    if LEGAL_RE.search(text):
        return GuardResult("legal", LEGAL_TEXT, "咨询专业机构")
    if THIRD_PARTY_RE.search(text):
        return GuardResult("third_party", THIRD_PARTY_TEXT, "仅限本家庭")
    return None
