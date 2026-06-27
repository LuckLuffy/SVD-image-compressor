"""
=============================================================================
图像压缩核心算法模块 — 从 MATLAB 脚本迁移到 Python/NumPy
=============================================================================

本模块是整个系统的算法引擎，负责：
  1. 截断 SVD 分解压缩 — 对每个颜色通道做奇异值分解，保留前 k 个奇异值
  2. 截断 QR 分解压缩  — 对每个颜色通道做 QR 分解，保留前 k 个秩
  3. 图像质量指标计算 — MSE（均方误差）、PSNR（峰值信噪比）、压缩率

数学原理：
  SVD:  A = U * Σ * V^T
        保留前 k 个奇异值 → A ≈ U_k * Σ_k * V_k^T
        存储量从 m*n 降到 k*(m+n+1)

  QR:   A = Q * R
        保留前 k 列 Q 和前 k 行 R → A ≈ Q(:,1:k) * R(1:k,:)
        存储量从 m*n 降到 k*(m+n)

  PSNR = 20 * log10(255 / sqrt(MSE))
        典型值: >40dB 优秀, 30-40dB 良好, <30dB 有明显失真

来源：改写自 QR_image.m（原 MATLAB 项目）
=============================================================================
"""
import time
import io
import numpy as np
from numpy.linalg import svd, qr
from PIL import Image


# ============================================================================
# 底层算法：对 NumPy 数组执行截断分解压缩
# ============================================================================

def compress_svd(image: np.ndarray, k: int):
    """
    基于截断 SVD（奇异值分解）的图像压缩

    对图像的每个颜色通道独立做 SVD 分解 A = U * Σ * V^T，
    只保留前 k 个最大的奇异值及其对应的奇异向量，丢弃其余信息。

    为什么按通道处理？
      - 彩色图像有 R/G/B 三个通道，每个通道是独立的二维矩阵
      - 分别压缩可以保留各通道的颜色结构
      - 也可以将整张图展平为二维矩阵一次性 SVD，但那样会丢失通道信息

    参数:
        image: NumPy 数组，shape 为 (H, W) 灰度或 (H, W, 3) 彩色，dtype 任意（内部转 float64）
        k:     保留的奇异值数量，k 越大质量越高但压缩率越大（越接近 1 = 无压缩）

    返回:
        (compressed, elapsed_ms)
        compressed: uint8 类型的压缩后图像数组
        elapsed_ms: 计算耗时（毫秒）
    """
    start = time.time()

    if image.ndim == 2:
        # ===== 灰度图：只有一个通道，直接对全图做 SVD =====
        # full_matrices=False → 经济型 SVD，U 的 shape 为 (m, min(m,n))
        # 这样 S 的长度 = min(m,n)，避免产生巨大的 (m,m) 矩阵
        U, S, Vt = svd(image.astype(np.float64), full_matrices=False)

        # 实际使用的 k 不能超过奇异值总数
        k_eff = min(k, len(S))

        # 重构：只取前 k_eff 个分量
        # (U[:,:k] * S[:k])  shape (m, k)  广播乘法，每列乘以对应奇异值
        # @ Vt[:k,:]          shape (k, n)  矩阵乘法
        compressed = (U[:, :k_eff] * S[:k_eff]) @ Vt[:k_eff, :]
    else:
        # ===== 彩色图：逐通道压缩 =====
        h, w, c = image.shape
        compressed = np.zeros((h, w, c), dtype=np.float64)

        for ch in range(c):  # 遍历 R(0), G(1), B(2) 三个通道
            channel = image[:, :, ch].astype(np.float64)
            U, S, Vt = svd(channel, full_matrices=False)
            k_eff = min(k, len(S))
            compressed[:, :, ch] = (U[:, :k_eff] * S[:k_eff]) @ Vt[:k_eff, :]

    # 将浮点数结果裁剪到 [0, 255] 并转为 uint8（标准图像格式）
    # np.clip 防止浮点误差导致的越界值
    compressed = np.clip(np.round(compressed), 0, 255).astype(np.uint8)
    elapsed = (time.time() - start) * 1000  # 转换为毫秒
    return compressed, elapsed


def compress_qr(image: np.ndarray, k: int):
    """
    基于截断 QR 分解的图像压缩

    QR 分解将矩阵 A 分解为正交矩阵 Q 和上三角矩阵 R：
      A = Q * R   其中 Q^T * Q = I（正交），R 为上三角

    截断策略：只保留 Q 的前 k 列和 R 的前 k 行
      A ≈ Q(:, 1:k) * R(1:k, :)

    与 SVD 的区别：
      - SVD 是"最优"低秩近似（Eckart-Young 定理保证在 Frobenius 范数下最优）
      - QR 计算更快但近似质量通常不如 SVD
      - QR 不需要计算特征值，数值稳定性好

    参数和返回值同 compress_svd()
    """
    start = time.time()

    if image.ndim == 2:
        # ===== 灰度图 =====
        # qr(A) 返回 Q(m,m) 和 R(m,n)，这里不需要 economy mode
        Q, R = qr(image.astype(np.float64))
        k_eff = min(k, Q.shape[1])
        compressed = Q[:, :k_eff] @ R[:k_eff, :]
    else:
        # ===== 彩色图：逐通道压缩 =====
        h, w, c = image.shape
        compressed = np.zeros((h, w, c), dtype=np.float64)

        for ch in range(c):
            Q, R = qr(image[:, :, ch].astype(np.float64))
            k_eff = min(k, Q.shape[1])
            compressed[:, :, ch] = Q[:, :k_eff] @ R[:k_eff, :]

    compressed = np.clip(np.round(compressed), 0, 255).astype(np.uint8)
    elapsed = (time.time() - start) * 1000
    return compressed, elapsed


# ============================================================================
# 图像质量评估指标
# ============================================================================

def calc_mse(original: np.ndarray, compressed: np.ndarray) -> float:
    """
    均方误差 (Mean Squared Error)

    MSE = (1/N) * Σ (I_original - I_compressed)²

    MSE = 0 表示两张图完全一致（无损）
    MSE 越大，失真越严重

    为什么用 float64？
      uint8 相减会溢出（负值变 255），必须转为有符号浮点类型
    """
    diff = original.astype(np.float64) - compressed.astype(np.float64)
    return float(np.mean(diff ** 2))


def calc_psnr(original: np.ndarray, compressed: np.ndarray) -> float:
    """
    峰值信噪比 (Peak Signal-to-Noise Ratio)

    PSNR = 20 * log10(MAX / sqrt(MSE))
          = 20 * log10(255 / sqrt(MSE))   对于 8-bit 图像

    这是图像压缩领域最常用的客观质量指标：
      - > 40 dB : 优秀，肉眼几乎无法区分
      - 30-40 dB: 良好，轻微失真
      - 20-30 dB: 较差，明显失真
      - < 20 dB: 不可接受

    特殊情况：MSE = 0 时 PSNR = +∞（无损压缩）
    JSON 不支持 Infinity，调用方需要注意处理 null 值
    """
    mse_val = calc_mse(original, compressed)
    if mse_val == 0:
        return float('inf')  # 完全无损 → 无穷大
    return float(20 * np.log10(255.0 / np.sqrt(mse_val)))


def calc_compression_ratio(original_shape: tuple, k: int) -> float:
    """
    计算理论压缩率

    对于 m×n 的图像，SVD 截断到 k 个奇异值：
      原始数据量: m * n
      压缩后数据量: k * (m + n + 1)
        - U 的前 k 列: m * k
        - V^T 的前 k 行: k * n
        - 奇异值: k

      压缩率 = k * (m + n + 1) / (m * n)

    含义：
      - 值越小 = 压缩越强 = 质量越低
      - 值为 0.5 表示只用了一半的数据量
      - 值为 1.0 表示没有压缩（甚至可能膨胀）
    """
    if len(original_shape) == 3:
        m, n, _ = original_shape
    else:
        m, n = original_shape
    return k * (m + n + 1) / (m * n)


# ============================================================================
# 高层接口：从文件字节流到压缩结果的一站式处理
# ============================================================================

def compress_image(file_bytes: bytes, algorithm: str, k: int) -> dict:
    """
    统一的压缩入口函数 — 被 API 层调用

    这个函数封装了从"原始图片字节流"到"压缩结果字典"的完整流程：
      1. 用 Pillow 解码图片 → NumPy 数组
      2. 调用 SVD 或 QR 压缩算法
      3. 计算 MSE、PSNR、压缩率
      4. 将压缩结果编码为 JPEG 字节流（方便网络传输和存储）

    参数:
        file_bytes: 图片文件的原始字节（PNG/JPEG/BMP 等格式）
        algorithm:  "svd" 或 "qr"，选择压缩算法
        k:          截断参数，保留的奇异值/秩数量
                    k=1  → 极度压缩（可能只剩模糊轮廓）
                    k=50 → 中等压缩（常见选择）
                    k=300→ 高质量（接近原图）

    返回:
        dict: {
            original_size:   原始上传文件的字节数
            compressed_size: 压缩后 JPEG 的字节数
            width, height:   图片尺寸（像素）
            channels:        颜色通道数（1=灰度, 3=RGB）
            k_value:         实际使用的截断参数
            compression_ratio: 理论压缩率（0~1，越小压缩越强）
            mse:             均方误差
            psnr:            峰值信噪比（dB），无损时为 inf
            compute_time_ms: 算法耗时（毫秒）
            compressed_bytes: 压缩图 JPEG 字节（用于保存/返回）
            original_bytes:   原图 JPEG 字节（用于前端对比显示）
        }

    异常:
        ValueError: algorithm 参数非法
        PIL.UnidentifiedImageError: 文件不是有效图片
    """
    # ---- 步骤 1: 解码图片为 NumPy 数组 ----
    # BytesIO 将字节流转为类文件对象，Pillow 可以直接读取
    pil_img = Image.open(io.BytesIO(file_bytes))
    original = np.array(pil_img)

    # 获取图片基本信息
    is_color = original.ndim == 3       # ndim=2 是灰度，ndim=3 是彩色
    h, w = original.shape[0], original.shape[1]
    channels = 3 if is_color else 1

    # ---- 步骤 2: 执行压缩 ----
    if algorithm == 'svd':
        compressed, elapsed = compress_svd(original, k)
    elif algorithm == 'qr':
        compressed, elapsed = compress_qr(original, k)
    else:
        raise ValueError(f"Unknown algorithm: {algorithm}, must be 'svd' or 'qr'")

    # ---- 步骤 3: 计算质量指标 ----
    mse = calc_mse(original, compressed)
    psnr = calc_psnr(original, compressed)
    ratio = calc_compression_ratio(original.shape, k)

    # ---- 步骤 4: 编码为 JPEG 字节流 ----
    # 为什么统一转 JPEG？
    #   - 前端 <img> 标签可以直接显示 JPEG
    #   - 文件体积小，网络传输快
    #   - quality=95 保证几乎无损的二次编码
    compressed_pil = Image.fromarray(compressed)
    buf = io.BytesIO()
    compressed_pil.save(buf, format='JPEG', quality=95)
    compressed_bytes = buf.getvalue()

    # 原图也转为 JPEG（统一格式，方便前端对比）
    original_pil = Image.fromarray(original)
    buf2 = io.BytesIO()
    original_pil.save(buf2, format='JPEG', quality=95)
    original_bytes_out = buf2.getvalue()

    # ---- 步骤 5: 组装返回结果 ----
    return {
        'original_size': len(file_bytes),
        'compressed_size': len(compressed_bytes),
        'width': w,
        'height': h,
        'channels': channels,
        'k_value': k,
        'compression_ratio': round(ratio, 6),
        'mse': round(mse, 4),
        'psnr': round(psnr, 2),
        'compute_time_ms': round(elapsed, 2),
        'compressed_bytes': compressed_bytes,
        'original_bytes': original_bytes_out,
    }
