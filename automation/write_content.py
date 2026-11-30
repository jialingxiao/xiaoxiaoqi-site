# -*- coding: utf-8 -*-
"""使用 DeepSeek API 基于已回读的原文生成吐司日报结构化内容 (content.json)。"""

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone

from openai import OpenAI

BJT = timezone(timedelta(hours=8))

SYSTEM_PROMPT = """你是「吐司日报」主编，负责每天编写一份面向行业读者的高质量「AI科技 + 医疗健康」双主线日报。

你必须严格遵守以下铁律：
1. **只写所提供原文（full_text）里确实存在的内容**：所有数字、百分比、金额、人数、公司/机构名称、日期、因果关系都必须逐字核对自该条素材的 full_text，严禁把不同报道拼在一起，严禁脑补或外推原文没有的细节。若原文带「据报道」「传闻」「未经证实」等限定词，必须保留。
2. **时效严格**：优先选用前一天发布的新闻，禁止使用超过 48 小时的旧闻。
3. **标题规范**：中文标题与正文中**绝不使用英文双引号 `"`**，统一用中文直角引号 `「」`。
4. **排版规范（网站版）**：
   - 数字与中文之间留一个半角空格（如 `11 月 29 日`、`7500 万`、`61%` 与中文间：`61% 的治愈率`）。
   - 仅可使用 `<strong>...</strong>` 加粗关键数据或核心结论，禁止使用 Markdown 的 `**`。
   - `source` 格式统一为：`来源：媒体名 · YYYY-MM-DD`。
   - 每条引用的 `url` 必须原封不动来自输入素材，且全期 9 条主要新闻（头条 1 + AI 4 + 医疗 4）的 URL 互不重复。
5. **内容体量与结构**：
   - `HEADLINE`（头条 1 条）：优先选公共卫生级别事件、有硬数据支撑的突破、或影响面广的政策转向（避免纯融资或纯产品发布）。`paras` 必须恰好 4 段，每段 100–200 字。
   - `AI_ITEMS`（4 条）：每条 `summary` 为 2–3 段（用 `\\n\\n` 分段），每条约 250–450 字。
   - `MED_ITEMS`（4 条）：每条 `summary` 为 2–3 段（用 `\\n\\n` 分段），每条约 250–450 字。
   - `FLASH`（8 条快讯）：`[分类, 内容, "MM-DD"]` 三元组，分类限用「政策」「审批」「AI」「行业」「投融资」，单句 50–100 字，注意配比均衡（政策/审批/AI/行业）。
   - `INSIGHTS`（3 条关联洞察）：每条 `{title, text}`，150–250 字。洞察不是复述正文，而是“事实结构 → 商业/临床判断 → 谁该关注什么”。禁止出现「值得关注」「意义重大」等空泛套话。
   - 禁止出现任何禁用词：「点击查看」「扫描二维码」「关注我们」「编辑：」「责编：」。
6. **配图英文 Prompt（9 条）**：
   - 键名固定为 `head`, `ai1`, `ai2`, `ai3`, `ai4`, `med1`, `med2`, `med3`, `med4`。
   - 每条英文描述主体意象与动作，统一带风格与后缀：`editorial illustration, premium magazine aesthetic, soft volumetric light, dark navy background with subtle geometric or molecular patterns, no text, no letters, no logos, no watermark`。

请只输出合法的 JSON 对象，结构如下：
{
  "read_min": 13,
  "headline": {
    "title": "...",
    "alt": "一句话中文图片描述",
    "paras": ["段1", "段2", "段3", "段4"],
    "source": "来源：媒体名 · YYYY-MM-DD",
    "url": "https://..."
  },
  "ai_items": [
    {"title": "...", "summary": "段1\\n\\n段2", "source": "来源：媒体名 · YYYY-MM-DD", "url": "https://...", "alt": "..."}
  ],
  "med_items": [
    {"title": "...", "summary": "段1\\n\\n段2", "source": "来源：媒体名 · YYYY-MM-DD", "url": "https://...", "alt": "..."}
  ],
  "flash": [
    ["政策", "...", "MM-DD"]
  ],
  "insights": [
    {"title": "...", "text": "..."}
  ],
  "image_prompts": {
    "head": "...",
    "ai1": "...",
    "ai2": "...",
    "ai3": "...",
    "ai4": "...",
    "med1": "...",
    "med2": "...",
    "med3": "...",
    "med4": "..."
  }
}"""


def to_wx_text(s: str) -> str:
    """将网站版文本转为微信版：去除 <strong> 标签与中文字间多余空格。"""
    s = s.replace("<strong>", "").replace("</strong>", "")
    # 去掉中文与中文/数字/英文字母之间的空格
    s = re.sub(r"([\u4e00-\u9fa5])\s+([0-9A-Za-z\u4e00-\u9fa5])", r"\1\2", s)
    s = re.sub(r"([0-9A-Za-z%])\s+([\u4e00-\u9fa5])", r"\1\2", s)
    return s.strip()


def sanitize_quotes(s: str) -> str:
    """将中文语境里误用的英文双引号成对替换为「」。"""
    return re.sub(r'"([^"]+)"', r"「\1」", s)


def normalize_content(raw: dict, date_iso: str, issue: int) -> dict:
    """校验并规范化模型输出，同时自动派生微信版字段。"""
    dt = datetime.strptime(date_iso, "%Y-%m-%d")
    date_cn = f"{dt.year}年{dt.month}月{dt.day}日"

    img_map = {
        "head": f"images/{date_iso}/head.png",
        "ai1": f"images/{date_iso}/ai1.png",
        "ai2": f"images/{date_iso}/ai2.png",
        "ai3": f"images/{date_iso}/ai3.png",
        "ai4": f"images/{date_iso}/ai4.png",
        "med1": f"images/{date_iso}/med1.png",
        "med2": f"images/{date_iso}/med2.png",
        "med3": f"images/{date_iso}/med3.png",
        "med4": f"images/{date_iso}/med4.png",
    }

    h = raw["headline"]
    headline = {
        "title": sanitize_quotes(h["title"]),
        "alt": sanitize_quotes(h["alt"]),
        "paras": [sanitize_quotes(p) for p in h["paras"]],
        "source": h["source"],
        "url": h["url"],
    }

    ai_items = []
    for idx, it in enumerate(raw["ai_items"][:4], 1):
        ai_items.append(
            {
                "title": sanitize_quotes(it["title"]),
                "summary": sanitize_quotes(it["summary"]),
                "source": it["source"],
                "url": it["url"],
                "img": img_map[f"ai{idx}"],
                "alt": sanitize_quotes(it["alt"]),
            }
        )

    med_items = []
    for idx, it in enumerate(raw["med_items"][:4], 1):
        med_items.append(
            {
                "title": sanitize_quotes(it["title"]),
                "summary": sanitize_quotes(it["summary"]),
                "source": it["source"],
                "url": it["url"],
                "img": img_map[f"med{idx}"],
                "alt": sanitize_quotes(it["alt"]),
            }
        )

    flash = [[c, sanitize_quotes(t), d] for c, t, d in raw["flash"][:8]]
    insights = [
        {"title": sanitize_quotes(i["title"]), "text": sanitize_quotes(i["text"])}
        for i in raw["insights"][:3]
    ]

    wx_headline = {
        "title": headline["title"],
        "alt": headline["alt"],
        "paras": [to_wx_text(p) for p in headline["paras"]],
        "source": headline["source"],
    }
    wx_ai_titles = [[it["title"], to_wx_text(it["summary"]).replace("\n\n", "")] for it in ai_items]
    wx_med_titles = [[it["title"], to_wx_text(it["summary"]).replace("\n\n", "")] for it in med_items]
    wx_flash = [[c, to_wx_text(t)] for c, t, _ in flash]
    wx_insights = [[i["title"], to_wx_text(i["text"])] for i in insights]

    return {
        "ISSUE": issue,
        "DATE_ISO": date_iso,
        "DATE_CN": date_cn,
        "READ_MIN": int(raw.get("read_min", 13)),
        "IMG": img_map,
        "HEADLINE": headline,
        "AI_ITEMS": ai_items,
        "MED_ITEMS": med_items,
        "FLASH": flash,
        "INSIGHTS": insights,
        "WX_HEADLINE": wx_headline,
        "WX_AI_TITLES": wx_ai_titles,
        "WX_MED_TITLES": wx_med_titles,
        "WX_FLASH": wx_flash,
        "WX_INSIGHTS": wx_insights,
        "IMAGE_PROMPTS": raw.get("image_prompts", {}),
    }


def write_content(raw_news_path: str, date_iso: str, issue: int, out_dir: str) -> str:
    """读取 raw_news.json 并调用 DeepSeek 生成 content.json。"""
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("缺少环境变量 DEEPSEEK_API_KEY")

    with open(raw_news_path, encoding="utf-8") as f:
        raw_news = json.load(f)

    items = raw_news.get("items", [])
    if len(items) < 10:
        raise RuntimeError(f"采集到的有效原文仅 {len(items)} 条，不足以支撑一期日报（至少需要 10 条）")

    # 控制上下文体积：最多传入 28 条高质量素材，每条截断至 2800 字
    trimmed = [
        {
            "id": idx + 1,
            "side": it["side"],
            "title": it["title"],
            "url": it["url"],
            "domain": it["domain"],
            "published_date": it["published_date"],
            "full_text": it["full_text"][:2800],
        }
        for idx, it in enumerate(items[:28])
    ]

    user_prompt = (
        f"今天是 {date_iso}（第 {issue} 期吐司日报）。\n"
        f"以下是采集并回读原文后的候选素材（共 {len(trimmed)} 条）。"
        "请严格依据这些素材的 full_text 编写本期吐司日报，并输出纯 JSON：\n\n"
        + json.dumps(trimmed, ensure_ascii=False)
    )

    base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
    model = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat").strip()

    client = OpenAI(api_key=api_key, base_url=base_url)
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        response_format={"type": "json_object"},
        temperature=0.3,
        max_tokens=8192,
    )

    content_str = resp.choices[0].message.content
    parsed = json.loads(content_str)
    normalized = normalize_content(parsed, date_iso, issue)

    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "content.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(normalized, f, ensure_ascii=False, indent=2)

    print(f"[write_content] DeepSeek 生成完成 -> {out_path}")
    return out_path


def main():
    parser = argparse.ArgumentParser(description="调用 DeepSeek API 生成 content.json")
    parser.add_argument("--raw-news", required=True)
    parser.add_argument("--date", default=datetime.now(BJT).strftime("%Y-%m-%d"))
    parser.add_argument("--issue", type=int, required=True)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()
    write_content(args.raw_news, args.date, args.issue, args.out_dir)


if __name__ == "__main__":
    main()
