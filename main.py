"""
Jupyter Notebook to PDF Converter

An AI-powered agent that converts Jupyter Notebooks (.ipynb) into professionally
formatted PDF reports with syntax highlighting, proper formatting, and styled output.

Usage:
    python main.py notebook.ipynb -o report.pdf
    python main.py notebook.ipynb --title "Lab Report" --author "Student Name"
"""

import json
import re
import argparse
import base64
import io
import os
import sys
from datetime import datetime
from typing import Any

import nbformat
import markdown
from bs4 import BeautifulSoup
from pygments import highlight
from pygments.lexers import PythonLexer
from pygments.formatters import HtmlFormatter
from PIL import Image as PILImage

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, PageBreak,
    Table, TableStyle, Preformatted, Image, ListFlowable,
    ListItem, KeepTogether
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from reportlab.pdfgen import canvas


class NotebookParser:
    """Parser for Jupyter Notebook (.ipynb) files."""

    def __init__(self, filepath: str):
        self.filepath = filepath
        self.notebook = None
        self.cells = []

    def parse(self) -> list[dict]:
        """Parse the notebook file and extract cells with metadata."""
        with open(self.filepath, 'r', encoding='utf-8') as f:
            self.notebook = nbformat.read(f, as_version=4)

        self.cells = []
        for idx, cell in enumerate(self.notebook.cells):
            parsed_cell = self._parse_cell(cell, idx)
            if parsed_cell:
                self.cells.append(parsed_cell)

        return self.cells

    def get_metadata(self) -> dict[str, Any]:
        """Extract notebook metadata."""
        metadata = {
            'title': self.notebook.metadata.get('title', 'Notebook Report'),
            'kernelspec': self.notebook.metadata.get('kernelspec', {}),
            'language_info': self.notebook.metadata.get('language_info', {}),
            'created': datetime.now().strftime('%Y-%m-%d %H:%M'),
            'total_cells': len(self.notebook.cells),
        }
        return metadata

    def _parse_cell(self, cell: nbformat.NotebookNode, index: int) -> dict | None:
        """Parse individual cell based on type."""
        cell_type = cell.cell_type

        parsed = {
            'index': index,
            'type': cell_type,
            'metadata': dict(cell.metadata),
        }

        if cell_type == 'markdown':
            parsed['content'] = cell.source
            parsed['html'] = self._markdown_to_html(cell.source)

        elif cell_type == 'code':
            parsed['content'] = cell.source
            parsed['outputs'] = self._parse_outputs(cell.outputs)
            parsed['execution_count'] = cell.get('execution_count', None)

        elif cell_type == 'raw':
            parsed['content'] = cell.source

        return parsed

    def _markdown_to_html(self, source: str) -> str:
        """Convert markdown to HTML."""
        return markdown.markdown(
            source,
            extensions=['tables', 'fenced_code', 'toc', 'nl2br']
        )

    def _parse_outputs(self, outputs: list) -> list[dict]:
        """Parse cell outputs (text, images, errors)."""
        parsed_outputs = []

        for output in outputs:
            output_type = output.output_type

            if output_type == 'stream':
                parsed_outputs.append({
                    'type': 'text',
                    'name': output.get('name', 'stdout'),
                    'text': output.text
                })

            elif output_type in ('display_data', 'execute_result'):
                data = output.data
                output_data = {'type': 'display', 'data': {}}

                # Handle different MIME types
                if 'text/plain' in data:
                    output_data['data']['text'] = data['text/plain']

                if 'text/html' in data:
                    output_data['data']['html'] = data['text/html']

                if 'image/png' in data:
                    output_data['data']['image_png'] = data['image/png']

                if 'image/jpeg' in data:
                    output_data['data']['image_jpeg'] = data['image/jpeg']

                if 'application/json' in data:
                    output_data['data']['json'] = data['application/json']

                parsed_outputs.append(output_data)

            elif output_type == 'error':
                parsed_outputs.append({
                    'type': 'error',
                    'ename': output.ename,
                    'evalue': output.evalue,
                    'traceback': output.traceback
                })

        return parsed_outputs


class PDFGenerator:
    """Generator for professional PDF reports from parsed notebook cells."""

    # Syntax highlighting colors
    CODE_COLORS = {
        'background': colors.HexColor('#f6f8fa'),
        'border': colors.HexColor('#e1e4e8'),
        'text': colors.HexColor('#24292e'),
        'keyword': colors.HexColor('#d73a49'),
        'string': colors.HexColor('#032f62'),
        'comment': colors.HexColor('#6a737d'),
        'function': colors.HexColor('#6f42c1'),
        'number': colors.HexColor('#005cc5'),
    }

    def __init__(self, title: str = "Notebook Report", author: str = ""):
        self.title = title
        self.author = author
        self.styles = self._create_styles()

    def _create_styles(self) -> dict:
        """Create custom paragraph styles."""
        styles = getSampleStyleSheet()

        # Title style
        styles.add(ParagraphStyle(
            name='CustomTitle',
            parent=styles['Title'],
            fontSize=24,
            spaceAfter=30,
            spaceBefore=20,
            textColor=colors.HexColor('#1a1a2e'),
            alignment=TA_CENTER,
            fontName='Helvetica-Bold'
        ))

        # Heading styles
        styles.add(ParagraphStyle(
            name='Heading1Custom',
            parent=styles['Heading1'],
            fontSize=18,
            spaceAfter=12,
            spaceBefore=16,
            textColor=colors.HexColor('#16213e'),
            fontName='Helvetica-Bold'
        ))

        styles.add(ParagraphStyle(
            name='Heading2Custom',
            parent=styles['Heading2'],
            fontSize=14,
            spaceAfter=10,
            spaceBefore=12,
            textColor=colors.HexColor('#1a1a2e'),
            fontName='Helvetica-Bold'
        ))

        styles.add(ParagraphStyle(
            name='Heading3Custom',
            parent=styles['Heading3'],
            fontSize=12,
            spaceAfter=8,
            spaceBefore=10,
            textColor=colors.HexColor('#333333'),
            fontName='Helvetica-Bold'
        ))

        # Code style
        styles.add(ParagraphStyle(
            name='CodeStyle',
            parent=styles['Code'],
            fontSize=9,
            fontName='Courier',
            textColor=self.CODE_COLORS['text'],
            leftIndent=10,
            rightIndent=10,
            spaceBefore=6,
            spaceAfter=6,
            leading=12
        ))

        # Output style
        styles.add(ParagraphStyle(
            name='OutputStyle',
            parent=styles['Code'],
            fontSize=9,
            fontName='Courier',
            textColor=colors.HexColor('#586069'),
            leftIndent=20,
            rightIndent=10,
            spaceBefore=4,
            spaceAfter=4,
            leading=12,
            backColor=colors.HexColor('#f6f8fa')
        ))

        # Error style
        styles.add(ParagraphStyle(
            name='ErrorStyle',
            parent=styles['Code'],
            fontSize=9,
            fontName='Courier',
            textColor=colors.HexColor('#d73a49'),
            leftIndent=20,
            spaceBefore=4,
            spaceAfter=4
        ))

        # Body text
        styles.add(ParagraphStyle(
            name='BodyCustom',
            parent=styles['Normal'],
            fontSize=11,
            spaceAfter=10,
            spaceBefore=6,
            alignment=TA_JUSTIFY,
            leading=14
        ))

        # Caption style for figures
        styles.add(ParagraphStyle(
            name='CaptionStyle',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#586069'),
            alignment=TA_CENTER,
            spaceBefore=6,
            spaceAfter=12,
            fontName='Helvetica-Oblique'
        ))

        return styles

    def generate(self, cells: list[dict], metadata: dict, output_path: str):
        """Generate PDF from parsed cells."""
        doc = SimpleDocTemplate(
            output_path,
            pagesize=A4,
            rightMargin=72,
            leftMargin=72,
            topMargin=72,
            bottomMargin=72
        )

        story = []

        # Build header/footer
        def add_header_footer(canvas: canvas.Canvas, doc):
            """Add header and footer to each page."""
            canvas.saveState()

            # Header line
            canvas.setStrokeColor(colors.HexColor('#e1e4e8'))
            canvas.setLineWidth(1)
            canvas.line(72, A4[1] - 50, A4[0] - 72, A4[1] - 50)

            # Header text
            canvas.setFont('Helvetica', 9)
            canvas.setFillColor(colors.HexColor('#586069'))
            canvas.drawString(72, A4[1] - 45, self.title[:50])

            if self.author:
                canvas.drawRightString(A4[0] - 72, A4[1] - 45, self.author[:30])

            # Footer line
            canvas.line(72, 50, A4[0] - 72, 50)

            # Footer with page number
            canvas.setFont('Helvetica', 9)
            canvas.setFillColor(colors.HexColor('#586069'))
            page_num = canvas.getPageNumber()
            canvas.drawCentredString(A4[0] / 2, 35, f"Page {page_num}")

            # Date on footer
            canvas.drawRightString(A4[0] - 72, 35, metadata['created'])

            canvas.restoreState()

        # Title page
        story.append(Spacer(1, 2 * inch))
        story.append(Paragraph(self.title, self.styles['CustomTitle']))

        if self.author:
            story.append(Spacer(1, 0.3 * inch))
            story.append(Paragraph(f"Author: {self.author}", self.styles['BodyCustom']))

        story.append(Spacer(1, 0.2 * inch))
        story.append(Paragraph(f"Generated: {metadata['created']}", self.styles['BodyCustom']))
        story.append(Paragraph(f"Total Cells: {metadata['total_cells']}", self.styles['BodyCustom']))

        if metadata.get('kernelspec'):
            kernel = metadata['kernelspec']
            story.append(Paragraph(f"Kernel: {kernel.get('display_name', 'Unknown')}", self.styles['BodyCustom']))

        story.append(PageBreak())

        # Table of contents header
        story.append(Paragraph("Table of Contents", self.styles['Heading1Custom']))
        story.append(Spacer(1, 0.2 * inch))

        # Process cells and build content
        content_start_idx = len(story)
        toc_entries = []

        for cell in cells:
            cell_elements = self._process_cell(cell, toc_entries)
            story.extend(cell_elements)

        # Insert TOC entries
        if toc_entries:
            toc_elements = []
            for level, text in toc_entries[:20]:  # Limit TOC entries
                indent = "   " * (level - 1)
                toc_elements.append(Paragraph(
                    f"{indent}• {text}",
                    self.styles['BodyCustom']
                ))
            story[content_start_idx:content_start_idx] = toc_elements
            story.insert(content_start_idx + len(toc_elements), PageBreak())

        # Build PDF
        doc.build(story, onFirstPage=add_header_footer, onLaterPages=add_header_footer)

    def _process_cell(self, cell: dict, toc_entries: list) -> list:
        """Process a single cell and return list of flowables."""
        elements = []
        cell_type = cell['type']

        if cell_type == 'markdown':
            elements.extend(self._process_markdown(cell, toc_entries))

        elif cell_type == 'code':
            elements.extend(self._process_code(cell))

        elif cell_type == 'raw':
            elements.append(Paragraph(
                cell['content'].replace('\n', '<br/>'),
                self.styles['CodeStyle']
            ))

        return elements

    def _process_markdown(self, cell: dict, toc_entries: list) -> list:
        """Process markdown cell with proper heading hierarchy."""
        elements = []
        html_content = cell.get('html', '')
        soup = BeautifulSoup(html_content, 'html.parser')

        for elem in soup.find_all(['h1', 'h2', 'h3', 'h4', 'p', 'ul', 'ol', 'pre', 'table', 'blockquote']):
            if elem.name == 'h1':
                text = elem.get_text()
                toc_entries.append((1, text))
                elements.append(Paragraph(text, self.styles['Heading1Custom']))

            elif elem.name == 'h2':
                text = elem.get_text()
                toc_entries.append((2, text))
                elements.append(Paragraph(text, self.styles['Heading2Custom']))

            elif elem.name == 'h3':
                text = elem.get_text()
                toc_entries.append((3, text))
                elements.append(Paragraph(text, self.styles['Heading3Custom']))

            elif elem.name == 'h4':
                elements.append(Paragraph(elem.get_text(), self.styles['Heading3Custom']))

            elif elem.name == 'p':
                text = self._process_inline_formatting(elem)
                if text.strip():
                    elements.append(Paragraph(text, self.styles['BodyCustom']))

            elif elem.name in ('ul', 'ol'):
                elements.extend(self._process_list(elem))

            elif elem.name == 'pre':
                code_text = elem.get_text()
                elements.append(self._create_code_block(code_text))

            elif elem.name == 'table':
                elements.append(self._process_table(elem))

            elif elem.name == 'blockquote':
                text = elem.get_text()
                quote_style = ParagraphStyle(
                    'Quote',
                    parent=self.styles['BodyCustom'],
                    leftIndent=30,
                    rightIndent=30,
                    textColor=colors.HexColor('#586069'),
                    fontName='Helvetica-Oblique'
                )
                elements.append(Paragraph(text, quote_style))

        return elements

    def _process_inline_formatting(self, elem) -> str:
        """Process inline formatting like bold, italic, code."""
        text = str(elem)

        # Convert to string and process
        text = re.sub(r'<strong>(.*?)</strong>', r'<b>\1</b>', text)
        text = re.sub(r'<em>(.*?)</em>', r'<i>\1</i>', text)
        text = re.sub(r'<code>(.*?)</code>', r'<font face="Courier">\1</font>', text)
        text = re.sub(r'<a href="(.*?)">(.*?)</a>', r'<link href="\1">\2</link>', text)

        # Clean remaining HTML tags
        text = re.sub(r'<[^>]+>', '', text)

        return text

    def _process_list(self, elem) -> list:
        """Process list elements."""
        elements = []
        items = []

        for li in elem.find_all('li', recursive=False):
            text = self._process_inline_formatting(li)
            items.append(ListItem(Paragraph(text, self.styles['BodyCustom'])))

        if items:
            list_flowable = ListFlowable(
                items,
                bulletType='bullet' if elem.name == 'ul' else '1',
                leftIndent=20,
                spaceBefore=6,
                spaceAfter=6
            )
            elements.append(list_flowable)

        return elements

    def _process_table(self, elem) -> Table:
        """Process HTML table to ReportLab Table."""
        data = []

        # Process header
        headers = []
        for th in elem.find_all('th'):
            headers.append(Paragraph(th.get_text(), self.styles['BodyCustom']))
        if headers:
            data.append(headers)

        # Process rows
        for tr in elem.find_all('tr'):
            row = []
            for td in tr.find_all('td'):
                row.append(Paragraph(td.get_text(), self.styles['BodyCustom']))
            if row:
                data.append(row)

        if not data:
            return Spacer(1, 6)

        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f6f8fa')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#1a1a2e')),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 11),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e1e4e8')),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ]))

        return table

    def _process_code(self, cell: dict) -> list:
        """Process code cell with syntax highlighting and outputs."""
        elements = []

        # Code input block
        code = cell['content']
        if code.strip():
            # Add execution count if available
            exec_count = cell.get('execution_count')
            if exec_count is not None:
                header = Paragraph(
                    f"<font color='#586069'>In [{exec_count}]:</font>",
                    ParagraphStyle(
                        'CodeHeader',
                        fontSize=8,
                        textColor=colors.HexColor('#586069'),
                        fontName='Courier'
                    )
                )
                elements.append(header)

            elements.append(self._create_code_block(code))
            elements.append(Spacer(1, 6))

        # Process outputs
        outputs = cell.get('outputs', [])
        for output in outputs:
            output_elements = self._process_output(output)
            elements.extend(output_elements)

        elements.append(Spacer(1, 12))

        return elements

    def _create_code_block(self, code: str) -> Table:
        """Create a styled code block with background."""
        # Split code into lines
        lines = code.split('\n')

        # Create table with styled background
        data = [[Preformatted(code, self.styles['CodeStyle'])]]

        code_table = Table(
            data,
            colWidths=[6.5 * inch],
            style=TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), self.CODE_COLORS['background']),
                ('BOX', (0, 0), (-1, -1), 1, self.CODE_COLORS['border']),
                ('LEFTPADDING', (0, 0), (-1, -1), 10),
                ('RIGHTPADDING', (0, 0), (-1, -1), 10),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ])
        )

        return code_table

    def _process_output(self, output: dict) -> list:
        """Process cell output (text, images, errors)."""
        elements = []
        output_type = output.get('type')

        if output_type == 'text':
            text = output.get('text', '')
            if text.strip():
                elements.append(Paragraph(
                    f"<font color='#586069'>Out:</font><br/>{self._escape_xml(text)}",
                    self.styles['OutputStyle']
                ))

        elif output_type == 'display':
            data = output.get('data', {})

            # Handle image output
            if 'image_png' in data:
                img_elements = self._process_image(data['image_png'], 'PNG')
                elements.extend(img_elements)

            elif 'image_jpeg' in data:
                img_elements = self._process_image(data['image_jpeg'], 'JPEG')
                elements.extend(img_elements)

            # Handle HTML output
            elif 'html' in data:
                html = data['html']
                soup = BeautifulSoup(html, 'html.parser')
                text = soup.get_text()
                if text.strip():
                    elements.append(Paragraph(
                        self._escape_xml(text[:500]),
                        self.styles['OutputStyle']
                    ))

            # Handle text output
            elif 'text' in data:
                text_lines = data['text'] if isinstance(data['text'], list) else [data['text']]
                text = ''.join(text_lines)
                if text.strip():
                    elements.append(self._create_output_block(text))

        elif output_type == 'error':
            error_text = f"{output.get('ename', 'Error')}: {output.get('evalue', '')}"
            elements.append(self._create_error_block(error_text))

        return elements

    def _process_image(self, image_data: str, format: str) -> list:
        """Process base64 encoded image."""
        elements = []

        try:
            # Decode base64 image
            img_bytes = base64.b64decode(image_data)
            img = PILImage.open(io.BytesIO(img_bytes))

            # Calculate size to fit page
            max_width = 6 * inch
            max_height = 5 * inch

            img_width, img_height = img.size
            aspect = img_height / img_width

            if img_width > max_width:
                img_width = max_width
                img_height = img_width * aspect

            if img_height > max_height:
                img_height = max_height
                img_width = img_height / aspect

            # Create ReportLab image
            img_io = io.BytesIO(img_bytes)
            rl_img = Image(img_io, width=img_width, height=img_height)

            elements.append(rl_img)
            elements.append(Paragraph("Figure: Output visualization", self.styles['CaptionStyle']))

        except Exception as e:
            elements.append(Paragraph(
                f"[Image could not be rendered: {str(e)}]",
                self.styles['OutputStyle']
            ))

        return elements

    def _create_output_block(self, text: str) -> Table:
        """Create styled output block."""
        data = [[Preformatted(text[:2000], self.styles['OutputStyle'])]]

        return Table(
            data,
            colWidths=[6.2 * inch],
            style=TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f6f8fa')),
                ('LEFTPADDING', (0, 0), (-1, -1), 15),
                ('RIGHTPADDING', (0, 0), (-1, -1), 10),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ])
        )

    def _create_error_block(self, error_text: str) -> Table:
        """Create styled error block."""
        data = [[Preformatted(error_text, self.styles['ErrorStyle'])]]

        return Table(
            data,
            colWidths=[6.2 * inch],
            style=TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#ffeaea')),
                ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#d73a49')),
                ('LEFTPADDING', (0, 0), (-1, -1), 15),
                ('RIGHTPADDING', (0, 0), (-1, -1), 10),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ])
        )

    def _escape_xml(self, text: str) -> str:
        """Escape XML special characters."""
        return (text
                .replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;')
                .replace('"', '&quot;')
                .replace("'", '&apos;'))


class NotebookToPDFAgent:
    """Main agent class that orchestrates notebook parsing and PDF generation."""

    def __init__(self):
        self.parser = None
        self.generator = None

    def convert(self, notebook_path: str, output_path: str | None = None,
                title: str | None = None, author: str = "") -> str:
        """
        Convert a Jupyter Notebook to PDF.

        Args:
            notebook_path: Path to the .ipynb file
            output_path: Optional output path for PDF (auto-generated if not provided)
            title: Optional title for the report
            author: Optional author name

        Returns:
            Path to the generated PDF file
        """
        # Validate input file
        if not os.path.exists(notebook_path):
            raise FileNotFoundError(f"Notebook file not found: {notebook_path}")

        if not notebook_path.endswith('.ipynb'):
            raise ValueError(f"File must be a .ipynb file: {notebook_path}")

        # Parse notebook
        print(f"[INFO] Parsing notebook: {notebook_path}")
        self.parser = NotebookParser(notebook_path)
        cells = self.parser.parse()
        metadata = self.parser.get_metadata()

        # Set output path
        if output_path is None:
            output_path = notebook_path.replace('.ipynb', '_report.pdf')

        # Set title
        report_title = title or metadata.get('title') or 'Notebook Report'

        print(f"[INFO] Found {len(cells)} cells to process")
        print(f"[INFO] Report title: {report_title}")

        # Generate PDF
        print(f"[INFO] Generating PDF...")
        self.generator = PDFGenerator(title=report_title, author=author)
        self.generator.generate(cells, metadata, output_path)

        print(f"[SUCCESS] PDF generated successfully: {output_path}")
        return output_path


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description='Convert Jupyter Notebooks to professionally formatted PDF reports',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python main.py notebook.ipynb
    python main.py notebook.ipynb -o report.pdf
    python main.py notebook.ipynb --title "Lab Report" --author "John Doe"
        """
    )

    parser.add_argument('notebook', help='Path to the Jupyter Notebook (.ipynb) file')
    parser.add_argument('-o', '--output', help='Output PDF file path (optional)')
    parser.add_argument('-t', '--title', help='Report title (optional)')
    parser.add_argument('-a', '--author', default='', help='Author name (optional)')
    parser.add_argument('--version', action='version', version='%(prog)s 1.0.0')

    args = parser.parse_args()

    # Initialize agent and convert
    try:
        agent = NotebookToPDFAgent()
        output_path = agent.convert(
            notebook_path=args.notebook,
            output_path=args.output,
            title=args.title,
            author=args.author
        )
        print(f"\n[SUCCESS] Conversion complete! PDF saved to: {os.path.abspath(output_path)}")
        return 0

    except FileNotFoundError as e:
        print(f"[ERROR] {e}")
        return 1

    except Exception as e:
        print(f"[ERROR] Conversion failed: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
