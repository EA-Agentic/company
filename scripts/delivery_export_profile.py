"""Fixed workbench-export-v2. Markdown is data, never an HTML or URI input."""
from html import escape
from io import BytesIO
from pathlib import Path
import os
import re
from zipfile import ZIP_STORED, ZipFile, ZipInfo


def blocks(lines):
    if len(lines) > 4000:
        raise ValueError("DOCUMENT_PARAGRAPH_LIMIT")
    code = False
    columns = None
    for line in lines:
        if len(line) > 4096 or any(c in "\ufffe\uffff" for c in line):
            raise ValueError("DOCUMENT_LINE_INVALID")
        line = line.expandtabs(4)
        if line.startswith("```"):
            code = not code
            columns = None
            continue
        if code:
            yield "code", [line]
        elif line.startswith("|") and line.endswith("|"):
            cells = [c.strip() for c in line[1:-1].split("|")]
            if len(cells) > 6 or any(len(c) > 200 for c in cells) or columns not in (None, len(cells)):
                raise ValueError("DOCUMENT_TABLE_LIMIT")
            columns = len(cells)
            if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                yield "row", cells
        else:
            columns = None
            title = re.fullmatch(r"#{1,6}\s+(.+)", line)
            if title:
                yield "heading", [title[1]]
            elif line.startswith(("- ", "* ")):
                yield "list", ["\u2022 " + line[2:]]
            else:
                # Links, HTML and image syntax remain literal inert text.
                yield "text", [line]


def pdf(document):
    import reportlab
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas

    fonts = Path(reportlab.__file__).parent / "fonts"
    if os.getenv("SOURCE_DATE_EPOCH", "").strip() not in ("", "946684800"):
        raise ValueError("EXPORT_PROFILE_EPOCH")
    if reportlab.Version != "4.4.10":
        raise ValueError("EXPORT_PROFILE_VERSION")
    for name in ("Vera", "VeraBd"):
        path = fonts / (name + ".ttf")
        if not path.is_file():
            raise ValueError("EXPORT_FONT_MISSING")
        pdfmetrics.registerFont(TTFont(name, str(path)))

    output = BytesIO()
    canvas = Canvas(output, pagesize=(595, 842), invariant=True, pageCompression=0, pdfVersion=(1, 4))
    canvas.setTitle("Native document export")
    y = 790

    def wrap(value, width, font, size):
        face = pdfmetrics.getFont(font).face
        line, used = "", 0
        for char in value:
            if ord(char) not in face.charToGlyph:
                raise ValueError("EXPORT_FONT_UNSUPPORTED")
            advance = face.charWidths[ord(char)] * size / 1000
            if used + advance > width:
                split = line.rfind(" ") + 1
                if split <= len(line) // 3:
                    split = len(line)
                yield line[:split]
                line = line[split:]
                used = sum(face.charWidths[ord(c)] for c in line) * size / 1000
            line += char
            used += advance
        yield line

    previous = None
    for kind, cells in document:
        if previous != kind and previous in ("row", "code"):
            y -= 5
        previous = kind
        width = 515 / len(cells)
        font, size = ("VeraBd", 14) if kind == "heading" else ("Vera", 9.5)
        rows = [list(wrap(value, width - 12, font, size)) for value in cells]
        step = 21 if kind == "heading" else 15
        row_count = max(map(len, rows))
        for i in range(row_count):
            if (y < 46 or (kind == "row" and i == 0 and y - (row_count - 1) * step < 46)
                    or (kind == "heading" and i == 0 and y < 82)):
                if canvas.getPageNumber() >= 80:
                    raise ValueError("DOCUMENT_PAGE_LIMIT")
                canvas.showPage()
                y = 790
            canvas.setFont(font, size)
            for column, parts in enumerate(rows):
                x = 40 + width * column
                if kind in ("row", "code"):
                    canvas.setFillColorRGB(*((.90, .95, .96) if kind == "row" else (.96, .96, .96)))
                    canvas.rect(x, y - 4, width - 1, step, fill=1, stroke=0)
                if i < len(parts):
                    canvas.setFillColorRGB(.06, .16, .24)
                    canvas.drawString(x + 5, y, parts[i])
            y -= step
        y -= 1 if kind == "row" else 3
    canvas.save()
    return output.getvalue()


def docx(document):
    def paragraph(value, kind):
        props = {"heading": '<w:b/><w:sz w:val="28"/>',
                 "code": '<w:rFonts w:ascii="Courier New" w:hAnsi="Courier New"/>'}.get(kind, "")
        return (f'<w:p><w:r><w:rPr>{props}</w:rPr><w:t xml:space="preserve">'
                f'{escape(value)}</w:t></w:r></w:p>')

    parts = []
    table = False
    for kind, cells in document:
        if kind == "row":
            if not table:
                parts.append('<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/>'
                             '<w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>'
                             + ('<w:gridCol w:w="%d"/>' % (9000 // len(cells))) * len(cells)
                             + '</w:tblGrid>')
                table = True
            parts.append('<w:tr>' + ''.join('<w:tc>' + paragraph(c, kind) + '</w:tc>'
                                             for c in cells) + '</w:tr>')
        else:
            if table:
                parts.append('</w:tbl>')
                table = False
            parts.append(paragraph(cells[0], kind))
    if table:
        parts.append('</w:tbl><w:p/>')
    members = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
            'wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            'officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body>' + ''.join(parts) + '</w:body></w:document>',
    }
    output = BytesIO()
    with ZipFile(output, "w", compression=ZIP_STORED) as archive:
        for name, value in members.items():
            entry = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            archive.writestr(entry, value.encode("utf-8"))
    return output.getvalue()


def render(lines, capability):
    return {"document.pdf": pdf, "document.docx": docx}[capability](blocks(lines))
