/**
 * API 客户端封装
 * ==============
 *
 * 集中管理所有后端 API 调用，提供类型安全的请求函数。
 *
 * 设计原则：
 *   - 每个函数封装一个 API 端点的完整调用逻辑
 *   - 使用原生的 fetch API（无需额外依赖如 axios）
 *   - 返回类型通过 TypeScript 泛型确保安全
 *   - 错误处理统一抛出 Error 对象，由调用方决定如何展示
 *
 * BASE URL 硬编码为 localhost:8000，生产环境应从环境变量读取。
 */
import type { CompressResult, HistoryResponse } from './types';


/** 后端 API 的基础地址 */
const BASE = 'http://localhost:8000';


/**
 * 上传图片并执行压缩
 *
 * 对应: POST /api/compress
 *
 * 使用 FormData 而非 JSON 是因为要上传二进制文件，
 * Content-Type 会自动设为 multipart/form-data。
 *
 * @param file      用户选择的图片文件
 * @param algorithm 压缩算法 "svd" | "qr"
 * @param k         截断参数，1~500
 * @returns         压缩结果（包含指标和图片 URL）
 * @throws          Error 压缩失败时抛出，detail 字段为错误描述
 */
export async function compressImage(
  file: File,
  algorithm: string,
  k: number
): Promise<CompressResult> {
  // 构建 multipart/form-data 请求体
  const form = new FormData();
  form.append('file', file);
  form.append('algorithm', algorithm);
  form.append('k', String(k));

  const res = await fetch(`${BASE}/api/compress`, {
    method: 'POST',
    body: form,
    // 注意：不要手动设置 Content-Type！
    // 浏览器会自动设置带 boundary 的 multipart/form-data
  });

  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || '压缩失败');
  }
  return res.json();
}


/**
 * 构造图片获取 URL
 *
 * 对应: GET /api/compress/{id}/image?img_type={type}
 *
 * 为什么用函数构造 URL 而不是直接拼接字符串？
 *   - 集中管理 URL 格式，修改时只需改一处
 *   - TypeScript 类型约束 img_type 只能是 'compressed' 或 'original'
 *
 * @param id   压缩记录 ID
 * @param type 'compressed' 获取压缩图，'original' 获取原图
 * @returns    可直接用于 <img src="..."> 的 URL
 */
export function getImageUrl(id: number, type: 'compressed' | 'original'): string {
  return `${BASE}/api/compress/${id}/image?img_type=${type}`;
}


/**
 * 获取压缩历史记录（分页）
 *
 * 对应: GET /api/history?page={page}&size={size}
 *
 * @param page 页码（从 1 开始）
 * @param size 每页记录数
 * @returns    分页的 HistoryResponse
 */
export async function getHistory(page = 1, size = 10): Promise<HistoryResponse> {
  const res = await fetch(`${BASE}/api/history?page=${page}&size=${size}`);
  if (!res.ok) throw new Error('获取历史失败');
  return res.json();
}


/**
 * 删除一条压缩记录
 *
 * 对应: DELETE /api/compress/{id}
 *
 * 删除操作同时移除数据库记录和磁盘上的图片文件。
 *
 * @param id 压缩记录 ID
 */
export async function deleteRecord(id: number): Promise<void> {
  const res = await fetch(`${BASE}/api/compress/${id}`, { method: 'DELETE' });
  if (!res.ok) throw new Error('删除失败');
}
