# -*- coding: utf-8 -*-
"""调用 OpenAI 兼容文生图 API（默认推荐硅基流动 SiliconFlow Flux）生成 9 张配图。"""

import argparse
import base64
import json
import os
import struct
import time
import zlib

import requests

KEYS = ["head", "ai1", "ai2", "ai3", "ai4", "med1", "med2", "med3", "med4"]
REQUIRED_SUFFIX = "no text, no letters, no logos, no watermark"


def make_placeholder_png(width: int, height: int, rgb: tuple[int, int, int]) -> bytes:
    """用标准库生成纯色占位 PNG，供未配置 IMAGE_API_KEY 时测试流程使用。"""
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    row = b"\x00" + bytes(rgb) * width
    raw = row * height
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, level=1))
        + chunk(b"IEND", b"")
    )


def ensure_prompt(prompt: str) -> str:
    """确保每条 prompt 都带防文字后缀。"""
    p = (prompt or "").strip().rstrip(",")
    if "no text" not in p.lower():
        p = f"{p}, {REQUIRED_SUFFIX}"
    return p


def call_image_api(
    base_url: str, api_key: str, model: str, prompt: str, size: str
) -> bytes:
    """请求 OpenAI 兼容 /images/generations 接口并返回图片二进制。"""
    url = f"{base_url.rstrip('/')}/images/generations"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "prompt": prompt,
        "image_size": size,
        "size": size,
        "n": 1,
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=90)
    if resp.status_code != 200 and size != "1024x1024":
        # 部分模型仅支持 1024x1024，做一次降级重试
        payload["image_size"] = "1024x1024"
        payload["size"] = "1024x1024"
        resp = requests.post(url, headers=headers, json=payload, timeout=90)

    resp.raise_for_status()
    data = resp.json()

    item = (data.get("data") or data.get("images") or [None])[0]
    if not item:
        raise RuntimeError(f"生图接口返回空数据: {data}")

    if isinstance(item, dict) and item.get("b64_json"):
        return base64.b64decode(item["b64_json"])

    img_url = item.get("url") if isinstance(item, dict) else str(item)
    if not img_url:
        raise RuntimeError(f"无法解析图片 URL: {item}")

    img_resp = requests.get(img_url, timeout=60)
    img_resp.raise_for_status()
    return img_resp.content


def generate_images(content_path: str, img_dir: str) -> list[str]:
    """根据 content.json 中的 IMAGE_PROMPTS 生成 9 张 PNG 配图。"""
    api_key = os.environ.get("IMAGE_API_KEY", "").strip()
    if not api_key:
        print("[generate_images] 警告：未配置 IMAGE_API_KEY，使用纯色占位图完成流程测试")
        os.makedirs(img_dir, exist_ok=True)
        saved = []
        for idx, key in enumerate(KEYS):
            out_path = os.path.join(img_dir, f"{key}.png")
            w, h = (1344, 768) if key == "head" else (1024, 768)
            png_bytes = make_placeholder_png(w, h, (26, 26 + idx * 4, 46 + idx * 6))
            with open(out_path, "wb") as f:
                f.write(png_bytes)
            saved.append(out_path)
        return saved

    base_url = os.environ.get("IMAGE_API_BASE", "https://api.siliconflow.cn/v1").strip()
    model = os.environ.get("IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell").strip()

    with open(content_path, encoding="utf-8") as f:
        content = json.load(f)

    prompts = content.get("IMAGE_PROMPTS", {})
    os.makedirs(img_dir, exist_ok=True)
    saved = []

    for key in KEYS:
        out_path = os.path.join(img_dir, f"{key}.png")
        if os.path.exists(out_path) and os.path.getsize(out_path) > 1024:
            print(f"[generate_images] 已存在，跳过: {out_path}")
            saved.append(out_path)
            continue

        size = "1344x768" if key == "head" else "1024x768"
        prompt = ensure_prompt(prompts.get(key, f"AI and healthcare technology news {key}"))

        last_err = None
        for attempt in range(3):
            try:
                img_bytes = call_image_api(base_url, api_key, model, prompt, size)
                with open(out_path, "wb") as f:
                    f.write(img_bytes)
                print(f"[generate_images] 生成成功 ({len(img_bytes)} bytes): {out_path}")
                saved.append(out_path)
                last_err = None
                break
            except Exception as exc:
                last_err = exc
                print(f"[generate_images] {key} 第 {attempt + 1} 次尝试失败: {exc}")
                time.sleep(3 * (attempt + 1))

        if last_err is not None:
            raise RuntimeError(f"生成图片 {key} 失败: {last_err}") from last_err

    return saved


def main():
    parser = argparse.ArgumentParser(description="生成吐司日报 9 张配图")
    parser.add_argument("--content", required=True)
    parser.add_argument("--img-dir", required=True)
    args = parser.parse_args()
    generate_images(args.content, args.img_dir)


if __name__ == "__main__":
    main()
