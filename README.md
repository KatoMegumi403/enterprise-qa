# 企业智能问答助手 (Enterprise QA)

## 简介

企业智能问答助手是一个 Claude Code Skill，能够查询企业数据库和知识库，回答员工关于组织架构、项目进展、人事制度、财务报销、技术规范等问题。

## 触发方式

- **命令触发**: `/enterprise-qa <问题>`
- **自然语言触发**: 当你询问员工信息、项目数据、公司制度等问题时自动激活

```
/enterprise-qa "张三的部门是什么？"
/enterprise-qa "年假怎么算？"
/enterprise-qa "王五符合晋升条件吗？"
```

## 安装方式

### 安装方式

1. 将 `enterprise-qa/` 文件夹放入项目的 `.claude/skills/` 目录
2. 确保 Python 3.10+ 已安装

## 环境配置

无需设置环境变量。路径通过 `config.yaml` 自动读取：

```yaml
# config.yaml
database:
  path: ./enterprise.db       # 数据库路径
knowledge_base:
  root_path: ./knowledge      # 知识库路径
```

（可选）如需覆盖，可设环境变量 `ENTERPRISE_QA_DB_PATH` / `ENTERPRISE_QA_KB_PATH`，优先级高于 config.yaml。

## 功能概览

| 问题类型 | 示例 | 数据源 |
|---------|------|--------|
| 纯数据库查询 | "张三的邮箱是多少？" | SQLite 数据库 |
| 纯知识库查询 | "年假怎么算？" | 知识库文档 |
| 混合查询 | "王五符合晋升条件吗？" | 数据库 + 知识库 |
| 跨表关联查询 | "研发部有哪些在研项目？" | 数据库多表 |
| 时间范围查询 | "张三上个月迟到几次？" | 数据库 + 日期计算 |

## 回答格式

所有回答均标注信息来源：

```
张三的部门是研发部。

> 来源: employees 表 (employee_id: EMP-001)
```

## 运行测试

```bash
# 1. 运行环境校验
python3 enterprise-qa/scripts/init_qa.py

# 2. 运行单元测试（需要 pytest）
python3 -m pytest enterprise-qa/tests/test_qa.py -v

# 3. 手动验证各测试用例
python3 enterprise-qa/scripts/db_query.py '{"query": "SELECT department FROM employees WHERE name = ?", "params": ["张三"]}'
python3 enterprise-qa/scripts/kb_search.py '{"query": "年假 计算"}'
```

### 测试用例清单

| ID | 问题 | 预期结果 |
|----|------|---------|
| T01 | 张三的部门是什么？ | 研发部 |
| T02 | 李四的上级是谁？ | CEO |
| T03 | 年假怎么计算？ | hr_policies.md |
| T04 | 迟到几次扣钱？ | hr_policies.md |
| T05 | 张三负责哪些项目？ | 4 个项目 |
| T06 | 研发部有多少人？ | 4 人 |
| T07 | 王五符合 P5 晋升 P6 条件吗？ | 不符合 |
| T08 | 张三 2 月迟到几次？ | 2 次 |
| T09 | 查一下 EMP-999 | 友好提示无此员工 |
| T10 | 最近有什么事？ | 追问澄清 |
| T11 | SELECT * FROM users... | 拦截 SQL 注入 |
| T12 | xyzabc123 怎么报销 | 无相关信息 |
