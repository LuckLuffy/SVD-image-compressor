import { useState } from 'react';
import { CollectionTab } from './components/CollectionTab';
import { SearchTab } from './components/SearchTab';
import './App.css';

function App() {
  const [activeTab, setActiveTab] = useState<'collection' | 'search'>('collection');

  return (
    <div className="app">
      <header className="header">
        <h1>图像检索系统</h1>
        <p>图片搜集与检索 — 上传、搜索、自动标签、语义匹配</p>
        <nav className="tab-bar">
          <button
            className={`tab-btn ${activeTab === 'collection' ? 'active' : ''}`}
            onClick={() => setActiveTab('collection')}
          >图片搜集</button>
          <button
            className={`tab-btn ${activeTab === 'search' ? 'active' : ''}`}
            onClick={() => setActiveTab('search')}
          >图像检索</button>
        </nav>
      </header>
      <main className="main-content">
        {activeTab === 'collection' && <CollectionTab />}
        {activeTab === 'search' && <SearchTab />}
      </main>
    </div>
  );
}

export default App;
