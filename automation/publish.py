# -*- coding: utf-8 -*-
"""发布脚本：复制网站版 HTML 到 daily/，自动识别上一期并更新三处导航。"""

import argparse
import os
import re
import shutil
from datetime import datetime


def detect_prev_date(repo_dir: str) -> str:
    """从 daily/index.html 自动提取当前的最新一期日期。"""
    daily_index = os.path.join(repo_dir, "daily", "index.html")
    with open(daily_index, encoding="utf-8") as f:
        content = f.read()
    m = re.search(r"(\d{4}-\d{2}-\d{2})\.html", content)
    if not m:
        raise RuntimeError(f"无法从 {daily_index} 提取上一期日期")
    return m.group(1)


def publish_site(repo_dir: str, src_html: str, date_iso: str, issue: int) -> None:
    dt = datetime.strptime(date_iso, "%Y-%m-%d")
    date_cn = f"{dt.year}年{dt.month}月{dt.day}日"

    dst_html = os.path.join(repo_dir, "daily", f"{date_iso}.html")
    shutil.copyfile(src_html, dst_html)
    print(f"[publish] copied -> {dst_html} ({os.path.getsize(dst_html)} bytes)")

    prev_date = detect_prev_date(repo_dir)
    if prev_date == date_iso:
        print(f"[publish] {date_iso} 已是当前最新一期，跳过导航更新")
        return

    # 1. 更新根 index.html
    root_idx = os.path.join(repo_dir, "index.html")
    with open(root_idx, encoding="utf-8") as f:
        h = f.read()
    old_link = f'href="daily/{prev_date}.html" class="daily-link"'
    new_link = f'href="daily/{date_iso}.html" class="daily-link"'
    if old_link not in h:
        raise RuntimeError(f"index.html 未找到上期链接: {old_link}")
    h = h.replace(old_link, new_link)
    with open(root_idx, "w", encoding="utf-8") as f:
        f.write(h)
    print(f"[publish] index.html updated: {prev_date} -> {date_iso}")

    # 2. 更新 daily/index.html
    daily_idx = os.path.join(repo_dir, "daily", "index.html")
    with open(daily_idx, encoding="utf-8") as f:
        h = f.read()
    h = h.replace(f"{prev_date}.html", f"{date_iso}.html")
    with open(daily_idx, "w", encoding="utf-8") as f:
        f.write(h)
    print(f"[publish] daily/index.html updated -> {date_iso}")

    # 3. 追加 daily/archive/index.html
    arch_idx = os.path.join(repo_dir, "daily", "archive", "index.html")
    with open(arch_idx, encoding="utf-8") as f:
        h = f.read()
    marker = '<div class="archive-list">'
    if marker not in h:
        raise RuntimeError("archive/index.html 未找到 <div class=\"archive-list\">")
    item = (
        f'<div class="archive-item"><div class="date">{date_cn}·第{issue}期</div>'
        f'<a href="../{date_iso}.html" class="read-btn">阅读 →</a></div>'
    )
    if item not in h:
        h = h.replace(marker, marker + item, 1)
        with open(arch_idx, "w", encoding="utf-8") as f:
            f.write(h)
        print(f"[publish] archive updated -> 第{issue}期")
    else:
        print(f"[publish] archive 已包含第{issue}期，跳过")


def main():
    parser = argparse.ArgumentParser(description="更新吐司日报站点三处导航")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--src", required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--issue", type=int, required=True)
    args = parser.parse_args()
    publish_site(args.repo, args.src, args.date, args.issue)


if __name__ == "__main__":
    main()
