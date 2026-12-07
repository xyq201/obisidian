#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
研发知识工厂 · 图谱数据生成脚本
扫描所有 Markdown，抽取笔记/双链/标签/目录，生成可视化页面用的 graph.json。

用法：
  python3 _scripts/build_graph.py                       # 输出到 _data/graph.json
  python3 _scripts/build_graph.py --out path/to/x.json  # 指定输出路径

设计：
- 纯本地、零网络依赖，数据不出本机。
- 输出结构与页面约定：nodes[{id,label,dir,tags,updated,summary,degree}] / links[{source,target}] / meta{...}
- 手机端可视化页面把这份 JSON 内嵌，实现单文件离线打开。
"""

import argparse
import json
import os
import re
from datetime import datetime

WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]")
TAG_RE = re.compile(r"tags:\s*\[([^\]]*)\]")
FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---", re.DOTALL)
SUMMARY_RE = re.compile(r"^#\s+.+$", re.MULTILINE)

EXCLUDE_DIRS = {"_logs", "_scripts", "_data", ".git", ".obsidian"}
# 目录配色（蓝绿商务风，与 WorkBuddy 偏好一致）
DIR_COLORS = {
    "00_收件箱": "#0ea5e9",
    "01_原料库": "#14b8a6",
    "02_配方库": "#f59e0b",
    "03_法规合规": "#f43f5e",
    "04_功效评价": "#8b5cf6",
    "05_竞品市场": "#ec4899",
    "06_项目输出": "#10b981",
    "07_复盘迭代": "#6366f1",
    "(root)": "#64748b",
}


def collect_md(root):
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for fn in filenames:
            if fn.endswith(".md"):
                full = os.path.join(dirpath, fn)
                files.append((os.path.relpath(full, root), full))
    return files


def parse_frontmatter(text):
    m = FRONTMATTER_RE.match(text)
    if not m:
        return {}, text
    fm = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip()
    return fm, text[m.end():]


def get_summary(body):
    """取第一个正文段落作为摘要（去掉标题、引用、表格、列表符号）"""
    lines = [l.strip() for l in body.splitlines() if l.strip()]
    for l in lines:
        if l.startswith("#") or l.startswith(">") or l.startswith("|") or l.startswith("-"):
            continue
        # 去掉行内 ** 加粗等 markdown 标记
        cleaned = re.sub(r"[*`,\[\]]", "", l).strip()
        if len(cleaned) > 12:
            return cleaned[:80]
    return ""


def main():
    ap = argparse.ArgumentParser(description="研发知识工厂 · 图谱数据生成")
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    root = os.path.abspath(args.root)
    out_path = args.out if args.out else os.path.join(root, "_data", "graph.json")
    files = collect_md(root)

    # 建立文件名/相对路径 → id 的索引
    def variants(rel):
        noext = rel[:-3] if rel.endswith(".md") else rel
        return {noext, os.path.basename(noext)}

    id_index = {}
    for rel, _ in files:
        for v in variants(rel):
            id_index.setdefault(v, rel)

    nodes = []
    links_set = set()
    tag_counter = {}
    dir_counter = {}

    for rel, full in files:
        try:
            raw = open(full, "r", encoding="utf-8").read()
        except Exception:
            continue
        fm, body = parse_frontmatter(raw)

        # 目录
        top = rel.split(os.sep)[0] if os.sep in rel else "(root)"
        dir_counter[top] = dir_counter.get(top, 0) + 1

        # 标签
        tags = []
        tm = TAG_RE.search(raw)
        if tm:
            tags = [t.strip().strip("\"'") for t in tm.group(1).split(",") if t.strip()]
        for t in tags:
            tag_counter[t] = tag_counter.get(t, 0) + 1

        # 更新时间
        updated = fm.get("updated", "")
        if not updated:
            try:
                updated = datetime.fromtimestamp(os.path.getmtime(full)).strftime("%Y-%m-%d")
            except Exception:
                updated = ""

        nodes.append({
            "id": rel,
            "label": os.path.basename(rel)[:-3],
            "dir": top,
            "color": DIR_COLORS.get(top, "#64748b"),
            "tags": tags,
            "updated": updated,
            "summary": get_summary(body),
            "degree": 0,
        })

        # 双链
        for target in WIKILINK_RE.findall(raw):
            target = target.strip().rstrip("\\").strip()
            if not target:
                continue
            matched = id_index.get(target) or id_index.get(os.path.basename(target))
            if matched and matched != rel:
                links_set.add((rel, matched))

    # 度数
    degree = {}
    for s, t in links_set:
        degree[s] = degree.get(s, 0) + 1
        degree[t] = degree.get(t, 0) + 1
    for n in nodes:
        n["degree"] = degree.get(n["id"], 0)

    links = [{"source": s, "target": t} for s, t in sorted(links_set)]

    data = {
        "meta": {
            "generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "note_count": len(nodes),
            "link_count": len(links),
            "tag_count": len(tag_counter),
            "dirs": [{"name": k, "count": v, "color": DIR_COLORS.get(k, "#64748b")} for k, v in sorted(dir_counter.items())],
            "top_tags": sorted(tag_counter.items(), key=lambda x: -x[1])[:12],
        },
        "nodes": nodes,
        "links": links,
    }

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"图谱数据已生成：{out_path}")
    print(f"笔记 {len(nodes)}｜双链 {len(links)}｜标签 {len(tag_counter)}")


if __name__ == "__main__":
    main()
