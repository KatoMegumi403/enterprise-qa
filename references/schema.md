# 数据库 Schema 参考

## 概述
- 数据库类型: SQLite
- 路径: 环境变量 `ENTERPRISE_QA_DB_PATH`
- 当前日期: 2026-03-27 (所有日期计算以此为基准)
- 表数量: 5 张 (employees, projects, project_members, attendance, performance_reviews)

---

## 表结构

### employees (员工信息表)

| 列名 | 类型 | 说明 |
|------|------|------|
| employee_id | VARCHAR(20) PK | 员工编号, 如 EMP-001 |
| name | VARCHAR(50) | 中文姓名 |
| department | VARCHAR(50) | 部门: 研发部/产品部/市场部/管理层 |
| level | VARCHAR(20) | 职级: P4~P10 |
| hire_date | DATE | 入职日期, 如 2023-06-15 |
| manager_id | VARCHAR(20) | 上级编号, FK→employees.employee_id, CEO 为 NULL |
| email | VARCHAR(100) | 邮箱地址 |
| status | VARCHAR(20) | 状态: active/on_leave/resigned |

**已有数据 (10人)**:
- EMP-000: CEO | 管理层 | P10
- EMP-001: 张三 | 研发部 | P6
- EMP-002: 李四 | 研发部 | P7
- EMP-003: 王五 | 产品部 | P5
- EMP-004: 赵六 | 产品部 | P6
- EMP-005: 钱七 | 研发部 | P5
- EMP-006: 孙八 | 市场部 | P6
- EMP-007: 周九 | 研发部 | P7
- EMP-008: 吴十 | 产品部 | P4
- EMP-009: 离职员工 | 研发部 | P5 | resigned

### projects (项目记录表)

| 列名 | 类型 | 说明 |
|------|------|------|
| project_id | VARCHAR(20) PK | 项目编号, 如 PRJ-001 |
| name | VARCHAR(100) | 项目名称 |
| lead_id | VARCHAR(20) | 负责人编号, FK→employees.employee_id |
| status | VARCHAR(20) | 状态: planning/active/on_hold/completed |
| start_date | DATE | 开始日期 |
| end_date | DATE | 结束日期, NULL 表示进行中 |
| budget | DECIMAL(10,2) | 预算金额 |

### project_members (项目成员关联表)

| 列名 | 类型 | 说明 |
|------|------|------|
| project_id | VARCHAR(20) | FK→projects (联合主键) |
| employee_id | VARCHAR(20) | FK→employees (联合主键) |
| role | VARCHAR(50) | 角色: lead/core/contributor |
| join_date | DATE | 加入日期 |

### attendance (考勤记录表)

| 列名 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增主键 |
| employee_id | VARCHAR(20) | FK→employees |
| date | DATE | 考勤日期 |
| status | VARCHAR(10) | 状态: on_time/late/absent/on_leave |

### performance_reviews (绩效考核表)

| 列名 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增主键 |
| employee_id | VARCHAR(20) | FK→employees |
| year | INTEGER | 考核年份 |
| quarter | INTEGER | 考核季度: 1/2/3/4 |
| kpi_score | DECIMAL(5,2) | KPI 分数: 0-100 |
| grade | VARCHAR(2) | 等级: S/A/B/C |

---

## 常用查询模式

### 按姓名查员工信息
```sql
SELECT * FROM employees WHERE name = ?
```

### 查上级 (自关联)
```sql
SELECT e2.name AS manager_name
FROM employees e1
JOIN employees e2 ON e1.manager_id = e2.employee_id
WHERE e1.name = ?
```

### 查员工参与的项目
```sql
SELECT p.name, pm.role
FROM project_members pm
JOIN projects p ON pm.project_id = p.project_id
WHERE pm.employee_id = (SELECT employee_id FROM employees WHERE name = ?)
```

### 部门人数统计 (排除离职)
```sql
SELECT COUNT(*) AS count, GROUP_CONCAT(name) AS names
FROM employees
WHERE department = ? AND status = 'active'
```

### 按月份查考勤
```sql
SELECT status, date FROM attendance
WHERE employee_id = (SELECT employee_id FROM employees WHERE name = ?)
AND strftime('%Y-%m', date) = ?
```

### 查员工 KPI
```sql
SELECT year, quarter, kpi_score, grade FROM performance_reviews
WHERE employee_id = (SELECT employee_id FROM employees WHERE name = ?)
ORDER BY year, quarter
```

### 查在研项目 (按状态)
```sql
SELECT name, lead_id, start_date FROM projects
WHERE status = ?
```

---

## SQL 生成规则

1. 所有用户输入值使用 `?` 占位符，放入 `params` 数组
2. 日期筛选使用 `strftime('%Y-%m', date) = ?`，参数如 `"2026-02"`
3. 姓名查询使用 `WHERE name = ?`，参数如 `"张三"`
4. 编号查询使用 `WHERE employee_id = ?`，参数如 `"EMP-001"` (注意: 不要用 EMP-001)
5. 统计人数默认添加 `WHERE status = 'active'` 排除离职员工
6. 多表关联时优先使用子查询获取 employee_id
7. 聚合姓名用 `GROUP_CONCAT(DISTINCT name)`
