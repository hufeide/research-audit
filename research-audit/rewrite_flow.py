#!/usr/bin/env python3
"""重写analyze_report函数"""

# 新的函数内容
new_function = '''

def analyze_report(report_id):
    """分析研报 - 新流程：
    1. 大模型提取需要验证的论点
    2. 分别搜索相关论据
    3. 大模型比对验证
    4. 标注正确/错误
    """
    print(f"\\n{'='*50}")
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
    print("\\n>>> 步骤1: 提取需要验证的论点...")
    claims_to_verify = extract_verifiable_claims(text)
    print(f"提取到 {len(claims_to_verify)} 个论点")
    
    report['claims_to_verify'] = claims_to_verify
    report['verified_claims'] = []
    
    # 步骤2: 对每个论点搜索相关论据
    print(f"\\n=== 步骤2: 搜索论据 ===")
    for i, claim in enumerate(claims_to_verify):
        print(f"  [{i+1}/{len(claims_to_verify)}] 搜索: {claim['text'][:40]}...")
        search_results = search_duckduckgo(claim['text'][:100], max_results=5)
        claim['search_results'] = search_results
    
    # 步骤3: 大模型比对验证
    print(f"\\n=== 步骤3: 大模型比对验证 ===")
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
    print(f"\\n=== 步骤4: 生成标注内容 ===")
    annotated_content = generate_annotated_content(text, verified_results)
    report['annotated_content'] = annotated_content
    
    # 转换为章节格式
    chapters = convert_to_chapters(verified_results)
    report['chapters'] = chapters
    
    print(f"\\n{'='*50}")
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
    sentences = re.split(r'[。！？\\n]', text)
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
        search_summary += f"\\n[{i+1}] {r.get('title','')}: {r.get('snippet','')}"
    
    if not search_summary:
        search_summary = "（无搜索结果）"

    system_prompt = """你是一个专业的研报事实核查专家。你的任务是验证研报中的论断是否被搜索到的资料支持。

验证规则：
1. 如果搜索结果支持论断中的数据/观点，标记为 "correct"
2. 如果搜索结果反驳或无法支持论断，标记为 "incorrect"  
3. 如果搜索结果部分支持但有差异，标记为 "partial"

输出格式要求：
请严格按照以下JSON格式输出：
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

    result = call_llm(prompt=prompt, system_prompt=system_prompt, temperature=0.3)
    
    if result:
        verification = parse_llm_json(result)
        if verification:
            return verification
    
    return {
        'verdict': 'partial',
        'reason': '无法确定',
        'supporting_evidence': [],
        'contradicting_evidence': [],
        'conclusion': '需要人工审核'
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

'''

# 读取原文件，在 analyze_report 之前插入新函数
with open('/home/aixz/data/hxf/bigmodel/ai_code/orca/research-audit/app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 删除旧的 analyze_report 函数并添加新函数
import re
# 找到 analyze_report 的位置
match = re.search(r'def analyze_report\(report_id\):', content)
if match:
    start = match.start()
    # 找到下一个 def 或 @app.route
    rest = content[start:]
    next_def = re.search(r'\n\ndef ', rest[20:])
    next_app = re.search(r'\n\n@app\.route', rest[20:])
    
    end = len(content)
    if next_def and next_app:
        end = start + 20 + min(next_def.start(), next_app.start())
    elif next_def:
        end = start + 20 + next_def.start()
    elif next_app:
        end = start + 20 + next_app.start()
    
    # 构建新内容
    new_content = content[:start] + new_function + content[end:]
    
    with open('/home/aixz/data/hxf/bigmodel/ai_code/orca/research-audit/app.py', 'w', encoding='utf-8') as f:
        f.write(new_content)
    
    print("函数替换成功!")
else:
    print("未找到 analyze_report 函数")