import { useState, useCallback, useEffect } from 'react';
import type { SearchResultItem, SearchHistoryItem } from '../types';
import { searchImages, getSearchHistory, getImageFileUrl } from '../api';
import { ImageDetailModal } from './ImageDetailModal';
import { TagChip } from './TagChip';

export function SearchTab() {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResultItem[]>([]);
  const [searching, setSearching] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState('');

  const [detailId, setDetailId] = useState<number | null>(null);

  const [history, setHistory] = useState<SearchHistoryItem[]>([]);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historyPage, setHistoryPage] = useState(1);

  const handleSearch = async () => {
    if (!query.trim()) return;
    setSearching(true); setError(''); setSearched(true);
    try {
      const res = await searchImages(query.trim(), [], 20);
      setResults(res.results);
      loadHistory(1);
    } catch (e: any) {
      setError(e.message || '搜索失败'); setResults([]);
    } finally { setSearching(false); }
  };

  const loadHistory = useCallback(async (page = 1) => {
    try {
      const data = await getSearchHistory(page, 10);
      setHistory(data.items); setHistoryTotal(data.total); setHistoryPage(page);
    } catch { /* silent */ }
  }, []);

  useEffect(() => { loadHistory(); }, [loadHistory]);

  const parseTags = (s: string) => { try { return JSON.parse(s); } catch { return []; } };
  const fmtTime = (iso: string) => new Date(iso).toLocaleString('zh-CN');

  const scoreColor = (s: number) => s >= 0.7 ? '#22c55e' : s >= 0.4 ? '#f59e0b' : '#94a3b8';

  return (
    <div className="search-tab">
      <section className="search-bar-section">
        <div className="search-bar-row">
          <input type="text" value={query}
                 onChange={e => setQuery(e.target.value)}
                 onKeyDown={e => e.key === 'Enter' && handleSearch()}
                 placeholder="描述你想找的图片，如：蓝天白云下的风景照片"
                 className="search-input" />
          <button className="btn-compress" onClick={handleSearch}
                  disabled={searching || !query.trim()}>
            {searching ? '🔍 搜索中...' : '🔍 搜索'}
          </button>
        </div>
        <p className="search-hint">系统会根据描述和标签匹配图片内容</p>
      </section>

      {error && <p className="error-msg">{error}</p>}

      <section className="search-results">
        {searching ? (
          <div className="empty-state">🔍 搜索中...</div>
        ) : searched && results.length === 0 ? (
          <div className="empty-state">
            <p>未找到匹配的图片</p>
            <p className="sub">请尝试其他关键词，或先在「搜集」页面上传更多图片</p>
          </div>
        ) : results.length > 0 ? (
          <>
            <h2>搜索结果 ({results.length})</h2>
            <div className="search-results-grid">
              {results.map(item => (
                <div key={item.id} className="search-result-card"
                     onClick={() => setDetailId(item.id)}>
                  <img src={getImageFileUrl(item.id, 'thumbnail')}
                       alt={`结果 ${item.id}`} loading="lazy" />
                  <div className="result-info">
                    <div className="result-tags">
                      {parseTags(item.tags).slice(0, 4).map((t: string) => (
                        <TagChip key={t} label={t} source="auto" />
                      ))}
                    </div>
                    <div className="result-score" style={{ color: scoreColor(item.relevance_score) }}>
                      {(item.relevance_score * 100).toFixed(0)}% 匹配
                    </div>
                  </div>
                  <div className="result-badge"
                       style={{ backgroundColor: scoreColor(item.relevance_score) }}>
                    {item.match_type === 'both' ? '标签+描述' :
                     item.match_type === 'tag' || item.match_type === 'kw_tag' ? '标签匹配' :
                     item.match_type === 'kw_semantic' ? '描述匹配' : '语义匹配'}
                  </div>
                </div>
              ))}
            </div>
          </>
        ) : (
          <div className="empty-state">
            <span className="empty-icon">🔍</span>
            <p>输入关键词开始检索图片</p>
          </div>
        )}
      </section>

      {history.length > 0 && (
        <section className="search-history">
          <h2>📋 搜索历史 ({historyTotal})</h2>
          <table className="history-table">
            <thead><tr><th>查询</th><th>结果数</th><th>类型</th><th>时间</th><th>操作</th></tr></thead>
            <tbody>
              {history.map(h => (
                <tr key={h.id}>
                  <td>{h.query_text}</td>
                  <td>{h.result_count}</td>
                  <td>{h.search_type === 'semantic' ? '语义搜索' :
                       h.search_type === 'tag_match' ? '标签匹配' : '组合搜索'}</td>
                  <td>{fmtTime(h.created_at || '')}</td>
                  <td>
                    <button className="btn-small" onClick={() => {
                      setQuery(h.query_text);
                      setTimeout(() => handleSearch(), 0);
                    }}>重新搜索</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {historyTotal > 10 && (
            <div className="pagination">
              <button disabled={historyPage <= 1}
                      onClick={() => loadHistory(historyPage-1)}>上一页</button>
              <span>{historyPage} / {Math.ceil(historyTotal / 10)}</span>
              <button disabled={historyPage >= Math.ceil(historyTotal / 10)}
                      onClick={() => loadHistory(historyPage+1)}>下一页</button>
            </div>
          )}
        </section>
      )}

      {detailId !== null && (
        <ImageDetailModal imageId={detailId} onClose={() => setDetailId(null)}
                          onDelete={() => {}} onTagsUpdated={() => {}} />
      )}
    </div>
  );
}
