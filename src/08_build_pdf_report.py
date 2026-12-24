"""Compile all markdown reports + PNG charts into a single executive PDF via Edge headless.

Page 1 is strictly the 1-page CFO Memo (M6), followed by:
  M1 Data Quality -> M2 Unit Economics -> M3 12 Questions -> M4 Experiment Readout -> Bonus -> M7 AI Judgment.
"""
from __future__ import annotations

import base64
import re
import subprocess
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
REP_DIR = ROOT / "report"
OUT_HTML = REP_DIR / "_report_print.html"
OUT_PDF = REP_DIR / "zippto_night_owl_report.pdf"
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")

SECTIONS = [
    ("m6_cfo_memo.md", True),
    ("m1_data_quality.md", False),
    ("m2_unit_economics.md", False),
    ("m3_12_questions.md", False),
    ("m4_experiment_readout.md", False),
    ("bonus_analysis.md", False),
    ("m7_ai_judgment.md", False),
]


def inline_images(html: str) -> str:
    """Replace relative figures/*.png img src with base64 data URIs so PDF rendering is self-contained."""
    def repl(match: re.Match) -> str:
        src = match.group(1)
        p = (REP_DIR / src).resolve()
        if p.exists() and p.suffix.lower() == ".png":
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            return f'src="data:image/png;base64,{b64}"'
        return match.group(0)
    return re.sub(r'src="([^"]+)"', repl, html)


def clean_latex_display(md_text: str) -> str:
    """Convert simple $$...$$ math blocks into clean readable formula callout boxes for HTML/PDF."""
    md_text = md_text.replace(
        "$$\\text{Net Revenue} = 0.22 \\times (\\text{GMV} - \\text{Discount}) + \\text{Delivery Fee}$$\n"
        "$$\\text{Contribution Margin} = \\text{Net Revenue} - \\text{Rider Cost} - \\text{Packaging (₹7)} - \\text{Night Store Cost (₹2,300 / store-night)}$$",
        "> **Net Revenue** = `0.22 × (GMV − Discount) + Delivery Fee`  \n"
        "> **Contribution Margin** = `Net Revenue − Rider Cost − Packaging (₹7) − Night Store Cost (₹2,300 / store-night)`",
    )
    md_text = md_text.replace("$\\chi^2 = 0.9147$", "χ² = 0.9147")
    md_text = md_text.replace("$\\chi^2 = 2.4062$", "χ² = 2.4062")
    return md_text


def main() -> None:
    md_ext = ["tables", "fenced_code", "sane_lists"]
    parts = []
    for fname, is_memo in SECTIONS:
        raw_md = (REP_DIR / fname).read_text(encoding="utf-8")
        raw_md = clean_latex_display(raw_md)
        html_body = markdown.markdown(raw_md, extensions=md_ext)
        html_body = inline_images(html_body)
        # Drop relative .py/.sql/.json file links cleanly to just filename text in print PDF
        html_body = re.sub(r'<a href="\.\./[^"]+">([^<]+)</a>', r'<code>\1</code>', html_body)
        cls = "section memo-page" if is_memo else "section"
        parts.append(f'<section class="{cls}">\n{html_body}\n</section>')

    full_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Zippto Night Owl — Analysis Report & CFO Memo</title>
<style>
  @page {{
    size: A4;
    margin: 14mm 13mm 14mm 13mm;
    @bottom-right {{
      content: "Zippto Night Owl · Page " counter(page);
      font-size: 7.5pt;
      color: #64748b;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, Arial, sans-serif;
    color: #0f172a;
    line-height: 1.34;
    font-size: 8.3pt;
    margin: 0;
  }}
  .section {{ page-break-before: always; }}
  .section.memo-page {{ page-break-before: avoid; font-size: 8.15pt; line-height: 1.31; }}
  .memo-page h1 {{ font-size: 14.5pt; margin-bottom: 4px; padding-bottom: 4px; }}
  .memo-page h2 {{ font-size: 10.3pt; margin: 9px 0 3px 0; }}
  .memo-page h3 {{ font-size: 8.8pt; margin: 6px 0 2px 0; }}
  .memo-page p {{ margin: 3px 0; }}
  .memo-page ul, .memo-page ol {{ margin: 2px 0 4px 18px; padding: 0; }}
  .memo-page li {{ margin: 1.5px 0; }}
  .memo-page table {{ margin: 4px 0; font-size: 7.6pt; }}
  .memo-page td, .memo-page th {{ padding: 3.5px 5px; }}
  .memo-page hr {{ margin: 6px 0; }}

  h1 {{
    font-size: 16pt;
    color: #0f172a;
    border-bottom: 2.5px solid #4f46e5;
    padding-bottom: 5px;
    margin: 0 0 8px 0;
  }}
  h2 {{
    font-size: 11.2pt;
    color: #1e293b;
    border-bottom: 1px solid #cbd5e1;
    padding-bottom: 2px;
    margin: 13px 0 5px 0;
    page-break-after: avoid;
  }}
  h3 {{
    font-size: 9.4pt;
    color: #334155;
    margin: 9px 0 3px 0;
    page-break-after: avoid;
  }}
  p {{ margin: 4px 0; }}
  hr {{ border: none; border-top: 1px solid #e2e8f0; margin: 9px 0; }}
  blockquote {{
    margin: 6px 0;
    padding: 7px 11px;
    background: #eef2ff;
    border-left: 3.5px solid #4f46e5;
    border-radius: 0 5px 5px 0;
    color: #1e293b;
    page-break-inside: avoid;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 6px 0 9px 0;
    font-size: 7.6pt;
    page-break-inside: auto;
  }}
  thead {{ display: table-header-group; }}
  tr {{ page-break-inside: avoid; }}
  th {{
    background: #0f172a;
    color: #f8fafc;
    font-weight: 600;
    text-align: left;
    padding: 4.5px 5.5px;
    border: 0.5px solid #0f172a;
  }}
  td {{
    padding: 4px 5.5px;
    border: 0.5px solid #cbd5e1;
    vertical-align: top;
  }}
  tbody tr:nth-child(even) {{ background: #f8fafc; }}
  code {{
    background: #f1f5f9;
    padding: 1px 3.5px;
    border-radius: 3px;
    font-family: Consolas, 'Cascadia Code', monospace;
    font-size: 7.6pt;
    color: #1e293b;
  }}
  th code {{
    background: transparent;
    color: #e2e8f0;
    padding: 0;
  }}
  pre {{
    background: #f8fafc;
    border: 0.75px solid #cbd5e1;
    border-radius: 5px;
    padding: 6px 8px;
    overflow: hidden;
    white-space: pre-wrap;
    word-break: break-word;
    page-break-inside: avoid;
    margin: 4px 0 7px 0;
  }}
  pre code {{
    background: transparent;
    padding: 0;
    font-size: 6.7pt;
    line-height: 1.28;
    white-space: pre-wrap;
    word-break: break-word;
  }}
  img {{
    display: block;
    max-width: 100%;
    height: auto;
    margin: 7px auto;
    border: 0.5px solid #e2e8f0;
    border-radius: 4px;
    page-break-inside: avoid;
  }}
  strong {{ color: #0f172a; }}
</style>
</head>
<body>
{''.join(parts)}
</body>
</html>
"""
    OUT_HTML.write_text(full_html, encoding="utf-8")

    # Render PDF using Chrome headless (fallback to Edge headless)
    import tempfile
    browser = CHROME if CHROME.exists() else EDGE
    with tempfile.TemporaryDirectory() as tmp_profile:
        cmd = [
            str(browser),
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            f"--user-data-dir={tmp_profile}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={OUT_PDF}",
            OUT_HTML.as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if res.returncode != 0 or not OUT_PDF.exists():
            raise RuntimeError(f"PDF export failed: rc={res.returncode}, stdout={res.stdout}, stderr={res.stderr}")
    size_kb = OUT_PDF.stat().st_size / 1024
    print(f"Generated PDF successfully: {OUT_PDF} ({size_kb:,.1f} KB)")


if __name__ == "__main__":
    main()
