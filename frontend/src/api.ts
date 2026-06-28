/**
 * API 客户端封装 — 图像检索系统
 *
 * 所有与后端通信的函数集中管理，前端组件不直接写 fetch 调用。
 *
 * 设计原则：
 *   - 每个函数对应一个后端 API 端点
 *   - 统一的错误处理（非 2xx 响应自动抛出 Error）
 *   - URL 参数构建逻辑封装在 api 层，组件只需传业务参数
 *   - BASE 常量方便切换环境（开发 localhost → 生产域名）
 */
import type {
  CompressResult, HistoryResponse,
  ImageRecord, ImageListResponse,
  WebSearchResult,
  SearchResponse, SearchHistoryResponse,
} from './types';

/** 后端 API 基础地址 — 生产部署时改为实际域名 */
const BASE = 'http://localhost:8000';

// ============================================================================
// 旧压缩 API（保留）
// ============================================================================

export async function compressImage(file: File, algorithm: string, k: number): Promise<CompressResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('algorithm', algorithm);
  form.append('k', String(k));
  const res = await fetch(`${BASE}/api/compress`, { method: 'POST', body: form });
  if (!res.ok) { const err = await res.json(); throw new Error(err.detail || '压缩失败'); }
  return res.json();
}

export function getCompressedImageUrl(id: number, type: 'compressed' | 'original'): string {
  return `${BASE}/api/compress/${id}/image?img_type=${type}`;
}

export async function getHistory(page = 1, size = 10): Promise<HistoryResponse> {
  const res = await fetch(`${BASE}/api/history?page=${page}&size=${size}`);
  if (!res.ok) throw new Error('获取历史失败');
  return res.json();
}

export async function deleteCompressRecord(id: number): Promise<void> {
  const res = await fetch(`${BASE}/api/compress/${id}`, { method: 'DELETE' });
  if (!res.ok) throw new Error('删除失败');
}

// ============================================================================
// 图片库 API
// ============================================================================

/** 上传图片到图片库 */
export async function uploadImage(
  file: File,
  algorithm?: string,
  k?: number,
): Promise<ImageRecord> {
  const form = new FormData();
  form.append('file', file);
  if (algorithm) form.append('algorithm', algorithm);
  if (k !== undefined) form.append('k', String(k));
  const res = await fetch(`${BASE}/api/images/upload`, { method: 'POST', body: form });
  if (!res.ok) { const err = await res.json(); throw new Error(err.detail || '上传失败'); }
  return res.json();
}

/** 获取图片列表 */
export async function getImages(page = 1, size = 20, tags?: string[]): Promise<ImageListResponse> {
  const params = new URLSearchParams({ page: String(page), size: String(size) });
  if (tags && tags.length > 0) params.set('tags', tags.join(','));
  const res = await fetch(`${BASE}/api/images?${params}`);
  if (!res.ok) throw new Error('获取图片列表失败');
  return res.json();
}

/** 获取单张图片详情 */
export async function getImageDetail(id: number): Promise<ImageRecord> {
  const res = await fetch(`${BASE}/api/images/${id}`);
  if (!res.ok) throw new Error('获取图片详情失败');
  return res.json();
}

/** 获取图片文件 URL */
export function getImageFileUrl(id: number, type: 'original' | 'thumbnail' | 'compressed'): string {
  return `${BASE}/api/images/${id}/image?img_type=${type}`;
}

/** 删除图片 */
export async function deleteImage(id: number): Promise<void> {
  const res = await fetch(`${BASE}/api/images/${id}`, { method: 'DELETE' });
  if (!res.ok) throw new Error('删除失败');
}

/** 更新图片标签 */
export async function updateImageTags(
  id: number,
  tags: string[],
  tagSources: Record<string, string>,
): Promise<void> {
  const res = await fetch(`${BASE}/api/images/${id}/tags`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ tags, tag_sources: tagSources }),
  });
  if (!res.ok) throw new Error('更新标签失败');
}

/** 更新图片描述 */
export async function updateDescription(id: number, description: string): Promise<void> {
  const res = await fetch(`${BASE}/api/images/${id}/description`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ description }),
  });
  if (!res.ok) throw new Error('更新描述失败');
}

// ============================================================================
// 网络搜图 API
// ============================================================================

/** 搜索网络图片 */
export async function searchWebImages(keyword: string, maxResults = 12): Promise<WebSearchResult[]> {
  const res = await fetch(`${BASE}/api/images/search-web`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ keyword, max_results: maxResults }),
  });
  if (!res.ok) throw new Error('网络搜图失败');
  const data = await res.json();
  return data.results || [];
}

/** 导入网络图片 */
export async function importWebImage(sourceUrl: string, keyword = ''): Promise<ImageRecord> {
  const res = await fetch(`${BASE}/api/images/import-web`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ source_url: sourceUrl, keyword }),
  });
  if (!res.ok) { const err = await res.json(); throw new Error(err.detail || '导入失败'); }
  return res.json();
}

// ============================================================================
// 检索 API
// ============================================================================

/** 文本检索图片 */
export async function searchImages(
  query: string,
  tagFilters: string[] = [],
  topK = 20,
): Promise<SearchResponse> {
  const res = await fetch(`${BASE}/api/search`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, tag_filters: tagFilters, top_k: topK }),
  });
  if (!res.ok) { const err = await res.json(); throw new Error(err.detail || '搜索失败'); }
  return res.json();
}

/** 获取搜索历史 */
export async function getSearchHistory(page = 1, size = 10): Promise<SearchHistoryResponse> {
  const res = await fetch(`${BASE}/api/search/history?page=${page}&size=${size}`);
  if (!res.ok) throw new Error('获取搜索历史失败');
  return res.json();
}
