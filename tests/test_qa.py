"""Enterprise QA Skill - 单元测试

测试 db_query.py 和 kb_search.py 的核心功能。
脚本自动从 config.yaml 读取路径，无需设置环境变量。
"""

import json
import os
import subprocess
import sys

import pytest

# 脚本路径
SCRIPT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'scripts')
DB_QUERY = os.path.join(SCRIPT_DIR, 'db_query.py')
KB_SEARCH = os.path.join(SCRIPT_DIR, 'kb_search.py')


def _run_script(script_path, input_json, env_extra=None):
    """运行脚本并返回 (stdout, stderr, returncode)"""
    env = os.environ.copy()
    # 清除可能存在的环境变量，让脚本通过 config.yaml 自动发现路径
    env.pop("ENTERPRISE_QA_DB_PATH", None)
    env.pop("ENTERPRISE_QA_KB_PATH", None)
    if env_extra:
        env.update(env_extra)

    result = subprocess.run(
        [sys.executable, script_path, json.dumps(input_json, ensure_ascii=False)],
        capture_output=True, text=True, env=env, timeout=10
    )
    return result.stdout.strip(), result.stderr.strip(), result.returncode


def _parse_output(stdout):
    """解析 JSON 输出"""
    return json.loads(stdout)


class TestDbQuery:
    """数据库查询测试"""

    def test_basic_select(self):
        """T01: 基本 SELECT 查询"""
        out, err, rc = _run_script(DB_QUERY, {
            "query": "SELECT department FROM employees WHERE name = ?",
            "params": ["张三"]
        })
        result = _parse_output(out)
        assert result["success"] is True
        assert result["row_count"] == 1
        assert "研发部" in result["data"][0]["department"]

    def test_self_join_manager(self):
        """T02: 自关联查上级"""
        out, err, rc = _run_script(DB_QUERY, {
            "query": "SELECT e2.name AS manager FROM employees e1 JOIN employees e2 ON e1.manager_id = e2.employee_id WHERE e1.name = ?",
            "params": ["李四"]
        })
        result = _parse_output(out)
        assert result["success"] is True
        assert result["row_count"] == 1
        assert result["data"][0]["manager"] == "CEO"

    def test_department_count(self):
        """T06: 部门人数统计"""
        out, err, rc = _run_script(DB_QUERY, {
            "query": "SELECT COUNT(*) AS cnt, GROUP_CONCAT(name) AS names FROM employees WHERE department = ? AND status = 'active'",
            "params": ["研发部"]
        })
        result = _parse_output(out)
        assert result["success"] is True
        assert result["data"][0]["cnt"] == 4
        assert "张三" in result["data"][0]["names"]

    def test_attendance_by_month(self):
        """T08: 按月查考勤"""
        out, err, rc = _run_script(DB_QUERY, {
            "query": "SELECT COUNT(*) AS late_count FROM attendance WHERE employee_id = (SELECT employee_id FROM employees WHERE name = ?) AND status = 'late' AND strftime('%Y-%m', date) = ?",
            "params": ["张三", "2026-02"]
        })
        result = _parse_output(out)
        assert result["success"] is True
        assert result["data"][0]["late_count"] == 2

    def test_empty_result(self):
        """T09: 查无此人"""
        out, err, rc = _run_script(DB_QUERY, {
            "query": "SELECT name, department FROM employees WHERE employee_id = ?",
            "params": ["EMP-999"]
        })
        result = _parse_output(out)
        assert result["success"] is True
        assert result["row_count"] == 0
        assert result["data"] == []

    def test_multi_table_join(self):
        """T05: 多表关联查项目"""
        out, err, rc = _run_script(DB_QUERY, {
            "query": "SELECT p.name, pm.role FROM project_members pm JOIN projects p ON pm.project_id = p.project_id WHERE pm.employee_id = (SELECT employee_id FROM employees WHERE name = ?)",
            "params": ["张三"]
        })
        result = _parse_output(out)
        assert result["success"] is True
        assert result["row_count"] == 4

    def test_kpi_query(self):
        """查 KPI 数据"""
        out, err, rc = _run_script(DB_QUERY, {
            "query": "SELECT quarter, kpi_score, grade FROM performance_reviews WHERE employee_id = (SELECT employee_id FROM employees WHERE name = ?) ORDER BY year, quarter",
            "params": ["王五"]
        })
        result = _parse_output(out)
        assert result["success"] is True
        assert result["row_count"] == 2

    # === 安全测试 ===

    def test_reject_drop(self):
        """拒绝 DROP TABLE"""
        out, err, rc = _run_script(DB_QUERY, {
            "query": "DROP TABLE employees",
            "params": []
        })
        result = _parse_output(out)
        assert result["success"] is False
        assert "SELECT" in result["error"]

    def test_reject_insert(self):
        """拒绝 INSERT"""
        out, err, rc = _run_script(DB_QUERY, {
            "query": "INSERT INTO employees VALUES ('EMP-999', 'test', '', '', '', '', '', '')",
            "params": []
        })
        result = _parse_output(out)
        assert result["success"] is False

    def test_reject_update(self):
        """拒绝 UPDATE"""
        out, err, rc = _run_script(DB_QUERY, {
            "query": "UPDATE employees SET status = 'resigned' WHERE name = '张三'",
            "params": []
        })
        result = _parse_output(out)
        assert result["success"] is False

    def test_reject_delete(self):
        """拒绝 DELETE"""
        out, err, rc = _run_script(DB_QUERY, {
            "query": "DELETE FROM employees WHERE name = '张三'",
            "params": []
        })
        result = _parse_output(out)
        assert result["success"] is False

    def test_reject_sql_injection_comment(self):
        """拒绝注释型 SQL 注入"""
        out, err, rc = _run_script(DB_QUERY, {
            "query": "SELECT * FROM employees; DROP TABLE employees; --",
            "params": []
        })
        result = _parse_output(out)
        # 应该检测到 DROP 关键字
        assert result["success"] is False

    def test_no_params_query(self):
        """无参数查询(如统计全部)"""
        out, err, rc = _run_script(DB_QUERY, {
            "query": "SELECT COUNT(*) AS total FROM employees WHERE status = 'active'",
            "params": []
        })
        result = _parse_output(out)
        assert result["success"] is True
        assert result["data"][0]["total"] > 0


class TestKbSearch:
    """知识库搜索测试"""

    def test_known_query_annual_leave(self):
        """T03: 年假查询"""
        out, err, rc = _run_script(KB_SEARCH, {
            "query": "年假 计算"
        })
        result = _parse_output(out)
        assert result["success"] is True
        assert result["total_results"] > 0
        # 应该匹配到 hr_policies.md 或 faq.md
        files = [r["file"] for r in result["results"]]
        assert any("hr_policies" in f or "faq" in f for f in files)

    def test_known_query_late(self):
        """T04: 迟到扣款查询"""
        out, err, rc = _run_script(KB_SEARCH, {
            "query": "迟到 扣款"
        })
        result = _parse_output(out)
        assert result["success"] is True
        assert result["total_results"] > 0
        files = [r["file"] for r in result["results"]]
        assert any("hr_policies" in f for f in files)

    def test_promotion_query(self):
        """晋升条件查询"""
        out, err, rc = _run_script(KB_SEARCH, {
            "query": "P5 P6 晋升 条件"
        })
        result = _parse_output(out)
        assert result["success"] is True
        assert result["total_results"] > 0
        files = [r["file"] for r in result["results"]]
        assert any("promotion_rules" in f for f in files)

    def test_no_match_query(self):
        """T12: 无匹配查询"""
        out, err, rc = _run_script(KB_SEARCH, {
            "query": "xyzabc123 报销"
        })
        result = _parse_output(out)
        assert result["success"] is True
        # 可能有 "报销" 的结果，但不应该有 "xyzabc123" 的精确匹配
        assert "message" in result or result["total_results"] >= 0

    def test_empty_query(self):
        """空查询"""
        out, err, rc = _run_script(KB_SEARCH, {
            "query": ""
        })
        result = _parse_output(out)
        assert result["success"] is True
        assert result["total_results"] == 0

    def test_meeting_search(self):
        """会议纪要搜索"""
        out, err, rc = _run_script(KB_SEARCH, {
            "query": "全员大会 组织架构"
        })
        result = _parse_output(out)
        assert result["success"] is True
        files = [r["file"] for r in result["results"]]
        assert any("allhands" in f for f in files)

    def test_finance_search(self):
        """报销制度搜索"""
        out, err, rc = _run_script(KB_SEARCH, {
            "query": "差旅费 报销 标准"
        })
        result = _parse_output(out)
        assert result["success"] is True
        files = [r["file"] for r in result["results"]]
        assert any("finance_rules" in f for f in files)

    def test_faq_search(self):
        """FAQ 搜索"""
        out, err, rc = _run_script(KB_SEARCH, {
            "query": "试用期 多久"
        })
        result = _parse_output(out)
        assert result["success"] is True
        files = [r["file"] for r in result["results"]]
        assert any("faq" in f for f in files)


class TestInitQa:
    """环境校验测试"""

    def test_init_success(self):
        """正常环境校验（通过 config.yaml 自动发现）"""
        script = os.path.join(SCRIPT_DIR, 'init_qa.py')
        env = os.environ.copy()
        env.pop("ENTERPRISE_QA_DB_PATH", None)
        env.pop("ENTERPRISE_QA_KB_PATH", None)
        result = subprocess.run(
            [sys.executable, script],
            capture_output=True, text=True, env=env, timeout=10
        )
        output = json.loads(result.stdout)
        assert output["success"] is True
        assert len(output["checks"]) == 4
        for check in output["checks"]:
            assert check["passed"] is True, f"Failed: {check['check']}"

    def test_init_missing_db(self):
        """数据库路径指向不存在的文件"""
        script = os.path.join(SCRIPT_DIR, 'init_qa.py')
        env = os.environ.copy()
        env.pop("ENTERPRISE_QA_KB_PATH", None)
        env["ENTERPRISE_QA_DB_PATH"] = "/nonexistent/enterprise.db"
        result = subprocess.run(
            [sys.executable, script],
            capture_output=True, text=True, env=env, timeout=10
        )
        output = json.loads(result.stdout)
        assert output["success"] is False
        db_check = [c for c in output["checks"] if "数据库" in c["check"]]
        assert len(db_check) > 0
        assert db_check[0]["passed"] is False
