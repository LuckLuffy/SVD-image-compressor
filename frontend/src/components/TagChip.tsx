import type { FC } from 'react';

interface TagChipProps {
  label: string;
  source?: 'auto' | 'user';  // auto = 灰色, user = 蓝色
  onRemove?: () => void;      // 有回调时显示 × 按钮
}

export const TagChip: FC<TagChipProps> = ({ label, source = 'auto', onRemove }) => {
  return (
    <span className={`tag-chip tag-${source}`}>
      {label}
      {onRemove && (
        <button className="tag-remove" onClick={onRemove} title="移除标签">
          ×
        </button>
      )}
    </span>
  );
};
