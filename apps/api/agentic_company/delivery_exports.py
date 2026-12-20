"""Re-authorize Markdown deliveries and check the fixed offline export envelope."""

from hashlib import sha256
from io import BytesIO
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile, ZIP_STORED

from fastapi import HTTPException
from sqlalchemy import select

from agentic_company.mission_delivery_models import MissionDocumentOutputRow
from agentic_company.mission_documents import document_bytes

PROFILE = "workbench-export-v2"
MEDIA_TYPES = {
    "document.pdf": "application/pdf",
    "document.docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def delivery_pin(session, workspace_id, artifact_id, actor, *, run_id=None):
    rows = session.scalars(select(MissionDocumentOutputRow).where(
        MissionDocumentOutputRow.workspace_id == workspace_id,
        MissionDocumentOutputRow.artifact_id == artifact_id,
    ).execution_options(populate_existing=True).limit(2)).all()
    if len(rows) != 1 or rows[0].media_type != "text/markdown":
        raise HTTPException(409, "EXPORT_REQUIRES_MARKDOWN_DELIVERY")
    output = rows[0]
    if run_id is not None and output.run_id != run_id:
        raise HTTPException(409, "EXPORT_REQUIRES_DELIVERY_RUN")
    document_bytes(session, output, actor)
    return {
        "profile": PROFILE,
        "document_id": output.id,
        "revision": output.revision,
        "source_manifest_sha256": sha256(output.source_refs_json.encode()).hexdigest(),
    }


def validate_export(data, capability):
    # The isolated renderer's output is reproduced byte-for-byte by the
    # operator runner before signing. Avoid general PDF parsing in the API.
    if capability == "document.pdf":
        if (not data.startswith(b"%PDF-1.4\n") or not data.endswith(b"%%EOF\n")
                or b"/Type /Catalog" not in data or b"/Type /Page" not in data
                or b"/FontFile2" not in data or b"startxref\n" not in data):
            raise ValueError("Invalid fixed PDF envelope")
        return
    if not data.startswith(b"PK\x03\x04"):
        raise ValueError("Invalid DOCX signature")
    try:
        with ZipFile(BytesIO(data)) as archive:
            names = ["[Content_Types].xml", "_rels/.rels", "word/document.xml"]
            if archive.namelist() != names:
                raise ValueError("Unexpected DOCX parts")
            for part in archive.infolist():
                if part.compress_type != ZIP_STORED or part.flag_bits or part.file_size > len(data):
                    raise ValueError("Invalid DOCX storage")
                raw = archive.read(part)
                if b"<!" in raw or b'TargetMode="External"' in raw:
                    raise ValueError("Unexpected DOCX markup")
                root = ElementTree.fromstring(raw.decode("utf-8"))
                if part.filename == names[-1] and root.tag != (
                        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}document"):
                    raise ValueError("Invalid DOCX document")
    except (BadZipFile, ElementTree.ParseError, RuntimeError, LookupError) as error:
        raise ValueError("Invalid fixed DOCX envelope") from error
