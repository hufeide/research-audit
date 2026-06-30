"""
研报审核系统 - Flask后端
提供REST API用于文档上传、章节分析、观点验证和审阅功能
"""

import os
import re
import json
import uuid
import datetime
from flask import Flask, request, jsonify, render_template
from docx import Document
import requests
from bs4 import BeautifulSoup
from collections import defaultdict

# Token estimation: ~1 token per 4 characters
MAX_TOKENS = 120000  # Leave room for prompt and response

def truncate_for_llm(text, max_chars=None):
    """Truncate text to fit within token limits"""
    if max_chars is None:
        max_chars = MAX_TOKENS * 4  # Rough estimate
    if len(text) > max_chars:
        return text[:max_chars] + "..."
    return text

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max
app.config['UPLOAD_FOLDER'] = '/tmp/research-audit'

# 内存存储
reports_store = {}

# 代理配置
PROXY = {
    'http': 'socks5://192.168.1.159:10808',
    'https': 'socks5://192.168.1.159:10808'
}

# 大模型配置
LLM_API_URL = "http://192.168.1.212:16000/v1"
LLM_MODEL = "Qwen3Coder"

def call_llm(prompt, system_prompt=None, temperature=0.7):
    """调用大模型API"""
    headers = {"Content-Type": "application/json"}
    
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    
    payload = {
        "model": LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": 2048
    }
    
    try:
        response = requests.post(
            f"{LLM_API_URL}/chat/completions",
            headers=headers,
            json=payload,
            timeout=120
        )
        
        if response.status_code == 200:
            result = response.json()
            return result.get("choices", [{}])[0].get("message", {}).get("content", "")
        else:
            print(f"LLM API Error: {response.status_code} - {response.text}")
            return None
    except Exception as e:
        print(f"LLM API Exception: {e}")
        return None

def parse_llm_json(result, data_type="data"):
    """解析大模型返回的JSON，处理各种异常情况"""
    if not result:
        return None
    
    # 清理可能的markdown代码块
    result = result.strip()
    if result.startswith("```json"):
        result = result[7:]
    elif result.startswith("```"):
        result = result[3:]
    if result.endswith("```"):
        result = result[:-3]
    
    result = result.strip()
    
    # 尝试解析JSON
    try:
        return json.loads(result)
    except json.JSONDecodeError as e:
        print(f"JSON解析失败: {e}")
        # 尝试提取JSON数组或对象
        import re
        json_match = re.search(r'\[[\s\S]*\]|\{[\s\S]*\}', result)
        if json_match:
            try:
                return json.loads(json_match.group())
            except:
                pass
        return None

def extract_chapters_with_llm(text):
    """使用大模型智能提取章节结构"""
    print(f"\n=== 步骤1: 使用大模型分析章节结构 ===")
    print(f"原文长度: {len(text)} 字符")
    
    # 首先尝试用传统方法做初步分段
    lines = text.split('\n')
    paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
    
    system_prompt = """你是一个专业的研报结构分析专家。你的任务是将研报内容智能地分割成逻辑清晰的章节。
    
分析原则：
1. 识别文档的宏观结构（摘要、引言、正文、结论、参考文献等）
2. 按主题内容聚合相关段落，而不是机械地按段落分割
3. 合并同一主题下的所有内容
4. 每个章节应该有明确的主题和实质内容

输出格式要求：
请严格按照以下JSON数组格式输出，不要有任何额外内容：
[
    {"title": "章节标题", "content": "该章节的完整内容"}
]

注意：
- title 只写标题文字，不要加编号
- content 是该章节下的所有完整内容
- 只输出JSON数组，不要其他任何内容"""

    # 限制输入长度，避免超出token限制
    max_input_length = 8000
    if len(text) > max_input_length:
        input_text = text[:max_input_length] + "\n\n[...内容已截断...]"
    else:
        input_text = text
    
    result = call_llm(
        prompt=f"请分析以下研报内容，将其分割成逻辑清晰的章节：\n\n{input_text}",
        system_prompt=system_prompt
    )
    
    if result:
        chapters = parse_llm_json(result)
        if chapters:
            print(f"大模型识别出 {len(chapters)} 个章节")
            
            # 转换为系统格式
            formatted_chapters = []
            for i, ch in enumerate(chapters):
                formatted_chapters.append({
                    'id': i + 1,
                    'title': ch.get('title', f'章节{i+1}'),
                    'level': 1,
                    'content': ch.get('content', ''),
                    'claims': [],
                    'status': 'pending',
                    'comments': [],
                    'analysis': None
                })
            
            return formatted_chapters
        else:
            print("大模型返回格式无法解析，回退到传统方法")
    
    # 如果大模型失败，使用传统方法
    print("回退到传统章节提取方法")
    return extract_chapters_fallback(text)

def extract_chapters_fallback(text):
    """传统方法提取章节（备用）"""
    chapters = []
    lines = text.split('\n')
    
    chapter_patterns = [
        r'^第[一二三四五六七八九十\d]+[章节部]\s*',
        r'^[一二三四五六七八九十\d]+[\.\、]\s*',
        r'^[A-Z]\.\s*',
        r'^(\d+\.)+\s*',
    ]
    
    current_chapter = {
        'id': 1,
        'title': '摘要/引言',
        'level': 1,
        'content': '',
        'claims': [],
        'status': 'pending',
        'comments': [],
        'analysis': None
    }
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
            
        is_title = False
        for pattern in chapter_patterns:
            if re.match(pattern, line) and len(line) < 100:
                is_title = True
                break
        
        if is_title:
            if current_chapter['content']:
                chapters.append(current_chapter)
            
            level = 1
            if re.match(r'^第[一二三四五六七八九十\d]+[节部]\s*', line):
                level = 2
            elif re.match(r'^(\d+\.){2,}\s*', line):
                level = 3
            
            current_chapter = {
                'id': len(chapters) + 1,
                'title': line,
                'level': level,
                'content': '',
                'claims': [],
                'status': 'pending',
                'comments': [],
                'analysis': None
            }
        else:
            current_chapter['content'] += line + '\n'
    
    if current_chapter['content']:
        chapters.append(current_chapter)
    
    if not chapters:
        chapters.append({
            'id': 1,
            'title': '全文',
            'level': 1,
            'content': text,
            'claims': [],
            'status': 'pending',
            'comments': [],
            'analysis': None
        })
    
    return chapters

def extract_claims_with_llm(chapter_text, chapter_title):
    """使用大模型提取关键观点"""
    print(f"\n=== 步骤2: 提取观点 - {chapter_title} ===")
    
    system_prompt = """你是一个专业的研报分析师。你的任务是从研报章节中提取关键观点和论据。

提取原则：
1. 只提取重要的、可验证的观点（数据、结论、预测等）
2. 忽略描述性内容和背景信息
3. 每个观点应该是完整的句子，能独立表达一个意思
4. 观点应该是有争议性或需要验证的陈述

输出格式要求：
请严格按照以下JSON数组格式输出：
[
    {"text": "观点文本", "reason": "为什么这个观点重要"}
]

注意：
- 只输出JSON数组，不要其他任何内容
- 最多提取10个观点"""

    max_input = 4000
    if len(chapter_text) > max_input:
        input_text = chapter_text[:max_input]
    else:
        input_text = chapter_text
    
    result = call_llm(
        prompt=f"请从以下章节中提取关键观点：\n\n标题: {chapter_title}\n\n内容: {input_text}",
        system_prompt=system_prompt
    )
    
    if result:
        claims_data = parse_llm_json(result)
        if claims_data:
            print(f"大模型提取了 {len(claims_data)} 个观点")
            
            return [{
                'text': c.get('text', ''),
                'reason': c.get('reason', ''),
                'search_results': [],
                'relevance': 0.0
            } for c in claims_data]
        else:
            print("观点JSON解析失败，回退到传统方法")
    
    return extract_claims_fallback(chapter_text)

def extract_claims_fallback(text):
    """传统方法提取观点（备用）"""
    claims = []
    claim_keywords = [
        '表明', '显示', '认为', '发现', '指出', '证明',
        '根据', '基于', '由于', '因为', '所以', '导致', '影响',
        '增加', '减少', '提高', '降低', '增长', '下降',
        '趋势', '预计', '预测', '可能', '应该', '必须'
    ]
    
    sentences = re.split(r'[。！？\n]', text)
    for sentence in sentences:
        sentence = sentence.strip()
        if len(sentence) > 10:
            for keyword in claim_keywords:
                if keyword in sentence:
                    claims.append({
                        'text': sentence,
                        'reason': '',
                        'search_results': [],
                        'relevance': 0.0
                    })
                    break
    
    return claims[:10]

def search_duckduckgo(query, max_results=5):
    """使用DuckDuckGo API搜索（通过代理）"""
    results = []
    
    try:
        url = f'https://api.duckduckgo.com/?q={requests.utils.quote(query)}&format=json&no_html=1'
        response = requests.get(url, headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'
        }, proxies=PROXY, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            
            # 获取RelatedTopics
            for item in data.get('RelatedTopics', [])[:max_results]:
                if isinstance(item, dict):
                    results.append({
                        'title': item.get('Text', '')[:100],
                        'url': item.get('URL', ''),
                        'snippet': item.get('Text', '')[:200],
                        'relevance': 0.6
                    })
            
            # 如果没有结果，尝试Abstract
            if not results and data.get('Abstract'):
                results.append({
                    'title': data.get('AbstractSource', 'DuckDuckGo'),
                    'url': data.get('AbstractURL', ''),
                    'snippet': data.get('Abstract', ''),
                    'relevance': 0.8
                })
                
    except Exception as e:
        print(f"Search error: {e}")
    
    return results[:max_results]

def analyze_argument_with_llm(chapter_title, claims, chapter_content):
    """使用大模型分析论据强度"""
    print(f"\n=== 步骤4: 论据分析 - {chapter_title} ===")
    
    system_prompt = """你是一个专业的研报质量评审专家。你的任务是评估研报章节的论据质量和完整性。

评估标准：
1. 论据是否充分支持核心观点
2. 数据来源是否可靠
3. 论证逻辑是否严密
4. 是否存在逻辑漏洞或未经验证的假设

输出格式要求：
请严格按照以下JSON格式输出：
{
    "strength": 评分(1-5整数),
    "weak_points": ["弱点评列表"],
    "suggestions": ["改进建议列表"]
}

注意：
- 只输出JSON对象，不要其他任何内容"""

    prompt = f"""请评估以下章节的论据质量：

章节标题: {chapter_title}

核心观点:
{chr(10).join([f"- {c['text']}" for c in claims[:5]])}

章节内容（摘要）:
{chapter_content[:2000]}"""

    result = call_llm(prompt=prompt, system_prompt=system_prompt)
    
    if result:
        analysis = parse_llm_json(result)
        if analysis:
            # 确保包含正确/错误论据字段
            analysis.setdefault('correct_claims', [])
            analysis.setdefault('incorrect_claims', [])
            analysis.setdefault('claim_verdicts', [])
            
            # 如果大模型没有返回正确/错误论据，基于strength推断
            strength = analysis.get('strength', 0)
            if not analysis.get('correct_claims') and not analysis.get('incorrect_claims'):
                # 根据强度评分推断
                if strength >= 4:
                    analysis['correct_claims'] = ['论据有数据支持，逻辑清晰']
                if strength <= 2:
                    analysis['incorrect_claims'] = ['论据缺乏数据支持，需要补充来源']
                
                # 为每个观点生成verdict
                for claim in claims[:3]:
                    verdict = 'correct' if strength >= 3 else 'incorrect'
                    analysis['claim_verdicts'].append({
                        'claim': claim.get('text', '')[:30],
                        'verdict': verdict,
                        'reason': f'根据论据强度评分({strength}/5)判断'
                    })
            
            print(f"大模型分析结果: 强度={analysis.get('strength', 0)}/5")
            print(f"  正确论据: {len(analysis.get('correct_claims', []))}条")
            print(f"  错误论据: {len(analysis.get('incorrect_claims', []))}条")
            return analysis
        else:
            print("分析JSON解析失败，回退到传统方法")
    
    return analyze_argument_fallback(claims)

def analyze_argument_fallback(claims):
    """传统方法分析论据（备用）"""
    if not claims:
        return {
            'strength': 0,
            'weak_points': [],
            'suggestions': ['未能提取到观点，请检查内容']
        }
    
    strong_count = 0
    weak_claims = []
    
    for claim in claims:
        search_results = claim.get('search_results', [])
        if search_results:
            avg_relevance = sum(r['relevance'] for r in search_results) / len(search_results)
            if avg_relevance > 0.6:
                strong_count += 1
            elif avg_relevance < 0.4:
                weak_claims.append(claim['text'][:50])
        else:
            weak_claims.append(claim['text'][:50])
    
    strength = min(5, max(1, strong_count * 2))
    
    suggestions = []
    if strength < 3:
        suggestions.append('论据较弱，建议补充更多数据支撑')
    if weak_claims:
        suggestions.append(f'以下观点需要更多验证: {"; ".join(weak_claims[:3])}')
    if not suggestions:
        suggestions.append('论据充分，观点合理')
    
    return {
        'strength': strength,
        'weak_points': weak_claims,
        'suggestions': suggestions
    }

@app.route('/')
def index():
    """主页"""
    return render_template('upload.html')

@app.route('/upload')
def upload_page():
    """上传页面"""
    return render_template('upload.html')

@app.route('/review/<report_id>')
def review_page(report_id):
    """审阅页面"""
    if report_id not in reports_store:
        return "Report not found", 404
    return render_template('index.html', report_id=report_id)

@app.route('/api/upload', methods=['POST'])
def upload_document():
    """上传文档"""
    report_id = str(uuid.uuid4())
    
    # 检查是文件上传还是文本输入
    if 'file' in request.files and request.files['file'].filename:
        file = request.files['file']
        filename = file.filename.lower()
        
        if filename.endswith('.docx'):
            doc = Document(file)
            text = '\n'.join([para.text for para in doc.paragraphs])
        elif filename.endswith('.txt'):
            text = file.read().decode('utf-8')
        else:
            return jsonify({'error': '仅支持 .docx 和 .txt 文件'}), 400
    elif request.json and 'text' in request.json:
        text = request.json['text']
    else:
        return jsonify({'error': '请提供文件或文本内容'}), 400
    
    title = (request.json.get('title') if request.json else None) or '未命名研报'
    
    # 存储报告
    reports_store[report_id] = {
        'id': report_id,
        'title': title,
        'raw_text': text,
        'chapters': [],
        'created_at': datetime.datetime.now().isoformat(),
        'status': 'pending'
    }
    
    return jsonify({
        'report_id': report_id,
        'status': 'uploaded'
    })

@app.route('/api/chapters/<report_id>', methods=['GET'])
def get_chapters(report_id):
    """获取章节列表"""
    if report_id not in reports_store:
        return jsonify({'error': 'Report not found'}), 404
    
    report = reports_store[report_id]
    chapters = []
    
    for chapter in report['chapters']:
        chapters.append({
            'id': chapter['id'],
            'title': chapter['title'],
            'level': chapter.get('level', 1),  # 默认层级
            'status': chapter.get('status', 'pending'),
            'verdict': chapter.get('verdict', 'partial'),
            'claim_count': len(chapter.get('search_results', []))
        })
    
    return jsonify({'chapters': chapters})

@app.route('/api/chapter/<report_id>/<int:chapter_id>', methods=['GET'])
def get_chapter(report_id, chapter_id):
    """获取单个章节详情"""
    if report_id not in reports_store:
        return jsonify({'error': 'Report not found'}), 404
    
    report = reports_store[report_id]
    chapter = None
    
    for c in report['chapters']:
        if c['id'] == chapter_id:
            chapter = c
            break
    
    if not chapter:
        return jsonify({'error': 'Chapter not found'}), 404
    
    return jsonify({
        'id': chapter['id'],
        'title': chapter['title'],
        'level': chapter.get('level', 1),
        'content': chapter.get('content', ''),
        'claims': chapter.get('verification', {}),
        'status': chapter.get('status', 'pending'),
        'comments': chapter.get('comments', []),
        'analysis': chapter.get('verification'),
        'verdict': chapter.get('verdict', 'partial'),
        'search_results': chapter.get('search_results', [])
    })

@app.route('/api/analyze/<report_id>', methods=['POST'])


def analyze_report(report_id):
    """分析研报 - 新流程：
    1. 大模型提取需要验证的论点
    2. 分别搜索相关论据
    3. 大模型比对验证
    4. 标注正确/错误
    """
    print(f"\n{'='*50}")
    print(f"开始分析研报: {report_id}")
    print(f"{'='*50}")
    
    if report_id not in reports_store:
        return jsonify({'error': 'Report not found'}), 404
    
    report = reports_store[report_id]
    text = report.get('raw_text', '')
    
    if not text:
        return jsonify({'error': 'No content to analyze'}), 400
    
    # Truncate text
    text = truncate_for_llm(text, max_chars=60000)
    print(f"文本长度: {len(text)} 字符")
    
    # 步骤1: 大模型提取需要验证的论点
    print("\n>>> 步骤1: 提取需要验证的论点...")
    claims_to_verify = extract_verifiable_claims(text)
    print(f"提取到 {len(claims_to_verify)} 个论点")
    
    report['claims_to_verify'] = claims_to_verify
    report['verified_claims'] = []
    
    # 步骤2: 对每个论点搜索相关论据
    print(f"\n=== 步骤2: 搜索论据 ===")
    for i, claim in enumerate(claims_to_verify):
        print(f"  [{i+1}/{len(claims_to_verify)}] 搜索: {claim['text'][:40]}...")
        search_results = search_duckduckgo(claim['text'][:100], max_results=5)
        claim['search_results'] = search_results
    
    # 步骤3: 大模型比对验证
    print(f"\n=== 步骤3: 大模型比对验证 ===")
    verified_results = []
    for claim in claims_to_verify:
        print(f"  验证: {claim['text'][:40]}...")
        verification = verify_claim_with_llm(claim, text)
        verified_results.append({
            'original_claim': claim,
            'verification': verification
        })
    
    report['verified_claims'] = verified_results
    
    # 步骤4: 生成带标注的内容
    print(f"\n=== 步骤4: 生成标注内容 ===")
    annotated_content = generate_annotated_content(text, verified_results)
    report['annotated_content'] = annotated_content
    
    # 转换为章节格式
    chapters = convert_to_chapters(verified_results)
    report['chapters'] = chapters
    
    print(f"\n{'='*50}")
    print(f"分析完成! 共 {len(claims_to_verify)} 个论点")
    print(f"{'='*50}")
    
    return jsonify({
        'status': 'analyzed',
        'total_claims': len(claims_to_verify),
        'verified_count': sum(1 for v in verified_results if v['verification'].get('verdict') == 'correct'),
        'incorrect_count': sum(1 for v in verified_results if v['verification'].get('verdict') == 'incorrect'),
        'chapters': chapters
    })


def extract_verifiable_claims(text):
    """步骤1: 使用大模型从文章中提取需要验证的论点/陈述"""
    system_prompt = """你是一个专业的研报分析师。你的任务是从研报中提取需要验证的关键论点和陈述。

提取标准：
- 包含具体数据、预测、统计的陈述
- 包含比较、排名、比例的陈述
- 包含因果关系或趋势判断的陈述
- 包含来源引用的关键结论

输出格式要求：
请严格按照以下JSON格式输出：
{
    "claims": [
        {
            "id": 1,
            "text": "论点在文章中的原文",
            "summary": "论点的简明摘要",
            "type": "data/prediction/comparison/trend/citation",
            "location": "在原文中的位置描述"
        }
    ]
}

注意：
- 只输出JSON数组，不要其他内容
- 论点要具体、可验证
- 提取5-15个最重要的论点"""

    prompt = f"""请从以下研报中提取需要验证的关键论点：

{text[:8000]}"""

    result = call_llm(prompt=prompt, system_prompt=system_prompt)
    
    if result:
        parsed = parse_llm_json(result)
        if parsed and 'claims' in parsed:
            return parsed['claims']
    
    # 回退：简单按句子分割
    import re
    sentences = re.split(r'[。！？\n]', text)
    claims = []
    for i, sent in enumerate([s.strip() for s in sentences if len(s.strip()) > 20]):
        if any(kw in sent for kw in ['增长', '减少', '预测', '预计', '达到', '超过', '全球', '中国', '销量', '市场', '比例', '%', '万', '亿']):
            claims.append({
                'id': i+1,
                'text': sent,
                'summary': sent[:50],
                'type': 'data',
                'location': f'第{i+1}句'
            })
    return claims[:15]


def verify_claim_with_llm(claim, full_text):
    """步骤3: 使用大模型比对验证论点和搜索结果"""
    search_results = claim.get('search_results', [])
    
    search_summary = ""
    for i, r in enumerate(search_results[:3]):
        search_summary += f"\n[{i+1}] {r.get('title','')}: {r.get('snippet','')}"
    
    has_search_results = bool(search_summary.strip())
    
    if has_search_results:
        # 有搜索结果，基于搜索结果验证
        system_prompt = """你是一个专业的研报事实核查专家。你的任务是验证研报中的论断是否被搜索到的资料支持。

验证规则：
1. 如果搜索结果支持论断中的数据/观点，标记为 "correct"
2. 如果搜索结果反驳或无法支持论断，标记为 "incorrect"  
3. 如果搜索结果部分支持但有差异，标记为 "partial"

输出格式要求：
请严格按以下JSON格式输出：
{
    "verdict": "correct/incorrect/partial",
    "reason": "判断原因的详细说明",
    "supporting_evidence": ["支持论据的搜索结果摘要"],
    "contradicting_evidence": ["反驳论据的搜索结果摘要"],
    "conclusion": "验证结论的简要总结"
}

注意：
- 只输出JSON对象，不要其他内容
- verdict只能是 correct/incorrect/partial 三个值之一"""

        prompt = f"""请验证以下研报论断是否正确：

【需要验证的论断】
{claim['text']}

【搜索到的相关资料】
{search_summary}

请判断该论断是否被搜索资料支持，并给出详细分析。"""
    else:
        # 无搜索结果，使用大模型自身知识验证
        system_prompt = """你是一个专业的研报事实核查专家。您的任务是验证研报中的论断是否准确。

由于当前搜索服务不可用，您需要基于自己的知识来验证论断的正确性。

验证规则：
1. 如果您确信该论断是准确的（与您知道的事实相符），标记为 "correct"
2. 如果您确信该论断是不准确的（与您知道的事实不符），标记为 "incorrect"
3. 如果您不确定或缺乏足够信息判断，标记为 "partial"

重要：
- 请诚实地基于您的知识进行判断
- 如果论断中的数据/事实与您已知的事实不符，请标记为 incorrect
- 即使没有外部搜索资料，也必须给出明确的判断结论

输出格式要求：
请严格按以下JSON格式输出：
{
    "verdict": "correct/incorrect/partial",
    "reason": "判断原因的详细说明（基于您的事实知识）",
    "supporting_evidence": ["支持该论断您知道的事实/数据"],
    "contradicting_evidence": ["反驳该论断您知道的事实/数据"],
    "conclusion": "验证结论的简要总结"
}

注意：
- 只输出JSON对象，不要其他内容
- verdict只能是 correct/incorrect/partial 三个值之一"""

        prompt = f"""请基于您的知识验证以下研报论断是否正确：

【需要验证的论断】
{claim['text']}

【论断所在原文上下文】
{full_text[:1000]}

请基于您的事实知识判断该论断的准确性，并给出详细分析。即使没有搜索资料，也必须给出明确的正确/错误判断。"""
    
    result = call_llm(prompt=prompt, system_prompt=system_prompt, temperature=0.3)
    
    print(f"[verify] LLM返回: {result[:200] if result else 'None'}")
    
    if result:
        verification = parse_llm_json(result)
        if verification:
            return verification
    
    return {
        'verdict': 'partial',
        'reason': '大模型判断（搜索不可用）',
        'supporting_evidence': [],
        'contradicting_evidence': [],
        'conclusion': '请人工核实数据准确性'
    }



def generate_annotated_content(text, verified_results):
    """步骤4: 生成带标注的内容"""
    annotated = text
    
    for vr in verified_results:
        claim = vr['original_claim']
        verification = vr['verification']
        verdict = verification.get('verdict', 'partial')
        
        claim_text = claim['text']
        if claim_text in annotated:
            if verdict == 'correct':
                annotated = annotated.replace(claim_text, f"【✓正确】{claim_text}")
            elif verdict == 'incorrect':
                annotated = annotated.replace(claim_text, f"【✗错误】{claim_text}")
            else:
                annotated = annotated.replace(claim_text, f"【?存疑】{claim_text}")
    
    return annotated


def convert_to_chapters(verified_results):
    """转换为前端显示的章节格式"""
    chapters = []
    
    for i, vr in enumerate(verified_results):
        claim = vr['original_claim']
        verification = vr['verification']
        
        chapters.append({
            'id': i+1,
            'title': claim.get('summary', claim['text'][:30]),
            'content': claim['text'],
            'claim_type': claim.get('type', 'data'),
            'status': 'reviewing',
            'verification': verification,
            'search_results': claim.get('search_results', []),
            'verdict': verification.get('verdict', 'partial'),
            'verdict_reason': verification.get('reason', ''),
            'conclusion': verification.get('conclusion', '')
        })
    
    return chapters



@app.route('/api/chapter/<report_id>/<int:chapter_id>/comment', methods=['POST'])
def add_comment(report_id, chapter_id):
    """添加批注"""
    if report_id not in reports_store:
        return jsonify({'error': 'Report not found'}), 404
    
    report = reports_store[report_id]
    chapter = None
    
    for c in report['chapters']:
        if c['id'] == chapter_id:
            chapter = c
            break
    
    if not chapter:
        return jsonify({'error': 'Chapter not found'}), 400
    
    comment_text = request.json.get('text', '')
    if not comment_text:
        return jsonify({'error': 'Comment text required'}), 400
    
    comment = {
        'id': len(chapter.get('comments', [])) + 1,
        'text': comment_text,
        'created_at': datetime.datetime.now().isoformat()
    }
    
    if 'comments' not in chapter:
        chapter['comments'] = []
    chapter['comments'].append(comment)
    
    return jsonify({'comment': comment})

@app.route('/api/chapter/<report_id>/<int:chapter_id>/status', methods=['POST'])
def update_status(report_id, chapter_id):
    """更新章节状态"""
    if report_id not in reports_store:
        return jsonify({'error': 'Report not found'}), 404
    
    report = reports_store[report_id]
    chapter = None
    
    for c in report['chapters']:
        if c['id'] == chapter_id:
            chapter = c
            break
    
    if not chapter:
        return jsonify({'error': 'Chapter not found'}), 400
    
    new_status = request.json.get('status', 'pending')
    if new_status not in ['pending', 'reviewing', 'approved', 'flagged']:
        return jsonify({'error': 'Invalid status'}), 400
    
    chapter['status'] = new_status
    
    return jsonify({'status': new_status})

@app.route('/api/report/<report_id>/summary', methods=['GET'])
def get_report_summary(report_id):
    """获取报告审核汇总"""
    if report_id not in reports_store:
        return jsonify({'error': 'Report not found'}), 404
    
    report = reports_store[report_id]
    
    summary = {
        'title': report['title'],
        'total_chapters': len(report['chapters']),
        'status_counts': defaultdict(int),
        'avg_strength': 0
    }
    
    total_strength = 0
    for chapter in report['chapters']:
        summary['status_counts'][chapter['status']] += 1
        if chapter.get('analysis'):
            total_strength += chapter['analysis'].get('strength', 0)
    
    if report['chapters']:
        summary['avg_strength'] = total_strength / len(report['chapters'])
    
    summary['status_counts'] = dict(summary['status_counts'])
    
    return jsonify(summary)


CORRECT_SYSTEM_PROMPT = """You are a professional research report writer. Based on the provided claim verification results, generate a correct research report.

Requirements:
- Do NOT use think/思考 content
- Do NOT use "论点", "论据", "论证" format
- Keep similar narrative style and format as original report
- Use natural paragraphs, describe each topic directly
- For content that needs correction, correct it directly without marking "修正说明"
- Keep article logically coherent, do not over-expand
- Evidence should be specific and source-supported
- Generate pure markdown format article content"""


@app.route('/api/correct/<report_id>', methods=['POST'])
def correct_and_generate_md(report_id):
    """修正错误和存疑的论点，生成正确的markdown文章"""
    if report_id not in reports_store:
        return jsonify({'error': 'Report not found'}), 404
    
    report = reports_store[report_id]
    
    # 收集需要修正的论点
    chapters = report.get('chapters', [])
    all_content = []
    
    for chapter in chapters:
        content = chapter.get('content', '')
        title = chapter.get('title', '')
        verification = chapter.get('verification', {})
        analysis = chapter.get('analysis', {})
        claims_data = chapter.get('claims', {})
        
        verdict = verification.get('verdict') or analysis.get('verdict') or claims_data.get('verdict', 'unknown')
        reason = verification.get('reason') or analysis.get('reason') or claims_data.get('reason', '')
        conclusion = verification.get('conclusion') or analysis.get('conclusion') or claims_data.get('conclusion', '')
        
        all_content.append({
            'title': title,
            'content': content,
            'verdict': verdict,
            'reason': reason,
            'conclusion': conclusion
        })
    
    # 构建prompt - 提供原始内容而不是论点格式
    prompt_text = "Original report content and verification results:\n\n"
    for item in all_content:
        prompt_text += f"## {item['title']}\n"
        prompt_text += f"Content: {item['content']}\n"
        if item['verdict'] == 'correct':
            prompt_text += f"Verification: CORRECT - {item['conclusion']}\n"
        elif item['verdict'] == 'incorrect':
            prompt_text += f"Verification: INCORRECT - {item['reason']}\n"
        elif item['verdict'] == 'partial':
            prompt_text += f"Verification: NEEDS CLARIFICATION - {item['reason']}\n"
        prompt_text += "\n"
    
    prompt_text += """
Generate a corrected research report based on the above. 

Requirements:
1. Correct any incorrect content directly
2. Keep original narrative style and format
3. Do NOT add labels like "论点", "论据", "论证"
4. Use natural paragraphs
5. Only keep correct statements
"""

    print("\n=== Generating corrected markdown ===")
    md_content = call_llm(prompt_text, system_prompt=CORRECT_SYSTEM_PROMPT, temperature=0.5)
    
    if not md_content:
        md_content = "# Correction Failed\n\nUnable to generate corrected report."
    
    # 保存到报告中
    report['corrected_md'] = md_content
    
    # 统计信息
    correct = len([c for c in all_content if c['verdict'] == 'correct'])
    incorrect = len([c for c in all_content if c['verdict'] == 'incorrect'])
    partial = len([c for c in all_content if c['verdict'] == 'partial'])
    
    return jsonify({
        'stats': {'correct': correct, 'incorrect': incorrect, 'partial': partial, 'total': len(chapters)},
        'md_content': md_content,
        'correct_claims': [c for c in all_content if c['verdict'] == 'correct'],
        'incorrect_claims': [c for c in all_content if c['verdict'] == 'incorrect'],
        'partial_claims': [c for c in all_content if c['verdict'] == 'partial']
    })


@app.route('/api/corrected-md/<report_id>', methods=['GET'])
def get_corrected_md(report_id):
    """获取修正后的markdown内容"""
    if report_id not in reports_store:
        return jsonify({'error': 'Report not found'}), 404
    
    report = reports_store[report_id]
    return jsonify({'md_content': report.get('corrected_md', '')})


@app.route('/api/corrected-md/<report_id>', methods=['POST'])
def update_corrected_md(report_id):
    """更新修正后的markdown内容"""
    if report_id not in reports_store:
        return jsonify({'error': 'Report not found'}), 404
    
    report = reports_store[report_id]
    report['corrected_md'] = request.json.get('md_content', '')
    return jsonify({'success': True})


@app.route('/api/export-md/<report_id>', methods=['GET'])
def export_md(report_id):
    """导出markdown文件"""
    if report_id not in reports_store:
        return jsonify({'error': 'Report not found'}), 404
    
    report = reports_store[report_id]
    md_content = report.get('corrected_md', '')
    
    if not md_content:
        return jsonify({'error': 'No corrected content to export'}), 400
    
    filename = f"{report.get('title', 'report')}_corrected.md"
    
    return jsonify({'filename': filename, 'content': md_content})


@app.route('/api/health', methods=['GET'])
def health_check():
    """健康检查 - 测试大模型连接"""
    print("\n=== 健康检查: 测试大模型连接 ===")
    
    # 测试大模型连接
    test_result = call_llm(
        prompt="请回复'OK'",
        system_prompt="你是一个简单的测试助手"
    )
    
    if test_result:
        return jsonify({
            'status': 'healthy',
            'llm_connected': True,
            'llm_response': test_result[:100]
        })
    else:
        return jsonify({
            'status': 'unhealthy',
            'llm_connected': False,
            'error': '无法连接到大模型API'
        }), 500

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)