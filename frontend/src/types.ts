/**
 * TypeScript 类型定义 — 图像检索系统
 */

// ============================================================================
// 旧压缩系统（保留向后兼容）
// ============================================================================

export interface CompressResult {
  id: number;
  original_name: string;
  original_size: number;       // 原始上传文件的字节数
  compressed_size: number;     // 压缩后 JPEG 的字节数
  image_width: number;
  image_height: number;
  channels: number;            // 1=灰度, 3=RGB
  algorithm: string;           // "svd" | "qr"
  k_value: number;             // 截断参数
  compression_ratio: number;   // 理论压缩率（0~1）
  mse: number;                 // 均方误差
  psnr: number;                // 峰值信噪比（dB），inf 表示无损
  compute_time_ms: number;     // 算法耗时（毫秒）
  created_at: string;
}

export interface HistoryItem {
  id: number;
  original_name: string;
  algorithm: string;
  k_value: number;
  psnr: number;
  compression_ratio: number;
  compute_time_ms: number;
  created_at: string;
}

export interface HistoryResponse {
  items: HistoryItem[];
  total: number;
  page: number;
  size: number;
}

// ============================================================================
// 图片库
// ============================================================================

export interface ImageRecord {
  id: number;
  original_name: string | null;
  source: string;           // "upload" | "web"
  source_url: string | null;
  image_width: number;
  image_height: number;
  channels: number;
  file_size: number;
  tags: string;             // JSON array
  tag_sources: string;      // JSON object
  detected_objects: string | null;  // JSON
  description: string | null;       // 自然语言描述
  has_embedding: boolean;
  // compression
  algorithm: string | null;
  k_value: number | null;
  compression_ratio: number | null;
  compressed_size: number | null;
  psnr: number | null;
  mse: number | null;
  compute_time_ms: number | null;
  created_at: string | null;
}

export interface ImageListItem {
  id: number;
  original_name: string | null;
  source: string;
  image_width: number;
  image_height: number;
  file_size: number;
  tags: string;
  tag_sources: string;
  has_embedding: boolean;
  created_at: string | null;
}

export interface ImageListResponse {
  items: ImageListItem[];
  total: number;
  page: number;
  size: number;
}

// ============================================================================
// 网络搜图
// ============================================================================

export interface WebSearchResult {
  source_url: string;
  thumbnail_url: string;
  title: string;
}

// ============================================================================
// 检索
// ============================================================================

export interface SearchResultItem {
  id: number;
  original_name: string | null;
  image_width: number;
  image_height: number;
  file_size: number;
  tags: string;
  tag_sources: string;
  description: string | null;
  relevance_score: number;
  match_type: string;       // "semantic" | "tag" | "both"
  created_at: string | null;
}

export interface SearchResponse {
  results: SearchResultItem[];
  query: string;
  total: number;
}

// ============================================================================
// 搜索历史
// ============================================================================

export interface SearchHistoryItem {
  id: number;
  query_text: string;
  result_ids: string;       // JSON
  result_count: number;
  search_type: string;
  created_at: string | null;
}

export interface SearchHistoryResponse {
  items: SearchHistoryItem[];
  total: number;
  page: number;
  size: number;
}
