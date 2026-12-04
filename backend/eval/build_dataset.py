"""由 corpus 生成 50 条评测题集（gold 随语料一起版本化）。

运行：`cd backend && python -m eval.build_dataset`
"""

from __future__ import annotations

import json
from pathlib import Path

from eval.corpus import build_cases

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "eval" / "dataset" / "qa_v0.jsonl"


def main() -> None:
    cases = build_cases()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8") as handle:
        for case in cases:
            handle.write(json.dumps(case, ensure_ascii=False) + "\n")
    print(f"wrote {len(cases)} cases to {OUTPUT}")


if __name__ == "__main__":
    main()
