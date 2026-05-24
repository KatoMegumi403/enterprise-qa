#!/usr/bin/env python3
"""Enterprise QA - 知识库关键词搜索引擎

基于倒排索引的关键词搜索，支持中文 bigram 分词。
"""

import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

# 将 scripts 目录加入路径以便导入 _config
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _config import get_kb_path


def tokenize(text: str) -> list:
    """中文分词: 字符 bigram + 空格切分 + 标点去除"""
    tokens = []
    # 按空格和常见标点分割英文/数字部分
    parts = re.split(r'[\s,，。.!！?？;；:：、()（）\[\]【】"\'""''/\\|@#$%^&*+=<>]+', text)
    for part in parts:
        if not part:
            continue
        # 纯英文字母/数字部分直接作为 token
        if re.match(r'^[a-zA-Z0-9_-]+$', part):
            tokens.append(part.lower())
        else:
            # 中文部分使用 bigram
            # 先提取连续中文字段
            chinese_chars = re.findall(r'[一-鿿]+', part)
            for segment in chinese_chars:
                # 单个字符也加入
                for i, ch in enumerate(segment):
                    tokens.append(ch)
                # bigram
                for i in range(len(segment) - 1):
                    tokens.append(segment[i:i+2])
            # 非中文部分 (可能有混合)
            non_chinese = re.sub(r'[一-鿿]+', ' ', part).strip()
            if non_chinese:
                for w in non_chinese.split():
                    if len(w) > 1:
                        tokens.append(w.lower())
    return tokens


def build_index(kb_path: str) -> dict:
    """构建倒排索引

    索引结构: {token: [(file, section, paragraph, line_number), ...]}
    """
    index = defaultdict(list)
    documents = {}  # doc_id -> metadata

    if not os.path.isdir(kb_path):
        return index, documents

    doc_id = 0
    for root, dirs, files in os.walk(kb_path):
        for filename in files:
            if not filename.endswith('.md'):
                continue
            filepath = os.path.join(root, filename)
            rel_path = os.path.relpath(filepath, kb_path).replace('\\', '/')

            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    content = f.read()
            except Exception:
                continue

            documents[doc_id] = {
                "file": rel_path,
                "path": filepath,
            }

            # 按段落拆分，追踪当前章节标题
            lines = content.split('\n')
            current_section = ""
            current_paragraph_lines = []
            line_number = 0
            paragraph_start_line = 0

            for i, line in enumerate(lines):
                stripped = line.strip()
                # 检测标题
                if re.match(r'^#{1,4}\s', stripped):
                    # 保存上一个段落
                    if current_paragraph_lines:
                        para_text = '\n'.join(current_paragraph_lines)
                        _index_paragraph(index, doc_id, rel_path, current_section,
                                         para_text, paragraph_start_line)
                        current_paragraph_lines = []
                    current_section = re.sub(r'^#+\s*', '', stripped)
                    paragraph_start_line = i + 1
                    continue

                # 空行分隔段落
                if not stripped and current_paragraph_lines:
                    para_text = '\n'.join(current_paragraph_lines)
                    _index_paragraph(index, doc_id, rel_path, current_section,
                                     para_text, paragraph_start_line)
                    current_paragraph_lines = []
                    paragraph_start_line = i + 1
                    continue

                if stripped:
                    current_paragraph_lines.append(stripped)

            # 最后一个段落
            if current_paragraph_lines:
                para_text = '\n'.join(current_paragraph_lines)
                _index_paragraph(index, doc_id, rel_path, current_section,
                                 para_text, paragraph_start_line)

            doc_id += 1

    return index, documents


def _index_paragraph(index: dict, doc_id: int, file: str, section: str,
                     text: str, line_number: int):
    tokens = set(tokenize(text))
    for token in tokens:
        index[token].append({
            "doc_id": doc_id,
            "file": file,
            "section": section,
            "text": text[:300],  # 截断长段落
            "line_number": line_number,
        })


def search(index: dict, documents: dict, query: str, top_k: int = 10) -> dict:
    """搜索并返回排序结果"""
    query_tokens = tokenize(query)
    if not query_tokens:
        return {"total_results": 0, "results": []}

    # 收集所有匹配的段落
    scored_paragraphs = {}  # (doc_id, line_number) -> accumulated score

    for token in set(query_tokens):
        matches = index.get(token, [])
        for match in matches:
            key = (match["doc_id"], match["line_number"])
            if key not in scored_paragraphs:
                scored_paragraphs[key] = {
                    "file": match["file"],
                    "section": match["section"],
                    "text": match["text"],
                    "line_number": match["line_number"],
                    "score": 0,
                    "matched_sections": set(),
                    "matched_filename": False,
                }

            info = scored_paragraphs[key]
            # 基础分: token 在内容中出现
            info["score"] += 2

            # 加分: 匹配章节标题
            if match["section"] and token in match["section"]:
                info["score"] += 5
                info["matched_sections"].add(match["section"])

            # 加分: 匹配文件名
            if token in match["file"].lower():
                info["score"] += 3
                info["matched_filename"] = True

    # 转为列表排序
    results = list(scored_paragraphs.values())
    results.sort(key=lambda x: x["score"], reverse=True)

    # 去重 (同一文件相邻段落合并为一个结果)
    merged = []
    seen_texts = set()
    for r in results:
        text_key = r["text"][:50]
        if text_key in seen_texts:
            continue
        seen_texts.add(text_key)
        merged.append({
            "file": r["file"],
            "section": r["section"] if r["section"] else "(无章节)",
            "snippet": r["text"][:500],
            "score": round(r["score"], 1),
            "line_number": r["line_number"],
        })

    merged = merged[:top_k]
    return {"total_results": len(merged), "results": merged}


def main():
    # 读取输入
    if not sys.stdin.isatty():
        raw_input = sys.stdin.read()
    elif len(sys.argv) > 1:
        raw_input = sys.argv[1]
    else:
        print(json.dumps(
            {"success": False, "error": "未提供输入，请传入包含 'query' 字段的 JSON"},
            ensure_ascii=False
        ))
        sys.exit(1)

    raw_input = raw_input.strip()
    if not raw_input:
        print(json.dumps(
            {"success": False, "error": "输入为空"},
            ensure_ascii=False
        ))
        sys.exit(1)

    try:
        data = json.loads(raw_input)
    except json.JSONDecodeError as e:
        print(json.dumps(
            {"success": False, "error": f"JSON 解析错误: {e}"},
            ensure_ascii=False
        ))
        sys.exit(1)

    kb_path = get_kb_path()
    query = data.get("query", "").strip()

    if not query:
        print(json.dumps({
            "success": True,
            "query": "",
            "total_results": 0,
            "results": [],
            "message": "查询关键词为空"
        }, ensure_ascii=False))
        sys.exit(0)

    if not os.path.isdir(kb_path):
        print(json.dumps({
            "success": False,
            "error": f"知识库目录不存在: {kb_path}"
        }, ensure_ascii=False))
        sys.exit(1)

    index, documents = build_index(kb_path)
    result = search(index, documents, query)

    output = {
        "success": True,
        "query": query,
        "total_results": result["total_results"],
        "results": result["results"],
    }
    if result["total_results"] == 0:
        output["message"] = "未找到相关信息"

    print(json.dumps(output, ensure_ascii=False))


if __name__ == "__main__":
    main()
