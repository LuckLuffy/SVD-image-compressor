/**
 * CollectionTab — 图片搜集标签页
 *
 * 功能：上传图片（可选 SVD 压缩）+ 网络搜图 + 图片网格 + 标签筛选
 */
import { useState, useCallback, useEffect, useRef } from 'react';
import type { ImageListItem, WebSearchResult } from '../types';
import {
  uploadImage, getImages, searchWebImages, importWebImage, deleteImage,
} from '../api';
import { ImageGrid } from './ImageGrid';
import { ImageDetailModal } from './ImageDetailModal';
import { TagChip } from './TagChip';

export function CollectionTab() {
  const [images, setImages] = useState<ImageListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);

  const [allTags, setAllTags] = useState<string[]>([]);
  const [activeTags, setActiveTags] = useState<string[]>([]);

  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [preview, setPreview] = useState('');
  const [k, setK] = useState(50);
  const [useCompression, setUseCompression] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [webKeyword, setWebKeyword] = useState('');
  const [webResults, setWebResults] = useState<WebSearchResult[]>([]);
  const [webSearching, setWebSearching] = useState(false);
  const [importingId, setImportingId] = useState<string | null>(null);

  const [detailId, setDetailId] = useState<number | null>(null);

  const PAGE_SIZE = 20;

  const loadImages = useCallback(async (p = 1) => {
    setLoading(true);
    try {
      const data = await getImages(p, PAGE_SIZE, activeTags);
      setImages(data.items);
      setTotal(data.total);
      setPage(p);
      const tagSet = new Set<string>();
      for (const img of data.items) {
        try { JSON.parse(img.tags).forEach((t: string) => tagSet.add(t)); } catch { /* skip */ }
      }
      setAllTags(prev => { const m = new Set(prev); tagSet.forEach(t => m.add(t)); return Array.from(m).sort(); });
    } catch { /* silent */ }
    finally { setLoading(false); }
  }, [activeTags]);

  useEffect(() => { loadImages(1); }, [loadImages]);

  // ---- 上传 ----
  const handleFile = useCallback((f: File) => {
    if (!f.type.startsWith('image/')) { setUploadError('请选择图片文件'); return; }
    setUploadFile(f); setUploadError('');
    const reader = new FileReader();
    reader.onload = (e) => setPreview(e.target?.result as string);
    reader.readAsDataURL(f);
  }, []);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    if (e.dataTransfer.files[0]) handleFile(e.dataTransfer.files[0]);
  }, [handleFile]);

  const handleUpload = async () => {
    if (!uploadFile) return;
    setUploading(true); setUploadError('');
    try {
      await uploadImage(uploadFile, useCompression ? 'svd' : undefined, useCompression ? k : undefined);
      setUploadFile(null); setPreview(''); loadImages(1);
    } catch (e: any) {
      setUploadError(e.message || '上传失败');
    } finally { setUploading(false); }
  };

  // ---- 网络搜图 ----
  const handleWebSearch = async () => {
    if (!webKeyword.trim()) return;
    setWebSearching(true);
    try {
      const results = await searchWebImages(webKeyword.trim());
      setWebResults(results);
    } catch { setWebResults([]); }
    finally { setWebSearching(false); }
  };

  const handleImport = async (url: string) => {
    setImportingId(url);
    try { await importWebImage(url, webKeyword); loadImages(1); }
    catch (e: any) { alert('导入失败: ' + (e.message || '未知错误')); }
    finally { setImportingId(null); }
  };

  // ---- 标签筛选 ----
  const toggleTag = (tag: string) => {
    setActiveTags(prev => prev.includes(tag) ? prev.filter(t => t !== tag) : [...prev, tag]);
  };

  const handleDelete = async (id: number) => {
    if (!confirm('确认删除此图片？')) return;
    try { await deleteImage(id); loadImages(page); } catch { alert('删除失败'); }
  };

  const fmtSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024*1024) return `${(bytes/1024).toFixed(1)} KB`;
    return `${(bytes/(1024*1024)).toFixed(2)} MB`;
  };

  return (
    <div className="collection-tab">
      <div className="collection-panels">
        {/* 上传区 */}
        <section className="collection-panel">
          <h2>📤 上传图片</h2>
          <div className="upload-zone"
               onDrop={handleDrop} onDragOver={e => e.preventDefault()}
               onClick={() => fileInputRef.current?.click()}>
            {preview ? (
              <img src={preview} alt="预览" className="preview-img" />
            ) : (
              <div className="upload-hint">
                <span className="upload-icon">📁</span>
                <p>拖拽图片到此处</p>
                <p className="sub">或点击选择文件</p>
              </div>
            )}
            <input ref={fileInputRef} type="file" accept="image/*" hidden
                   onChange={e => e.target.files?.[0] && handleFile(e.target.files[0])} />
          </div>
          {uploadFile && (
            <p className="file-info">已选择: {uploadFile.name} ({fmtSize(uploadFile.size)})</p>
          )}

          {/* SVD 压缩选项 */}
          <div className="compress-option">
            <label>
              <input type="checkbox" checked={useCompression}
                     onChange={e => setUseCompression(e.target.checked)} />
              启用 SVD 有损压缩
            </label>
          </div>
          {useCompression && (
            <div className="param-group">
              <label className="param-label">截断参数 k: <strong>{k}</strong></label>
              <input type="range" min={1} max={300} value={k}
                     onChange={e => setK(Number(e.target.value))} className="slider" />
              <div className="slider-range">
                <span>1 (高压缩)</span><span>300 (高质量)</span>
              </div>
            </div>
          )}

          <button className="btn-compress" disabled={!uploadFile || uploading} onClick={handleUpload}>
            {uploading ? '⏳ 上传中...' : '🚀 上传到图片库'}
          </button>
          {uploadError && <p className="error-msg">{uploadError}</p>}
        </section>

        {/* 网络搜图 */}
        <section className="collection-panel">
          <h2>🌐 网络搜图</h2>
          <div className="web-search-row">
            <input type="text" value={webKeyword}
                   onChange={e => setWebKeyword(e.target.value)}
                   onKeyDown={e => e.key === 'Enter' && handleWebSearch()}
                   placeholder="输入关键词，如：日落 海滩" />
            <button onClick={handleWebSearch} disabled={webSearching || !webKeyword.trim()}>
              {webSearching ? '搜索中...' : '搜索'}
            </button>
          </div>
          {webResults.length > 0 && (
            <div className="web-results">
              {webResults.map((r, i) => (
                <div key={i} className="web-result-card">
                  <img src={r.thumbnail_url} alt={r.title} referrerPolicy="no-referrer" />
                  <button onClick={() => handleImport(r.source_url)}
                          disabled={importingId === r.source_url}>
                    {importingId === r.source_url ? '导入中...' : '导入'}
                  </button>
                </div>
              ))}
            </div>
          )}
          {webResults.length === 0 && webKeyword && !webSearching && (
            <p className="dim-text">未找到结果，请尝试其他关键词</p>
          )}
        </section>
      </div>

      {/* 图片库 */}
      <section className="image-library">
        <div className="library-header">
          <h2>🖼️ 图片库 ({total})</h2>
          {allTags.length > 0 && (
            <div className="tag-filter-bar">
              {allTags.map(tag => (
                <TagChip key={tag} label={tag}
                         source={activeTags.includes(tag) ? 'user' : 'auto'}
                         onRemove={activeTags.includes(tag) ? () => toggleTag(tag) : undefined} />
              ))}
              {activeTags.length > 0 && (
                <button className="btn-small" onClick={() => setActiveTags([])}>清除筛选</button>
              )}
            </div>
          )}
        </div>

        {loading ? (
          <div className="empty-state">加载中...</div>
        ) : (
          <>
            <ImageGrid images={images} onImageClick={setDetailId} onDelete={handleDelete}
                       emptyText="图片库为空，请上传图片或从网络搜索导入" />
            {total > PAGE_SIZE && (
              <div className="pagination">
                <button disabled={page <= 1} onClick={() => loadImages(page-1)}>上一页</button>
                <span>{page} / {Math.ceil(total / PAGE_SIZE)}</span>
                <button disabled={page >= Math.ceil(total / PAGE_SIZE)}
                        onClick={() => loadImages(page+1)}>下一页</button>
              </div>
            )}
          </>
        )}
      </section>

      {detailId !== null && (
        <ImageDetailModal imageId={detailId} onClose={() => setDetailId(null)}
                          onDelete={() => loadImages(page)} onTagsUpdated={() => loadImages(page)} />
      )}
    </div>
  );
}
