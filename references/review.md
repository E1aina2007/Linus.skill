# 审查范围和项目规则

## 生成清单

脚本只依赖 Python 3.9+ 标准库，比较版本时还需要本地 Git。Windows 可用 `py -3` 代替 `python3`。`-B` 避免生成 Python 缓存。

在目标项目根目录运行以下命令。将 `/path/to/linus-skill` 替换为当前 Agent 加载的 `SKILL.md` 所在目录，按实际情况替换基线和文件名。

```sh
python3 -B "/path/to/linus-skill/scripts/review.py" --root .
python3 -B "/path/to/linus-skill/scripts/review.py" --root . --base origin/main --format json
python3 -B "/path/to/linus-skill/scripts/review.py" --root . --files src/a.go "docs/接口 变更.md"
```

各范围互斥。`--root` 默认指向当前目录，Git 模式会定位到所属仓库的根目录。用户只要求评审某个子目录时，按根目录相对路径筛选相关记录，或用 `--files` 查看指定文件的当前内容概况。

| 选择 | 实际范围 | 查看对应证据 |
| --- | --- | --- |
| 不指定 | 已暂存、未暂存、未跟踪分列，忽略 Git 已忽略的未跟踪文件 | 分别读下面两种差异，同一文件可有两条记录 |
| `--staged` | 当前提交到暂存区，支持尚无提交的仓库 | `git diff --cached --no-ext-diff --no-textconv -- <path>` |
| `--unstaged` | 暂存区到工作区，另列未跟踪文件 | `git diff --no-ext-diff --no-textconv -- <path>`，未跟踪文件直接读 |
| `--base REF` | REF 与 HEAD 的共同祖先到 HEAD，排除本地未提交改动 | 用报告给出的两个提交运行 `git diff --no-ext-diff --no-textconv FROM TO -- <path>` |
| `--commit REV` | 第一父提交到 REV，首次提交从空树算起 | 普通或合并提交使用报告中的 FROM 和 TO，首次提交用 `git show REV -- <path>` |
| `--files FILE ...` | 根目录内明确给出的普通文件，支持非 Git 目录 | 直接读原文件。没有对照版本时只报告观察到的行为 |

Git 命令在目标仓库根目录执行。重命名时同时传入原路径和新路径。报告的 `U` 代表未解决的冲突，先看各方版本和冲突位置，脚本将相同路径的冲突合并成一条。

`--format md` 是默认的阅读视图。`--format json` 输出完整的 `changes` 数组和匹配的 `checks`。每条记录包含来源、状态、路径、命中规则和大改动标记。可用的计数由 `added`、`removed` 或快照的 `lines` 给出。二进制文件和冲突可能没有计数，未跟踪文件与快照超过 2 MiB 时跳过计行。缺少计数不代表零行。

运行成功时退出码为 0，空清单也算成功。版本缺失、没有共同祖先、配置或文件错误时退出码为 1，命令参数错误为 2。不能把读取失败当作审查通过，也不要擅自切换到其他基线。

## 按项目调整

直接使用 [默认规则](../config/defaults.json) 即可。需定制时，参考 [项目示例](../config/project.example.json)。用下列命令在不改目标仓库的情况下试用示例。

```sh
python3 -B "/path/to/linus-skill/scripts/review.py" --root . --config "/path/to/linus-skill/config/project.example.json"
```

- 脚本默认叠加目标根目录下的 `.linus-review.json`。`--config PATH` 选择另一份项目配置，路径相对运行命令的目录。`--no-config` 只使用技能内置规则。比较历史版本时，项目配置仍取自当前磁盘。
- `large_change_lines` 默认为 300。一条记录的新增与删除行数合计达到阈值时优先展示。`max_files` 默认为 40，仅限制 Markdown 展示的记录数。两者都必须是正整数。
- `rules` 按规则名合并。同名规则整体替换，必须包含 `paths` 数组和 `check` 文本。用空数组停用一条规则。命中多条规则时全部保留，重命名前后的路径都会参与匹配。
- 路径使用 `/`，区分大小写。没有 `/` 的模式匹配任意目录中的文件名，带 `/` 的模式匹配根目录相对路径。采用 Python `fnmatchcase` 语义，`*` 可跨目录，前导 `**/` 也匹配零层目录。例子中 `services/orders/*` 包含其下所有层级。
- `check` 用一句话描述要验证的行为。脚本只将其作为文字输出，不运行项目测试，也不根据路径自动给代码打分。

## 从提示到证据

- **公开接口** 取一个仍在使用的旧请求，分别传入缺省值、零值或空集合，核对返回结构与错误码。
- **数据迁移** 在隔离环境用旧记录验证升级和回退。检查部署期间旧代码读新记录、新代码读旧记录的结果。
- **重试与并发** 让同一操作在写入后、确认前中断，再次提交。比较最终状态和对外副作用的次数。
- **构建与发布** 对照仓库实际支持的运行版本、锁文件和 CI 入口。确认本地通过的检查是否覆盖用户的部署方式。
- **用户界面** 沿一次操作检查加载、成功、空结果和失败，确认慢请求不会覆盖更新的选择。

只选与本次改动有关的检查。保留可定位的路径和触发输入，报告里不要抄录凭据或个人数据。
