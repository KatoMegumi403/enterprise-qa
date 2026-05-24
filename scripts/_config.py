"""Enterprise QA - 配置加载

优先级: 环境变量 > config.yaml > 默认值
"""

import os
import sys


def _find_skill_dir():
    """定位 Skill 根目录（scripts/ 的父目录）"""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_config_yaml():
    """尝试加载 config.yaml，返回 dict 或 None"""
    try:
        import yaml
        config_path = os.path.join(_find_skill_dir(), "config.yaml")
        if os.path.isfile(config_path):
            with open(config_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
    except ImportError:
        pass
    # 如果没有 PyYAML，手动解析简单 YAML（只取 path / root_path）
    config_path = os.path.join(_find_skill_dir(), "config.yaml")
    if not os.path.isfile(config_path):
        return None
    result = {}
    with open(config_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line.startswith('path:') and 'database' in result.get('_section', ''):
                val = line.split(':', 1)[1].strip().strip('"').strip("'")
                result['database'] = {'path': val}
            elif line.startswith('root_path:') and 'knowledge_base' in result.get('_section', ''):
                val = line.split(':', 1)[1].strip().strip('"').strip("'")
                result['knowledge_base'] = {'root_path': val}
            elif line.startswith('database:'):
                result['_section'] = 'database'
            elif line.startswith('knowledge_base:'):
                result['_section'] = 'knowledge_base'
    result.pop('_section', None)
    return result if result else None


def get_db_path():
    """获取数据库路径"""
    # 优先环境变量
    path = os.environ.get("ENTERPRISE_QA_DB_PATH", "")
    if path:
        return path

    # 其次 config.yaml
    config = _load_config_yaml()
    if config:
        db_cfg = config.get("database", {})
        if isinstance(db_cfg, dict) and db_cfg.get("path"):
            path = db_cfg["path"]
            if not os.path.isabs(path):
                path = os.path.join(_find_skill_dir(), path)
            return os.path.normpath(path)

    # 默认值
    return os.path.join(_find_skill_dir(), "enterprise.db")


def get_kb_path():
    """获取知识库路径"""
    # 优先环境变量
    path = os.environ.get("ENTERPRISE_QA_KB_PATH", "")
    if path:
        return path

    # 其次 config.yaml
    config = _load_config_yaml()
    if config:
        kb_cfg = config.get("knowledge_base", {})
        if isinstance(kb_cfg, dict) and kb_cfg.get("root_path"):
            path = kb_cfg["root_path"]
            if not os.path.isabs(path):
                path = os.path.join(_find_skill_dir(), path)
            return os.path.normpath(path)

    # 默认值
    return os.path.join(_find_skill_dir(), "knowledge")
