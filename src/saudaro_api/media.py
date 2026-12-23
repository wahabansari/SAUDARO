"""Upload checks (doc section 7). The type comes from the bytes, never from the name or Content-Type header."""

import hashlib
import io
import os
import uuid
from dataclasses import dataclass

import filetype
import pikepdf
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from saudaro_api.errors import AppError
from saudaro_api.security import FieldCrypto

Image.MAX_IMAGE_PIXELS = 36_000_000  # a decompression bomb is refused before it is decoded

IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
DOC_TYPES = {"application/pdf", "image/jpeg", "image/png"}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
ATTACHMENT_TYPES = {"application/pdf", "image/jpeg", "image/png", XLSX}
ORDER_FILE_TYPES = {"application/pdf", "image/jpeg", "image/png", XLSX, DOCX}
PHOTO_TYPES = {"image/jpeg", "image/png"}
_EXTENSIONS = {
    "application/pdf": "pdf",
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    XLSX: "xlsx",
    DOCX: "docx",
}
MAX_IMAGE_SIDE = 6000
MAX_PDF_PAGES = 30
IMAGE_SIZES = (1200, 600, 240)
CHUNK = 64 * 1024
_PDF_DANGER = {"/JavaScript", "/JS", "/Launch", "/OpenAction", "/AA", "/EmbeddedFile", "/RichMedia"}

MB = 1024 * 1024
LIMIT_PRODUCT_IMAGE = 8 * MB
LIMIT_LOGO = 2 * MB
LIMIT_COVER = 5 * MB
LIMIT_DOCUMENT = 10 * MB
LIMIT_ATTACHMENT = 20 * MB
LIMIT_ORDER_DOC = 15 * MB
LIMIT_PROOF = 10 * MB
LIMIT_REVIEW_PHOTO = 5 * MB


def too_large() -> AppError:
    return AppError("FILE_TOO_LARGE", "This file is too large.", 413)


def not_allowed() -> AppError:
    return AppError("FILE_TYPE_NOT_ALLOWED", "This file type is not allowed.", 415)


async def read_limited(upload: UploadFile, max_bytes: int) -> bytes:
    """Reads in chunks and stops as soon as the limit is passed, so a huge file never sits in memory."""
    parts: list[bytes] = []
    total = 0
    while chunk := await upload.read(CHUNK):
        total += len(chunk)
        if total > max_bytes:
            raise too_large()
        parts.append(chunk)
    if total == 0:
        raise AppError("VALIDATION_FAILED", "Some fields are invalid.", 422,
                       extra={"field_errors": [{"field": "file", "message": "The file is empty."}]})  # fmt: skip
    return b"".join(parts)


def detect_type(data: bytes, allowed: set[str]) -> str:
    kind = filetype.guess(data[:8192])
    if kind is None or kind.mime not in allowed:
        raise not_allowed()
    return str(kind.mime)


def extension(mime: str) -> str:
    return _EXTENSIONS[mime]


def scan(data: bytes) -> None:
    """The one place a malware scanner (ClamAV) plugs in later. Raise not_allowed() to refuse a file."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def display_name(name: str | None) -> str | None:
    """The original name is kept only as display text: no path, no control characters, 120 characters."""
    if not name:
        return None
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = "".join(ch for ch in base if ch.isprintable() and ch not in "<>")
    return cleaned[:120] or None


@dataclass(frozen=True)
class ProcessedImage:
    variants: dict[int, bytes]  # long side in pixels -> WebP bytes
    width: int
    height: int


def process_image(data: bytes, *, sizes: tuple[int, ...] = IMAGE_SIZES) -> ProcessedImage:
    """Decode, strip all metadata, fix rotation and re-encode to WebP. The original bytes are never kept."""
    try:
        with Image.open(io.BytesIO(data)) as probe:
            if max(probe.size) > MAX_IMAGE_SIDE:
                raise AppError("FILE_TOO_LARGE", "The image is larger than 6000 px.", 413)
            probe.load()
            upright = ImageOps.exif_transpose(probe)
            mode = "RGBA" if "A" in upright.getbands() else "RGB"
            fresh = Image.new(mode, upright.size)  # a new image carries none of the old EXIF, GPS or ICC data
            fresh.paste(upright.convert(mode))
    except Image.DecompressionBombError as exc:
        raise AppError("FILE_TOO_LARGE", "The image is larger than 6000 px.", 413) from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise not_allowed() from exc
    variants: dict[int, bytes] = {}
    for side in sizes:
        copy = fresh.copy()
        copy.thumbnail((side, side))
        out = io.BytesIO()
        copy.save(out, format="WEBP", quality=82, method=4)
        variants[side] = out.getvalue()
    return ProcessedImage(variants, fresh.width, fresh.height)


def inspect_pdf(data: bytes) -> None:
    """Looks inside a PDF without rendering anything. Refuses scripts, launch actions, encryption and long files."""
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
        raise not_allowed()
    try:
        with pikepdf.open(io.BytesIO(data)) as pdf:
            if pdf.is_encrypted or len(pdf.pages) > MAX_PDF_PAGES or len(pdf.pages) == 0:
                raise not_allowed()
            for obj in pdf.objects:
                if isinstance(obj, pikepdf.Dictionary | pikepdf.Stream) and _PDF_DANGER & {str(k) for k in obj}:
                    raise not_allowed()
    except pikepdf.PdfError as exc:  # includes password errors
        raise not_allowed() from exc


def check_document(data: bytes) -> str:
    """Type by content, then the extra checks for that type. Returns the mime type."""
    mime = detect_type(data, DOC_TYPES)
    if mime == "application/pdf":
        inspect_pdf(data)
    else:
        process_image(data, sizes=(240,))  # a corrupt or oversized picture is refused here
    scan(data)
    return mime


def inspect_xlsx(data: bytes) -> None:
    """A workbook must be a plain zip of XML parts: no macros, no embedded objects, and it must open read only."""
    import io
    import zipfile

    from openpyxl import load_workbook

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 200 * MB:  # a zip bomb
                raise not_allowed()
            names = {i.filename.lower() for i in archive.infolist()}
        if any(n.endswith("vbaproject.bin") or n.startswith("xl/embeddings/") for n in names):
            raise not_allowed()
        workbook = load_workbook(io.BytesIO(data), read_only=True, keep_vba=False, data_only=True)
        workbook.close()
    except AppError:
        raise
    except Exception as exc:  # a corrupt or hostile file is simply refused
        raise not_allowed() from exc


def inspect_docx(data: bytes) -> None:
    """A Word file must be a plain zip of XML parts: no macros and no embedded objects."""
    import io
    import zipfile

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 200 * MB:
                raise not_allowed()
            names = {i.filename.lower() for i in archive.infolist()}
        if "word/document.xml" not in names or any(
            n.endswith("vbaproject.bin") or n.startswith("word/embeddings/") for n in names
        ):
            raise not_allowed()
    except AppError:
        raise
    except Exception as exc:
        raise not_allowed() from exc


def check_order_file(data: bytes, *, photos_only: bool = False) -> str:
    """Order documents and evidence: PDF, JPG, PNG, XLSX or DOCX (photos only for review pictures)."""
    mime = detect_type(data, PHOTO_TYPES if photos_only else ORDER_FILE_TYPES)
    if mime == "application/pdf":
        inspect_pdf(data)
    elif mime == XLSX:
        inspect_xlsx(data)
    elif mime == DOCX:
        inspect_docx(data)
    else:
        process_image(data, sizes=(240,))
    scan(data)
    return mime


def check_attachment(data: bytes) -> str:
    """PDF, JPG, PNG or XLSX, by content. Returns the mime type."""
    mime = detect_type(data, ATTACHMENT_TYPES)
    if mime == "application/pdf":
        inspect_pdf(data)
    elif mime == XLSX:
        inspect_xlsx(data)
    else:
        process_image(data, sizes=(240,))
    scan(data)
    return mime


def new_object_path(company_id: str, mime: str) -> str:
    return f"{company_id}/{uuid.uuid4()}.{extension(mime)}"


def encrypt_file(crypto: FieldCrypto, data: bytes, *, context: str) -> tuple[bytes, bytes]:
    """AES-256-GCM with a fresh data key per file. Returns (stored bytes, wrapped data key).

    The data key is wrapped by the Module 1 field keyring, so a copy of the bucket alone cannot be read.
    """
    data_key = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    sealed = nonce + AESGCM(data_key).encrypt(nonce, data, context.encode())
    return sealed, crypto.encrypt(data_key.hex(), context=context)


def decrypt_file(crypto: FieldCrypto, sealed: bytes, wrapped_key: bytes, *, context: str) -> bytes:
    data_key = bytes.fromhex(crypto.decrypt(wrapped_key, context=context))
    return AESGCM(data_key).decrypt(sealed[:12], sealed[12:], context.encode())
