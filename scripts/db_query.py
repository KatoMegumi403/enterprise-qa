#!/usr/bin/env python3
"""Enterprise QA - 安全 SQL 查询执行器

只允许 SELECT 查询，使用参数化查询防止 SQL 注入。
"""

import json
import os
import re
import sqlite3
import sys

# 将 scripts 目录加入路径以便导入 _config
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _config import get_db_path

# 禁用的 SQL 关键字
DISALLOWED_KEYWORDS = [
    'DROP', 'ALTER', 'INSERT', 'UPDATE', 'DELETE',
    'CREATE', 'TRUNCATE', 'REPLACE', 'EXEC', 'EXECUTE',
    'ATTACH', 'DETACH', 'PRAGMA', 'GRANT', 'REVOKE',
    'BEGIN', 'COMMIT', 'ROLLBACK', 'SAVEPOINT', 'VACUUM',
]

# 最大返回行数
MAX_ROWS = 500


def validate_sql(sql: str) -> tuple:
    """校验 SQL 安全性，返回 (is_valid, error_message)"""
    # 移除单行注释
    cleaned = re.sub(r'--.*$', '', sql, flags=re.MULTILINE)
    # 移除多行注释
    cleaned = re.sub(r'/\*.*?\*/', '', cleaned, flags=re.DOTALL)
    cleaned = cleaned.strip()

    if not cleaned:
        return False, "SQL 查询为空"

    # 必须以 SELECT 开头
    if not re.match(r'^\s*SELECT\b', cleaned, re.IGNORECASE):
        return False, "仅允许 SELECT 查询"

    # 检查禁用关键字
    for kw in DISALLOWED_KEYWORDS:
        if re.search(r'\b' + kw + r'\b', cleaned, re.IGNORECASE):
            return False, f"查询中不允许使用 '{kw}' 关键字"

    return True, ""


def query_database(db_path: str, sql: str, params: list) -> dict:
    """执行参数化 SQL 查询"""
    if not os.path.isfile(db_path):
        return {"success": False, "error": f"数据库文件不存在: {db_path}"}

    conn = None
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(sql, params)
        rows = cursor.fetchmany(MAX_ROWS + 1)

        truncated = len(rows) > MAX_ROWS
        if truncated:
            rows = rows[:MAX_ROWS]

        result = {
            "success": True,
            "data": [dict(r) for r in rows],
            "row_count": len(rows),
        }
        if truncated:
            result["truncated"] = True
            result["message"] = f"结果已截断，仅显示前 {MAX_ROWS} 行"

        return result
    except sqlite3.OperationalError as e:
        return {"success": False, "error": f"SQL 执行错误: {e}"}
    except sqlite3.ProgrammingError as e:
        return {"success": False, "error": f"SQL 语法错误: {e}"}
    except Exception as e:
        return {"success": False, "error": f"未知错误: {e}"}
    finally:
        if conn:
            conn.close()


def main():
    # 读取输入: stdin 或第一个命令行参数
    if not sys.stdin.isatty():
        raw_input = sys.stdin.read()
    elif len(sys.argv) > 1:
        raw_input = sys.argv[1]
    else:
        print(json.dumps(
            {"success": False, "error": "未提供输入，请传入包含 'query' 和 'params' 字段的 JSON"},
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

    db_path = get_db_path()
    sql = data.get("query", "").strip()
    params = data.get("params", [])

    if not sql:
        print(json.dumps(
            {"success": False, "error": "SQL 查询为空"},
            ensure_ascii=False
        ))
        sys.exit(1)

    # 安全校验
    is_valid, err_msg = validate_sql(sql)
    if not is_valid:
        print(json.dumps(
            {"success": False, "error": err_msg},
            ensure_ascii=False
        ))
        sys.exit(1)

    # 确保 params 是列表
    if not isinstance(params, list):
        params = [params]

    result = query_database(db_path, sql, params)
    print(json.dumps(result, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
