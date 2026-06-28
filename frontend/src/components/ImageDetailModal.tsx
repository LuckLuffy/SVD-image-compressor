import { useState, useEffect, useCallback, type FC } from 'react';
import type { ImageRecord } from '../types';
import { getImageDetail, getImageFileUrl, updateImageTags, updateDescription, deleteImage } from '../api';
import { TagChip } from './TagChip';

interface ImageDetailModalProps {
  imageId: number;
  onClose: () => void;
  onDelete: (id: number) => void;
  onTagsUpdated: () => void;
}

export const ImageDetailModal: FC<ImageDetailModalProps> = ({
  imageId, onClose, onDelete, onTagsUpdated,
}) => {
  const [record, setRecord] = useState<ImageRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [newTag, setNewTag] = useState('');
  const [saving, setSaving] = useState(false);
  const [descDraft, setDescDraft] = useState('');
  const [descSaving, setDescSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const r = await getImageDetail(imageId);
      setRecord(r); setDescDraft(r.description || '');
    } catch { setError('加载图片详情失败'); }
    finally { setLoading(false); }
  }, [imageId]);

  useEffect(() => { load(); }, [load]);

  const parseTags = (): string[] => {
    if (!record) return [];
    try { return JSON.parse(record.tags); } catch { return []; }
  };
  const parseTagSources = (): Record<string, string> => {
    if (!record) return {};
    try { return JSON.parse(record.tag_sources); } catch { return {}; }
  };
  const parseObjects = () => {
    if (!record?.detected_objects) return [];
    try { return JSON.parse(record.detected_objects); } catch { return []; }
  };

  const handleSaveDesc = async () => {
    if (!record || descDraft === record.description) return;
    const desc = descDraft.trim().slice(0, 100);
    setDescSaving(true);
    try {
      await updateDescription(record.id, desc);
      setRecord({ ...record, description: desc || null });
    } catch { setError('保存描述失败'); }
    finally { setDescSaving(false); }
  };

  const handleAddTag = async () => {
    const tag = newTag.trim().toLowerCase();
    if (!tag || !record) return;
    const tags = parseTags(); if (tags.includes(tag)) { setNewTag(''); return; }
    const tagSources = parseTagSources();
    setSaving(true);
    try {
      await updateImageTags(record.id, [...tags, tag], { ...tagSources, [tag]: 'user' });
      setRecord({ ...record, tags: JSON.stringify([...tags, tag]),
                  tag_sources: JSON.stringify({ ...tagSources, [tag]: 'user' }) });
      setNewTag(''); onTagsUpdated();
    } catch { setError('保存标签失败'); }
    finally { setSaving(false); }
  };

  const handleRemoveTag = async (tag: string) => {
    if (!record) return;
    const tags = parseTags().filter(t => t !== tag);
    const tagSources = parseTagSources(); delete tagSources[tag];
    setSaving(true);
    try {
      await updateImageTags(record.id, tags, tagSources);
      setRecord({ ...record, tags: JSON.stringify(tags), tag_sources: JSON.stringify(tagSources) });
      onTagsUpdated();
    } catch { setError('删除标签失败'); }
    finally { setSaving(false); }
  };

  const handleDelete = async () => {
    if (!record || !confirm('确认删除此图片？')) return;
    try { await deleteImage(record.id); onDelete(record.id); onClose(); }
    catch { setError('删除失败'); }
  };

  const fmtSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024*1024) return `${(bytes/1024).toFixed(1)} KB`;
    return `${(bytes/(1024*1024)).toFixed(2)} MB`;
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  if (loading) return <ModalShell onClose={onClose}><div className="modal-loading">加载中...</div></ModalShell>;
  if (error || !record) return <ModalShell onClose={onClose}><div className="modal-error">{error || '图片不存在'}</div></ModalShell>;

  const tags = parseTags();
  const tagSources = parseTagSources();
  const objects = parseObjects();
  const hasCompression = record.algorithm && record.psnr !== null;

  return (
    <ModalShell onClose={onClose}>
      <div className="modal-detail">
        <div className="modal-image-section">
          <img src={getImageFileUrl(record.id, 'original')} alt="预览" />
          <div className="modal-image-info">
            {record.original_name && <span>📄 {record.original_name}</span>}
            <span>📐 {record.image_width}×{record.image_height}</span>
            <span>💾 {fmtSize(record.file_size)}</span>
            <span>📌 {record.source === 'web' ? '网络来源' : '用户上传'}</span>
          </div>
        </div>

        <div className="modal-panel">
          {/* 描述 */}
          <section className="detail-section">
            <h3>📝 图片描述</h3>
            <textarea className="desc-textarea" value={descDraft}
                      onChange={e => setDescDraft(e.target.value)}
                      onBlur={handleSaveDesc}
                      onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSaveDesc(); }}}
                      placeholder="输入图片描述..." maxLength={100} rows={2} />
            <div className="desc-hint">
              {descSaving ? '保存中...' : `${descDraft.length}/100 字，失去焦点或按 Enter 保存`}
            </div>
          </section>

          {/* 标签 */}
          <section className="detail-section">
            <h3>🏷️ 标签</h3>
            <div className="tag-list">
              {tags.map(tag => (
                <TagChip key={tag} label={tag}
                         source={tagSources[tag] === 'user' ? 'user' : 'auto'}
                         onRemove={() => handleRemoveTag(tag)} />
              ))}
              {tags.length === 0 && <span className="dim-text">暂无标签</span>}
            </div>
            <div className="tag-input-row">
              <input type="text" value={newTag}
                     onChange={e => setNewTag(e.target.value)}
                     onKeyDown={e => e.key === 'Enter' && handleAddTag()}
                     placeholder="新标签，Enter 添加" disabled={saving} />
              <button onClick={handleAddTag} disabled={saving || !newTag.trim()}>添加</button>
            </div>
          </section>

          {/* 检测物体 */}
          {objects.length > 0 && (
            <section className="detail-section">
              <h3>🔍 检测到的物体</h3>
              <div className="object-list">
                {objects.map((obj: any, i: number) => (
                  <div key={i} className="object-item">
                    <span className="object-label">{obj.label}</span>
                    <span className="object-confidence">{(obj.confidence * 100).toFixed(0)}%</span>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* 压缩信息 */}
          {hasCompression && (
            <section className="detail-section">
              <h3>📦 SVD 压缩信息</h3>
              <div className="stats-row">
                <span>k = {record.k_value}</span>
                <span>PSNR: {record.psnr} dB</span>
                <span>MSE: {record.mse}</span>
                <span>压缩率: {((record.compression_ratio || 0) * 100).toFixed(1)}%</span>
                <span>耗时: {record.compute_time_ms} ms</span>
              </div>
            </section>
          )}

          <section className="detail-actions">
            <a href={getImageFileUrl(record.id, 'original')}
               download={record.original_name || `图片-${record.id}.jpg`} className="btn-small">
              下载原图
            </a>
            {record.compressed_size && (
              <a href={getImageFileUrl(record.id, 'compressed')}
                 download={`压缩-${record.original_name || record.id}.jpg`} className="btn-small">
                下载压缩图
              </a>
            )}
            <button className="btn-small btn-delete" onClick={handleDelete}>删除图片</button>
          </section>
        </div>
      </div>
    </ModalShell>
  );
};

const ModalShell: FC<{ onClose: () => void; children: React.ReactNode }> = ({ onClose, children }) => (
  <div className="modal-overlay" onClick={onClose}>
    <div className="modal-container" onClick={e => e.stopPropagation()}>
      <button className="modal-close" onClick={onClose}>✕</button>
      {children}
    </div>
  </div>
);
