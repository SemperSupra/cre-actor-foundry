"""Bounded, read-only legacy-document identity probe. Never executes/converts input.

Classification by directory/package evidence is a *candidate* identity, not a
complete parser or assertion that Office will open a file without repair. Before
conversion, a trusted format reader must independently establish version,
encryption/macros/signatures, supported semantics and a source witness. The
immutable bytes/hash must be used or reverified; do not convert the pathname
blindly.  Public-safe synthetic lab only; no external inputs needed by tests.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import stat
import struct
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

MAX_FILE = 64 * 1024 * 1024
MAX_XML = 1024 * 1024
MAX_ZIP_ENTRIES = 10000
MAX_ZIP_UNCOMPRESSED = 256 * 1024 * 1024
MAX_CFB_DIR = 4 * 1024 * 1024
CFB_MAGIC = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
FREE, END, FAT, DIF = 0xffffffff, 0xfffffffe, 0xfffffffd, 0xfffffffc
CT_NS = 'http://schemas.openxmlformats.org/package/2006/content-types'
MSP_NS = 'http://schemas.microsoft.com/project'

# Content types identify the actual format rather than the filename suffix.
OOXML = {
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml': ('docx', 'word/document.xml'),
    'application/vnd.openxmlformats-officedocument.wordprocessingml.template.main+xml': ('dotx', 'word/document.xml'),
    'application/vnd.ms-word.document.macroEnabled.main+xml': ('docm', 'word/document.xml'),
    'application/vnd.ms-word.template.macroEnabledTemplate.main+xml': ('dotm', 'word/document.xml'),
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml': ('xlsx', 'xl/workbook.xml'),
    'application/vnd.openxmlformats-officedocument.spreadsheetml.template.main+xml': ('xltx', 'xl/workbook.xml'),
    'application/vnd.ms-excel.sheet.macroEnabled.main+xml': ('xlsm', 'xl/workbook.xml'),
    'application/vnd.ms-excel.template.macroEnabled.main+xml': ('xltm', 'xl/workbook.xml'),
    'application/vnd.ms-excel.sheet.binary.macroEnabled.main': ('xlsb', 'xl/workbook.bin'),
    'application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml': ('pptx', 'ppt/presentation.xml'),
    'application/vnd.openxmlformats-officedocument.presentationml.template.main+xml': ('potx', 'ppt/presentation.xml'),
    'application/vnd.openxmlformats-officedocument.presentationml.slideshow.main+xml': ('ppsx', 'ppt/presentation.xml'),
    'application/vnd.ms-powerpoint.presentation.macroEnabled.main+xml': ('pptm', 'ppt/presentation.xml'),
    'application/vnd.ms-powerpoint.template.macroEnabled.main+xml': ('potm', 'ppt/presentation.xml'),
    'application/vnd.ms-powerpoint.slideshow.macroEnabled.main+xml': ('ppsm', 'ppt/presentation.xml'),
    'application/vnd.ms-visio.drawing.main+xml': ('vsdx', 'visio/document.xml'),
    'application/vnd.ms-visio.template.main+xml': ('vstx', 'visio/document.xml'),
    'application/vnd.ms-visio.stencil.main+xml': ('vssx', 'visio/document.xml'),
    'application/vnd.ms-visio.drawing.macroEnabled.main+xml': ('vsdm', 'visio/document.xml'),
    'application/vnd.ms-visio.template.macroEnabled.main+xml': ('vstm', 'visio/document.xml'),
    'application/vnd.ms-visio.stencil.macroEnabled.main+xml': ('vssm', 'visio/document.xml'),
}
TARGET = {'doc': 'docx', 'xls': 'xlsx', 'ppt': 'pptx', 'vsd': 'vsdx', 'mpp': 'mpp'}
# Some legacy template suffixes share indistinguishable directory fingerprints;
# never claim an exact document-vs-template identity without a trusted reader.
FAMILY_SUFFIX = {'doc': {'doc', 'dot'}, 'xls': {'xls', 'xlt'}, 'ppt': {'ppt', 'pot', 'pps'},
                 'vsd': {'vsd', 'vst', 'vss'}, 'mpp': {'mpp', 'mpt'}, 'mspdi': {'xml', 'mspdi'}}


class ProbeError(ValueError):
    pass


@dataclass(frozen=True)
class Receipt:
    sha256: str
    size: int
    suffix: str
    detected_format: str
    container: str
    status: str
    reasons: tuple[str, ...]
    evidence: tuple[str, ...]
    target_hint: str | None = None
    reader_preflight_required: bool = True
    conversion_authorized: bool = False

    def to_dict(self):
        d = vars(self).copy()
        d['reasons'] = list(self.reasons)
        d['evidence'] = list(self.evidence)
        return d


@dataclass(frozen=True)
class SourceSnapshot:
    """Immutable bounded bytes + identity receipt, not a live path capability."""
    data: bytes
    receipt: Receipt


def _suffix(name):
    return Path(name).suffix.lower().lstrip('.')


def _xml(data):
    # Reject DTD/entity declarations even though ElementTree does not resolve
    # external entities. This avoids expansion and ambiguity in admission.
    if len(data) > MAX_XML:
        raise ProbeError('XML inspection budget exceeded')
    # OOXML metadata must be UTF-8/ASCII for this narrow scanner; reject NUL
    # encodings instead of accidentally missing a declaration in UTF-16.
    if b'\x00' in data or b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():
        raise ProbeError('unsupported XML encoding/declaration')
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise ProbeError('malformed XML') from exc


def _zip(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ZIP_ENTRIES or sum(e.file_size for e in entries) > MAX_ZIP_UNCOMPRESSED:
                raise ProbeError('ZIP inspection budget exceeded')
            names = {}
            for e in entries:
                name = e.filename
                segments = name.rstrip('/').split('/')
                # Reject duplicate case-insensitive paths, even though no ZIP
                # extraction occurs; readers may disagree on part identity.
                if (not name or name.startswith('/') or '\\' in name or ':' in name or
                    any(s in ('', '.', '..') for s in segments) or
                    name.casefold() in names or stat.S_ISLNK(e.external_attr >> 16)):
                    raise ProbeError('unsafe or ambiguous ZIP part identity')
                if e.flag_bits & 1:
                    return 'unknown', ('encrypted ZIP member',), ('ZIP',)
                names[name.casefold()] = e
            manifest = names.get('[content_types].xml')
            if not manifest or manifest.filename != '[Content_Types].xml':
                return 'unknown', ('not a recognized OOXML package',), ('ZIP',)
            if manifest.file_size > MAX_XML:
                raise ProbeError('manifest budget exceeded')
            with archive.open(manifest) as f:
                root = _xml(f.read(MAX_XML + 1))
            if root.tag != f'{{{CT_NS}}}Types':
                raise ProbeError('invalid OOXML content types root')
            parts, found = set(), []
            for el in root.findall(f'{{{CT_NS}}}Override'):
                part = el.get('PartName', '')
                mime = el.get('ContentType', '')
                if not part.startswith('/') or not mime or part.casefold() in parts:
                    raise ProbeError('ambiguous OOXML part declaration')
                parts.add(part.casefold())
                if mime in OOXML:
                    typ, expected = OOXML[mime]
                    if part != '/' + expected or expected not in names or names[expected].filename != expected:
                        raise ProbeError('declared main part missing or unexpected')
                    if names[expected].file_size == 0:
                        raise ProbeError('empty OOXML main part')
                    found.append((typ, expected))
            if len(found) != 1:
                return 'unknown', ('no unique recognized OOXML main part',), ('ZIP',)
            typ, part = found[0]
            reasons = []
            # Macro-enabled and signed artefacts remain preserve-only, even if
            # the ZIP is mislabeled or contains no immediately visible payload.
            if typ in {'docm', 'dotm', 'xlsm', 'xltm', 'xlsb', 'pptm', 'potm', 'ppsm', 'vsdm', 'vstm', 'vssm'} or any('vbaproject' in n or '/macros/' in n for n in names):
                reasons.append('macro-enabled package or VBA part')
            if any(n.startswith('_xmlsignatures/') or '/_xmlsignatures/' in n or 'vbaprojectsignature' in n for n in names):
                reasons.append('signature part present')
            return typ, tuple(reasons), ('ZIP', 'OOXML declared main part: ' + part)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, UnicodeError) as exc:
        raise ProbeError('malformed/unsupported ZIP') from exc


def _cfb_paths(data):
    """Read bounded CFB directory topology and stream names (not stream content).

    File-format reader remains necessary. The parser will not classify or
    allocate file contents from individual evidence streams; directory entries
    alone are never proof of format fidelity, plaintext, or absence of macros.
    """
    if len(data) < 512 or data[:8] != CFB_MAGIC:
        raise ProbeError('invalid CFB header')
    u16 = lambda at: struct.unpack_from('<H', data, at)[0]
    u32 = lambda at: struct.unpack_from('<I', data, at)[0]
    major, byte_order, shift, mini = u16(26), u16(28), u16(30), u16(32)
    if (major, shift) not in ((3, 9), (4, 12)) or byte_order != 0xfffe or mini != 6 or u32(56) != 4096:
        raise ProbeError('unsupported CFB geometry')
    sec = 1 << shift
    if len(data) < sec * 2 or len(data) % sec:
        raise ProbeError('truncated CFB')
    count = len(data) // sec - 1
    nfat, start_dir, ndir, start_dif, ndif = u32(44), u32(48), u32(40), u32(68), u32(72)
    if (not 0 < nfat <= count or not 0 <= ndif <= count or (major == 3 and ndir != 0) or
        nfat * sec > MAX_CFB_DIR or ndif * sec > MAX_CFB_DIR):
        raise ProbeError('invalid CFB allocation counts')
    def sector(i):
        if i >= count:
            raise ProbeError('out-of-range CFB sector')
        return data[(i + 1) * sec:(i + 2) * sec]
    def words(b):
        return struct.unpack('<' + 'I' * (len(b) // 4), b)
    fat_ids = [i for i in words(data[76:512]) if i != FREE]
    dif_ids, at = set(), start_dif
    for _ in range(ndif):
        if at in dif_ids or at >= count:
            raise ProbeError('cyclic/out-of-range CFB DIFAT')
        dif_ids.add(at)
        ints = words(sector(at))
        fat_ids.extend(i for i in ints[:-1] if i != FREE)
        at = ints[-1]
        if len(fat_ids) > nfat:
            raise ProbeError('CFB FAT count mismatch')
    if ((ndif and at != END) or (not ndif and start_dif not in (END, FREE)) or
        len(fat_ids) != nfat or len(set(fat_ids)) != nfat or set(fat_ids) & dif_ids or any(i >= count for i in fat_ids)):
        raise ProbeError('CFB FAT/DIFAT inconsistency')
    fat_set = set(fat_ids)
    fat = [v for i in fat_ids for v in words(sector(i))]
    if len(fat) < count or any(fat[i] != FAT for i in fat_ids) or any(fat[i] != DIF for i in dif_ids):
        raise ProbeError('CFB allocation marker mismatch')
    at, seen, chunks = start_dir, set(), []
    while at != END:
        if at in seen or at >= count or at in fat_set or at in dif_ids or (len(chunks) + 1) * sec > MAX_CFB_DIR:
            raise ProbeError('CFB directory chain invalid or over budget')
        seen.add(at)
        chunks.append(sector(at))
        at = fat[at]
    if not chunks or (major == 4 and len(chunks) != ndir):
        raise ProbeError('CFB directory count mismatch')
    d = b''.join(chunks)
    entries = []
    for i in range(0, len(d), 128):
        e = d[i:i+128]
        n, kind = struct.unpack_from('<H', e, 64)[0], e[66]
        if kind == 0:
            entries.append(None)
            continue
        if kind not in (1, 2, 5) or not 2 <= n <= 64 or n % 2 or e[n-2:n] != b'\x00\x00':
            raise ProbeError('invalid CFB directory entry')
        try:
            name = e[:n-2].decode('utf-16le')
        except UnicodeError as exc:
            raise ProbeError('invalid CFB entry name') from exc
        if not name or '\x00' in name or '/' in name or '\\' in name:
            raise ProbeError('unsafe CFB entry name')
        left, right, child = struct.unpack_from('<III', e, 68)
        stream_at = struct.unpack_from('<I', e, 116)[0]
        size = struct.unpack_from('<Q', e, 120)[0]
        if kind == 2 and (size > len(data) or (size and stream_at >= 0xfffffffa)):
            raise ProbeError('implausible CFB stream size/location')
        entries.append((name, kind, left, right, child, size))
    if not entries or not entries[0] or entries[0][1] != 5 or entries[0][0].casefold() != 'root entry':
        raise ProbeError('invalid CFB root')
    if entries[0][2] != FREE or entries[0][3] != FREE:
        raise ProbeError('unexpected CFB root sibling')
    # Iterative graph traversal: no recursion, no cyclic or multiply-owned
    # nodes, cap hierarchy depth. Reject orphan active entries (conservative).
    visited = {0}
    paths = {}
    pending = [(entries[0][4], ())]
    while pending:
        idx, parent = pending.pop()
        if idx == FREE:
            continue
        if idx in visited or idx >= len(entries) or not entries[idx] or len(parent) > 32:
            raise ProbeError('CFB directory graph invalid')
        visited.add(idx)
        name, kind, left, right, child, size = entries[idx]
        if kind == 5 or (kind == 2 and child != FREE):
            raise ProbeError('invalid CFB entry type/children')
        path = parent + (name.casefold(),)
        if path in paths:
            raise ProbeError('duplicate CFB entry identity')
        paths[path] = (kind, size)
        pending.extend(((left, parent), (right, parent)))
        if kind == 1:
            pending.append((child, path))
    if len(visited) != sum(e is not None for e in entries):
        raise ProbeError('orphan CFB directory entry')
    return paths


def _cfb(data):
    paths = _cfb_paths(data)
    top = {p[0] for p, (k, size) in paths.items() if len(p) == 1 and k == 2 and size > 0}
    if 'encryptioninfo' in top or 'encryptedpackage' in top:
        return 'unknown', ('encrypted Office container',), ('CFB directory',)
    found = []
    if 'worddocument' in top and top & {'0table', '1table'}:
        found.append(('doc', 'WordDocument + 0Table/1Table'))
    if top & {'workbook', 'book'}:
        found.append(('xls', 'Workbook/Book'))
    if {'powerpoint document', 'current user'} <= top:
        found.append(('ppt', 'PowerPoint Document + Current User'))
    if 'visiodocument' in top:
        found.append(('vsd', 'VisioDocument'))
    # Project MPP 9/12/14 family candidate only: variant storage and nested
    # TBkndTask + nonempty FixedData and VarMeta streams. This is not a version
    # determination; other variants are UNKNOWN rather than filename-guessed.
    for p, (k, _) in paths.items():
        if len(p) == 2 and k == 1 and p[0].strip() in {'19', '112', '114'} and p[1] == 'tbkndtask':
            if all(paths.get(p + (s,), (0, 0))[0] == 2 and paths[p + (s,)][1] > 0 for s in ('fixeddata', 'varmeta')):
                found.append(('mpp', 'project variant/TBkndTask/FixedData+VarMeta'))
                break
    if len(found) != 1:
        reason = 'no unique recognized legacy stream family' if not found else 'multiple legacy stream families'
        return 'unknown', (reason,), ('CFB directory',)
    typ, witness = found[0]
    reasons = []
    # Inspect all nested directory names as well as root, even though nested
    # embedded docs must not influence the primary format classification.
    if any(any(n in {'vba', 'macros', '_vba_project_cur', '_vba_project'} or 'vbaproject' in n for n in p) for p in paths):
        reasons.append('macro/VBA directory indicator')
    if any(any('digitalsignature' in n or 'vbaprojectsignature' in n or n == '_xmlsignatures' for n in p) for p in paths):
        reasons.append('signature directory indicator')
    return typ, tuple(reasons), ('CFB directory', witness)


def probe_bytes(data: bytes, filename: str) -> Receipt:
    if not isinstance(data, bytes):
        raise TypeError('immutable bytes required')
    if len(data) > MAX_FILE:
        raise ProbeError('file size budget exceeded')
    sha = hashlib.sha256(data).hexdigest()
    suffix = _suffix(filename)
    kind, container, reasons, evidence = 'unknown', 'unknown', ('unrecognized format',), ()
    try:
        if data.startswith(CFB_MAGIC):
            container = 'cfb'
            kind, reasons, evidence = _cfb(data)
        elif data.startswith(b'PK\x03\x04'):
            container = 'zip'
            kind, reasons, evidence = _zip(data)
        elif data.startswith(b'%PDF-'):
            kind, container, reasons, evidence = 'pdf', 'pdf', ('PDF fidelity/signatures require independent reader',), ('PDF header',)
        elif data.startswith(b'{\\rtf'):
            kind, container, reasons, evidence = 'rtf', 'rtf', ('RTF requires independent semantic reader',), ('RTF header',)
        elif data.lstrip().startswith(b'<') and len(data) <= MAX_XML:
            container = 'xml'
            root = _xml(data)
            if root.tag == f'{{{MSP_NS}}}Project':
                kind, reasons, evidence = 'mspdi', (), ('MSPDI Project namespace/root',)
    except ProbeError as exc:
        return Receipt(sha, len(data), suffix, 'unknown', container, 'HOLD', (str(exc),), ())
    mismatch = kind != 'unknown' and suffix not in FAMILY_SUFFIX.get(kind, {kind})
    if mismatch:
        reasons += ('filename suffix contradicts detected content identity',)
    if kind == 'unknown' or mismatch:
        status = 'HOLD'
    elif reasons:
        status = 'PRESERVE_ONLY'
    elif kind in TARGET:
        # Never a conversion authorization. CFB stream directories cannot prove
        # old-document version, password flags, all signatures or macro absence.
        status = 'LEGACY_CANDIDATE'
    else:
        status = 'MODERN_CANDIDATE'
    # A legacy template candidate cannot assume target document vs template.
    # MPP requires independent read/save version; no lossy MSPDI fallback implied.
    target = TARGET.get(kind) if status == 'LEGACY_CANDIDATE' and suffix == kind else None
    return Receipt(sha, len(data), suffix, kind, container, status, tuple(reasons), tuple(evidence), target)


def capture_source(path: Path | str, *, limit=MAX_FILE) -> SourceSnapshot:
    """Read one bounded regular-file snapshot; reject symlink/unstable source.

    No original write, no automatic conversion, no implied permission to use
    path on a separate worker. Use snapshot.data for later staged execution.
    """
    p = Path(path)
    # O_NOFOLLOW protects the final path on POSIX. On Windows, explicitly
    # reject link/reparse entries; caller still controls parent directory scope.
    before = p.lstat()
    if not stat.S_ISREG(before.st_mode) or getattr(before, 'st_file_attributes', 0) & 0x400:
        raise ProbeError('source is not a regular non-reparse file')
    if before.st_size > min(limit, MAX_FILE):
        raise ProbeError('source size budget exceeded')
    fd = os.open(p, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(fd, 'rb') as f:
        start = os.fstat(f.fileno())
        if not stat.S_ISREG(start.st_mode) or (start.st_dev, start.st_ino) != (before.st_dev, before.st_ino):
            raise ProbeError('source identity changed before read')
        data = f.read(min(limit, MAX_FILE) + 1)
        finish = os.fstat(f.fileno())
    after = p.lstat()
    identity = lambda st: (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    if len(data) > min(limit, MAX_FILE) or not identity(before) == identity(start) == identity(finish) == identity(after) or len(data) != finish.st_size:
        raise ProbeError('source changed during capture or exceeded budget')
    return SourceSnapshot(data, probe_bytes(data, p.name))


def verify_source(path, snapshot: SourceSnapshot) -> bool:
    """Confirm current content hash+size+suffix against an earlier snapshot."""
    try:
        current = capture_source(path)
    except (OSError, ProbeError):
        return False
    return (current.receipt.sha256, current.receipt.size, current.receipt.suffix) == (snapshot.receipt.sha256, snapshot.receipt.size, snapshot.receipt.suffix)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source')
    a = p.parse_args()
    try:
        receipt = capture_source(a.source).receipt
        print(json.dumps(receipt.to_dict(), sort_keys=True))
        return 0 if receipt.status.endswith('_CANDIDATE') else 2
    except (OSError, ProbeError) as exc:
        # No raw pathname content or secret bytes in output.
        print(json.dumps({'status': 'HOLD', 'reason': str(exc) if isinstance(exc, ProbeError) else 'source unavailable'}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
