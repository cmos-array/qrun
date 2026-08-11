# VCS 编译仿真 Makefile 代码生成方案

## 1. 目标与边界

使用 Python 3.11 及以上版本实现一个命令行工具，读取 `$HVL_TOP_PATH/regress/` 下的 TOML 配置，在所有配置、引用和继承关系通过检查后，生成 VCS 编译、elaboration 和仿真所需文件。

本方案只负责配置解析、检查和文件生成，不直接执行 `vlogan`、`vcs`、`simv` 或 `bsub`。生成后的 Makefile 和提交脚本负责实际任务执行。

仓库中的参考来源如下：

- 配置参考：`src/config/regress/`
- 生成物参考：实际目录为 `src/mk/demo_sanity/`
- 需求中写到的 `src/config/mk` 当前不存在，实现与测试应以实际的 `src/mk/demo_sanity/` 为准
- 预检说明：`code_plan/precheck_code_plan.md`

参考产物只能用于确认 Makefile 结构，若其行为与本需求冲突，以本需求为准。例如 demo 的 case 配置 seed 为 `123456`，旧参考 `sim.mk` 使用了随机 seed；新工具必须使用配置 seed，除非命令行 `-seed` 覆盖它。

## 2. 建议目录与模块

```text
sim_flow/
├── precheck.py                 # 已有，所有命令的第一道门禁
├── qrun.py                     # 命令行入口及流程编排
├── errors.py                   # 业务异常和退出码
├── config_loader.py            # TOML 加载、引用拆分、配置缓存
├── inheritance.py              # extends 解析、循环检测和合并
├── config_model.py             # dataclass 模型、类型与字段校验
├── validator.py                # 依赖图和生成前完整校验
├── generator.py                # 输出目录、seed 展开、原子写入
├── renderers.py                # Jinja2 上下文/渲染及 sim.do、csh 渲染
├── templates/                  # Jinja2 Makefile 模板
│   ├── com.mk.j2               # HDL/HVL 共用编译模板
│   ├── elab.mk.j2
│   └── sim.mk.j2
└── tests/
    ├── test_cli.py
    ├── test_config_loader.py
    ├── test_inheritance.py
    ├── test_validator.py
    ├── test_renderers.py
    └── test_end_to_end.py
```

TOML 使用标准库 `tomllib`，测试使用 `unittest`。所有 `*.mk` 必须使用 Jinja2 模板生成，不得在 Python 中通过字符串拼接或固定片段组装 Makefile；Jinja2 作为项目运行依赖显式声明并固定兼容版本范围。`sim.do` 和 csh 可继续由专用纯函数渲染。

## 3. 命令行接口

### 3.1 正常生成

```bash
python ./sim_flow/qrun.py -sl demo -sm demo_sanity -ci demo_smoke_test
python ./sim_flow/qrun.py -sl demo -sm demo_sanity -ci demo_smoke_test -seed 987654
```

参数定义：

| 参数 | 含义 | 规则 |
| --- | --- | --- |
| `-sl`, `--summary-list` | summary list 名称 | 映射到 `$HVL_TOP_PATH/regress/summary_list/<值>.toml` |
| `-sm`, `--summary-mode` | summary TOML 内的模式表名 | 必须是 `-sl` 文件中的表 |
| `-ci`, `--case-id` | test list TOML 内的 case 表名 | 这里的“编号”按字符串表名处理，不按显示序号处理 |
| `-seed`, `--seed` | 仿真 seed | 可选，必须为 `1..2147483647` 的整数，优先级高于 case TOML 的 `seed` |
| `-s`, `--show` | 显示 summary、mode 和 case | 可由 `-sl`、`-sm` 逐级缩小展示范围；纯查询，不生成任何文件 |

正常生成时 `-sl`、`-sm`、`-ci` 必填。展示时 `-s` 可以和 `-sl`、`-sm` 组合，但 `-sm` 依赖 `-sl`；`-s` 仍与 `-ci`、`-seed` 互斥，因为展示不选择单个 case，也不生成仿真 seed。只要出现 `-s`，程序就不得创建 `$WORK_PATH` 下的时间戳目录，不得生成 Makefile、`sim.do`、csh 或任何临时输出文件。

所有会参与文件名拼接的参数都要拒绝 `/`、`\`、NUL、`.`、`..` 和空白值，防止路径穿越。summary 名可以由工具自动补 `.toml`，但命令行帮助和示例统一要求传 stem，例如 `demo`。

### 3.2 `-s` 展示规则

展示顺序固定为：summary 文件名、summary mode 表名、引用的 test list、case id、`test_case`。所有层级按名称升序排序。筛选规则如下：

| 命令形式 | 展示范围 |
| --- | --- |
| `-s` | 显示全部 summary list，以及每个 mode 引用的全部 case |
| `-s -sl demo` | 只显示 `demo.toml` 内的全部 mode 及其 case |
| `-s -sl demo -sm demo_sanity` | 只显示 `demo_sanity` 引用的 test list 内部 case |

`-s -sm demo_sanity` 因缺少 `-sl` 而报 CLI 用法错误；指定的 summary 文件或 mode 不存在时也应明确报错。

```text
demo
  demo_sanity -> test_list: demo_sanity
    demo_smoke_test -> test_case: tc_base
```

对每个展示分组应用同一截断函数：

- 条目数不超过 20：全部显示
- 条目数超过 20：显示前 10 条和后 10 条
- 中间输出 `... omitted N item(s) ...`

summary 文件、mode 和每个 test list 的 case 分别计数，不能用一个全局计数把后面的 summary 全部截掉。`-s` 也必须先运行 precheck，并解析继承后的有效配置；任一展示范围内的引用损坏时返回错误，不输出可能误导用户的半份清单。带 `-sl` 或 `-sm` 时只检查和展示筛选范围内的语义依赖，但 precheck 仍会检查整个 regress 目录的 TOML 语法。

## 4. 固定执行顺序

`qrun.py` 的 `main()` 严格按以下顺序执行：

1. 使用 `Path(__file__).resolve().parent / "precheck.py"` 定位预检脚本。
2. 使用 `subprocess.run([sys.executable, precheck_path])` 运行预检，不能只 import 其中函数来代替“运行文件”。
3. 若 precheck 返回非零值，原样返回其退出码，且不解析业务配置、不创建 `$WORK_PATH` 子目录。
4. 解析 CLI。若指定 `--show`，根据是否同时提供 `-sl`、`-sm` 确定展示范围，加载、校验并打印相应 summary/mode/case 后立即返回 `0`，不得调用 renderer、不得计算时间戳、不得创建目录或写入文件。
5. 正常生成时定位并加载 `summary_list/<sl>.toml`。
6. 解析该文件全部表的 `extends`，再检查 `<sm>` 是否存在。
7. 读取 mode 指定的 test list，并解析该文件全部表的继承关系。
8. 检查 `<ci>` 是否存在，校验选中 case 的字段。
9. 解析并校验 mode、case 引用的全部策略文件、表和检查规则文件。
10. 建立规范化配置模型，计算本次全部 seed 规格，包括显式数字 seed 或 VCS 自动随机模式。
11. 在内存中渲染所有目标文件并进行渲染结果自检。
12. 仅在以上步骤全部成功后计算时间戳、创建输出目录并原子写入。
13. 输出生成目录、模式、case、seed 模式和文件清单，返回 `0`。

时间戳必须在检查完成后获取，避免失败流程留下“看似存在的一次运行”。

## 5. TOML 引用规则

### 5.1 summary list

`$HVL_TOP_PATH/regress/summary_list/<sl>.toml` 中每个顶层表表示一个 summary mode。继承解析后字段如下：

| 字段 | 类型 | 必填 | 目标 |
| --- | --- | --- | --- |
| `test_list` | 非空字符串 | 是 | `regress/test_list/<值>.toml` |
| `com_grp_opts` | `文件::表` 字符串 | 是 | `regress/build/<文件>.toml` 的编译策略表 |
| `elab_grp_opts` | `文件::表` 字符串 | 是 | `regress/build/<文件>.toml` 的 elab 策略表 |
| `job_grp_opts` | `文件::表` 字符串 | 是 | `regress/preparation/<文件>.toml` 的 bsub 策略表 |
| `cov_grp_opts` | `文件::表` 字符串 | 否 | `regress/build/<文件>.toml` 的覆盖率策略表；缺省时关闭本次覆盖率参数生成 |

`文件::表` 必须恰好拆出两个非空部分。文件部分若没有 `.toml` 后缀则自动补齐。例如 `demo.com::DEFAULT` 映射为 `regress/build/demo.com.toml` 中的 `[DEFAULT]`。

### 5.2 test list

`$HVL_TOP_PATH/regress/test_list/<test_list>.toml` 中每个顶层表表示一个 case。继承解析后字段如下：

| 字段 | 类型 | 必填 | 规则 |
| --- | --- | --- | --- |
| `test_case` | 非空字符串 | 是 | 写入 `+UVM_TESTNAME=<test_case>` |
| `wav_opts` | 非空字符串 | 是 | 映射到 `regress/run/<值>.toml` |
| `sim_grp_opts` | `文件::表` 字符串 | 是 | 映射到 `regress/run/<文件>.toml` 的仿真策略表 |
| `sim_opts` | 字符串或字符串数组 | 否 | 追加在策略表的 `sim_opts` 后 |
| `count` | 正整数 | 否 | 默认 `1` |
| `seed` | 正整数 | 否 | CLI 未提供 `-seed` 时使用 |

case id 是 TOML 表名和输出目录名，`test_case` 是传给 UVM 的类名，两者不能混用。demo 中前者为 `demo_smoke_test`，后者为 `tc_base`。

### 5.3 策略表字段

首版支持参考配置中已经出现或注释声明的字段：

- compile：`pre_hdl_com_opts`、`pre_hvl_com_opts`、`hdl_com_opts`、`hvl_com_opts`、`post_hdl_com_opts`、`post_hvl_com_opts`
- elab：`pre_elab_opts`、`elab_opts`、`post_elab_opts`、`top`
- job：`job_opts`
- coverage：`cov_opts`、`cov_hier`
- simulation：`pre_sim_opts`、`sim_opts`、`post_sim_opts`、`sim_verb`
- waveform：`dump_opts`

option 字段接受字符串或字符串数组，并在模型层统一规范化为 `tuple[str, ...]`。`top` 接受非空字符串或字符串数组，规范化为 top 列表。`job_opts` 和 `dump_opts` 可使用 TOML 多行字符串，保留行顺序。

compile 策略中的 `hdl_com_opts` 和 `hvl_com_opts` 均允许缺省，且互不依赖。继承解析后未得到 `hdl_com_opts` 时，不生成 `hdl_top_lib.com.mk`；未得到 `hvl_com_opts` 时，不生成 `hvl_top_lib.com.mk`。两个字段均缺省时，两份编译 Makefile 均不生成。对应语言的 pre/post 字段不能单独触发编译 Makefile 生成。

未知字段默认报错并给出“文件、表、字段”三段定位，防止拼写错误被静默忽略。如后续要兼容新字段，应先扩展 schema 和对应 renderer，不能只放开未知字段。

## 6. `extends` 继承方案

### 6.1 解析范围

任何上述 TOML 的顶层表都可包含 `extends = "BASE_NAME"`。继承只能引用同一个 TOML 文件中的另一个顶层表，不跨文件搜索。

解析器对文件中的所有表执行 DFS，而不只解析当前选中的表，从而保证参与文件内部的全部继承关系在生成前有效。需要检测：

- 父表不存在
- `extends` 不是非空字符串
- 表继承自身
- 多级循环，例如 `A -> B -> C -> A`
- `extends` 递归深度超过 10 层
- 父表或子表不是键值映射
- 同名字段出现不可合并的类型冲突

错误必须打印完整继承链，例如：

```text
ERROR: inheritance cycle in .../demo.sim.toml: A -> B -> C -> A
```

继承深度按 `extends` 跳转次数计算：无 `extends` 的基础表深度为 `0`，直接继承基础表的子表深度为 `1`，最大允许深度为 `10`。解析器准备进入第 `11` 次跳转时立即报错并结束运行，错误中必须包含 TOML 绝对路径、起始表名、当前深度和完整继承链，例如：

```text
ERROR: inheritance depth exceeds 10 in .../demo.sim.toml: A -> B -> C -> ... -> L
```

深度超限属于配置错误，退出码为 `65`。正常生成和 `-s` 展示都执行此检查；超限时立即结束运行，不得继续解析或渲染，也不得创建本次 `$WORK_PATH` 时间戳目录。

### 6.2 合并顺序

采用“父在前、子在后”的递归合并，最终配置中移除 `extends`：

1. 子表没有该字段：继承父值。
2. option 类字段双方均为字符串或字符串数组：先规范化为列表，再执行 `parent + child`。
3. `job_opts`、`dump_opts` 双方均为字符串：以换行连接父内容和子内容。
4. `top` 双方存在：规范化为列表后执行 `parent + child`。
5. 单值标识或控制字段，如 `test_list`、各 `*_grp_opts`、`wav_opts`、`test_case`、`count`、`seed`、`sim_verb`：子值覆盖父值。
6. 类型不符合该字段 schema：报错，不做隐式字符串化。

这一规则使参数类键值满足“子键值添加至父键值后方”，同时避免把 `seed=100` 和 `seed=200` 错误地算成 `300`。解析结果必须深拷贝或使用不可变结构，不能修改 `tomllib` 返回的原始字典。

### 6.3 算法

使用三色 DFS 和 memo：

```text
UNVISITED -> VISITING -> RESOLVED
```

访问 `VISITING` 表表示存在循环；访问 `RESOLVED` 表直接复用缓存。DFS 参数同时携带当前继承链，递归前先检查下一层深度是否超过 `10`。单个文件的时间复杂度为 `O(表数 + 字段数)`。

## 7. 生成前完整校验

正常生成时至少检查以下依赖图：

```text
summary_list/<sl>.toml::<sm>
├── test_list/<test_list>.toml::<ci>
│   ├── run/<wav_opts>.toml
│   └── run/<sim file>.toml::<sim table>
├── build/<com file>.toml::<com table>
├── build/<elab file>.toml::<elab table>
├── preparation/<job file>.toml::<job table>
├── [配置 cov_grp_opts 时] build/<cov file>.toml::<cov table>
├── [生成任一编译 Makefile 时] build/default.com.chk.toml
├── build/default.elab.chk.toml
└── build/default.sim.chk.toml
```

可选引用只在字段存在时加入依赖图并执行引用、继承和语义检查；字段缺省不构成配置错误。`cov_grp_opts` 一旦出现，其引用格式、目标文件、目标表和 coverage schema 仍必须完整通过检查。

检查分为五层：

1. precheck 已完成环境变量、regress 目录和全量 TOML 语法检查。
2. 选择检查：summary 文件、mode、test list 和 case id 存在。
3. 引用检查：引用格式合法、目标文件是普通可读文件、目标表存在。
4. 语义检查：必填字段、字段类型、值域、未知字段和 `extends` 全部合法。
5. 输出检查：`WORK_PATH` 存在且是可写目录，计划输出路径位于解析后的 `WORK_PATH` 内，目标文件名不冲突。

“所有涉及文件”指配置字段实际引用的 TOML、当前产物需要的默认 log-check TOML 和全部 Jinja2 Makefile 模板。`sim_opts` 内的 `-file`、`-P` 等自由格式 VCS 参数不适合由字符串扫描可靠识别，因此不把其中的路径猜测为配置引用；这些路径由 VCS 执行时检查。`${UVM_HOME}` 等占位符保留给 Make/shell 展开，不在 Python 中提前替换。

任何失败均须发生在创建本次时间戳目录之前。错误输出到 `stderr`，同时带绝对路径、表名、字段名和原因。

## 8. seed 与 count

当 `count == 1` 时，seed 选择优先级为：

```text
命令行 -seed > case 表 seed > VCS 自动随机种子
```

规则如下：

- `count` 默认值为 `1`。
- `count == 1` 且 CLI 和 case TOML 均未提供 seed 时，Python 不生成随机整数，`sim.mk` 使用 VCS 的 `+ntb_random_seed_automatic` 参数，由 VCS 在仿真启动时选择随机 seed。
- `count == 1` 且存在 CLI 或 case seed 时，按上述优先级使用显式数字 seed，并生成 `+ntb_random_seed=<seed>`。
- `count > 1` 与显式 seed 互斥。此时无论 CLI `-seed` 或 case TOML `seed` 是否存在，均忽略其值，强制对每个 run 使用 `+ntb_random_seed_automatic`。
- `count > 1` 且 CLI 或 case TOML 确实提供了 seed 时，应向 `stderr` 输出一次 `WARNING`，说明显式 seed 已因多次回归而被忽略，但该提示不导致非零退出码；原本没有 seed 时无需警告。
- `count > 1` 时创建编号 `0..count-1` 的独立 run 目录，每个目录各自生成 `sim.mk`、`sim.do` 和 `sim.csh`，日志、波形和覆盖率路径均指向自己的目录。

该约定保证单次运行可由显式 seed 复现，同时保证 `count > 1` 真正执行多次 VCS 随机回归。自动模式不能在仿真启动前获知 VCS 最终选择的数字 seed，因此目录使用 `randseed` 标识，而不伪造一个由 Python 生成的数字。

## 9. 输出目录与事务性写入

时间戳格式与现有参考风格一致：`YYYY_MM_DD__HH_MM_SS`。

```text
$WORK_PATH/
└── <summary_list>_<YYYY_MM_DD__HH_MM_SS>/
    └── <summary_mode>/
        ├── elab.mk
        ├── [存在 hvl_com_opts 时] hvl_top_lib.com.mk
        ├── [存在 hdl_com_opts 时] hdl_top_lib.com.mk
        ├── synopsys_sim.setup
        ├── [生成 HDL 编译 Makefile 时] hdl_com.csh
        ├── [生成 HVL 编译 Makefile 时] hvl_com.csh
        ├── elab.csh
        └── <case_id>_<seed_token>[_<count_token>]/
            ├── sim.mk
            ├── sim.do
            └── sim.csh
```

编译 Makefile 是条件产物，不能为了维持固定文件数量而生成空壳文件；对应的 `hdl_com.csh` 或 `hvl_com.csh` 也随 Makefile 一起省略，避免提交脚本引用不存在的文件。其余 `*.csh` 用于实际消费 `job_grp_opts`，结构对应 `src/mk/demo_sanity/` 中现有的提交脚本。若产品最终不允许额外的 csh 文件，也可把同一 bsub 命令改为 Makefile 的 `submit` target；两种方式只能选一种，首版建议保留与参考一致的 csh 脚本。

目录中的“case 名称”明确使用 `case_id`。目录命名规则为：

```text
count == 1: <case_id>_<seed_token>
count > 1 : <case_id>_<seed_token>_<count_token>
```

其中 `count_token` 是从 `0` 到 `count-1` 的十进制整数，不补零。显式 seed 直接作为 `seed_token`：

```text
$WORK_PATH/demo_2026_08_10__14_27_29/demo_sanity/demo_smoke_test_123456/
```

`count == 1` 且没有任何显式 seed 时使用 `randseed`：

```text
$WORK_PATH/demo_2026_08_10__14_27_29/demo_sanity/demo_smoke_test_randseed/
```

当 `count > 1` 时，`seed_token` 固定为 `randseed`，`count_token` 依次取 `0..count-1`，因此最后一级目录为：

```text
<case_id>_randseed_0/
<case_id>_randseed_1/
...
<case_id>_randseed_<count-1>/
```

每个 count token 目录都是独立仿真目录，并拥有独立的 `sim.mk`。CLI 或 TOML 中即使存在 seed，也不改变 `seed_token=randseed` 或 VCS 随机参数；实际数字 seed 由对应目录的 `sim.log` 记录。

同一秒发生同名生成时，不覆盖旧目录，而是报错并提示重试。所有文件先在目标目录同级的临时目录写入、flush 后再整体 rename；失败时清理已确认位于临时根目录内的临时内容，不能留下半套 Makefile。

## 10. 各文件渲染职责

### 10.1 `hdl_top_lib.com.mk`

仅当继承解析后的 compile 策略包含 `hdl_com_opts` 时，使用 `com.mk.j2` 生成该文件；缺省时不得生成空文件或占位 target。

- `pre_hdl_com_opts` 渲染为前置 phony target，空配置时使用 `@true`
- `hdl_com_opts` 按“父在前、子在后”逐条渲染为 `com_opts += ...`
- 固定追加 HDL compile log 和 `-work hdl_top_lib`
- 使用 `vlogan ${com_opts}`
- `post_hdl_com_opts` 渲染为后置 target
- 使用 `default.com.chk.toml` 生成 compile log-check target
- `run` 依赖前置、compile、后置、check 四个 target

### 10.2 `hvl_top_lib.com.mk`

仅当继承解析后的 compile 策略包含 `hvl_com_opts` 时，使用同一个 `com.mk.j2` 生成该文件；缺省时不得生成空文件或占位 target。其结构与 HDL Makefile 相同，但消费 `pre_hvl_com_opts`、`hvl_com_opts`、`post_hvl_com_opts`，work library 为 `hvl_top_lib`，日志名为 `hvl_top_lib.com.log`。

### 10.3 `synopsys_sim.setup`

固定生成：

```text
WORK > DEFAULT
DEFAULT: ./work
HDL_TOP_LIB: ./hdl_top_lib
HVL_TOP_LIB: ./hvl_top_lib
```

### 10.4 `elab.mk`

- 将 `pre_elab_opts` 和 `post_elab_opts` 渲染为 phony targets
- 将策略表 `elab_opts` 逐条写入 `elab_opts += ...`
- 每个 top 写为一条 `elab_opts += -top <top>`
- 固定添加 `-l <mode_dir>/elab.log` 和 `-o <mode_dir>/simv`
- 配置 `cov_grp_opts` 时，将 `cov_opts`、`cov_hier` 以及 mode 级 coverage log/vdb 路径写入 `cov_opts`，并执行 `vcs ${elab_opts} ${cov_opts}`
- 未配置 `cov_grp_opts` 时，不生成 `cov_opts` 赋值或 coverage log/vdb 参数，并执行 `vcs ${elab_opts}`
- 使用 `default.elab.chk.toml` 生成 log-check target

### 10.5 `sim.mk`

- 生成 `run_verdi`、`pre_sim_opts`、`sim`、`post_sim_opts`、`sim_chk`、`run` targets
- sim 参数顺序固定为：继承后的策略 `sim_opts`、case `sim_opts`、`-ucli -i <sim.do>`、seed 参数、`+UVM_TESTNAME=<test_case>`、`-l <sim.log>`
- `count == 1` 时，显式 seed 的参数为 `+ntb_random_seed=<seed>`；CLI 和 case 均无 seed 时使用 `+ntb_random_seed_automatic`
- `count > 1` 时，每个编号目录的 `sim.mk` 都只使用 `+ntb_random_seed_automatic`，不得出现 CLI 或 TOML 的数字 seed
- 配置 `cov_grp_opts` 时，覆盖率参数来自 summary mode 的 coverage 策略，路径定位在本 case+seed 目录；`-cm_test` 使用 case id，保证回归合并时名称稳定
- 未配置 `cov_grp_opts` 时，`sim.mk` 不得生成 `cov_opts` 变量、赋值、引用、`-cm_test` 或任何 coverage log/vdb 参数
- 仿真可执行文件使用 `<mode_dir>/simv`
- 使用 `default.sim.chk.toml` 生成 log-check target
- `run_verdi` 中 fsdb 和 simv 路径必须指向本次绝对输出路径

### 10.6 `sim.do`

使用 `wav_opts` 所指 TOML 表解析、继承后的 `dump_opts` 原样生成。写入时统一使用 LF，文件末尾保证一个换行。若 `dump_opts` 为空则在生成前报错。

### 10.7 提交脚本

将 `job_opts` 多行字符串拆成非空行并用单个空格连接，再追加 `make -f <绝对路径> run`。脚本使用 `#!/usr/bin/env csh`，Makefile 路径使用安全 shell 引号，并设置用户可执行位，不使用宽泛的 `chmod 777`。

## 11. 渲染安全与确定性

- Makefile recipe 必须以真实 tab 开头，不能用空格模拟。
- `com.mk.j2`、`elab.mk.j2` 和 `sim.mk.j2` 由 Jinja2 `Environment` 加载；启用 `StrictUndefined`，并显式设置换行和末尾换行行为，模板变量缺失必须在写目录前报错。
- Jinja2 模板只负责展示逻辑；是否生成编译 Makefile、是否启用 coverage 等业务分支由规范化模型和生成计划决定，再以显式布尔值和已规范化参数传入模板。
- option 数组一项生成一行 `变量 += 值`，保留 TOML 顺序。
- shell 命令片段属于受信任的项目配置，保持原意，但路径和由 CLI 产生的值必须使用 shell 引号。
- 所有普通文本使用 UTF-8、LF 和末尾换行。
- 渲染器只接收已经校验的 dataclass，不能在模板阶段继续猜类型或回退默认值。
- 时间和环境映射都通过参数注入，保证测试可重复；自动 seed 测试检查 VCS 参数，不 mock Python 随机数。
- 写文件前检查渲染文本中不存在 NUL，必需 target、VCS 命令和正确的 seed 参数均存在。

建议核心模型：

```python
@dataclass(frozen=True)
class RunRequest:
    summary_list: str
    summary_mode: str
    case_id: str
    cli_seed: int | None

@dataclass(frozen=True)
class ResolvedCase:
    case_id: str
    test_case: str
    sim_opts: tuple[str, ...]
    count: int
    configured_seed: int | None

@dataclass(frozen=True)
class SeedSpec:
    automatic: bool
    value: int | None
    directory_token: str
    count_token: int | None

@dataclass(frozen=True)
class GenerationPlan:
    request: RunRequest
    mode: ResolvedMode
    case: ResolvedCase
    seeds: tuple[SeedSpec, ...]
    output_root: Path
```

## 12. 错误与退出码

| 退出码 | 场景 |
| --- | --- |
| `0` | 展示或生成成功 |
| `2/3/4` | 原样透传 `precheck.py` 的环境、发现、TOML 语法错误 |
| `64` | CLI 用法或参数值错误 |
| `65` | 配置 schema、选择、引用、继承或 seed/count 错误 |
| `73` | 输出目录或文件写入失败 |

统一错误格式：

```text
ERROR[E_CONFIG]: file=/abs/path/demo.toml table=demo_sanity field=com_grp_opts: referenced table 'FAST' does not exist
```

正常成功摘要示例：

```text
Generated VCS flow: /work/demo_2026_08_10__14_27_29/demo_sanity
case=demo_smoke_test test_case=tc_base seeds=123456 files=10
```

## 13. 测试计划

### 13.1 单元测试

1. `文件::表` 正常拆分、缺分隔符、多分隔符、空文件名和空表名。
2. 单层、多层、菱形继承的父前子后合并。
3. 缺失父表、自继承、两节点循环和多节点循环。
4. 继承深度为 `9`、`10` 时通过，深度为 `11` 时返回配置错误并输出完整继承链。
5. option 数组、字符串、多行字符串和不兼容类型。
6. summary、case 和各策略表的必填字段、未知字段、值域。
7. `count == 1` 时，CLI seed 覆盖 case seed，case seed 覆盖 VCS 自动随机模式。
8. `count == 1` 且 CLI 与 case 均无 seed 时，目录名为 `<case_id>_randseed`，并且只生成 `+ntb_random_seed_automatic`。
9. `count > 1` 时忽略 CLI 和 case seed，并按 `<case_id>_<seed_token>_<count_token>` 命名；其中 `seed_token=randseed`、`count_token=0..count-1`，每个目录拥有独立 `sim.mk`。
10. `count > 1` 时，每个 `sim.mk` 只包含 `+ntb_random_seed_automatic`；仅在 CLI 或 TOML 原本提供 seed 时输出 seed 被忽略的 warning。
11. `-s`、`-s -sl`、`-s -sl -sm` 三种展示范围，以及 `-s -sm` 的用法错误。
12. 展示条目为 0、1、20、21、25 时的首尾截断。
13. Makefile 中 recipe tab、参数顺序、绝对路径、log-check rule 和末尾换行。
14. `sim.do` 精确保留 dump 命令顺序。
15. compile 策略分别包含两种主编译字段、仅 `hdl_com_opts`、仅 `hvl_com_opts`、两者均缺省时，验证只生成对应的编译 Makefile；pre/post 字段不能单独触发生成。
16. summary mode 缺省 `cov_grp_opts` 时 schema 校验通过，`elab.mk` 和 `sim.mk` 均不出现 `cov_opts`、`-cm_test` 或 coverage 路径；配置该字段时仍按原顺序生成全部覆盖率参数。
17. Jinja2 使用 `StrictUndefined`，缺失模板变量时在写目录前失败；三个 `*.mk.j2` 的渲染结果继续满足 recipe tab、LF 和末尾换行要求。

### 13.2 集成测试

1. mock precheck 失败时，验证不加载业务 TOML且 `$WORK_PATH` 无新增目录。
2. summary 文件不存在、mode 不存在、test list 不存在、case id 不存在。
3. 四类必填 `*_grp_opts` 的目标文件或表分别缺失，以及已配置的可选 `cov_grp_opts` 目标文件或表缺失。
4. wav TOML、三个默认 check TOML 分别缺失。
5. 任何引用文件中存在无关表的坏 `extends` 时也阻止生成。
6. 使用 `src/config/regress/` 复制出的 demo fixture 运行完整生成。
7. demo 无 CLI seed 时，`sim.mk` 和目录均使用 `123456`。
8. demo 使用 `-seed 987654` 时，配置 seed 被覆盖且只出现 `987654`。
9. 删除 demo case 的 seed 后，目录使用 `demo_smoke_test_randseed`，`sim.mk` 使用 `+ntb_random_seed_automatic`。
10. 将 demo 的 `count` 设为 `3`，同时分别配置 TOML seed 和 CLI `-seed`，验证两者均被忽略，并生成 `demo_smoke_test_randseed_0..2` 三个目录及三份独立 `sim.mk`。
11. 人为让第二个文件写入失败，验证没有可见的半成品时间戳目录。
12. 固定时钟与 seed 后，分别对完整配置及条件产物组合执行 golden-file 对比。
13. 三种 `-s` 命令执行前后比较 `$WORK_PATH` 目录快照，验证没有新增目录或文件，且 renderer、generator 未被调用。
14. 删除 summary mode 的 `cov_grp_opts`，验证生成成功，且 `elab.mk`、`sim.mk` 均无覆盖率变量和参数。
15. 分别删除 compile 策略的 `hdl_com_opts`、`hvl_com_opts` 和两者，验证对应编译 Makefile 与提交脚本精确省略，其他产物不受影响。
16. 模板文件缺失、模板语法错误或 `StrictUndefined` 触发时，验证没有可见的半成品时间戳目录。

### 13.3 CLI 验收

```bash
python ./sim_flow/qrun.py -s
python ./sim_flow/qrun.py -s -sl demo
python ./sim_flow/qrun.py -s -sl demo -sm demo_sanity
python ./sim_flow/qrun.py -sl demo -sm demo_sanity -ci demo_smoke_test
python ./sim_flow/qrun.py -sl demo -sm demo_sanity -ci demo_smoke_test -seed 987654
```

第四条命令使用当前 demo 配置时，应生成：

```text
<WORK_PATH>/demo_<timestamp>/demo_sanity/
<WORK_PATH>/demo_<timestamp>/demo_sanity/demo_smoke_test_123456/
```

## 14. 实施顺序

1. 保持现有 `precheck.py` 及其测试通过，并补入口集成测试。
2. 实现错误类型、CLI 和 precheck 子进程门禁。
3. 实现 TOML 缓存加载器和同文件继承解析器。
4. 实现 summary、case、策略和 waveform 的 dataclass/schema 校验。
5. 实现依赖图检查、`--show` 分层筛选和 seed 规格展开。
6. 引入 Jinja2 依赖，建立 `com.mk.j2`、`elab.mk.j2`、`sim.mk.j2`，实现严格模板环境和规范化上下文，并先做 snapshot/golden 测试。
7. 实现临时目录写入、原子发布和 csh 可执行位。
8. 使用 demo 完成端到端验收，检查生成目录中不含硬编码的旧 workspace 路径。

## 15. 完成标准

- 每次调用首先实际运行 `sim_flow/precheck.py`，失败即终止。
- `-sl`、`-sm`、`-ci`、`-s`、`-seed` 行为和错误均可由自动化测试证明。
- 所有直接引用文件、表、字段以及文件内全部继承关系在创建输出目录前完成检查。
- `extends` 支持递归继承、父前子后追加和循环检测。
- `extends` 最多允许 10 次递归跳转，超过限制立即报错并保证无生成物。
- `-s` 支持全量、指定 summary、指定 summary mode 三种展示范围。
- 任意 `-s` 调用都只输出终端清单，不产生 Makefile、`sim.do`、csh、时间戳目录或临时文件。
- `count == 1` 时 CLI seed 的优先级高于 case seed；两者均缺失时生成 `<case_id>_randseed` 并由 VCS 使用自动随机种子。
- `count > 1` 时忽略所有显式 seed，按 `<case_id>_<seed_token>_<count_token>` 生成目录，其中 `seed_token=randseed`、`count_token=0..count-1`；每个目录包含独立 `sim.mk` 并使用 VCS 自动随机种子。
- `hdl_com_opts`、`hvl_com_opts` 可分别缺省，且只生成已配置语言对应的编译 Makefile 和提交脚本；不得生成空壳编译文件。
- `cov_grp_opts` 可缺省；缺省时 `elab.mk` 和 `sim.mk` 均不包含 `cov_opts` 或其他覆盖率参数，存在时覆盖率参数来自正确配置。
- 所有 `*.mk` 均由 Jinja2 模板生成，严格变量检查、recipe tab、UTF-8、LF 和末尾换行可由自动化测试证明。
- 所有无条件产物及按配置启用的条件产物内容完整，elab、仿真、波形和 log check 参数均来自正确配置。
- 输出路径位于 `$WORK_PATH/<summary>_<timestamp>/<mode>/`；case 目录包含 case id 和 seed token，`count > 1` 时还包含 count token。
- 任一失败都不留下可见的半成品运行目录，成功时返回 `0` 并打印完整路径。
