# Linus.skill

一个受 Linus Torvalds 工程理念启发的中文 Codex 技能，用于代码审查、设计取舍和回归排查。

> 问题真实存在吗？有更简单的做法吗？会破坏哪些现有行为？

## 快速开始

将仓库克隆到 Codex 的用户技能目录。

```sh
git clone https://github.com/E1aina2007/Linus.skill.git "$HOME/.codex/skills/linus-skill"
```

在目标项目中打开 Codex，用 `$linus-skill` 发起评审。

```text
$linus-skill 审查暂存区的改动，指出哪些旧调用方可能受影响。
$linus-skill 这个接口需要加缓存吗？先评估现有查询的成本。
$linus-skill 排查这次重构后 timeout=0 为什么失效，给出最小修复和回归用例。
```

也可以直接贴代码片段或设计方案。只要求评审时，技能会给出问题位置、触发条件和改进建议，保留工作区原样。

## 可选的审查脚本

[审查脚本](scripts/review.py) 可以按工作区、暂存区、分支或提交生成 Markdown 或 JSON 变更清单。脚本只依赖 Python 3.9+ 标准库，比较版本时还需要 Git。

在目标仓库根目录放置 `.linus-review.json` 即可定制审查规则。详见[配置示例](config/project.example.json)和[命令说明](references/review.md)。
