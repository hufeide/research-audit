import re

with open('/home/aixz/data/hxf/bigmodel/ai_code/orca/research-audit/static/js/main.js', 'r', encoding='utf-8') as f:
    content = f.read()

# 修复统计代码 - 添加partial统计并显示存疑
old_stats = '''// 统计
        const correctCount = data.chapters.filter(c => c.verdict === 'correct').length;
        const incorrectCount = data.chapters.filter(c => c.verdict === 'incorrect').length;
        
        // 添加统计信息
        chapterTree.innerHTML = `
            <div style="padding: 10px; background: #f8f9fa; border-radius: 8px; margin-bottom: 10px;">
                <div style="color: #28a745; font-weight: bold;">✓ 正确: ${correctCount}</div>
                <div style="color: #dc3545; font-weight: bold;">✗ 错误: ${incorrectCount}</div>
                <div style="color: #666;">总计: ${data.chapters.length} 个论点</div>
            </div>
        `;
        
        data.chapters.forEach(chapter => {
            const item = document.createElement('div');
            const verdict = chapter.verdict || 'partial';'''

new_stats = '''// 统计 - 包含correct, incorrect, partial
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
            const verdict = chapter.verdict || 'incorrect';'''

content = content.replace(old_stats, new_stats)

with open('/home/aixz/data/hxf/bigmodel/ai_code/orca/research-audit/static/js/main.js', 'w', encoding='utf-8') as f:
    f.write(content)

print("修改完成！")