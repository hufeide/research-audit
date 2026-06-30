#!/usr/bin/env python3
import re

# 读取文件
with open('/home/aixz/data/hxf/bigmodel/ai_code/orca/research-audit/app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 替换system_prompt中的输出格式要求
old_prompt = '''输出格式要求：
请严格按照以下JSON格式输出：
{
    "strength": 评分(1-5整数),
    "weak_points": ["弱点评论列表"],
    "suggestions": ["改进建议列表"]
}

注意：
- 只输出JSON对象，不要其他任何内容"""

    prompt = f"""请评估以下章节的论据质量：

章节标题: {chapter_title}

核心观点:
'''

new_prompt = '''输出格式要求：
请严格按照以下JSON格式输出：
{
    "strength": 评分(1-5整数),
    "weak_points": ["弱点评论列表"],
    "suggestions": ["改进建议列表"],
    "correct_claims": ["正确论据列表"],
    "incorrect_claims": ["错误论据列表"],
    "claim_verdicts": [{"claim": "论据内容摘要", "verdict": "correct/incorrect", "reason": "判断原因"}]
}

注意：
- correct_claims: 已被数据支持或逻辑严密的论据
- incorrect_claims: 缺乏数据支持或存在逻辑问题的论据
- claim_verdicts: 对每个主要论据的详细判断
- 只输出JSON对象，不要其他任何内容"""

    prompt = f"""请评估以下章节的论据质量，逐条判断每个观点的正确或错误：

章节标题: {chapter_title}

核心观点:
'''

content = content.replace(old_prompt, new_prompt)

# 修改analyze_argument_with_llm的返回值处理，添加默认字段
old_return = '''if analysis:
            print(f"大模型分析结果: 强度={analysis.get('strength', 0)}/5")
            return analysis'''

new_return = '''if analysis:
            # 确保包含正确/错误论据字段
            analysis.setdefault('correct_claims', [])
            analysis.setdefault('incorrect_claims', [])
            analysis.setdefault('claim_verdicts', [])
            print(f"大模型分析结果: 强度={analysis.get('strength', 0)}/5")
            print(f"  正确论据: {len(analysis.get('correct_claims', []))}条")
            print(f"  错误论据: {len(analysis.get('incorrect_claims', []))}条")
            return analysis'''

content = content.replace(old_return, new_return)

# 修改extract_claims_with_llm，让它包含正确/错误标记
# 在prompt中添加要求
old_claims_prompt = '请从以下文本中提取关键观点'

new_claims_prompt = '请从以下文本中提取关键观点，并初步判断每个观点是否有数据支持'

content = content.replace(old_claims_prompt, new_claims_prompt)

# 保存文件
with open('/home/aixz/data/hxf/bigmodel/ai_code/orca/research-audit/app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("修改完成!")