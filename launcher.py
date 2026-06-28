#!/usr/bin/env python3
"""
Image Retrieval System — 一键启动器
=====================================

用法:
    python launcher.py              # 启动服务（如前端未构建则自动构建）
    python launcher.py --build      # 强制重新构建前端
    python launcher.py --backend    # 仅启动后端

功能:
    1. 检查 Python 依赖
    2. 自动构建前端（如需）
    3. 启动 FastAPI 服务
    4. 打开浏览器

前端 build 产物由 FastAPI 直接托管，不需要 Node.js 运行时。
"""
import os
import sys
import subprocess
import time
import webbrowser


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(BASE_DIR, "backend")
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
DIST_DIR = os.path.join(FRONTEND_DIR, "dist")


def check_python_deps():
    """检查核心 Python 依赖"""
    missing = []
    for mod in ["fastapi", "uvicorn", "sqlalchemy", "numpy", "PIL"]:
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        print(f"[!] 缺少 Python 依赖: {', '.join(missing)}")
        print(f"    请运行: pip install -r {os.path.join(BACKEND_DIR, 'requirements.txt')}")
        return False
    return True


def build_frontend(force=False):
    """构建前端（Vite + TypeScript）"""
    dist_index = os.path.join(DIST_DIR, "index.html")
    if os.path.exists(dist_index) and not force:
        print("[✓] 前端已构建")
        return True

    print("[...] 构建前端...")
    npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"

    # 检查 npm
    try:
        subprocess.run([npm_cmd, "--version"], capture_output=True, cwd=FRONTEND_DIR, check=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("[!] npm 未找到，跳过前端构建")
        print("    前端将使用已有 build 产物或空页面")
        return False

    try:
        # 安装依赖（如需要）
        if not os.path.exists(os.path.join(FRONTEND_DIR, "node_modules")):
            print("[...] 安装前端依赖...")
            subprocess.run([npm_cmd, "install"], cwd=FRONTEND_DIR, check=True)

        # 构建
        subprocess.run([npm_cmd, "run", "build"], cwd=FRONTEND_DIR, check=True)

        if os.path.exists(dist_index):
            print("[✓] 前端构建完成")
            return True
        else:
            print("[!] 构建失败：dist/index.html 未生成")
            return False
    except subprocess.CalledProcessError as e:
        print(f"[!] 前端构建失败: {e}")
        return False


def start_backend():
    """启动 FastAPI 后端"""
    print()
    print("=" * 55)
    print("  Image Retrieval System v3.0")
    print("=" * 55)
    print(f"  API 文档: http://localhost:8000/docs")
    print(f"  Web 界面: http://localhost:8000")
    print("=" * 55)
    print()
    print("按 Ctrl+C 停止服务...")

    # 打开浏览器
    time.sleep(1.5)
    webbrowser.open("http://localhost:8000")

    # 启动 uvicorn
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False,
                app_dir=BACKEND_DIR)


def main():
    force_build = "--build" in sys.argv
    backend_only = "--backend" in sys.argv

    # 切换到 backend 目录（uvicorn 需要）
    os.chdir(BACKEND_DIR)

    if not check_python_deps():
        sys.exit(1)

    if not backend_only:
        build_frontend(force=force_build)

    start_backend()


if __name__ == "__main__":
    main()
