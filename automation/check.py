# -*- coding: utf-8 -*-
"""吐司日报参数化硬校验：39 项结构校验 + 4 项内容抽检。"""

import argparse
import os
import re
import sys
from datetime import datetime

SITE_WL = set(
    """header header-title header-meta header-categories headline headline-badge
headline-image headline-title headline-summary headline-source columns column column-title
column-item column-item-inner column-item-image column-item-content column-item-title
column-item-summary column-item-source breaking-news breaking-news-title breaking-news-list
breaking-news-item breaking-news-num breaking-news-cat breaking-news-text breaking-news-time
insights insights-title insights-content insights-highlight footer""".split()
)

WX_WL = set(
    """wechat-article masthead masthead-title masthead-sub masthead-meta masthead-tags
section-banner orange headline-card headline-badge headline-img headline-body headline-title
headline-text source-line news-item news-head news-num news-title news-summary news-source
medical flash-grid flash-item flash-cat flash-text insight-card insight-head insight-text footer""".split()
)

SITE_BAD = set(
    """container hero hero-badge hero-title stat-grid stat-card two-columns column-icon
item-index item-footer section-header-bar section-badge flash-grid flash-section insight-section
insight-marker footer-sub""".split()
)

WX_BAD = set("""cover-card article-card""".split())

BANNED_WORDS = ["点击查看", "扫描二维码", "关注我们", "编辑：", "责编："]


def run_checks(
    out_dir: str,
    date_iso: str,
    issue: int,
    img_root: str | None = None,
    skip_local_img_check: bool = False,
) -> bool:
    dt = datetime.strptime(date_iso, "%Y-%m-%d")
    date_cn = f"{dt.year}年{dt.month}月{dt.day}日"

    site_path = os.path.join(out_dir, f"{date_iso}.html")
    wx_path = os.path.join(out_dir, f"wechat_{date_iso}.html")
    md_path = os.path.join(out_dir, f"{date_iso}.md")

    ok: list[str] = []
    errs: list[str] = []

    def check(cond: bool, msg: str):
        (ok if cond else errs).append(msg)

    prev_issue = issue - 1
    next_issue = issue + 1

    for path, wl, bad, name in (
        (site_path, SITE_WL, SITE_BAD, "网站版"),
        (wx_path, WX_WL, WX_BAD, "公众号版"),
    ):
        with open(path, encoding="utf-8") as f:
            h = f.read()

        check(len(h) > 5000, f"{name} 非空字节数={len(h)}")
        style = h.split("</style>")[0]
        defined = set(re.findall(r"\.([a-zA-Z][\w-]*)", style))
        used = {x for c in re.findall(r'class="([^"]+)"', h) for x in c.split()}
        undef = used - defined
        check(not undef, f"{name} 有class未定义: {undef}")
        outside = used - wl
        check(not outside, f"{name} 白名单外class: {outside}")
        hit_bad = used & bad
        check(not hit_bad, f"{name} 命中跑偏class: {hit_bad}")

        opens = len(re.findall(r"<div\b", h))
        closes = len(re.findall(r"</div>", h))
        check(opens == closes, f"{name} div开闭平衡 {opens}/{closes}")

        imgs = re.findall(r'<img[^>]+src="([^"]+)"', h)
        check(len(imgs) == 9, f"{name} img数量={len(imgs)} (应为9)")
        check(len(set(imgs)) == 9, f"{name} 9张图片URL互不重复")

        if name == "网站版":
            expected_prefix = f"images/{date_iso}/"
            check(all(u.startswith(expected_prefix) for u in imgs), f"{name} 图片路径均以 {expected_prefix} 开头")
            if not skip_local_img_check and img_root:
                missing = [
                    u for u in imgs
                    if not os.path.exists(os.path.join(img_root, u))
                    or os.path.getsize(os.path.join(img_root, u)) < 1024
                ]
                check(not missing, f"{name} 本地图片文件存在且非空: 缺失 {missing}")
        else:
            check(all(f"/daily/images/{date_iso}/" in u for u in imgs), f"{name} 图片URL均指向本期图库")

        check(f"第{issue}期" in h, f"{name} 含期数{issue}")
        check(date_cn in h, f"{name} 含日期{date_cn}")
        check(
            f"第{prev_issue}期" not in h and f"第{next_issue}期" not in h,
            f"{name} 无错期数",
        )

        # 内容抽检：禁用词 & Markdown 星号 & 重复句
        body = re.sub(r"<style[\s\S]*?</style>", "", h)
        hit_banned = [w for w in BANNED_WORDS if w in body]
        check(not hit_banned, f"{name} 无禁用词: {hit_banned}")
        check("**" not in body, f"{name} 无残留Markdown星号**")

        sents = [
            s.strip()
            for s in re.split(r"[。！？\n]", re.sub(r"<[^>]+>", "", body))
            if len(s.strip()) >= 20
        ]
        dups = [s for s in set(sents) if sents.count(s) > 1]
        check(not dups, f"{name} 无>=20字重复句: {len(dups)}")

    with open(site_path, encoding="utf-8") as f:
        hs = f.read()
    with open(wx_path, encoding="utf-8") as f:
        hw = f.read()

    site_links = re.findall(
        r'<p class="column-item-source">.*?<a href="([^"]+)" target="_blank" rel="noopener noreferrer">阅读原文 ↗</a></p>',
        hs,
    )
    check(len(site_links) == 8, f"网站版 栏目原文链接条数={len(site_links)} (应为8)")
    check(len(set(site_links)) == 8, "网站版 8条原文链接互不重复")

    wx_links = re.findall(r'<div class="news-source">.*?<a href="([^"]+)">阅读原文 ↗</a></div>', hw)
    check(len(wx_links) == 8, f"公众号版 栏目原文链接条数={len(wx_links)} (应为8)")
    check(set(wx_links) == set(site_links), "公众号版与网站版链接集合一致")

    check("headline-img" in hw, "公众号版 头条图class=headline-img")
    check("headline-image" not in hw, "公众号版 未混入网站版headline-image")
    check("column-item" not in hw, "公众号版 未混入网站版column-item")
    check("news-source a" in hw.split("</style>")[0], "公众号版 已补 news-source a 样式")
    check("column-item-source a" in hs.split("</style>")[0], "网站版 已补 column-item-source a 样式")
    check("@keyframes" not in hw, "公众号版 无@keyframes")

    # 微信版同文本节点内中文字间空格抽检
    wx_body = re.sub(r"<style[\s\S]*?</style>", "", hw)
    nodes = re.findall(r">([^<>]+)<", wx_body)
    bad_spaces = [n for n in nodes if re.search(r"[\u4e00-\u9fa5]\s+[\u4e00-\u9fa5]", n)]
    check(not bad_spaces, f"公众号版 同节点内无中文字间空格: {len(bad_spaces)}")

    m = re.search(r'headline-badge">[^<]*</span>\s*<img[^>]*class="headline-image"', hs)
    check(bool(m), "网站版 头条图位于badge与title之间")
    m2 = re.search(r'headline-badge">[^<]*</span>\s*<img[^>]*class="headline-img"', hw)
    check(bool(m2), "公众号版 头条图位于badge与title之间")

    check(hs.count('class="column-item-inner"') == 8, "网站版 column-item-inner=8")
    check(hs.count('class="column-item-image"') == 8, "网站版 column-item-image=8")

    with open(md_path, encoding="utf-8") as f:
        md = f.read()
    check(len(md) > 3000, f"MD 字节数={len(md)}")
    check(md.count("\n→ http") == 9, f"MD 原文链接行数={md.count(chr(10) + '→ http')} (应为9)")
    check(f"第{issue}期" in md and date_cn in md, "MD 期数日期正确")

    print("=" * 60)
    for o in ok:
        print("  PASS:", o)
    print("-" * 60)
    if errs:
        for e in errs:
            print("  FAIL:", e)
        print("=" * 60)
        print(f"校验失败：{len(errs)} 项")
        return False
    print(f"全部 {len(ok)} 项校验通过")
    return True


def main():
    parser = argparse.ArgumentParser(description="吐司日报硬校验")
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--issue", type=int, required=True)
    parser.add_argument("--img-root", default=None)
    parser.add_argument("--skip-local-img-check", action="store_true")
    args = parser.parse_args()
    passed = run_checks(
        args.out_dir,
        args.date,
        args.issue,
        img_root=args.img_root,
        skip_local_img_check=args.skip_local_img_check,
    )
    if not passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
