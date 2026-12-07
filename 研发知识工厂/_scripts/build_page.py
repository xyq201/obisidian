#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把图谱数据内嵌进 HTML 模板，生成单文件自包含可视化页面（手机可离线打开）。

用法：
  python3 _scripts/build_page.py
  python3 _scripts/build_page.py --out /workspace/output/可视化知识库.html

流程：build_graph.py 生成 graph.json → 本脚本读取并注入模板 → 输出最终 HTML。
每次知识库更新后依次跑这两个脚本即可刷新。
"""

import argparse
import json
import os
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def main():
    ap = argparse.ArgumentParser(description="生成单文件可视化知识库页面")
    ap.add_argument("--graph", default=os.path.join(ROOT, "_data", "graph.json"))
    ap.add_argument("--template", default=os.path.join(HERE, "graph_template.html"))
    ap.add_argument("--out", default=os.path.join(ROOT, "_data", "可视化知识库.html"))
    args = ap.parse_args()

    data = json.load(open(args.graph, "r", encoding="utf-8"))
    tpl = open(args.template, "r", encoding="utf-8").read()

    # 内嵌 JSON；转义 </script> 防止提前闭合
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")
    if "/*__GRAPH_DATA__*/" not in tpl:
        raise RuntimeError("模板缺少占位符 /*__GRAPH_DATA__*/")
    html = tpl.replace("/*__GRAPH_DATA__*/", payload)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html)

    size = os.path.getsize(args.out)
    print(f"页面已生成：{args.out}")
    print(f"大小 {size/1024:.1f} KB｜内嵌笔记 {data['meta']['note_count']} 条｜双链 {data['meta']['link_count']} 条")


if __name__ == "__main__":
    main()
