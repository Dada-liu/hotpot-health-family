#!/usr/bin/env python3
"""给当前家庭补齐五口之家的 demo 成员。

只新增缺失的关系，不删除已有成员；已存在的成员只补空字段。
默认取最早创建的家庭；单家庭部署直接运行即可。

用法：
    .venv/bin/python scripts/seed_demo.py
    .venv/bin/python scripts/seed_demo.py --dry-run
    .venv/bin/python scripts/seed_demo.py --household-id hh_xxx
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import select  # noqa: E402

from app.core.db import get_session_factory  # noqa: E402
from app.core.ids import new_id  # noqa: E402
from app.store.models import AppUser, Household, Member  # noqa: E402


@dataclass(frozen=True)
class DemoMember:
    relation: str
    name: str
    sex: str
    birth_date: date
    aliases: tuple[str, ...]
    is_minor: bool = False


DEMO_MEMBERS = (
    DemoMember("本人", "王可林", "male", date(1987, 6, 18), ("我", "可林")),
    DemoMember("妻子", "李静", "female", date(1989, 7, 9), ("老婆", "爱人")),
    DemoMember("女儿", "王悦", "female", date(2015, 3, 21), ("女儿", "悦悦"), True),
    DemoMember("父亲", "王建国", "male", date(1957, 9, 12), ("爸", "老爸")),
    DemoMember("母亲", "张秀兰", "female", date(1962, 1, 16), ("妈", "老妈")),
)


def main() -> int:
    parser = argparse.ArgumentParser(description="给当前家庭补齐五口之家的 demo 成员")
    parser.add_argument("--household-id", help="指定家庭 ID；默认取最早创建的家庭")
    parser.add_argument("--dry-run", action="store_true", help="只打印将要变更的内容，不写数据库")
    args = parser.parse_args()

    session_factory = get_session_factory()
    with session_factory() as db:
        stmt = select(Household).order_by(Household.created_at)
        if args.household_id:
            stmt = stmt.where(Household.id == args.household_id)
        household = db.scalars(stmt).first()
        if household is None:
            print("没有找到家庭。请先在网页完成初始化，再运行本脚本。", file=sys.stderr)
            return 1

        owner = db.scalars(
            select(AppUser)
            .where(AppUser.household_id == household.id, AppUser.role == "owner")
            .order_by(AppUser.created_at)
        ).first()
        existing_members = list(
            db.scalars(
                select(Member)
                .where(Member.household_id == household.id, Member.deleted_at.is_(None))
                .order_by(Member.created_at)
            )
        )
        by_relation: dict[str, Member] = {}
        for member in existing_members:
            by_relation.setdefault(member.relation, member)

        print(f"家庭：{household.name} ({household.id})")
        created = 0
        updated = 0
        for demo in DEMO_MEMBERS:
            member = by_relation.get(demo.relation)
            if member is None:
                print(f"+ 新增 {demo.relation}：{demo.name}，{demo.birth_date.isoformat()}")
                created += 1
                if not args.dry_run:
                    member = Member(
                        id=new_id("mem"),
                        household_id=household.id,
                        name=demo.name,
                        relation=demo.relation,
                        sex=demo.sex,
                        birth_date=demo.birth_date,
                        aliases=list(demo.aliases),
                        is_minor=demo.is_minor,
                        guardian_user_id=owner.id if demo.is_minor and owner else None,
                        note="演示成员",
                    )
                    db.add(member)
                continue

            changes: dict[str, object] = {}
            if member.birth_date is None and demo.birth_date:
                changes["birth_date"] = demo.birth_date
            if member.sex in ("", "unknown"):
                changes["sex"] = demo.sex
            if not member.aliases:
                changes["aliases"] = list(demo.aliases)
            if demo.is_minor and not member.is_minor:
                changes["is_minor"] = True
            if demo.is_minor and member.guardian_user_id is None and owner is not None:
                changes["guardian_user_id"] = owner.id

            if changes:
                fields = ", ".join(changes)
                print(f"~ 补齐 {demo.relation}：{member.name}（{fields}）")
                updated += 1
                if not args.dry_run:
                    for key, value in changes.items():
                        setattr(member, key, value)
            else:
                print(f"= 已存在 {demo.relation}：{member.name}")

        if args.dry_run:
            print(f"dry-run：将新增 {created} 位、补齐 {updated} 位，未写入数据库。")
            return 0

        db.commit()
        print(f"完成：新增 {created} 位、补齐 {updated} 位。")
        final_members = db.scalars(
            select(Member)
            .where(Member.household_id == household.id, Member.deleted_at.is_(None))
            .order_by(Member.created_at)
        )
        print("当前成员：" + "、".join(f"{m.relation}/{m.name}" for m in final_members))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
