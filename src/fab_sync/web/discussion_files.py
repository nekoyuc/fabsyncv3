"""Bounded admission and private reading of Discussion attachments."""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import zipfile
import zlib
from xml.etree import ElementTree


MAX_ATTACHMENTS = 4
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_ATTACHMENT_BODY = 4 * ((MAX_ATTACHMENT_BYTES + 2) // 3) + 128 * 1024
MAX_ATTACHMENT_TEXT = 48000
MAX_DOCX_XML = 4 * 1024 * 1024
MAX_PDF_PAGES = 100
MAX_PREVIEW_BYTES = 3 * 1024 * 1024
MEDIA_TYPES = {
    '.pdf': 'application/pdf',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.txt': 'text/plain',
    '.md': 'text/markdown',
    '.csv': 'text/csv',
}
WORD = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
WORD_STRICT = '{http://purl.oclc.org/ooxml/wordprocessingml/main}'


def _plain_text(body):
    try:
        value = body.decode('utf-16' if body.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig')
    except UnicodeError:
        raise ValueError('Text attachments need UTF-8 or BOM-marked UTF-16 encoding.') from None
    if re.search(r'[\x00-\x08\x0b\x0e-\x1f\x7f]', value):
        raise ValueError('This attachment is not a plain text document.')
    return value


def _word_body(body):
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            content = archive.getinfo('[Content_Types].xml')
            document = archive.getinfo('word/document.xml')
            if content.file_size > MAX_DOCX_XML or document.file_size > MAX_DOCX_XML:
                raise ValueError('The Word document contains too much XML to read safely.')
            with archive.open(document) as stream:
                raw = stream.read(MAX_DOCX_XML + 1)
    except (KeyError, OSError, EOFError, zipfile.BadZipFile, NotImplementedError, RuntimeError, zlib.error):
        raise ValueError('Choose a readable Word DOCX document.') from None
    if len(raw) > MAX_DOCX_XML:
        raise ValueError('The Word document contains too much XML to read safely.')
    if re.search(br'<!\s*(?:DOCTYPE|ENTITY)', raw.replace(b'\x00', b''), flags=re.I):
        raise ValueError('Word XML with custom entity definitions is unsupported.')
    try:
        root = ElementTree.fromstring(raw)
    except (ElementTree.ParseError, LookupError):
        raise ValueError('The Word document contains unreadable XML.') from None
    ns = root.tag.removesuffix('document')
    doc_body = root.find(ns + 'body') if ns in {WORD, WORD_STRICT} else None
    if doc_body is None:
        raise ValueError('Choose a Word DOCX with a main document body.')
    return ns, doc_body


def parse_uploads(value):
    """Validate the ordered file list and return (metadata, exact bytes) pairs."""
    if not isinstance(value, list) or len(value) > MAX_ATTACHMENTS:
        raise ValueError('Attach up to four documents in one message.')
    result = []
    remaining = MAX_ATTACHMENT_BYTES
    for item in value:
        if not isinstance(item, dict) or set(item) != {'filename', 'content_base64'}:
            raise ValueError('Supply a filename and file contents for each document.')
        name, encoded = item['filename'], item['content_base64']
        if (not isinstance(name, str) or not name.strip() or len(name) > 200 or name.startswith('.')
                or '/' in name or '\\' in name or re.search(r'[\x00-\x1f\x7f]', name)):
            raise ValueError('Use a filename without folders or control characters.')
        suffix = Path(name).suffix.lower()
        if suffix not in MEDIA_TYPES:
            raise ValueError('Choose a PDF, DOCX, TXT, Markdown, or CSV document.')
        if not isinstance(encoded, str) or not encoded:
            raise ValueError('Choose a nonempty document.')
        if len(encoded) > 4 * ((remaining + 2) // 3):
            raise ValueError('Documents in one message must total at most 10 MiB.')
        try:
            body = base64.b64decode(encoded, validate=True)
        except ValueError:
            raise ValueError('The uploaded document data is invalid.') from None
        if not body or len(body) > remaining:
            raise ValueError('Documents must be nonempty and total at most 10 MiB.')
        if suffix == '.pdf':
            if not re.match(br'%PDF-\d\.\d(?:\r|\n|\s)', body):
                raise ValueError('Choose a PDF document with a valid PDF header.')
        elif suffix == '.docx':
            _word_body(body)
        else:
            _plain_text(body)
        remaining -= len(body)
        result.append(({'filename': name, 'size': len(body), 'sha256': hashlib.sha256(body).hexdigest(),
                        'mime': MEDIA_TYPES[suffix]}, body))
    return result


def _docx_text(body):
    ns, document = _word_body(body)
    lines = []
    length = 0
    for paragraph in document.iter(ns + 'p'):
        line = ''.join((element.text or '') if element.tag == ns + 't' else
                       '\t' if element.tag == ns + 'tab' else
                       '\n' if element.tag in {ns + 'br', ns + 'cr'} else ''
                       for element in paragraph.iter())
        length += len(line) + bool(lines)
        lines.append(line)
        if length > MAX_ATTACHMENT_TEXT:
            break
    return '\n'.join(lines)


def _inspect_pdf(body):
    from ..capability_sandbox import SandboxUnavailable, kill_worker, sandbox_command

    source = Path(__file__).resolve()
    media = source.parents[1] / 'url_media.py'
    args = sandbox_command(['/usr/bin/python3', '-I', '/worker/discussion_files.py'],
                           [(source, '/worker/discussion_files.py'), (media, '/worker/url_media.py')])
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, env={'PATH': '/usr/bin:/bin'}, start_new_session=True) as process:
        try:
            output, _ = process.communicate(body, timeout=40)
        except subprocess.TimeoutExpired:
            kill_worker(process)
            raise ValueError('The PDF reader exceeded its time limit.') from None
    if process.returncode or len(output) > 4 * ((MAX_PREVIEW_BYTES + 2) // 3) + 6 * MAX_ATTACHMENT_TEXT + 16384:
        raise SandboxUnavailable('The isolated reader could not inspect this PDF.')
    result = json.loads(output)
    result['visuals'] = [(label, base64.b64decode(image, validate=True)) for label, image in result['visuals']]
    return result


def inspect_upload(filename, body):
    """Return bounded text and available page images. Preserve originals on failure."""
    from ..capability_sandbox import SandboxUnavailable

    suffix = Path(filename).suffix.lower()
    try:
        if suffix == '.pdf':
            return _inspect_pdf(body)
        value = _docx_text(body) if suffix == '.docx' else _plain_text(body)
        coverage = ('Main Word document text. Formatting, drawings, and embedded objects are omitted.'
                    if suffix == '.docx' else 'Plain text document.')
        if len(value) > MAX_ATTACHMENT_TEXT:
            coverage += f' First {MAX_ATTACHMENT_TEXT:,} characters shown.'
        return {'text': value[:MAX_ATTACHMENT_TEXT], 'visuals': [], 'coverage': coverage}
    except (OSError, ValueError, SandboxUnavailable):
        return {'text': '', 'visuals': [], 'coverage': 'Original available for download.',
                'warning': 'FabSync could not extract a readable preview of this document.'}


def _pdf_worker(body):
    """Run only inside the disposable PDF sandbox."""
    import resource
    import runpy
    import tempfile
    from PIL import Image

    media = runpy.run_path('/worker/url_media.py')
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_ATTACHMENT_BYTES, MAX_ATTACHMENT_BYTES))
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / 'document.pdf'
        source.write_bytes(body)
        info = media['command'](['/usr/bin/pdfinfo', str(source)]).decode('utf-8', 'replace')
        match = re.search(r'^Pages:\s+(\d+)', info, re.M)
        if not match or int(match[1]) < 1:
            raise ValueError('PDF page count is unavailable.')
        pages = int(match[1])
        text_path = source.with_suffix('.txt')
        text_failed = False
        try:
            media['command'](['/usr/bin/pdftotext', '-f', '1', '-l', str(min(pages, MAX_PDF_PAGES)),
                              '-enc', 'UTF-8', '-layout', str(source), str(text_path)], timeout=12)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            text_failed = True
        value = ''
        if text_path.is_file():
            with text_path.open(encoding='utf-8', errors='replace') as stream:
                value = stream.read(MAX_ATTACHMENT_TEXT + 1)
        clipped = len(value) > MAX_ATTACHMENT_TEXT
        value = value[:MAX_ATTACHMENT_TEXT].strip()
        try:
            media['command'](['/usr/bin/pdftoppm', '-f', '1', '-l', str(min(pages, 3)),
                              '-scale-to', '1550', '-png', str(source), str(source.with_suffix(''))], timeout=16)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        budget = MAX_PREVIEW_BYTES
        visuals = []
        for raster in sorted(source.parent.glob('document-*.png')):
            try:
                page = int(raster.stem.split('-')[-1])
                label = f'PDF page {page}'
                with Image.open(raster) as image:
                    visual = media['preview'](image, {}, 'pdf_page', label, {'page': page})
                encoded = visual['image_base64']
                size = len(encoded) * 3 // 4
                if size <= budget:
                    visuals.append((label, encoded))
                    budget -= size
            except (OSError, ValueError):
                continue
    coverage = f'PDF has {pages} page(s).'
    if value:
        coverage += f' Text extracted from up to the first {min(pages, MAX_PDF_PAGES)} page(s).'
        if clipped:
            coverage += f' First {MAX_ATTACHMENT_TEXT:,} characters shown.'
    if visuals:
        coverage += ' Image previews: ' + ', '.join(label for label, _ in visuals) + '.'
    result = {'text': value, 'visuals': visuals, 'coverage': coverage}
    if not value:
        result['warning'] = 'No readable text was extracted. Use the available page previews or the original PDF.'
    elif text_failed:
        result['warning'] = 'Text extraction ended early. Use the original PDF for the rest.'
    return result


if __name__ == '__main__':
    import sys

    uploaded = sys.stdin.buffer.read(MAX_ATTACHMENT_BYTES + 1)
    if not 0 < len(uploaded) <= MAX_ATTACHMENT_BYTES:
        raise SystemExit('PDF input exceeded its byte limit.')
    print(json.dumps(_pdf_worker(uploaded)))
