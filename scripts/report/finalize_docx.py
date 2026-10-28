"""Fill in the table of contents and caption numbers with Microsoft Word, save, and export a PDF copy.

Windows only (Word + pywin32). Runs its own hidden Word process, so open Word windows are not touched.
Usage: python scripts/report/finalize_docx.py [report.docx] [report.pdf]
"""

import sys
from pathlib import Path

import pythoncom
import win32com.client

ROOT = Path(__file__).resolve().parents[2]
DOCX = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "docs" / "report" / "Semen_Analysis_Minor_Project_Report.docx").resolve()
PDF = Path(sys.argv[2] if len(sys.argv) > 2 else DOCX.with_suffix(".pdf")).resolve()
WD_FORMAT_PDF, WD_STAT_WORDS, WD_STAT_PAGES = 17, 0, 2


def main() -> None:
    pythoncom.CoInitialize()
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(str(DOCX), AddToRecentFiles=False)
        # Two passes: page numbers in the TOC settle only after the TOC itself has been laid out.
        for _ in range(2):
            doc.Fields.Update()
            for i in range(1, doc.TablesOfContents.Count + 1):
                doc.TablesOfContents(i).Update()
            doc.Repaginate()
        doc.Save()
        doc.ExportAsFixedFormat(str(PDF), WD_FORMAT_PDF)
        print(f"{DOCX.name}: {doc.ComputeStatistics(WD_STAT_PAGES)} pages, {doc.ComputeStatistics(WD_STAT_WORDS)} words; PDF -> {PDF}")
        doc.Close(False)
    finally:
        word.Quit()


if __name__ == "__main__":
    main()
