"""
图像检索引擎 — 统一模块
=======================

合并了原有的 6 个 service 文件，所有核心功能集中管理：
  - 图片存储与缩略图
  - 感知哈希（pHash/dHash）— 重复检测
  - CLIP ONNX 嵌入（懒加载）
  - YOLOv8 ONNX 目标检测（懒加载）
  - OpenCV 颜色/边缘/亮度分析（懒加载）
  - FAISS 向量索引与组合搜索
  - DuckDuckGo 网络搜图与下载（懒加载）
"""
import os, io, json, uuid, time, struct
import numpy as np
from PIL import Image
from config import (
    UPLOAD_DIR, THUMBNAIL_DIR, THUMBNAIL_MAX_SIZE,
    CLIP_IMAGE_MODEL, CLIP_TEXT_MODEL, CLIP_TOKENIZER_DIR,
    YOLO_MODEL_PATH, COCO_LABELS_PATH,
    FAISS_INDEX_PATH, DETECTION_CONFIDENCE_THRESHOLD, EMBEDDING_DIM,
    SEARCH_DEFAULT_TOP_K, SEARCH_MAX_CANDIDATES,
    SEARCH_WEIGHT_SEMANTIC, SEARCH_WEIGHT_TAG, SEARCH_WEIGHT_STRUCTURAL,
)

# ============================================================================
# 1. 感知哈希 — 重复图片检测
# ============================================================================

def compute_phash(img: Image.Image) -> str:
    """
    感知哈希 (pHash)：基于 DCT 的指纹，对缩放/压缩/亮度变化鲁棒。

    用于快速检测重复或高度相似的图片。
    返回 64 位十六进制字符串。
    """
    # 转灰度，缩放到 32x32
    gray = img.convert("L").resize((32, 32), Image.LANCZOS)
    arr = np.array(gray, dtype=np.float64)

    # DCT-II（用离散余弦变换提取频域特征）
    dct = _dct2d(arr)
    # 取左上角 8x8 低频部分
    dct_low = dct[:8, :8]

    # 与均值比较，生成 64 位哈希
    mean_val = dct_low.mean()
    bits = (dct_low > mean_val).flatten()

    # 64 位 → 16 字符 hex
    hex_str = ''
    for i in range(0, 64, 4):
        nibble = (int(bits[i]) << 3) | (int(bits[i+1]) << 2) | (int(bits[i+2]) << 1) | int(bits[i+3])
        hex_str += format(nibble, 'x')
    return hex_str


def compute_dhash(img: Image.Image) -> str:
    """
    差分哈希 (dHash)：基于相邻像素梯度的指纹，对平移/缩放鲁棒。

    比 pHash 更快，适合大规模快速筛选。
    """
    gray = img.convert("L").resize((9, 8), Image.LANCZOS)
    arr = np.array(gray, dtype=np.int16)
    # 水平差分：每行像素相减
    diff = arr[:, 1:] > arr[:, :-1]
    bits = diff.flatten()
    hex_str = ''
    for i in range(0, 64, 4):
        nibble = (int(bits[i]) << 3) | (int(bits[i+1]) << 2) | (int(bits[i+2]) << 1) | int(bits[i+3])
        hex_str += format(nibble, 'x')
    return hex_str


def hamming_distance(hash1: str, hash2: str) -> int:
    """两个 hex 哈希的汉明距离（不同位数）"""
    n = int(hash1, 16) ^ int(hash2, 16)
    return n.bit_count()


def _dct2d(arr: np.ndarray) -> np.ndarray:
    """
    2D DCT-II（离散余弦变换）— 纯 NumPy 实现，不依赖 scipy

    DCT-II 公式:
      X[k,l] = Σ_i Σ_j x[i,j] * cos(πk(2i+1)/(2N)) * cos(πl(2j+1)/(2M))

    与 DFT 的区别：DCT 只使用实数余弦基，能量集中在低频分量。
    这对图像哈希很重要——去掉高频细节（噪声），保留低频结构（主要特征）。

    复杂度: O(N²×M²)，对于 32×32 的输入可以接受。
    生产环境建议用 scipy.fftpack.dct 替代（O(N log N)）。
    """
    N, M = arr.shape
    dct = np.zeros((N, M), dtype=np.float64)
    # 计算每个 (k,l) 频率分量
    for k in range(N):
        for l in range(M):
            total = 0.0
            # 对每个像素 (i,j) 计算该频率下的投影
            for i in range(N):
                for j in range(M):
                    # DCT-II 的核心：余弦基函数与像素值的加权和
                    total += arr[i, j] * np.cos(np.pi * k * (2*i+1) / (2*N)) * np.cos(np.pi * l * (2*j+1) / (2*M))
            dct[k, l] = total
    return dct


# ============================================================================
# 2. 文件存储
# ============================================================================

def save_image_file(file_bytes: bytes, source: str) -> dict:
    """保存图片到磁盘，生成缩略图。返回 metadata dict。"""
    prefix = str(uuid.uuid4())[:8]
    pil_img = Image.open(io.BytesIO(file_bytes))
    w, h = pil_img.size
    channels = 3 if pil_img.mode == "RGB" else (1 if pil_img.mode == "L" else len(pil_img.getbands()))

    if pil_img.mode in ("RGBA", "P", "LA"):
        pil_img = pil_img.convert("RGB")

    # 原图（JPEG）
    file_path = os.path.join(UPLOAD_DIR, f"{prefix}.jpg")
    pil_img.save(file_path, format="JPEG", quality=95)

    # 缩略图
    thumb_path = os.path.join(THUMBNAIL_DIR, f"{prefix}_thumb.jpg")
    thumb = pil_img.copy()
    thumb.thumbnail((THUMBNAIL_MAX_SIZE, THUMBNAIL_MAX_SIZE), Image.LANCZOS)
    thumb.save(thumb_path, format="JPEG", quality=85)

    # 感知哈希
    phash = compute_phash(pil_img)
    dhash = compute_dhash(pil_img)

    return {
        "file_path": file_path,
        "thumbnail_path": thumb_path,
        "width": w, "height": h, "channels": channels,
        "file_size": os.path.getsize(file_path),
        "phash": phash, "dhash": dhash,
    }


def delete_image_files(file_path: str, thumb_path: str | None = None,
                       compressed_path: str | None = None):
    for p in (file_path, thumb_path, compressed_path):
        if p and os.path.exists(p):
            os.remove(p)


# ============================================================================
# 3. CLIP 嵌入（ONNX Runtime，懒加载）
# ============================================================================

_embedding_initialized = False
_image_session = None
_text_session = None
_tokenizer = None


def _init_embedding():
    global _embedding_initialized, _image_session, _text_session, _tokenizer
    if _embedding_initialized:
        return
    try:
        import onnxruntime as ort
        if os.path.exists(CLIP_IMAGE_MODEL):
            _image_session = ort.InferenceSession(CLIP_IMAGE_MODEL, providers=['CPUExecutionProvider'])
        if os.path.exists(CLIP_TEXT_MODEL):
            _text_session = ort.InferenceSession(CLIP_TEXT_MODEL, providers=['CPUExecutionProvider'])
        tokenizer_json = os.path.join(CLIP_TOKENIZER_DIR, "tokenizer.json")
        if os.path.exists(tokenizer_json):
            from tokenizers import Tokenizer
            _tokenizer = Tokenizer.from_file(tokenizer_json)
    except Exception:
        pass
    _embedding_initialized = True


def embed_image(image_path: str) -> np.ndarray:
    """CLIP 图像 → 512 维 L2 归一化向量"""
    _init_embedding()
    if _image_session is None:
        return None

    img = Image.open(image_path).convert("RGB").resize((224, 224), Image.LANCZOS)
    arr = np.array(img, dtype=np.float32) / 255.0
    mean = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
    std = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
    arr = (arr - mean) / std
    arr = np.transpose(arr, (2, 0, 1))[np.newaxis, ...]  # (1,3,224,224)

    input_name = _image_session.get_inputs()[0].name
    vec = _image_session.run(None, {input_name: arr})[0][0].astype(np.float32)
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 0 else vec


def embed_text(text: str) -> np.ndarray:
    """CLIP 文本 → 512 维 L2 归一化向量"""
    _init_embedding()
    if _text_session is None or _tokenizer is None:
        return None

    max_len, eos = 77, 49407
    if hasattr(_tokenizer, 'encode'):
        enc = _tokenizer.encode(text)
        ids = enc.ids[:max_len]
        if len(ids) < max_len:
            ids = ids + [eos] * (max_len - len(ids))
        input_ids = np.array([ids], dtype=np.int64)
    else:
        return np.zeros(EMBEDDING_DIM, dtype=np.float32)

    input_name = _text_session.get_inputs()[0].name
    vec = _text_session.run(None, {input_name: input_ids})[0][0].astype(np.float32)
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 0 else vec


# ============================================================================
# 4. YOLOv8 目标检测（ONNX Runtime，懒加载）
# ============================================================================

_detection_initialized = False
_yolo_session = None
_coco_labels = []

COCO_80 = [
    "person","bicycle","car","motorcycle","airplane","bus","train","truck","boat",
    "traffic light","fire hydrant","stop sign","parking meter","bench","bird","cat",
    "dog","horse","sheep","cow","elephant","bear","zebra","giraffe","backpack",
    "umbrella","handbag","tie","suitcase","frisbee","skis","snowboard","sports ball",
    "kite","baseball bat","baseball glove","skateboard","surfboard","tennis racket",
    "bottle","wine glass","cup","fork","knife","spoon","bowl","banana","apple",
    "sandwich","orange","broccoli","carrot","hot dog","pizza","donut","cake","chair",
    "couch","potted plant","bed","dining table","toilet","tv","laptop","mouse",
    "remote","keyboard","cell phone","microwave","oven","toaster","sink","refrigerator",
    "book","clock","vase","scissors","teddy bear","hair drier","toothbrush",
]


def _init_detection():
    global _detection_initialized, _yolo_session, _coco_labels
    if _detection_initialized:
        return
    try:
        if os.path.exists(YOLO_MODEL_PATH):
            import onnxruntime as ort
            _yolo_session = ort.InferenceSession(YOLO_MODEL_PATH, providers=['CPUExecutionProvider'])
        if os.path.exists(COCO_LABELS_PATH):
            with open(COCO_LABELS_PATH) as f:
                _coco_labels = [l.strip() for l in f if l.strip()]
        else:
            _coco_labels = COCO_80
    except Exception:
        pass
    _detection_initialized = True


def detect_objects(image_path: str) -> list[dict]:
    """YOLOv8 → [{label, confidence, bbox}, ...]"""
    _init_detection()
    if _yolo_session is None:
        return []

    import cv2
    # np.fromfile + imdecode 解决 Windows 中文路径问题
    img = cv2.imdecode(np.fromfile(image_path, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return []
    h0, w0 = img.shape[:2]
    inp, ratio, (pl, pt) = _yolo_preprocess(img)
    outputs = _yolo_session.run(None, {_yolo_session.get_inputs()[0].name: inp})[0]
    return _yolo_postprocess(outputs, w0, h0, ratio, pl, pt)


def _yolo_preprocess(img: np.ndarray):
    import cv2
    h, w = img.shape[:2]
    r = min(640/w, 640/h)
    nw, nh = int(w*r), int(h*r)
    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((640, 640, 3), 114, dtype=np.uint8)
    pl, pt = (640-nw)//2, (640-nh)//2
    canvas[pt:pt+nh, pl:pl+nw] = resized
    canvas = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    return np.transpose(canvas, (2, 0, 1))[np.newaxis, ...], r, (pl, pt)


def _yolo_postprocess(preds, w0, h0, r, pl, pt):
    preds = np.transpose(preds[0], (1, 0))
    boxes, scores = preds[:, :4], preds[:, 4:]
    cls_ids = np.argmax(scores, axis=1)
    confs = np.max(scores, axis=1)
    mask = confs >= DETECTION_CONFIDENCE_THRESHOLD
    boxes, confs, cls_ids = boxes[mask], confs[mask], cls_ids[mask]
    if len(boxes) == 0:
        return []

    # cxcywh → xyxy
    xyxy = np.zeros_like(boxes)
    xyxy[:, 0] = boxes[:, 0] - boxes[:, 2]/2
    xyxy[:, 1] = boxes[:, 1] - boxes[:, 3]/2
    xyxy[:, 2] = boxes[:, 0] + boxes[:, 2]/2
    xyxy[:, 3] = boxes[:, 1] + boxes[:, 3]/2
    # 映射回原图
    xyxy[:, [0,2]] = (xyxy[:, [0,2]] - pl) / r
    xyxy[:, [1,3]] = (xyxy[:, [1,3]] - pt) / r
    xyxy = np.clip(xyxy, 0, [w0, h0, w0, h0])

    # 简单 NMS
    keep = _simple_nms(xyxy, confs, cls_ids)
    return [{"label": _coco_labels[int(cls_ids[i])] if int(cls_ids[i]) < len(_coco_labels) else f"cls_{int(cls_ids[i])}",
             "confidence": round(float(confs[i]), 4),
             "bbox": [round(float(v), 1) for v in xyxy[i]]}
            for i in keep]


def _simple_nms(boxes, scores, cls_ids, iou_thresh=0.45):
    keep, order = [], list(np.argsort(-scores))
    while order:
        i = order[0]; keep.append(i)
        if len(order) == 1: break
        # IoU with remaining
        x1 = np.maximum(boxes[i][0], boxes[order[1:]][:, 0])
        y1 = np.maximum(boxes[i][1], boxes[order[1:]][:, 1])
        x2 = np.minimum(boxes[i][2], boxes[order[1:]][:, 2])
        y2 = np.minimum(boxes[i][3], boxes[order[1:]][:, 3])
        inter = np.maximum(0, x2-x1) * np.maximum(0, y2-y1)
        area_i = (boxes[i][2]-boxes[i][0]) * (boxes[i][3]-boxes[i][1])
        area_o = (boxes[order[1:]][:, 2]-boxes[order[1:]][:, 0]) * (boxes[order[1:]][:, 3]-boxes[order[1:]][:, 1])
        ious = np.where(area_i + area_o - inter > 0, inter / (area_i + area_o - inter), 0)
        mask = (cls_ids[order[1:]] != cls_ids[i]) | (ious < iou_thresh)
        order = [order[j+1] for j in range(len(order)-1) if mask[j]]
    return keep


# ============================================================================
# 5. 图片自然语言描述与标签提取
# ============================================================================

_DEFAULT_DESC = "待添加描述"


def generate_description(image_path: str | None = None, detected_objects: list[dict] | None = None,
                         image_width: int = 0, image_height: int = 0) -> str:
    """
    自动生成图片的自然语言描述（≤20 字）。

    有 YOLO 检测结果时用物体标签造句，否则返回占位描述供用户编辑。

    不再生成像素尺寸类描述——描述应反映内容而非文件属性。
    """
    if detected_objects:
        objs = sorted(detected_objects, key=lambda x: x.get("confidence", 0), reverse=True)
        labels = [o["label"] for o in objs[:3]]
        if labels:
            if len(labels) == 1:
                return f"包含{labels[0]}的图片"
            elif len(labels) == 2:
                return f"包含{labels[0]}和{labels[1]}的图片"
            else:
                desc = f"包含{labels[0]}、{labels[1]}和{labels[2]}"
                if len(desc) <= 16:
                    desc += "的图片"
                return desc[:20]

    return _DEFAULT_DESC


# ---- 从描述文本中提取标签 ----

_STOP_WORDS = {
    # 中文停用词
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一", "一个",
    "上", "也", "很", "到", "说", "要", "去", "你", "会", "着", "没有", "看", "好",
    "自己", "这", "他", "她", "它", "们", "那", "些", "所", "为", "所以", "因为",
    "图片", "照片", "图像", "画面", "场景", "构图", "这个", "那个", "可以", "里面",
    "一张", "一幅", "这张", "图中", "包含", "显示", "展示", "呈现",
    "下的", "中的", "里的", "上的", "一个", "一种", "一片", "一层",
    # 英文
    "a", "an", "the", "is", "are", "of", "in", "on", "to", "with", "and", "or",
    "image", "photo", "picture", "scene", "this", "that", "show", "shows",
}

# 单字停用词——用于过滤 2-gram 中的垃圾组合
_SINGLE_STOPS = {"的", "了", "在", "和", "是", "与", "或", "下", "中", "里",
                 "上", "有", "也", "很", "到", "说", "要", "去", "你", "我",
                 "他", "她", "它", "们", "这", "那", "会", "着", "就", "都"}


def extract_tags_from_description(description: str) -> list[str]:
    """
    从描述文本中自动提取关键词作为标签。

    提取策略：
      1. 按标点/空格分词
      2. 过滤停用词和单字
      3. 对中文做 2-gram 切分（增强召回）
      4. 去重，最多返回 5 个
    """
    import re

    desc = description.strip()
    if not desc or desc == _DEFAULT_DESC:
        return []

    # 按标点拆分
    segments = re.split(r'[，。！？、；：\s,;:!?]+', desc)

    candidates = []
    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue

        # 英文单词
        eng_words = re.findall(r'[a-zA-Z]{2,}', seg)
        candidates.extend(w.lower() for w in eng_words if w.lower() not in _STOP_WORDS)

        # 中文提取：移除英文和数字后取连续中文
        chinese = re.sub(r'[a-zA-Z0-9\s]+', '', seg)
        if len(chinese) >= 2 and chinese not in _STOP_WORDS:
            candidates.append(chinese)
            # 2-gram 切分（从长词组中拆出短标签），跳过含停用字的位置
            if len(chinese) >= 4:
                for i in range(len(chinese) - 1):
                    bigram = chinese[i:i+2]
                    # 跳过：含停用词、含单字停用字、纯数字
                    if bigram not in _STOP_WORDS \
                       and chinese[i] not in _SINGLE_STOPS \
                       and chinese[i+1] not in _SINGLE_STOPS:
                        candidates.append(bigram)

    # 去重 + 过滤停用词 + 限制长度
    seen = set()
    result = []
    for c in candidates:
        c = c.strip().lower()
        if c in seen or c in _STOP_WORDS or len(c) < 2 or len(c) > 10:
            continue
        seen.add(c)
        result.append(c)
        if len(result) >= 5:
            break

    return result


# ============================================================================
# 6. FAISS 搜索
# ============================================================================

_faiss_index = None
_faiss_id_map: dict[int, int] = {}     # pos → record_id
_faiss_reverse: dict[int, int] = {}    # record_id → pos


def search_init(db_records: list[dict] | None = None):
    global _faiss_index, _faiss_id_map, _faiss_reverse
    try:
        import faiss
    except ImportError:
        return

    # 尝试从磁盘加载
    if db_records is None and os.path.exists(FAISS_INDEX_PATH):
        try:
            _faiss_index = faiss.read_index(FAISS_INDEX_PATH)
            map_path = FAISS_INDEX_PATH + ".map"
            if os.path.exists(map_path):
                with open(map_path) as f:
                    d = json.load(f)
                    _faiss_id_map = {int(k): v for k, v in d["id_map"].items()}
                    _faiss_reverse = {v: int(k) for k, v in _faiss_id_map.items()}
            return
        except Exception:
            pass

    # 从 DB 重建
    _faiss_index = faiss.IndexFlatIP(EMBEDDING_DIM)
    _faiss_id_map, _faiss_reverse = {}, {}
    if db_records:
        vectors = []
        for pos, rec in enumerate(db_records):
            blob = rec.get("embedding_blob")
            if not blob: continue
            try:
                v = np.frombuffer(blob, dtype=np.float32).copy()
                if len(v) == EMBEDDING_DIM:
                    vectors.append(v)
                    _faiss_id_map[pos] = rec["id"]
                    _faiss_reverse[rec["id"]] = pos
            except Exception:
                continue
        if vectors:
            _faiss_index.add(np.stack(vectors).astype(np.float32))
        _save_index()


def _save_index():
    if _faiss_index is None or _faiss_index.ntotal == 0: return
    try:
        import faiss
        faiss.write_index(_faiss_index, FAISS_INDEX_PATH)
        with open(FAISS_INDEX_PATH + ".map", "w") as f:
            json.dump({"id_map": _faiss_id_map}, f)
    except Exception:
        pass


def search_add(record_id: int, embedding: np.ndarray):
    global _faiss_index
    if _faiss_index is None:
        import faiss; _faiss_index = faiss.IndexFlatIP(EMBEDDING_DIM)
    pos = _faiss_index.ntotal
    _faiss_index.add(embedding.reshape(1, -1).astype(np.float32))
    _faiss_id_map[pos] = record_id
    _faiss_reverse[record_id] = pos
    _save_index()


def search_remove(record_id: int):
    _faiss_reverse.pop(record_id, None)


def search_execute(query_vec: np.ndarray, top_k=SEARCH_DEFAULT_TOP_K,
                   tag_filters: list[str] | None = None,
                   db_lookup: dict[int, dict] | None = None) -> list[dict]:
    """
    执行 FAISS 向量相似度搜索 + 标签过滤 + 组合排序

    流水线：
      1. FAISS 内积搜索（内积 = L2 归一化后的余弦相似度）
      2. 标签过滤器（如果指定了 tag_filters，剔除不含指定标签的结果）
      3. 组合评分（语义相似度 + 标签匹配度 + 结构特征）
      4. 排序 + 截断

    参数:
        query_vec:   查询文本的 CLIP 嵌入向量（已 L2 归一化）
        top_k:       最终返回的结果数量
        tag_filters: 如果指定，只返回包含所有这些标签的图片
        db_lookup:   通过 image_id 查询数据库记录的字典

    返回:
        [{id, relevance_score, match_type}, ...] 按相关性降序排列
    """
    if _faiss_index is None or _faiss_index.ntotal == 0:
        return []

    # ---- 步骤 1: FAISS 内积搜索 ----
    # 搜索 n 个候选（实际有效结果可能更少，因为后面还要过滤）
    n = min(SEARCH_MAX_CANDIDATES, _faiss_index.ntotal)
    D, I = _faiss_index.search(query_vec.reshape(1, -1).astype(np.float32), n)
    # D: 距离/相似度数组，shape (1, n)
    # I: 索引位置数组，shape (1, n)

    # ---- 步骤 2: 遍历搜索结果，计算组合评分 ----
    results = []
    for dist, pos in zip(D[0], I[0]):
        if pos < 0: continue  # FAISS 用 -1 表示无效结果
        rid = _faiss_id_map.get(int(pos))
        if rid is None or rid not in _faiss_reverse: continue  # 已删除的图片

        rec = (db_lookup or {}).get(rid, {})
        tags = _parse_tags(rec.get("tags", "[]"))

        # 标签过滤：如果用户指定了标签，只保留包含全部筛选标签的图片
        if tag_filters and not all(t in tags for t in tag_filters):
            continue

        # ---- 步骤 3: 组合评分 ----
        # 语义分：FAISS 返回的内积值（已通过 normalize → 等于余弦相似度）
        semantic = max(0.0, min(1.0, float(dist)))

        # 标签分：计算查询标签和图片标签的 Jaccard 相似度
        # 只有在指定了 tag_filters 时才计算，避免不必要的虚增
        tag_score = _tag_score(tag_filters, tags) if tag_filters else 0.0

        # 结构分：已移除颜色分析功能，固定为 0
        structural = 0.0

        # 加权求和 → 最终相关性分数
        relevance = SEARCH_WEIGHT_SEMANTIC * semantic + SEARCH_WEIGHT_TAG * tag_score + SEARCH_WEIGHT_STRUCTURAL * structural
        match_type = "both" if tag_filters and tag_score > 0 else ("tag" if tag_filters and tag_score > 0 else "semantic")

        results.append({"id": rid, "relevance_score": round(relevance, 4), "match_type": match_type})

    # ---- 步骤 4: 排序并截断 ----
    results.sort(key=lambda x: -x["relevance_score"])
    return results[:top_k]


def _parse_tags(tags_raw) -> list:
    if isinstance(tags_raw, list): return tags_raw
    if isinstance(tags_raw, str):
        try: return json.loads(tags_raw)
        except: return []
    return []


def _tag_score(qt, it):
    if not qt or not it: return 0.0
    qs, ims = set(qt), set(it)
    inter = len(qs & ims)
    return inter / len(qs | ims) if inter else 0.0


# ============================================================================
# 7. 关键词搜索（基于描述和标签）
# ============================================================================

def search_by_keywords(query: str, db_records: list[dict],
                       top_k: int = SEARCH_DEFAULT_TOP_K) -> list[dict]:
    """
    基于描述和标签的关键词匹配搜索。

    不需要任何 ML 模型，纯文本匹配。
    适用场景：CLIP 模型未安装时的回退方案，或作为组合搜索的补充。

    评分规则：
      - 查询分词 → 关键词列表
      - 标签精确匹配：每个命中 +0.6
      - 描述包含匹配：每个命中 +0.3
      - 最终得分归一化到 [0, 1]
    """
    if not query.strip():
        return []

    # 分词：按空格、逗号、中文单字拆分
    import re
    keywords = [kw.lower() for kw in re.split(r'[\s,，、]+', query.strip()) if kw]

    if not keywords:
        return []

    results = []
    for rec in db_records:
        # 解析标签
        tags_raw = rec.get("tags", "[]")
        tags = _parse_tags(tags_raw)
        tags_lower = [t.lower() for t in tags]

        # 解析描述
        desc = (rec.get("description") or "").lower()

        # 计算标签匹配分
        tag_hits = 0
        for kw in keywords:
            for tag in tags_lower:
                if kw == tag or kw in tag:
                    tag_hits += 1
                    break

        # 计算描述匹配分
        desc_hits = 0
        for kw in keywords:
            if kw in desc:
                desc_hits += 1

        # 综合得分（标签权重 > 描述权重）
        max_tag = len(keywords)
        max_desc = len(keywords)
        tag_score = tag_hits / max_tag if max_tag > 0 else 0
        desc_score = desc_hits / max_desc if max_desc > 0 else 0
        score = 0.6 * tag_score + 0.4 * desc_score

        if score > 0:
            match_type = "both" if tag_hits > 0 and desc_hits > 0 else ("tag" if tag_hits > 0 else "semantic")
            results.append({
                "id": rec["id"],
                "relevance_score": round(min(score, 1.0), 4),
                "match_type": match_type,
            })

    results.sort(key=lambda x: -x["relevance_score"])
    return results[:top_k]


# ============================================================================
# 8. 网络搜图（懒加载）
# ============================================================================

def web_search(keyword: str, max_results=12) -> list[dict]:
    """
    网络搜图 — 多级回退策略。

    优先级：ddgs > LoremFlickr（免费无 key）> 空
    """
    # 方案1：ddgs
    try:
        from ddgs import DDGS
        with DDGS(timeout=8) as ddgs:
            results = []
            for r in ddgs.images(keyword, max_results=max_results):
                results.append({
                    "source_url": r.get("image", ""),
                    "thumbnail_url": r.get("thumbnail", ""),
                    "title": r.get("title", keyword),
                })
            if results:
                return results
    except Exception:
        pass

    # 方案2：LoremFlickr（免费，无需 API Key，支持中英文关键词）
    try:
        from urllib.parse import quote
        results = []
        for i in range(max_results):
            kw = quote(keyword)
            results.append({
                "source_url": f"https://loremflickr.com/1200/900/{kw}?random={i}",
                "thumbnail_url": f"https://loremflickr.com/400/300/{kw}?random={i}",
                "title": f"{keyword} #{i+1}",
            })
        return results
    except Exception:
        pass

    return []


def web_download(url: str, timeout=15) -> bytes:
    try:
        import requests
    except ImportError:
        raise ValueError("requests 未安装")

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    resp = requests.get(url, headers=headers, timeout=timeout, stream=True)
    resp.raise_for_status()
    if not resp.headers.get("Content-Type","").startswith("image/"):
        raise ValueError("非图片 URL")

    data = io.BytesIO()
    total = 0
    for chunk in resp.iter_content(8192):
        data.write(chunk)
        total += len(chunk)
        if total > 20*1024*1024:
            raise ValueError("图片过大")
    return data.getvalue()
