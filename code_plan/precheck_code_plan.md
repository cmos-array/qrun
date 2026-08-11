# TOML 回归配置预检执行计划

## 1. 目标与范围

使用 Python 实现一个命令行预检程序。在执行后续回归流程之前，程序必须依次完成环境变量检查和 TOML 语法检查；任一检查失败时，立即在 terminal 输出明确错误并以非零状态码终止，不再执行后续步骤。

本阶段只负责以下内容：

1. 检查 `PROJ_PATH`、`WORK_PATH`、`HDL_TOP_PATH`、`HVL_TOP_PATH`、`UVM_HOME`、`VERDI_HOME`、`NOVAS_HOME`。
2. 递归扫描 `$HVL_TOP_PATH/regress/` 下的全部 `*.toml` 文件。
3. 使用 Python 标准库解析每个 TOML 文件，确认其符合 TOML 语法规范。

## 2. 实现方案

### 2.1 程序入口

- 新增一个 Python 命令行入口脚本，所有检查由 `main()` 统一调度。
- 使用 `if __name__ == "__main__": sys.exit(main())` 保证退出码能够返回给 shell、CI 或回归调度脚本。
- 仅使用 Python 3.11 及以上版本的标准库：`os`、`sys`、`pathlib`、`tomllib`；不引入第三方依赖。

### 2.2 环境变量检查

- 将 7 个必需变量集中定义为不可变列表，避免散落在业务代码中。
- 通过 `os.environ.get(name)` 读取变量。
- 变量不存在、值为空或仅包含空白字符时，均判定为缺失。
- 一次性收集所有缺失项，并向 `stderr` 输出，例如：

```text
ERROR: missing required environment variables: UVM_HOME, VERDI_HOME
```

- 检查失败时立即返回退出码 `2`，不得开始目录扫描。
- 检查成功后，使用 `HVL_TOP_PATH` 的原始值构造扫描路径；不修改当前工作目录，也不依赖程序从何处启动。

### 2.3 扫描目录检查

- 使用 `pathlib.Path(os.environ["HVL_TOP_PATH"]) / "regress"` 构造目标目录。
- 目标不存在或不是目录时，向 `stderr` 输出包含绝对路径的错误并返回退出码 `3`。
- 使用 `Path.rglob("*.toml")` 递归查找文件，并按路径排序，以保证每次检查顺序和报错顺序稳定。
- 若目录中没有任何 `*.toml`，按配置缺失处理：输出错误并返回退出码 `3`，避免无配置时出现误报成功。

### 2.4 TOML 语法检查

- 逐个以二进制模式打开文件，并调用 `tomllib.load()`；该方式直接使用 Python 标准库实现的 TOML 解析器，而不是通过正则表达式或字符串规则自行判断语法。
- 捕获 `tomllib.TOMLDecodeError`，错误信息必须包含：
  - TOML 文件完整路径；
  - 解析器提供的行号、列号和错误原因；
  - 明确的 `ERROR` 前缀。
- 捕获 `OSError`，将权限不足、文件消失或读取失败同样视为预检失败，并报告文件路径和系统错误。
- 为便于一次修复全部配置，扫描过程中收集所有无效文件；扫描结束后，只要存在任一错误，就返回退出码 `4`。
- 所有文件均解析成功时，在 `stdout` 输出检查文件数量和扫描目录，并返回退出码 `0`。
- 本阶段只验证 TOML 语法，不把 `${VERDI_HOME}`、`${UVM_HOME}` 等字符串当作环境变量展开，也不校验表名、字段名或字段类型等项目级语义规则。

## 3. 建议代码结构

```text
REQUIRED_ENV_VARS
  -> validate_environment()
  -> discover_toml_files(regress_dir)
  -> validate_toml_files(paths)
  -> main()
```

- `validate_environment()`：返回已验证的环境变量映射，失败时抛出程序内部的预检异常或返回错误结果。
- `discover_toml_files()`：检查目录并返回排序后的 TOML 路径列表。
- `validate_toml_files()`：解析全部文件并返回结构化错误列表。
- `main()`：负责阶段顺序、terminal 输出以及最终退出码，不在辅助函数中调用 `sys.exit()`。

## 4. 执行顺序

1. 启动 Python 程序。
2. 检查 7 个必需环境变量；失败则报错并终止。
3. 定位 `$HVL_TOP_PATH/regress/`；目录无效则报错并终止。
4. 递归获取并排序全部 `*.toml` 文件；未发现文件则报错并终止。
5. 使用 `tomllib` 依次解析全部文件。
6. 汇总并输出所有语法或读取错误；存在错误则终止。
7. 输出成功摘要并以状态码 `0` 结束，允许后续回归流程继续。

## 5. 验证计划

使用临时目录和隔离后的环境变量编写自动化测试，至少覆盖：

1. 7 个环境变量全部存在，且一个合法 TOML 文件能够通过，退出码为 `0`。
2. 单个环境变量缺失、空字符串和纯空白三种情况均失败，退出码为 `2`，且错误发送到 `stderr`。
3. 多个环境变量同时缺失时，一次报出全部缺失变量。
4. `regress` 目录不存在或不是目录时失败，退出码为 `3`。
5. `regress` 目录为空或只有非 TOML 文件时失败，退出码为 `3`。
6. TOML 位于多级子目录时仍能被发现并验证。
7. TOML 存在非法键值、未闭合字符串或错误数组语法时失败，退出码为 `4`，报错包含文件名和解析位置。
8. 多个 TOML 文件同时无效时，terminal 输出全部错误。
9. 文件无法读取时失败，退出码为 `4`。
10. TOML 字符串中包含 `${UVM_HOME}` 等占位文本时保持原样并正常通过语法检查。

## 6. 完成标准

- 程序由 Python 实现，运行时无需额外安装包。
- 缺少任一必需环境变量时，不访问回归配置目录。
- `$HVL_TOP_PATH/regress/` 下每个 `*.toml` 都经过标准 TOML 解析器验证。
- 所有失败均在 terminal 中可见，并通过非零退出码阻止后续执行。
- 成功时退出码为 `0`，输出中包含已检查的 TOML 文件总数。

## 7. 与 Makefile 生成入口的集成约束

- `sim_flow/qrun.py` 启动后必须先使用当前 Python 解释器以子进程方式运行本文件对应的 `sim_flow/precheck.py`，不能仅通过 import 绕过脚本入口。
- `precheck.py` 的定位以 `qrun.py` 自身路径为基准，不能依赖调用者的当前工作目录。
- precheck 返回非零值时，`qrun.py` 原样返回该退出码，不解析 `-sl`、`-sm`、`-ci` 所指配置，也不创建本次 `$WORK_PATH` 时间戳目录。
- `-s` 展示模式同样受 precheck 门禁约束，确保展示内容建立在环境变量完整且全部 TOML 语法有效的前提上；预检通过后只展示配置，不创建目录或生成 Makefile 等文件。
- precheck 只承担环境、目录和 TOML 语法检查；引用目标、表名、字段 schema、`extends`、seed/count 及输出路径检查由后续生成器负责，职责不可重复或混淆。
- 完整生成方案见 `code_plan/vcs_makefile_codegen_plan.md`。
