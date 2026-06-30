// 研报审核系统 - 前端逻辑

// 获取URL参数
function getReportId() {
    const path = window.location.pathname;
    const match = path.match(/\/review\/([^/]+)/);
    return match ? match[1] : null;
}

const reportId = getReportId(); console.log('ReportId from URL:', reportId);

// 状态映射
const statusMap = {
    'pending': '待审核',
    'reviewing': '审核中',
    'approved': '已通过',
    'flagged': '有问题',
    'correct': '正确',
    'incorrect': '错误',
    'partial': '存疑'
};

// 当前选中的论点
let currentClaimId = null;

// 初始化
document.addEventListener('DOMContentLoaded', () => {
    console.log('DOM loaded, reportId:', reportId);
    if (reportId) {
        loadChapters();
        setupEventListeners();
    }
});

// 设置事件监听
function setupEventListeners() {
    const analyzeAllBtn = document.getElementById('analyzeAllBtn');
    if (analyzeAllBtn) {
        analyzeAllBtn.addEventListener('click', analyzeAll);
    }
    
    const addCommentBtn = document.getElementById('addCommentBtn');
    if (addCommentBtn) {
        addCommentBtn.addEventListener('click', addComment);
    }
    
    document.querySelectorAll('.btn-status').forEach(btn => {
        btn.addEventListener('click', () => updateStatus(btn.dataset.status));
    });
}

// 加载论点列表
async function loadChapters() {
    try {
        const response = await fetch(`/api/chapters/${reportId}`);
        const data = await response.json();
        
        const chapterTree = document.getElementById('chapterTree');
        chapterTree.innerHTML = '';
        
        // 统计 - 包含correct, incorrect, partial
        const correctCount = data.chapters.filter(c => c.verdict === 'correct').length;
        const incorrectCount = data.chapters.filter(c => c.verdict === 'incorrect').length;
        const partialCount = data.chapters.filter(c => c.verdict === 'partial').length;
        
        // 添加统计信息 - 显示三种状态
        chapterTree.innerHTML = `
            <div style="padding: 10px; background: #f8f9fa; border-radius: 8px; margin-bottom: 10px;">
                <div style="color: #28a745; font-weight: bold;">✓ 正确: ${correctCount}</div>
                <div style="color: #dc3545; font-weight: bold;">✗ 错误: ${incorrectCount}</div>
                <div style="color: #ffc107; font-weight: bold;">? 存疑: ${partialCount}</div>
                <div style="color: #666; margin-top: 5px;">总计: ${data.chapters.length} 个论点</div>
            </div>
        `;
        
        data.chapters.forEach(chapter => {
            const item = document.createElement('div');
            const verdict = chapter.verdict || 'incorrect';
            const verdictClass = verdict === 'correct' ? 'correct' : (verdict === 'incorrect' ? 'incorrect' : 'partial');
            
            item.className = `chapter-item level-1 ${verdictClass}`;
            item.dataset.id = chapter.id;
            item.innerHTML = `
                <span class="chapter-title">${chapter.title}</span>
                <span class="status-badge ${verdictClass}">${statusMap[verdict] || verdict}</span>
            `;
            item.addEventListener('click', () => selectChapter(chapter.id));
            chapterTree.appendChild(item);
        });
    } catch (error) {
        console.error('加载章节失败:', error);
        document.getElementById('chapterTree').innerHTML = '<div style="padding:10px;color:red;">加载失败: ' + error.message + '</div>';
    }
}

// 选择论点
async function selectChapter(claimId) {
    console.log('selectChapter called with:', claimId, 'reportId:', reportId);
    // 保存当前选中的论点ID
    currentClaimId = claimId;
    
    // 转换为数字
    const claimIdNum = parseInt(claimId);
    
    // 更新选中状态
    document.querySelectorAll('.chapter-item').forEach(item => {
        item.classList.toggle('active', parseInt(item.dataset.id) === claimIdNum);
    });
    
    // 获取章节详情
    try {
        const response = await fetch(`/api/chapter/${reportId}/${claimIdNum}`);
        const data = await response.json();
        
        console.log('API Response:', data);
        
        // 显示原文内容（带标注）
        const documentContent = document.getElementById('documentContent');
        const verdict = data.verdict || 'partial';
        const verdictColor = verdict === 'correct' ? '#28a745' : (verdict === 'incorrect' ? '#dc3545' : '#ffc107');
        
        documentContent.innerHTML = `
            <div style="padding: 15px; border-left: 4px solid ${verdictColor}; background: #f8f9fa; border-radius: 4px; margin-bottom: 20px;">
                <h3>需要验证的论断</h3>
                <p style="font-size: 16px;">${data.content}</p>
            </div>
            <div style="margin-top: 20px;">
                <h4>论断类型: ${data.claim_type || '数据'}</h4>
            </div>
        `;
        
        // 显示验证结果
        const claimsList = document.getElementById('claimsList');
        const verification = data.verification || data.analysis || data.claims || data.verification || {};
        const verdictResult = verification.verdict || data.verdict || 'partial';
        
        claimsList.innerHTML = `
            <div class="review-section">
                <h4 style="color: ${verdictColor};">验证结果: ${statusMap[verdictResult] || verdictResult}</h4>
                <div style="background: #fff; padding: 12px; border-radius: 8px; margin-top: 10px;">
                    <p><strong>判断原因:</strong></p>
                    <p>${verification.reason || '无'}</p>
                </div>
                ${verification.conclusion ? `
                <div style="background: #e9ecef; padding: 12px; border-radius: 8px; margin-top: 10px;">
                    <p><strong>结论:</strong></p>
                    <p>${verification.conclusion}</p>
                </div>
                ` : ''}
            </div>
        `;
        
        // 显示搜索结果
        const searchResults = document.getElementById('searchResults');
        const searchList = data.search_results || [];
        
        if (searchList.length > 0) {
            searchResults.innerHTML = `
                <h4>搜索到的相关资料</h4>
                ${searchList.map(r => `
                    <div class="search-result-item" onclick="window.open('${r.url}', '_blank')">
                        <div class="title">${r.title}</div>
                        <div class="url">${r.url}</div>
                        <div class="snippet">${r.snippet}</div>
                    </div>
                `).join('')}
            `;
        } else {
            searchResults.innerHTML = '<p style="color: var(--text-secondary);">暂无搜索结果</p>';
        }
        
        // 显示分析结果
        const analysisResult = document.getElementById('analysisResult');
        
        const supporting = verification.supporting_evidence || [];
        const contradicting = verification.contradicting_evidence || [];
        
        analysisResult.innerHTML = `
            <div class="strength-meter">
                ${[1,2,3,4,5].map(i => {
                    const strength = verdictResult === 'correct' ? 5 : (verdictResult === 'incorrect' ? 1 : 3);
                    return `<div class="strength-dot ${i <= strength ? (verdictResult === 'correct' ? 'active' : 'weak') : ''}"></div>`;
                }).join('')}
            </div>
            
            ${supporting.length > 0 ? `
            <div style="margin-top: 15px;">
                <h5 style="color: #28a745;">✓ 支持论据</h5>
                ${supporting.map(s => `<div class="claim-correct" style="margin: 5px 0;">${s}</div>`).join('')}
            </div>
            ` : ''}
            
            ${contradicting.length > 0 ? `
            <div style="margin-top: 15px;">
                <h5 style="color: #dc3545;">✗ 反驳论据</h5>
                ${contradicting.map(c => `<div class="claim-incorrect" style="margin: 5px 0;">${c}</div>`).join('')}
            </div>
            ` : ''}
            
            <div class="suggestions-list" style="margin-top: 15px;">
                <h5>改进建议</h5>
                ${verification.conclusion ? `<div class="suggestion-item">💡 ${verification.conclusion}</div>` : ''}
            </div>
        `;
        
        // 显示批注
        const commentsList = document.getElementById('commentsList');
        const comments = data.comments || [];
        if (comments.length > 0) {
            commentsList.innerHTML = comments.map(comment => `
                <div class="comment-item">
                    <div class="text">${comment.text}</div>
                    <div class="time">${new Date(comment.created_at).toLocaleString()}</div>
                </div>
            `).join('');
        } else {
            commentsList.innerHTML = '<p style="color: var(--text-secondary);">暂无批注</p>';
        }
        
        // 更新状态按钮
        document.querySelectorAll('.btn-status').forEach(btn => {
            btn.classList.toggle('active', btn.dataset.status === (data.status || 'pending'));
        });
        
    } catch (error) {
        console.error('获取详情失败:', error);
    }
}

// 重新分析全部
async function analyzeAll() {
    const btn = document.getElementById('analyzeAllBtn');
    btn.disabled = true;
    btn.textContent = '分析中...';
    
    try {
        const response = await fetch(`/api/analyze/${reportId}`, {
            method: 'POST'
        });
        
        if (response.ok) {
            loadChapters();
            alert('分析完成！');
        }
    } catch (error) {
        console.error('分析失败:', error);
        alert('分析失败: ' + error.message);
    }
    
    btn.disabled = false;
    btn.textContent = '重新分析全部';
}

// 添加批注
async function addComment() {
    const text = document.getElementById('commentText').value.trim();
    if (!text) return;
    
    try {
        await fetch(`/api/chapter/${reportId}/comment`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                chapter_id: currentClaimId || 1,
                text: text
            })
        });
        
        document.getElementById('commentText').value = '';
        selectChapter(currentClaimId || 1);
    } catch (error) {
        console.error('添加批注失败:', error);
    }
}

// 更新状态
async function updateStatus(status) {
    try {
        await fetch(`/api/chapter/${reportId}/status`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                chapter_id: currentClaimId || 1,
                status: status
            })
        });
        
        loadChapters();
    } catch (error) {
        console.error('更新状态失败:', error);
    }
}