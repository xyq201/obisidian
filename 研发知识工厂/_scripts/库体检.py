#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
研发知识工厂 · 本地库体检脚本
借鉴 Wikian「库体检和接入」范式，但完全本地运行：零网络、无手机号、无黑盒核心。

扫描三类问题：
  1. 断链：[[双链]] 目标笔记不存在
  2. 孤立节点：没有任何入链的笔记（README/模板/_logs 等排除）
  3. README 索引缺漏：库内档案未被对应 README 列出

用法：
  python3 _scripts/库体检.py
  python3 _scripts/库体检.py --root /path/to/研发知识工厂
  python3 _scripts/库体检.py --out _logs/库体检报告_YYYY-MM-DD.md

输出 Markdown 报告，按「断链→孤立→索引缺漏」排序，附修复建议。
"""

import argparse
import os
import re
import sys
from datetime import date

# [[目标]] 或 [[目标|显示文本]] 或 [[目标#标题]]
ATTACH_EXT = {".pdf", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".pptx", ".xlsx", ".docx", ".mp4"}
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]")

EXCLUDE_DIRS = {"_logs", "_scripts", ".git", ".obsidian"}
INDEX_NAMES = {"README.md", "_知识图谱.md", "_知识与工具清单.md"}
TEMPLATE_PREFIX = "_模板"
EXCLUDE_ISOLATED = {"README.md", "_知识图谱.md", "_知识与工具清单.md", "_待重试.md", "_运行手册.md"}


def collect_md(root):
    """返回 {相对路径: 绝对路径}"""
    files = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for fn in filenames:
            if fn.endswith(".md"):
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, root)
                files[rel] = full
    return files


def basename_variants(rel_path):
    """一个笔记可被哪些 [[链接目标]] 命中：不含扩展名的相对路径、文件名"""
    noext = rel_path[:-3] if rel_path.endswith(".md") else rel_path
    name = os.path.basename(noext)
    return {noext, name}


def main():
    ap = argparse.ArgumentParser(description="研发知识工厂本地库体检")
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    help="知识工厂根目录（默认取脚本上级目录）")
    ap.add_argument("--out", default=None, help="报告输出路径；缺省打印到 stdout")
    args = ap.parse_args()

    root = os.path.abspath(args.root)
    files = collect_md(root)

    # 建立 链接目标 -> 相对路径 的索引
    target_index = {}
    for rel in files:
        for v in basename_variants(rel):
            target_index.setdefault(v, []).append(rel)

    # 扫描双链，统计出链/入链
    outlinks = {rel: set() for rel in files}
    inlinks = {rel: set() for rel in files}
    broken = []  # (来源, 目标)

    for rel, full in files.items():
        try:
            text = open(full, "r", encoding="utf-8").read()
        except Exception as e:
            print(f"警告：无法读取 {rel}: {e}", file=sys.stderr)
            continue
        for m in WIKILINK_RE.finditer(text):
            target = m.group(1).strip().rstrip("\\").strip()  # 去掉表格内 \| 转义残留的反斜杠
            if not target:
                continue
            # 附件双链（![[x.svg]] / [[x.pdf]]）不是笔记，跳过断链判定
            if os.path.splitext(target)[1].lower() in ATTACH_EXT:
                continue
            matched = target_index.get(target) or target_index.get(os.path.basename(target))
            if matched:
                for t in matched:
                    if t != rel:
                        outlinks[rel].add(t)
                        inlinks[t].add(rel)
            else:
                broken.append((rel, target))

    # 孤立节点
    isolated = []
    for rel in files:
        name = os.path.basename(rel)
        if name in EXCLUDE_ISOLATED or name.startswith(TEMPLATE_PREFIX):
            continue
        if not inlinks[rel] and not outlinks[rel]:
            isolated.append(rel)
        elif not inlinks[rel]:
            isolated.append(rel)  # 有出链无入链也算孤立（无回溯入口）

    # README 索引缺漏：每个有 README.md 的目录，检查同目录 md 是否出现在 README 文本里
    index_gaps = []  # (README相对路径, 缺失档案)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        if "README.md" not in filenames:
            continue
        readme_full = os.path.join(dirpath, "README.md")
        readme_rel = os.path.relpath(readme_full, root)
        try:
            readme_text = open(readme_full, "r", encoding="utf-8").read()
        except Exception:
            continue
        for fn in filenames:
            if not fn.endswith(".md") or fn == "README.md" or fn.startswith(TEMPLATE_PREFIX):
                continue
            stem = fn[:-3]
            if stem not in readme_text:
                index_gaps.append((readme_rel, os.path.relpath(os.path.join(dirpath, fn), root)))

    # 生成报告
    today = date.today().isoformat()
    lines = [
        f"# 库体检报告 · {today}",
        "",
        f"> 扫描根目录：`{root}`｜Markdown 文件数：{len(files)}",
        "> 本地运行，零网络依赖；断链/孤立/索引缺漏三类问题，按修复优先级排序。",
        "",
        "## 一、断链（高优先级）",
    ]
    if broken:
        lines.append("| 来源笔记 | 失效目标 |")
        lines.append("|---|---|")
        for src, tgt in sorted(set(broken)):
            lines.append(f"| {src} | `{tgt}` |")
    else:
        lines.append("- ✅ 未发现断链。")

    lines += ["", "## 二、孤立节点（无入链，中优先级）"]
    if isolated:
        for rel in sorted(set(isolated)):
            lines.append(f"- {rel}")
    else:
        lines.append("- ✅ 未发现孤立节点。")

    lines += ["", "## 三、README 索引缺漏（低优先级）"]
    if index_gaps:
        lines.append("| README | 未列出档案 |")
        lines.append("|---|---|")
        for readme, gap in sorted(set(index_gaps)):
            lines.append(f"| {readme} | {gap} |")
    else:
        lines.append("- ✅ 各库 README 索引完整。")

    lines += [
        "",
        "## 修复建议",
        "1. 断链：核对目标笔记是否已改名/移动，修正 `[[...]]` 或补建目标笔记。",
        "2. 孤立节点：在相关笔记或 `_知识图谱.md` 中补一条入链，让笔记可被检索到。",
        "3. 索引缺漏：在对应库 README 的索引区补一行双链。",
        "",
        f"## 汇总",
        f"- 断链 {len(set(broken))} 处｜孤立节点 {len(set(isolated))} 个｜索引缺漏 {len(set(index_gaps))} 处",
        "",
    ]

    report = "\n".join(lines)
    if args.out:
        out_path = args.out if os.path.isabs(args.out) else os.path.join(root, args.out)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"报告已写入：{out_path}")
        print(f"断链 {len(set(broken))} 处｜孤立节点 {len(set(isolated))} 个｜索引缺漏 {len(set(index_gaps))} 处")
    else:
        print(report)


if __name__ == "__main__":
    main()
