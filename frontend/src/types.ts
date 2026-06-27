/**
 * TypeScript 类型定义
 * ===================
 *
 * 定义前端和后端之间传递的数据结构。
 * 这些类型与后端的 Pydantic schemas 保持一一对应，
 * 确保前后端数据契约一致。
 *
 * 使用 interface 而非 type：
 *   - interface 可以被扩展（extends），更符合面向对象风格
 *   - TypeScript 对 interface 的错误提示更友好
 */


/**
 * POST /api/compress 的响应类型
 *
 * 包含一次压缩操作的完整结果。
 * 前端使用这些数据展示指标卡片和图片对比。
 */
export interface CompressResult {
  /** 数据库中的记录 ID，用于后续请求图片和历史 */
  id: number;
  /** 用户上传时的原始文件名 */
  original_name: string;
  /** 原始上传文件的字节数 */
  original_size: number;
  /** 压缩后 JPEG 文件的字节数 */
  compressed_size: number;
  /** 图片宽度（像素） */
  image_width: number;
  /** 图片高度（像素） */
  image_height: number;
  /** 颜色通道数: 1 = 灰度, 3 = RGB */
  channels: number;
  /** 使用的压缩算法: "svd" 或 "qr" */
  algorithm: string;
  /** 截断参数 k */
  k_value: number;
  /** 理论压缩率，k*(m+n+1)/(m*n)，0~1 之间，越小压缩越强 */
  compression_ratio: number;
  /** 均方误差，越小越好（0 = 无损） */
  mse: number;
  /** 峰值信噪比 dB，越大越好（>40dB = 优秀） */
  psnr: number;
  /** 压缩算法耗时（毫秒） */
  compute_time_ms: number;
  /** ISO 8601 格式的创建时间字符串 */
  created_at: string;
}


/**
 * 历史记录列表中的单条记录
 *
 * 相比 CompressResult 精简了部分字段（不包含图片尺寸、文件大小等），
 * 因为列表页只需要展示关键指标。
 */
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


/**
 * GET /api/history 的响应类型
 *
 * 标准的分页响应格式。
 * 前端根据 total 和 size 计算总页数，实现翻页控件。
 */
export interface HistoryResponse {
  /** 当前页的数据列表 */
  items: HistoryItem[];
  /** 总记录数 */
  total: number;
  /** 当前页码 */
  page: number;
  /** 每页记录数 */
  size: number;
}
