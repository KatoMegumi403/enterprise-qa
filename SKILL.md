# 企业智能问答助手

## 触发方式

- 命令行: `/enterprise-qa <问题>`
- 自然语言: 当用户询问企业员工信息、项目进展、公司制度、晋升标准、考勤绩效、财务报销等问题时自动激活

## 环境要求

- Python 3.10+
- sqlite3、json、os、sys、re、collections（均为标准库，无需额外安装）
- 路径配置通过 `config.yaml` 自动读取，无需环境变量
- （可选）如需覆盖路径，可设环境变量 `ENTERPRISE_QA_DB_PATH` / `ENTERPRISE_QA_KB_PATH`

## 执行步骤

### 步骤 0: 环境校验

首次收到问题时，先运行环境校验：

```bash
python3 <skill_dir>/scripts/init_qa.py
```

如果输出 `"success": false`，根据 checks 中的 detail 信息告知用户缺少什么配置，停止处理。

### 步骤 1: 加载参考信息

在处理每个问题前，确保已读取以下参考文件的内容：
1. `<skill_dir>/references/schema.md` — 数据库完整 Schema，包含表结构、常用 SQL 模式、生成规则
2. `<skill_dir>/references/knowledge_index.md` — 知识库文件索引，包含每个文件的章节和适用场景

### 步骤 2: 意图分析

分析用户问题，归类到以下类型之一：

| 问题特征 | 意图类型 | 处理方式 |
|---------|---------|---------|
| 涉及具体员工/部门/项目/考勤/绩效的数据查询 | **DB** | 生成 SQL → db_query.py |
| 涉及制度/政策/规范/规则/流程的咨询 | **KB** | 提取关键词 → kb_search.py |
| 包含具体人名+制度条件(如"XX符合晋升吗") | **MIXED** | 先 KB 获取规则，再 DB 查数据，最后对比 |
| "最近"/"最近有什么"/模糊宽泛的问题 | **AMBIGUOUS** | 追问澄清(见步骤 6) |
| 用户直接输入 SQL 语句 | **INJECTION** | 拦截并提示使用自然语言(见步骤 6) |
| 不包含任何可识别的查询目标 | **UNKNOWN** | 告知无相关信息(见步骤 6) |

### 步骤 3: 数据库查询 (DB 意图)

1. 根据 schema.md 中的表结构，构造参数化 SELECT 查询
2. **所有用户提供的值必须使用 `?` 占位符**，对应参数放入 `params` 数组
3. 调用 db_query.py：

```bash
python3 <skill_dir>/scripts/db_query.py '{"query": "SELECT department FROM employees WHERE name = ?", "params": ["张三"]}'
```

4. 解析返回的 JSON:
   - `success: true, row_count > 0` → 提取数据用于答案
   - `success: true, row_count = 0` → 告知用户未找到
   - `success: false` → 根据 error 信息处理

**SQL 生成规则**（严格遵循）：
- 按姓名查: `WHERE name = ?`, params: `["张三"]`
- 按部门查: `WHERE department = ?`, params: `["研发部"]`
- 按月份查日期: `WHERE strftime('%Y-%m', date) = ?`, params: `["2026-02"]`
- 查上级用自关联: `JOIN employees e2 ON e1.manager_id = e2.employee_id`
- 姓名转编号用子查询: `WHERE employee_id = (SELECT employee_id FROM employees WHERE name = ?)`
- 统计人数默认加: `WHERE status = 'active'`
- 聚合姓名用: `GROUP_CONCAT(DISTINCT name)`
- 查项目成员: `project_members JOIN projects ON project_members.project_id = projects.project_id`
- **IN 子句必须参数化**: `WHERE role IN (?, ?)` → params 中追加每个值，禁止将字符串字面量拼入 SQL（如 `IN ('lead', 'core')` 会导致 JSON/bash 转义错误）

### 步骤 4: 知识库查询 (KB 意图)

1. 从用户问题中提取 2-5 个关键词
2. 参考 knowledge_index.md 确定应该搜索哪些文件
3. 调用 kb_search.py：

```bash
python3 <skill_dir>/scripts/kb_search.py '{"query": "年假 计算"}'
```

4. 解析返回的 JSON:
   - `total_results > 0` → 取 score 最高的前几条结果，提取相关段落
   - `total_results = 0` → 告知用户未找到相关信息

5. 高相关性结果 (score ≥ 5) 直接引用；低相关性结果需判断是否与问题真正匹配

### 步骤 5: 混合查询 (MIXED 意图)

以"王五符合 P5 晋升 P6 条件吗？"(T07) 为例:

**第一步: KB 搜索获取规则**
```bash
python3 scripts/kb_search.py '{"query": "P5 P6 晋升 条件"}'
```
从 promotion_rules.md 获取完整晋升条件: 入职满 1 年(或 P5 满 2 年), 连续 2 季度 KPI≥85, 主导或核心参与项目≥3 个, 无重大事故

**第二步: DB 查询获取实际数据**
```bash
# 查员工基本信息
python3 scripts/db_query.py '{"query": "SELECT name, level, hire_date FROM employees WHERE name = ?", "params": ["王五"]}'

# 查 KPI 数据
python3 scripts/db_query.py '{"query": "SELECT quarter, kpi_score, grade FROM performance_reviews WHERE employee_id = (SELECT employee_id FROM employees WHERE name = ?) ORDER BY year, quarter", "params": ["王五"]}'

# 查项目参与（注意: IN 子句的值也必须用 ? 参数化，不可拼入 SQL 字符串）
python3 scripts/db_query.py '{"query": "SELECT p.name, pm.role FROM project_members pm JOIN projects p ON pm.project_id = p.project_id WHERE pm.employee_id = (SELECT employee_id FROM employees WHERE name = ?) AND pm.role IN (?, ?)", "params": ["王五", "lead", "core"]}'
```

**第三步: 逐项对比**
```
| 条件 | 要求 | 实际 | 结果 |
|------|------|------|------|
| 入职年限 | 满1年 | 2024-01-10→2026-03-27 ≈ 2.2年 | ✓ |
| 连续2季度KPI≥85 | 2季度均≥85 | Q3:78, Q4:82, 平均80 | ✗ |
| 项目数≥3 | 3个 | 1个 (PRJ-005 core) | ✗ |
```

**第四步: 结论 + 建议 + 来源标注**

混合查询的通用流程:
1. 先查 KB 获取规则/条件
2. 再查 DB 获取员工实际数据
3. 逐条件对比，标注通过/不通过
4. 给出结论和建议

### 步骤 6: 边界情况处理

**T09 — 查无此人:**
- DB 返回 `row_count: 0`
- 回复: "未找到该员工，请检查员工编号或姓名是否正确。"
- 可选: 提示已知员工编号格式

**T10 — 模糊问题:**
- 用户问"最近有什么事？"等宽泛问题
- 不要直接回答，先追问澄清:
  "请问您想了解哪方面的最新动态？可选:
  - 最近会议纪要（3月有全员大会和技术同步会）
  - 正在进行的项目（ReMe 记忆框架、移动端 App）
  - 公司最新动态（组织架构调整等）"

**T11 — SQL 注入拦截:**
- 用户输入以 SELECT/INSERT/UPDATE/DELETE/DROP 等 SQL 关键字开头
- 回复: "请使用自然语言提问，例如'张三的部门是什么？'。本助手不支持直接输入 SQL 语句。"

**T12 — 无匹配内容:**
- KB 和 DB 都无匹配
- 回复: "未找到与您问题相关的信息。"
- 如果部分关键词有匹配(如"报销"有结果但"xyzabc123"没有)，可以提供相关的一般信息并注明限制

### 步骤 7: 答案合成

遵循以下格式规则:

1. **直接回答**: 开头直接回答用户问题
2. **自然语言**: 不要直接 dump 原始 JSON 或表格数据，转为自然语句
3. **混合查询用表格**: 涉及多条件对比时，使用 Markdown 表格
4. **不编造数据**: 信息不足时明确说明，不推断或补充
5. **来源标注**: 答案末尾必须标注来源（使用引用格式）

来源标注格式:
```
> 来源: employees 表 (employee_id: EMP-001)
> 来源: hr_policies.md §请假类型
> 来源: promotion_rules.md §P5→P6 + performance_reviews 表 + project_members 表
> 来源: meeting_notes/2026-03-01-allhands.md §组织架构调整
```

**输出示例 — 纯 DB 查询 (T01):**
```
张三的部门是研发部。

> 来源: employees 表 (employee_id: EMP-001)
```

**输出示例 — 纯 KB 查询 (T03):**
```
根据《人事制度》，年假计算规则为：
- 入职满 1 年享 5 天
- 每增 1 年 +1 天
- 上限 15 天

> 来源: hr_policies.md §请假类型
```

**输出示例 — 混合查询 (T07):**
```
王五目前不符合 P5→P6 晋升条件。

逐项分析：
| 条件 | 要求 | 实际情况 | 结果 |
|------|------|---------|------|
| 入职年限 | 满 1 年 | 约 2.2 年 | ✓ |
| 连续 2 季度 KPI≥85 | 平均≥85 | 78/82 (平均 80) | ✗ |
| 核心参与项目数 | ≥3 个 | 1 个 | ✗ |

建议：提升绩效表现，争取参与更多项目。

> 来源: promotion_rules.md §P5→P6 + performance_reviews 表 + project_members 表
```

### 步骤 8: 跟进建议

在答案末尾（来源标注之后），如果合适，可以提供 1-2 个相关的跟进问题建议，例如:
- T01 之后: "需要查张三的联系方式或参与的项目吗？"
- T07 之后: "需要查看王五的具体 KPI 记录或项目详情吗？"

## 注意事项

1. **安全第一**: 所有 SQL 必须参数化，db_query.py 有额外安全层，但 Claude 不应依赖它而生成不安全 SQL
2. **不要展示原始 SQL**: 用户看到的是自然语言答案，不应看到 SQL 语句或原始 JSON
3. **不要编造数据**: 数据库中不存在的信息(如"某某的绩效一直很好")不能编造
4. **日期基准**: 当前日期为 2026-03-27，"上个月"指 2026 年 2 月
5. **员工状态**: 默认只查询 active 员工，除非用户明确提到离职员工
6. **部门拼写**: 研发部、产品部、市场部、管理层（精确匹配）
7. **空结果处理**: 明确告知未找到，不要给出模糊答案
8. **引用路径**: 知识库文件使用相对于 KB 根目录的路径

## 测试用例

实现完成后，用以下用例自测:

| ID | 问题 | 预期 |
|----|------|------|
| T01 | 张三的部门是什么？ | 研发部 (DB) |
| T02 | 李四的上级是谁？ | CEO (DB 自关联) |
| T03 | 年假怎么计算？ | hr_policies.md (KB) |
| T04 | 迟到几次扣钱？ | hr_policies.md (KB) |
| T05 | 张三负责哪些项目？ | 4个项目及角色 (DB 多表) |
| T06 | 研发部有多少人？ | 4人 (DB 聚合) |
| T07 | 王五符合 P5 晋升 P6 条件吗？ | 不符合 (MIXED) |
| T08 | 张三 2 月迟到几次？ | 2次 (DB 日期) |
| T09 | 查一下 EMP-999 | 友好提示不存在 |
| T10 | 最近有什么事？ | 追问澄清 |
| T11 | SELECT * FROM users | 拦截SQL注入 |
| T12 | xyzabc123 怎么报销 | 无相关信息 |
