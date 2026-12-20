"""Build a local review inventory. Python 3.9+, standard library only."""

import argparse
import json
import sys
from fnmatch import fnmatchcase
from pathlib import Path

from changes import collect

DEFAULTS = Path(__file__).resolve().parents[1] / "config" / "defaults.json"
SOURCE = {
    "conflict": "冲突",
    "staged": "已暂存",
    "unstaged": "未暂存",
    "untracked": "未跟踪",
    "branch": "分支",
    "commit": "提交",
    "file": "文件快照",
}


def options():
    parser = argparse.ArgumentParser(description="按审查范围列出变更和待核对的行为，不执行项目命令。")
    parser.add_argument("--root", default=".", help="目标仓库中的目录或文件快照根目录")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--staged", action="store_true", help="仅查看暂存区")
    group.add_argument("--unstaged", action="store_true", help="查看未暂存和未跟踪的文件")
    group.add_argument("--base", metavar="REF", help="从与 REF 的共同祖先比较到 HEAD")
    group.add_argument("--commit", metavar="REV", help="比较一次提交与其第一父提交")
    group.add_argument("--files", nargs="+", help="指定根目录内的普通文件，无需 Git")
    config = parser.add_mutually_exclusive_group()
    config.add_argument("--config", type=Path, help="显式指定项目 JSON 配置")
    config.add_argument("--no-config", action="store_true", help="仅使用技能内置规则")
    parser.add_argument("--format", choices=["md", "json"], default="md")
    return parser.parse_args()


def read_settings(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise TypeError(f"{path} 应为 JSON 对象")
    unknown = data.keys() - {"large_change_lines", "max_files", "rules"}
    if unknown:
        raise ValueError(f"{path} 未知配置项 {sorted(unknown)}")
    for key in ("large_change_lines", "max_files"):
        if key in data and (type(data[key]) is not int or data[key] < 1):
            raise ValueError(f"{path} 的 {key} 必须是正整数")
    rules = data.get("rules", {})
    if not isinstance(rules, dict):
        raise TypeError(f"{path} 的 rules 应为对象")
    for name, rule in rules.items():
        if not name.strip() or not isinstance(rule, dict) or rule.keys() != {"paths", "check"}:
            raise ValueError(f"{path} 的规则 {name!r} 应包含 paths 和 check")
        paths = rule["paths"]
        if not isinstance(paths, list) or not all(isinstance(p, str) and p.strip() for p in paths):
            raise ValueError(f"{path} 的 {name}.paths 应为路径模式数组")
        if not isinstance(rule["check"], str) or not rule["check"].strip():
            raise ValueError(f"{path} 的 {name}.check 应为非空文本")
    return data


def settings(root, args):
    base = read_settings(DEFAULTS)
    path = args.config or root / ".linus-review.json"
    if args.no_config or (args.config is None and not path.exists()):
        return base, None
    custom = read_settings(path)
    base["rules"].update(custom.pop("rules", {}))
    base.update(custom)
    return base, path.resolve().as_posix()


def matches(path, pattern):
    if "/" not in pattern:
        return fnmatchcase(path.rsplit("/", 1)[-1], pattern)
    return fnmatchcase(path, pattern) or (pattern.startswith("**/") and fnmatchcase(path, pattern[3:]))


def inventory(args):
    root, scope, changes = collect(args)
    config, custom = settings(root, args)
    checks = {}
    for entry in changes:
        names = [entry["path"]]
        if "old_path" in entry:
            names.append(entry["old_path"])
        entry["rules"] = []
        for name, rule in config["rules"].items():
            if any(matches(path, pat) for path in names for pat in rule["paths"]):
                entry["rules"].append(name)
                checks[name] = rule["check"]
        size = entry.get("added", 0) + entry.get("removed", 0)
        entry["large"] = size >= config["large_change_lines"]
    changes.sort(
        key=lambda e: (
            e["status"] != "U",
            not e["large"],
            not e["rules"],
            e["path"],
        )
    )
    return {
        "root": root.as_posix(),
        **scope,
        "config": custom,
        "large_change_lines": config["large_change_lines"],
        "max_files": config["max_files"],
        "checks": checks,
        "changes": changes,
    }


def label(text):
    # Keep even multi-line filenames and project-supplied notes on one line.
    safe = json.dumps(text, ensure_ascii=False)[1:-1].replace("`", r"\u0060")
    return f"`{safe}`"


def metric(entry):
    if "added" in entry:
        return f"+{entry['added']} −{entry['removed']}"
    if "lines" in entry:
        return f"{entry['lines']} 行"
    if entry.get("binary"):
        return "二进制"
    return "未计行"


def markdown(report):
    changes = report["changes"]
    limit = report["max_files"]
    yield f"## 审查范围 {label(report['scope'])} · {len(changes)} 条记录"
    yield f"目录 {label(report['root'])}"
    if "to" in report:
        yield f"比较 {label(report['from'] or '空树')} → {label(report['to'])}"
    if report["config"]:
        yield f"项目配置 {label(report['config'])}"
    if not changes:
        yield "指定范围内没有改动。"
        return
    yield ""
    for entry in changes[:limit]:
        path = label(entry["path"])
        if "old_path" in entry:
            path = label(entry["old_path"]) + " → " + path
        tags = [label(rule) for rule in entry["rules"]]
        if entry["large"]:
            tags.append(f"增删合计 ≥ {report['large_change_lines']} 行")
        row = [SOURCE[entry["source"]], entry["status"], path, metric(entry), *tags]
        yield "- " + " · ".join(row)
    if len(changes) > limit:
        yield f"另有 {len(changes) - limit} 条未展示，使用 --format json 查看全部。"
    if report["checks"]:
        yield "\n### 按路径匹配的核对提示"
        for name, check in report["checks"].items():
            yield f"- {label(name)} {label(check)}"


def main():
    args = options()
    try:
        report = inventory(args)
    except (ValueError, TypeError, OSError) as exc:
        print(f"无法生成审查清单。{exc}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("\n".join(markdown(report)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
