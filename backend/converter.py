import asyncio
import io
from pathlib import Path
from typing import Optional, Tuple

from pypdf import PdfReader
from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

from backend.config import UPLOAD_DIR, OUTPUT_DIR


class PDFConverter:
    def __init__(self):
        pass

    async def convert(
        self,
        input_filename: str,
        output_filename: Optional[str] = None,
    ) -> Tuple[str, str, int, str]:
        input_path = UPLOAD_DIR / input_filename

        if not input_path.exists():
            raise FileNotFoundError(f"输入文件不存在: {input_path}")

        if output_filename is None:
            output_filename = Path(input_filename).stem + ".docx"

        output_path = OUTPUT_DIR / output_filename

        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            self._convert_sync,
            str(input_path),
            str(output_path),
        )

        return output_filename, str(output_path), result["page_count"], result["text_summary"]

    def _convert_sync(self, input_path: str, output_path: str) -> dict:
        document = Document()

        title_style = document.styles["Title"]
        title_style.font.size = Pt(18)
        title_style.font.bold = True

        heading_style = document.styles["Heading 2"]
        heading_style.font.size = Pt(14)
        heading_style.font.bold = True

        normal_style = document.styles["Normal"]
        normal_style.font.size = Pt(11)
        normal_style.paragraph_format.line_spacing = 1.5

        reader = PdfReader(input_path)
        total_pages = len(reader.pages)

        if total_pages == 0:
            raise ValueError("PDF 文件为空或无法读取")

        all_text = []

        for page_num, page in enumerate(reader.pages, 1):
            if page_num > 1:
                document.add_page_break()

            page_heading = document.add_heading(f"第 {page_num} 页", level=2)
            page_heading.alignment = WD_ALIGN_PARAGRAPH.CENTER

            text = page.extract_text()

            if text and text.strip():
                all_text.append(text.strip())
                lines = text.split("\n")
                for line in lines:
                    line = line.strip()
                    if line:
                        paragraph = document.add_paragraph(line)
                        paragraph.paragraph_format.first_line_indent = Inches(0.2)
            else:
                paragraph = document.add_paragraph("(本页无文本内容或仅包含图片)")
                paragraph.italic = True

        document.save(output_path)

        full_text = "\n".join(all_text)
        text_summary = self._generate_summary(full_text)

        return {
            "page_count": total_pages,
            "text_summary": text_summary,
        }

    def _generate_summary(self, text: str, max_length: int = 500) -> str:
        if not text or not text.strip():
            return ""
        
        text = text.replace("\n", " ").replace("\r", " ")
        text = " ".join(text.split())
        
        if len(text) <= max_length:
            return text
        
        return text[:max_length] + "..."


pdf_converter = PDFConverter()
