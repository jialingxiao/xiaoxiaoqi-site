# -*- coding: utf-8 -*-
"""吐司日报全自动主控入口：采集 -> DeepSeek撰稿 -> 文生图 -> 构建 -> 硬校验 -> 更新站点。"""

import argparse
import os
import sys
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from build import build_all  # noqa: E402
from check import run_checks  # noqa: E402
from collect import collect  # noqa: E402
from generate_images import generate_images  # noqa: E402
from publish import publish_site  # noqa: E402
from write_content import write_content  # noqa: E402

BJT = timezone(timedelta(hours=8))
EPOCH_DATE = date(2026, 4, 21)


def calc_issue(date_iso: str) -> int:
    dt = datetime.strptime(date_iso, "%Y-%m-%d").date()
    return (dt - EPOCH_DATE).days + 1


def main():
    parser = argparse.ArgumentParser(description="吐司日报自动化全流程")
    parser.add_argument(
        "--date",
        default=datetime.now(BJT).strftime("%Y-%m-%d"),
        help="目标日期 YYYY-MM-DD（默认当天北京时间）",
    )
    parser.add_argument("--issue", type=int, default=None, help="期数（默认按公式自动计算）")
    parser.add_argument("--skip-publish", action="store_true", help="只构建与校验，不修改站点导航")
    args = parser.parse_args()

    date_iso = args.date
    issue = args.issue or calc_issue(date_iso)
    work_dir = os.path.join(HERE, "work", date_iso)
    img_dir = os.path.join(REPO_ROOT, "daily", "images", date_iso)
    daily_dir = os.path.join(REPO_ROOT, "daily")

    print(f"=== 吐司日报自动化启动：{date_iso}（第 {issue} 期） ===")

    raw_news_path = collect(date_iso, work_dir)
    content_path = write_content(raw_news_path, date_iso, issue, work_dir)
    generate_images(content_path, img_dir)
    site_html, _, _ = build_all(content_path, work_dir)

    passed = run_checks(work_dir, date_iso, issue, img_root=daily_dir)
    if not passed:
        raise RuntimeError("硬校验未全部通过，中止发布")

    if not args.skip_publish:
        publish_site(REPO_ROOT, site_html, date_iso, issue)
        print(f"=== 发布准备完成：{date_iso}（第 {issue} 期） ===")
    else:
        print("=== 已跳过站点导航更新（--skip-publish） ===")


if __name__ == "__main__":
    main()
