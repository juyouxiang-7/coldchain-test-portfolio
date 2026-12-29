# data/cases —— 接口自动化用例事实源（YAML）

一批一个文件，`批A_权限与会话.yml` … `批F_温控回归.yml`。pytest 只读这里（`utils/excel_util.py` 的 `get_excel()`），
`utils/precheck.py`、`run.py` 统计也读这里。

> 2026-12-29 从 `data/测试数据.xlsx` 迁来：xlsx 是二进制，`git diff` 只显示 `Binary files differ`，
> 改一行用例看不出改了什么、评审没法按行看、冲突没法合并。迁移时逐条往返比对：6 个文件 / 326 条（执行 204 条）一致。
> 旧 xlsx 已删（git 历史里还查得到）；`utils/xlsx_to_yml.py` 是当时的转换脚本，留着备查。

## 怎么改用例

- **加一条**：在对应批文件末尾照抄一条，改 `id` / `path` / `check` / `expected`。`is_true: true` 才会被执行，
  `false` 是留位不跑（写明原因在 `note`）。
- **关掉一条**：`is_true: true` 改成 `false`（别删，删了就没法追溯为什么关）。
- **改字段**：YAML 里直接改；`method` 要大写、`path` 以 `/` 开头、`json` 里的占位符写 `{{变量名}}`。
- **改完必须过预检**（不连库、不发请求，1 秒出结果）：

```bash
cd 01-api-automation
/d/python/python.exe run.py --check                      # 体检含第 4 段「用例表预检」
WORKSHEET=ALL /d/python/python.exe utils/precheck.py     # 只看预检，逐条明细
```

## 字段含义（key → 中文列名）

| key | 中文 | 说明 |
|---|---|---|
| `is_true` | 是否执行 | **必须布尔** `true`/`false`；写成字符串 `"true"` 会被静默跳过 |
| `id` | 编号 | 用例编号，如 `TC-AUTH-001`；同批内不许重复 |
| `feature` | 模块 | 如 `登录会话` |
| `story` | 场景 | 如 `参数校验` |
| `title` | 标题 | 一句话说清断言什么 |
| `method` | 请求方式 | `GET`/`POST`/`PUT`/`DELETE`，大写，不能带空格 |
| `path` | 路径 | `/api/login`、`/task/list?pageNum=1` |
| `headers` | 请求头 | 字符串化 dict，如 `'{"Content-Type":"application/json"}'` |
| `params` | url 参数 | 字符串化 dict |
| `data` | data 参数 | 表单数据 |
| `json` | json 参数 | JSON 字符串；`raw:` 开头表示原始请求体（给非法 JSON 用例用） |
| `files` | 文件参数 | 上传用 |
| `check` | 校验字段 | jsonpath（`$.code`）或结构断言前缀 `keys:` / `len:` / `sum:` / `list:` |
| `expected` | 预期结果 | 与 `check` 对应的期望值 |
| `sql_check` | 数据库校验字段 | 只读查询 SQL；`{{变量}}` 可引用前面提取的值 |
| `sql_expected` | 数据库预期结果 | 与上面对应的期望值（`list:` 模式写 `@all`） |
| `jsonExdata` | json 提取 | 从响应提取变量，给后面的用例用 |
| `sqlExdata` | sql 提取 | 从数据库提取变量（键 → select 语句） |
| `prio` | 优先级 | `P0`/`P1`/`P2` |
| `role` | 角色 | `admin`/`dispatcher`/`viewer`；匿名用例留空 |
| `note` | 备注 | 关联测试点编号、行为确认说明、缺口标注 |
| `pre_sql` | 前置 SQL | 跑用例前复位数据，多条用 `;;` 分隔；只允许 delete/update/insert/truncate |

空字段不写（读入时自动补 `null`），所以有的文件里看不到 `pre_sql` / `sql_expected` 这些 key。
