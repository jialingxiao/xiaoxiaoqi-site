# -*- coding: utf-8 -*-
"""新闻采集与源文回读脚本：Tavily 搜索 (48h窗口) + 正文抓取验证。"""

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

BJT = timezone(timedelta(hours=8))
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)

BLOCKED_DOMAINS = {
    "coze.cn",
    "www.coze.cn",
    "youtube.com",
    "www.youtube.com",
    "bilibili.com",
    "www.bilibili.com",
}


def build_queries(target_date: datetime) -> list[tuple[str, str]]:
    """按医疗侧和 AI 侧构造当日及前一日的检索 query。"""
    prev_day = target_date - timedelta(days=1)
    d_cn = f"{prev_day.month}月{prev_day.day}日"
    t_cn = f"{target_date.month}月{target_date.day}日"

    return [
        ("med", f"{d_cn} 创新药 获批 上市 药监局"),
        ("med", f"{d_cn} 医保 集采 医药政策 卫健委"),
        ("med", f"{t_cn} 医疗AI 医疗器械 临床 医院落地"),
        ("med", f"NMPA FDA drug approval clinical trial {prev_day.strftime('%Y-%m-%d')}"),
        ("ai", f"{d_cn} 大模型 发布 开源 AI"),
        ("ai", f"{d_cn} 人工智能 芯片 机器人 融资"),
        ("ai", f"{t_cn} AI 智能体 模型 开源 发布"),
        ("ai", f"AI model release open source robotics {prev_day.strftime('%Y-%m-%d')}"),
    ]


def tavily_search(api_key: str, query: str, max_results: int = 8) -> list[dict]:
    """调用 Tavily Search API，限定最近 2 天（48 小时窗口）。"""
    resp = requests.post(
        "https://api.tavily.com/search",
        json={
            "api_key": api_key,
            "query": query,
            "search_depth": "advanced",
            "topic": "news",
            "days": 2,
            "max_results": max_results,
            "include_raw_content": True,
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json().get("results", [])


def fetch_article_text(url: str) -> str:
    """抓取目标网页的正文文本，用于源文回读。"""
    try:
        resp = requests.get(url, headers={"User-Agent": UA}, timeout=15)
        if resp.status_code != 200:
            return ""
        resp.encoding = resp.apparent_encoding or "utf-8"
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer", "aside", "noscript"]):
            tag.decompose()

        container = soup.find("article") or soup.find("main") or soup.body
        if not container:
            return ""
        paras = [
            re.sub(r"\s+", " ", p.get_text(" ", strip=True))
            for p in container.find_all(["p", "h1", "h2", "h3", "li"])
        ]
        paras = [p for p in paras if len(p) >= 15]
        text = "\n".join(paras)
        if len(text) < 120:
            text = re.sub(r"\s+", " ", container.get_text(" ", strip=True))
        return text[:6000].strip()
    except Exception:
        return ""


def clean_text(raw: str) -> str:
    """规范化空白并截断过长正文。"""
    text = re.sub(r"\r\n?", "\n", raw or "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:6000]


def collect(target_date_str: str, out_dir: str) -> str:
    """采集新闻并回读原文，输出 raw_news.json。"""
    api_key = os.environ.get("TAVILY_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("缺少环境变量 TAVILY_API_KEY")

    target_dt = datetime.strptime(target_date_str, "%Y-%m-%d").replace(tzinfo=BJT)
    queries = build_queries(target_dt)

    seen_urls: set[str] = set()
    items: list[dict] = []

    for side, q in queries:
        try:
            results = tavily_search(api_key, q)
        except Exception as exc:
            print(f"[collect] 搜索失败 ({q}): {exc}")
            continue

        for r in results:
            url = (r.get("url") or "").strip()
            if not url or url in seen_urls:
                continue
            domain = urlparse(url).netloc.lower()
            if domain in BLOCKED_DOMAINS:
                continue
            seen_urls.add(url)

            raw_content = clean_text(r.get("raw_content") or "")
            if len(raw_content) < 300:
                fetched = fetch_article_text(url)
                if len(fetched) > len(raw_content):
                    raw_content = fetched

            # SOP 1.4：页面打不开或正文不足以支撑一段话则弃用
            if len(raw_content) < 120:
                print(f"[collect] 弃用(正文过短/无法回读): {url}")
                continue

            items.append(
                {
                    "side": side,
                    "title": (r.get("title") or "").strip(),
                    "url": url,
                    "domain": domain,
                    "published_date": (r.get("published_date") or "").strip(),
                    "snippet": (r.get("content") or "").strip(),
                    "full_text": raw_content,
                }
            )

    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "raw_news.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "date": target_date_str,
                "collected_at": datetime.now(BJT).isoformat(),
                "count": len(items),
                "items": items,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"[collect] 完成：保留 {len(items)} 条已回读原文的新闻 -> {out_path}")
    return out_path


def main():
    parser = argparse.ArgumentParser(description="采集 48h 内 AI 与医疗健康新闻并回读原文")
    parser.add_argument("--date", default=datetime.now(BJT).strftime("%Y-%m-%d"))
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()
    collect(args.date, args.out_dir)


if __name__ == "__main__":
    main()
