# -*- coding: utf-8 -*-
"""参数化渲染脚本：读取 content.json，输出网站版 HTML、公众号版 HTML、Markdown。"""

import argparse
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
TPL_DIR = os.path.join(HERE, "templates")
SITE_BASE_URL = "https://xiaoxiaoqi-site.vercel.app"


def esc_attr(s: str) -> str:
    return s.replace("&", "&amp;").replace('"', "&quot;")


def wx_img_url(rel_path: str) -> str:
    """将相对路径转为公众号可用的完整线上 URL。"""
    if rel_path.startswith("http"):
        return rel_path
    return f"{SITE_BASE_URL}/daily/{rel_path.lstrip('/')}"


def build_site(data: dict, out_dir: str) -> str:
    tpl_path = os.path.join(TPL_DIR, "网站版模板.html")
    with open(tpl_path, encoding="utf-8") as f:
        tpl = f.read()
    prefix = tpl[: tpl.index("<body>")]
    prefix = prefix.replace(
        "</style>",
        ".column-item-source a{color:#ff6b35;text-decoration:none;font-weight:600}</style>",
    )

    issue = data["ISSUE"]
    date_iso = data["DATE_ISO"]
    date_cn = data["DATE_CN"]
    read_min = data["READ_MIN"]
    img = data["IMG"]
    h = data["HEADLINE"]

    parts = ["<body>\n"]
    parts.append(
        """
<!-- 报纸头部 -->
<header class="header">
    <h1 class="header-title">吐 司 日 报</h1>
    <div class="header-meta">
        <span>DAILY · BRIEFING</span>
        <span>|</span>
        <span>%s</span>
        <span>|</span>
        <span>第%d期</span>
        <span>|</span>
        <span>阅读约%d分钟</span>
    </div>
    <div class="header-categories">
        <span>AI科技</span>
        <span>医疗健康</span>
        <span>商业财经</span>
    </div>
</header>
"""
        % (date_cn, issue, read_min)
    )

    parts.append(
        """
<!-- 头条区域 -->
<section class="headline">
    <span class="headline-badge">★ 今日头条</span>
    <img src="%s" alt="%s" class="headline-image" style="aspect-ratio: 16/9;">
    <h2 class="headline-title">%s</h2>
"""
        % (img["head"], esc_attr(h["alt"]), h["title"])
    )
    for p in h["paras"]:
        parts.append('    <p class="headline-summary">\n        %s\n    </p>\n' % p)
    parts.append(
        '    <p class="headline-source">\n        %s\n    </p>\n</section>\n'
        % h["source"]
    )

    parts.append('\n<!-- 分栏内容 -->\n<div class="columns">\n')
    for col_title, items in (
        ("🚀 AI大模型前沿", data["AI_ITEMS"]),
        ("💊 医疗健康与政策", data["MED_ITEMS"]),
    ):
        parts.append('\n    <section class="column">\n        <h3 class="column-title">%s</h3>\n' % col_title)
        for it in items:
            parts.append(
                """
        <article class="column-item">
            <div class="column-item-inner">
                <img src="%s" alt="%s" class="column-item-image">
                <div class="column-item-content">
                    <h4 class="column-item-title">%s</h4>
                    <p class="column-item-summary">%s</p>
                    <p class="column-item-source">%s <a href="%s" target="_blank" rel="noopener noreferrer">阅读原文 ↗</a></p>
                </div>
            </div>
        </article>
"""
                % (it["img"], esc_attr(it["alt"]), it["title"], it["summary"], it["source"], it["url"])
            )
        parts.append("    </section>\n")
    parts.append("</div>\n")

    parts.append(
        """
<!-- 快讯区域 -->
<section class="breaking-news">
    <h3 class="breaking-news-title">商业雷达 · 快讯</h3>
    <div class="breaking-news-list">
"""
    )
    for i, (cat, text, tm) in enumerate(data["FLASH"], 1):
        parts.append(
            """        <div class="breaking-news-item">
            <span class="breaking-news-num">%d</span>
            <span class="breaking-news-cat">%s</span>
            <span class="breaking-news-text">%s</span>
            <span class="breaking-news-time">%s</span>
        </div>
"""
            % (i, cat, text, tm)
        )
    parts.append("    </div>\n</section>\n")

    parts.append(
        """
<!-- 洞察 -->
<section class="insights">
    <h3 class="insights-title">关联洞察</h3>
    <div class="insights-content">
"""
    )
    nums = ["一", "二", "三", "四"]
    for idx, ins in enumerate(data["INSIGHTS"]):
        parts.append('        <p><strong>趋势%s：%s</strong></p>\n' % (nums[idx], ins["title"]))
        parts.append('        <div class="insights-highlight">\n            %s\n        </div>\n\n' % ins["text"])
    parts.append("    </div>\n</section>\n")

    parts.append(
        """
<!-- 页脚 -->
<footer class="footer">
    <p>吐司日报 · DAILY BRIEFING · 第%d期 · %s</p>
    <p>官网：<a href="https://xiaoxiaoqi-site.vercel.app/daily/%s.html">xiaoxiaoqi-site.vercel.app</a> · 信息仅供参考，不构成投资建议</p>
</footer>

</body>
</html>
"""
        % (issue, date_cn, date_iso)
    )

    path = os.path.join(out_dir, f"{date_iso}.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(prefix + "".join(parts))
    return path


def build_wx(data: dict, out_dir: str) -> str:
    tpl_path = os.path.join(TPL_DIR, "公众号排版模板.html")
    with open(tpl_path, encoding="utf-8") as f:
        tpl = f.read()
    prefix = tpl[: tpl.index("<body>")]
    prefix = prefix.replace(
        "</style>",
        ".news-source a{color:#ff6b35;text-decoration:none;font-weight:600}</style>",
    )

    issue = data["ISSUE"]
    date_iso = data["DATE_ISO"]
    date_cn = data["DATE_CN"]
    read_min = data["READ_MIN"]
    img = data["IMG"]
    wh = data["WX_HEADLINE"]

    prefix = re.sub(
        r"<title>吐司日报[^<]*</title>",
        f"<title>吐司日报 · 第{issue}期 · {date_iso}</title>",
        prefix,
    )

    parts = ['<body>\n<div class="wechat-article">\n\n']
    parts.append(
        """  <div class="masthead">
    <div class="masthead-title">吐司日报</div>
    <div class="masthead-sub">DAILY · BRIEFING</div>
    <div class="masthead-meta">第%d期 · %s · 阅读约%d分钟</div>
    <div class="masthead-tags">
      <span>AI科技</span><span>医疗健康</span><span>商业财经</span>
    </div>
  </div>

"""
        % (issue, date_cn, read_min)
    )

    parts.append(
        """  <div class="section-banner orange">★ 今日头条</div>
  <div class="headline-card">
    <span class="headline-badge">今日头条</span>
    <img class="headline-img" src="%s" alt="%s">
    <div class="headline-body">
      <h2 class="headline-title">%s</h2>
"""
        % (wx_img_url(img["head"]), esc_attr(wh["alt"]), wh["title"])
    )
    for p in wh["paras"]:
        parts.append('      <p class="headline-text">%s</p>\n' % p)
    parts.append('      <div class="source-line">%s</div>\n    </div>\n  </div>\n\n' % wh["source"])

    parts.append('  <div class="section-banner">🚀 AI大模型前沿</div>\n\n')
    for i, ((title, summary), it) in enumerate(zip(data["WX_AI_TITLES"], data["AI_ITEMS"]), 1):
        parts.append(
            """  <div class="news-item">
    <div class="news-head"><span class="news-num">%d</span><h3 class="news-title">%s</h3></div>
    <img src="%s" style="width:100%%;height:150px;object-fit:cover;border-radius:4px;margin:8px 0;display:block;">
    <p class="news-summary">%s</p>
    <div class="news-source">%s <a href="%s">阅读原文 ↗</a></div>
  </div>

"""
            % (i, title, wx_img_url(it["img"]), summary, it["source"], it["url"])
        )

    parts.append('  <div class="section-banner">💊 医疗健康与政策</div>\n\n  <div class="medical">\n')
    for i, ((title, summary), it) in enumerate(zip(data["WX_MED_TITLES"], data["MED_ITEMS"]), 1):
        parts.append(
            """    <div class="news-item">
      <div class="news-head"><span class="news-num">%d</span><h3 class="news-title">%s</h3></div>
    <img src="%s" style="width:100%%;height:150px;object-fit:cover;border-radius:4px;margin:8px 0;display:block;">
      <p class="news-summary">%s</p>
      <div class="news-source">%s <a href="%s">阅读原文 ↗</a></div>
    </div>

"""
            % (i, title, wx_img_url(it["img"]), summary, it["source"], it["url"])
        )
    parts.append("  </div>\n\n")

    parts.append('  <div class="section-banner">⚡ 商业雷达 · 快讯</div>\n\n  <div class="flash-grid">\n')
    for cat, text in data["WX_FLASH"]:
        parts.append('    <div class="flash-item"><span class="flash-cat">%s</span><span class="flash-text">%s</span></div>\n' % (cat, text))
    parts.append("  </div>\n\n")

    parts.append('  <div class="section-banner">🔍 关联洞察</div>\n\n')
    for head, text in data["WX_INSIGHTS"]:
        parts.append(
            """  <div class="insight-card">
    <div class="insight-head">%s</div>
    <p class="insight-text">%s</p>
  </div>

"""
            % (head, text)
        )

    parts.append(
        """  <div class="footer">
    <p>吐司日报 · DAILY BRIEFING · 第%d期</p>
    <p>%s · 信息仅供参考，不构成投资建议</p>
    <p><a href="https://xiaoxiaoqi-site.vercel.app/daily/%s.html">访问吐司日报官网</a></p>
  </div>

</div>
</body>
</html>
"""
        % (issue, date_cn, date_iso)
    )

    path = os.path.join(out_dir, f"wechat_{date_iso}.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(prefix + "".join(parts))
    return path


def build_md(data: dict, out_dir: str) -> str:
    issue = data["ISSUE"]
    date_iso = data["DATE_ISO"]
    date_cn = data["DATE_CN"]
    read_min = data["READ_MIN"]
    h = data["HEADLINE"]

    lines = [
        f"# 吐司日报 · 第{issue}期\n",
        f"**{date_cn} · DAILY BRIEFING · 阅读约{read_min}分钟**\n",
        "---\n",
        "## ★ 今日头条\n",
        f"### {h['title']}\n",
    ]
    for p in h["paras"]:
        lines.append(p.replace("<strong>", "**").replace("</strong>", "**") + "\n")
    lines.append(f"→ {h['url']}\n")
    lines.append(f"{h['source']}\n")
    lines.append("---\n")

    for col_title, items in (
        ("🚀 AI大模型前沿", data["AI_ITEMS"]),
        ("💊 医疗健康与政策", data["MED_ITEMS"]),
    ):
        lines.append(f"## {col_title}\n")
        for i, it in enumerate(items, 1):
            lines.append(f"### {i}. {it['title']}\n")
            lines.append(it["summary"].replace("<strong>", "**").replace("</strong>", "**") + "\n")
            lines.append(f"→ {it['url']}\n")
            lines.append(f"{it['source']}\n")

    lines.append("---\n")
    lines.append("## ⚡ 商业雷达 · 快讯\n")
    for i, (cat, text, tm) in enumerate(data["FLASH"], 1):
        lines.append(f"{i}. **[{cat}]** {text}（{tm}）")
    lines.append("")

    lines.append("\n---\n")
    lines.append("## 🔍 关联洞察\n")
    nums = ["一", "二", "三", "四"]
    for idx, ins in enumerate(data["INSIGHTS"]):
        lines.append(f"### 趋势{nums[idx]}：{ins['title']}\n")
        lines.append(ins["text"].replace("<strong>", "**").replace("</strong>", "**") + "\n")

    lines.append("\n---\n")
    lines.append(f"吐司日报 · 第{issue}期 · {date_cn} ｜ 官网：{SITE_BASE_URL}/daily/{date_iso}.html")

    path = os.path.join(out_dir, f"{date_iso}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return path


def build_all(content_path: str, out_dir: str) -> tuple[str, str, str]:
    with open(content_path, encoding="utf-8") as f:
        data = json.load(f)
    os.makedirs(out_dir, exist_ok=True)
    p_site = build_site(data, out_dir)
    p_wx = build_wx(data, out_dir)
    p_md = build_md(data, out_dir)
    print(f"[build] 生成完成:\n  - {p_site}\n  - {p_wx}\n  - {p_md}")
    return p_site, p_wx, p_md


def main():
    parser = argparse.ArgumentParser(description="构建吐司日报 HTML 与 Markdown")
    parser.add_argument("--content", required=True)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()
    build_all(args.content, args.out_dir)


if __name__ == "__main__":
    main()
