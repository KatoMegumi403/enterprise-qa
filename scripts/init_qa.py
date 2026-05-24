#!/usr/bin/env python3
"""Enterprise QA - 环境校验脚本

校验 Python 版本、sqlite3 模块、环境变量、数据库文件和知识库目录。
"""

import sys
import os
import json

# 将 scripts 目录加入路径以便导入 _config
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _config import get_db_path, get_kb_path


def check_python_version() -> dict:
    version = sys.version_info
    ok = version >= (3, 10)
    return {
        "check": "Python 版本 >= 3.10",
        "passed": ok,
        "detail": f"当前版本: {version.major}.{version.minor}.{version.micro}"
    }


def check_sqlite3_module() -> dict:
    try:
        import sqlite3
        ok = True
        detail = f"sqlite3 模块可用 (版本: {sqlite3.sqlite_version})"
    except ImportError:
        ok = False
        detail = "sqlite3 模块不可用"
    return {
        "check": "sqlite3 模块",
        "passed": ok,
        "detail": detail
    }


def check_db_env() -> dict:
    db_path = get_db_path()
    if not db_path:
        return {
            "check": "数据库路径 (ENTERPRISE_QA_DB_PATH 或 config.yaml)",
            "passed": False,
            "detail": "未找到数据库路径配置（环境变量 ENTERPRISE_QA_DB_PATH 或 config.yaml 中的 database.path）"
        }
    if not os.path.isfile(db_path):
        return {
            "check": f"数据库文件: {db_path}",
            "passed": False,
            "detail": f"文件不存在: {db_path}"
        }
    size_kb = os.path.getsize(db_path) / 1024
    return {
        "check": f"数据库文件: {db_path}",
        "passed": True,
        "detail": f"文件存在 (大小: {size_kb:.1f} KB)"
    }


def check_kb_env() -> dict:
    kb_path = get_kb_path()
    if not kb_path:
        return {
            "check": "知识库路径 (ENTERPRISE_QA_KB_PATH 或 config.yaml)",
            "passed": False,
            "detail": "未找到知识库路径配置（环境变量 ENTERPRISE_QA_KB_PATH 或 config.yaml 中的 knowledge_base.root_path）"
        }
    if not os.path.isdir(kb_path):
        return {
            "check": f"知识库目录: {kb_path}",
            "passed": False,
            "detail": f"目录不存在: {kb_path}"
        }
    md_files = []
    for root, dirs, files in os.walk(kb_path):
        for f in files:
            if f.endswith('.md'):
                md_files.append(os.path.relpath(os.path.join(root, f), kb_path))
    if not md_files:
        return {
            "check": f"知识库目录: {kb_path}",
            "passed": False,
            "detail": "目录中没有 .md 文件"
        }
    return {
        "check": f"知识库目录: {kb_path}",
        "passed": True,
        "detail": f"目录存在 (包含 {len(md_files)} 个 .md 文件: {', '.join(md_files)})"
    }


def main():
    results = [
        check_python_version(),
        check_sqlite3_module(),
        check_db_env(),
        check_kb_env(),
    ]
    all_passed = all(r["passed"] for r in results)
    output = {
        "success": all_passed,
        "checks": results
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
