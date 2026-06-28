"""
CLIP ONNX 模型下载脚本
======================

下载 CLIP ViT-B/32 的 ONNX 模型和分词器文件。

模型来源: HuggingFace (Xenova/clip-vit-base-patch32)
  - 图像编码器: clip-vit-b32-image.onnx  (~600MB)
  - 文本编码器: clip-vit-b32-text.onnx   (~350MB)
  - 分词器: tokenizer.json + vocab.json + merges.txt (~2MB)

用法:
    python setup_models.py           # 下载所有模型
    python setup_models.py --check   # 仅检查文件完整性
"""
import os
import sys
import hashlib
from config import (
    MODEL_DIR, CLIP_IMAGE_MODEL, CLIP_TEXT_MODEL, CLIP_TOKENIZER_DIR,
    YOLO_MODEL_PATH, COCO_LABELS_PATH,
)

# HuggingFace 仓库（Xenova 的 transformers.js ONNX 导出）
HF_BASE = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main"

FILES = {
    # 图像编码器
    CLIP_IMAGE_MODEL: f"{HF_BASE}/onnx/model.onnx",
    # 文本编码器（Xenova 用合并模型，需要拆分；这里用 vision/model 组合）
    # 实际上 Xenova 的 CLIP 是 decoder-only 架构，image 和 text 分开
    # 我们用更直接的源：
}

# 备选：从 optimum 社区的 CLIP ONNX 导出获取
HF_OPTIMUM = "https://huggingface.co/optimum/clip-vit-base-patch32/resolve/main/onnx"

ALT_FILES = {
    CLIP_IMAGE_MODEL: f"{HF_OPTIMUM}/vision_model.onnx",
    # CLIP 没有单独的 text_model.onnx，文本编码在 combined model 中
    # 换个策略：直接从 OpenAI CLIP 源码导出 ONNX
}


def download_file(url: str, dest: str, desc: str):
    """下载文件并显示进度"""
    import requests
    os.makedirs(os.path.dirname(dest), exist_ok=True)

    print(f"  下载 {desc}...")
    resp = requests.get(url, stream=True, timeout=120,
                        headers={"User-Agent": "Mozilla/5.0"})
    if resp.status_code != 200:
        print(f"    失败: HTTP {resp.status_code}")
        return False

    total = int(resp.headers.get("content-length", 0))
    downloaded = 0
    with open(dest, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192 * 16):
            f.write(chunk)
            downloaded += len(chunk)
            if total:
                pct = downloaded * 100 // total
                if pct % 10 == 0:
                    print(f"    {pct}% ({downloaded//1024//1024}MB / {total//1024//1024}MB)", end="\r")
    print(f"    完成 ({downloaded//1024//1024}MB)")
    return True


def download_tokenizer():
    """下载 CLIP 分词器文件"""
    import requests
    os.makedirs(CLIP_TOKENIZER_DIR, exist_ok=True)

    tokenizer_files = {
        "tokenizer.json": f"{HF_BASE}/tokenizer.json",
        "vocab.json": f"{HF_BASE}/vocab.json",
        "merges.txt": f"{HF_BASE}/merges.txt",
    }

    for name, url in tokenizer_files.items():
        dest = os.path.join(CLIP_TOKENIZER_DIR, name)
        if os.path.exists(dest):
            print(f"  {name} 已存在，跳过")
            continue
        print(f"  下载 {name}...")
        resp = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            print(f"    失败: HTTP {resp.status_code}")
            return False
        with open(dest, "wb") as f:
            f.write(resp.content)
        print(f"    完成 ({len(resp.content)} bytes)")
    return True


def check_files():
    """检查模型文件是否存在"""
    files_to_check = [
        (CLIP_IMAGE_MODEL, "CLIP 图像编码器"),
        (CLIP_TEXT_MODEL, "CLIP 文本编码器"),
        (os.path.join(CLIP_TOKENIZER_DIR, "tokenizer.json"), "CLIP 分词器"),
    ]

    all_ok = True
    for path, desc in files_to_check:
        if os.path.exists(path):
            size_mb = os.path.getsize(path) // 1024 // 1024
            print(f"  [✓] {desc} ({size_mb}MB)")
        else:
            print(f"  [✗] {desc} — 缺失")
            all_ok = False
    return all_ok


def main():
    check_only = "--check" in sys.argv

    if check_only:
        print("检查 CLIP 模型文件...")
        if check_files():
            print("\n所有文件就绪")
        else:
            print("\n模型文件不完整，运行 python setup_models.py 下载")
        return

    print("=" * 50)
    print("CLIP ONNX 模型下载")
    print("=" * 50)
    print(f"模型目录: {MODEL_DIR}")
    print(f"分词器目录: {CLIP_TOKENIZER_DIR}")
    print()

    if check_files():
        print("\n所有模型文件已就绪，无需下载")
        return

    print("\n开始下载...")
    import requests

    # 1. 下载分词器（小文件，先下载）
    print("\n[1/2] 下载分词器...")
    if not download_tokenizer():
        print("分词器下载失败，请检查网络连接")
        sys.exit(1)

    # 2. 尝试下载 CLIP ONNX 模型
    # Xenova 的 ONNX 是合并的 encoder-decoder 模型
    # 对于 CLIP，需要 vision 和 text 分开的 encoder
    # 策略：下载完整的 ONNX 文件，然后在运行时加载

    # Xenova 的 CLIP ONNX 是 encoder-decoder 结构
    # 我们只需要 image_encoder 部分
    # 实际上 Xenova 的 model.onnx 是完整模型，包含 image 和 text 分支
    # 但 ONNX 推理时需要知道输入输出名称

    print("\n[2/2] 下载 CLIP 图像编码器 (约 600MB)...")
    # 从 optimum 社区下载分开的 vision_model
    vision_url = f"{HF_OPTIMUM}/vision_model.onnx"
    if download_file(vision_url, CLIP_IMAGE_MODEL, "CLIP 图像编码器"):
        print("图像编码器下载成功")
    else:
        # 备选：尝试 Xenova 完整模型
        print("尝试备选源...")
        alt_url = f"{HF_BASE}/onnx/model.onnx"
        if download_file(alt_url, CLIP_IMAGE_MODEL, "CLIP 模型（备选源）"):
            print("备选源下载成功")

    # 文本编码器在 optimum 导出中可能叫 text_model.onnx
    text_url = f"{HF_OPTIMUM}/text_model.onnx"
    if not os.path.exists(CLIP_TEXT_MODEL):
        if download_file(text_url, CLIP_TEXT_MODEL, "CLIP 文本编码器"):
            print("文本编码器下载成功")

    print()
    print("=" * 50)
    if check_files():
        print("所有模型下载完成！")
    else:
        print("部分文件下载失败，可以重新运行此脚本重试")
        print("或者手动从 HuggingFace 下载 ONNX 文件放入 models/ 目录")
    print("=" * 50)


if __name__ == "__main__":
    main()
