# Linus.skill

一个受 Linus Torvalds 工程理念启发的中文代码评审技能。它遵循 [Agent Skills 规范](https://agentskills.io/specification)，让 Claude Code、DeepSeek Harness、Codex 等编程助手共用一份 [SKILL.md](SKILL.md)。

> 问题真实存在吗？有更简单的做法吗？会破坏哪些现有行为？

## 安装

**多端共用**　有 Node.js 时，可用 [Skills CLI](https://github.com/vercel-labs/skills) 一次安装。下面命令里的 `codex` 选择共享目录 `~/.agents/skills/linus-skill`，`claude-code` 为 Claude Code 建立链接。

```sh
npx skills add E1aina2007/Linus.skill -g -a codex claude-code -s linus-skill --symlink
```

**只用 Git**　按使用的客户端选择对应的命令。

```sh
# DeepSeek Harness、Codex、OpenCode、Gemini CLI、GitHub Copilot CLI 共用
git clone https://github.com/E1aina2007/Linus.skill.git "$HOME/.agents/skills/linus-skill"

# Claude Code
git clone https://github.com/E1aina2007/Linus.skill.git "$HOME/.claude/skills/linus-skill"
```

- **仅限一个项目**　将完整技能目录放到项目的 `.agents/skills/linus-skill/`，Claude Code 使用 `.claude/skills/linus-skill/`。DeepSeek Harness 也支持专用目录 [`.dsh/skills/linus-skill/`](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/skill/skill-filesystem/README.zh.md)。
- **从旧版迁移**　如果已装在 `~/.codex/skills/linus-skill`，只用 Codex 时可保留原位置。要多端共享时，把原目录或链接迁移到 `~/.agents/skills/linus-skill`，避免重复加载。

## 调用

在目标项目中打开对应的助手。下表中的示例都可以直接输入。

| 编程助手 | 示例 |
| --- | --- |
| [Claude Code](https://code.claude.com/docs/en/skills) | `/linus-skill 审查暂存区的改动，指出受影响的调用方。` |
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/client/ui-skill/README.zh.md) | `/linus-skill 排查重构后 timeout=0 失效的原因。` |
| [Codex](https://developers.openai.com/codex/skills/) | `$linus-skill 判断这个接口是否值得加缓存。` |
| [OpenCode](https://opencode.ai/docs/skills/) | `请使用 linus-skill 审查当前分支的兼容性。` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `请使用 linus-skill 评估这个重构方案。` |
| [GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills) | `/linus-skill 找出这次修改遗漏的回归用例。` |

其他支持 Agent Skills 的工具也可将整个 `linus-skill/` 目录放入各自的技能搜索路径，让 `SKILL.md` 位于该目录第一层。[agents/openai.yaml](agents/openai.yaml) 仅供 Codex 展示和快捷调用。

若助手无法自动发现技能，可直接让它读取 [SKILL.md](SKILL.md)，再提供代码片段或设计方案。只要求评审时，技能会保留工作区原样。

## 可选的审查脚本

[审查脚本](scripts/review.py) 可以按工作区、暂存区、分支或提交生成 Markdown 或 JSON 变更清单。脚本只依赖 Python 3.9+ 标准库，比较版本时还需要 Git。

在目标仓库根目录放置 `.linus-review.json` 即可定制审查规则。详见[配置示例](config/project.example.json)和[命令说明](references/review.md)。
