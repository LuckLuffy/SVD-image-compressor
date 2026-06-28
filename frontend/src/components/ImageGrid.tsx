import type { FC } from 'react';
import type { ImageListItem } from '../types';
import { getImageFileUrl } from '../api';

interface ImageGridProps {
  images: ImageListItem[];
  onImageClick: (id: number) => void;
  onDelete?: (id: number) => void;
  emptyText?: string;
}

export const ImageGrid: FC<ImageGridProps> = ({
  images, onImageClick, onDelete, emptyText = '暂无图片',
}) => {
  if (images.length === 0) {
    return <div className="empty-state">{emptyText}</div>;
  }

  return (
    <div className="image-grid">
      {images.map(img => (
        <div key={img.id} className="image-card" onClick={() => onImageClick(img.id)}>
          <img src={getImageFileUrl(img.id, 'thumbnail')}
               alt={img.original_name || `图片 ${img.id}`} loading="lazy" />
          <div className="image-card-overlay">
            <span className="source-badge">{img.source === 'web' ? '网络' : '上传'}</span>
            {onDelete && (
              <button className="card-delete-btn" onClick={e => { e.stopPropagation(); onDelete(img.id); }}>
                🗑
              </button>
            )}
          </div>
        </div>
      ))}
    </div>
  );
};
