#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
研发知识工厂 · 每周趋势分析洞察报告 → PDF 交付件

用途：
  每周高保真 PPTX（slidep 产出，仅作可编辑源文件）→ 转成最终交付 PDF。
  默认自动定位 00_收件箱 下最新一期含 pptx 的文件夹。

用法：
  python3 _scripts/趋势报告转PDF.py                 # 处理最新一期
  python3 _scripts/趋势报告转PDF.py 某文件夹名        # 处理指定期次文件夹（相对 00_收件箱）
  python3 _scripts/趋势报告转PDF.py --list           # 只列出可转换的期次

依赖：LibreOffice（soffice）+ poppler-utils（pdfinfo/pdffonts）+ pypdf
      缺失时：apt-get install -y --no-install-recommends libreoffice-impress poppler-utils
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INBOX = os.path.join(ROOT, "00_收件箱")


def find_issues():
    out = []
    if not os.path.isdir(INBOX):
        return out
    for name in sorted(os.listdir(INBOX)):
        d = os.path.join(INBOX, name)
        if os.path.isdir(d) and any(f.endswith(".pptx") and not f.startswith("~$") for f in os.listdir(d)):
            out.append(name)
    return out


def pick_pptx(folder):
    """避开「初版」与临时文件，取页数/体积最大的正稿。"""
    files = [f for f in os.listdir(folder) if f.endswith(".pptx") and not f.startswith("~$")]
    final = [f for f in files if "初版" not in f]
    pool = final or files
    pool.sort(key=lambda f: os.path.getsize(os.path.join(folder, f)), reverse=True)
    return os.path.join(folder, pool[0])


def soffice_to_pdf(pptx, outdir):
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        sys.exit("未找到 soffice：请执行 apt-get install -y --no-install-recommends libreoffice-impress")
    cmd = [exe, "--headless", "--norestore", "--convert-to", "pdf", "--outdir", outdir, pptx]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    pdf = os.path.join(outdir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
    if not os.path.exists(pdf):
        sys.exit("转换失败：\n" + (r.stdout or "") + (r.stderr or ""))
    return pdf


def pdf_pages(path):
    r = subprocess.run(["pdfinfo", path], capture_output=True, text=True)
    m = re.search(r"^Pages:\s+(\d+)", r.stdout, re.M)
    return int(m.group(1)) if m else -1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("issue", nargs="?", help="00_收件箱 下的期次文件夹名")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    issues = find_issues()
    if args.list:
        for i in issues:
            print(i)
        return
    if not issues:
        sys.exit("00_收件箱 下没有含 pptx 的期次文件夹")
    folder_name = args.issue or issues[-1]
    folder = os.path.join(INBOX, folder_name)
    if not os.path.isdir(folder):
        sys.exit("找不到文件夹：" + folder)

    pptx = pick_pptx(folder)
    print("源文件：", os.path.relpath(pptx, ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        pdf = soffice_to_pdf(pptx, tmp)
        target = os.path.join(folder, folder_name + ".pdf")
        shutil.move(pdf, target)

    # 页数校验
    n = pdf_pages(target)
    print("PDF 页数：", n, "｜体积：", round(os.path.getsize(target) / 1024 / 1024, 2), "MB")

    # 写元数据（标题/作者/主题/关键词），便于入库检索与分享
    try:
        from pypdf import PdfReader, PdfWriter
        rd = PdfReader(target)
        w = PdfWriter()
        for p in rd.pages:
            w.add_page(p)
        m = re.search(r"(\d{4}-W\d{2})", folder_name)
        week = m.group(1) if m else ""
        title = re.sub(r"_\d{4}-W\d{2}$", "", folder_name)
        w.add_metadata({
            "/Title": f"{title}（{week}）",
            "/Author": "华喜研发知识工厂",
            "/Subject": "每周趋势分析洞察报告 · 最终交付件",
            "/Keywords": "趋势洞察,研发知识工厂,华喜,PDF交付",
            "/Creator": "slidep + LibreOffice + 趋势报告转PDF.py",
        })
        tmpf = target + ".tmp"
        with open(tmpf, "wb") as fh:
            w.write(fh)
        os.replace(tmpf, target)
    except Exception as e:  # 元数据写入失败不阻断交付
        print("（元数据写入跳过：%s）" % e)

    print("交付件：", os.path.relpath(target, ROOT))


if __name__ == "__main__":
    main()
