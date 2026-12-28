"""Pure synthetic tests. Fixtures are directory/package identity witnesses only."""
import hashlib
import io
import os
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

from legacy_probe import (CFB_MAGIC, CT_NS, END, FAT, FREE, MSP_NS, ProbeError,
                          capture_source, probe_bytes, verify_source)


def make_cfb(entries):
    """Build small CFB v3 directory + actual dummy stream allocation.

    This is deliberately not a real Office document body. `entries` is an
    iterable of path tuples; every non-leaf path is a storage. All leaf streams
    have 4096 bytes, so no MiniFAT is needed. Distinguishes directory-only
    format identification from a trusted native reader's semantic validation.
    """
    nodes = [('Root Entry', 5, (), ())]
    seen = {()}
    for path in entries:
        for i in range(1, len(path)+1):
            p = path[:i]
            if p not in seen:
                nodes.append((p[-1], 2 if i == len(path) else 1, p[:-1], p))
                seen.add(p)
    child_lists = {}
    for i, (_, _, parent, _) in enumerate(nodes[1:], 1):
        child_lists.setdefault(parent, []).append(i)
    children, left, right = {}, {}, {}
    def build(seq):
        if not seq:
            return FREE
        j = len(seq)//2
        k = seq[j]
        left[k] = build(seq[:j])
        right[k] = build(seq[j+1:])
        return k
    for p, seq in child_lists.items():
        children[p] = build(sorted(seq, key=lambda i:(len(nodes[i][0]),nodes[i][0].upper())))
    n_dir = (len(nodes)+3)//4
    fat = [FREE] * 128
    fat[0] = FAT
    for i in range(1, n_dir+1):
        fat[i] = i+1 if i < n_dir else END
    d = bytearray(n_dir * 512)
    next_sector = n_dir+1
    payload = bytearray()
    for i, (name, kind, _, p) in enumerate(nodes):
        off = i*128
        b = name.encode('utf-16le') + b'\x00\x00'
        d[off:off+len(b)] = b
        struct.pack_into('<HBBIII', d, off+64, len(b), kind, 1, left.get(i, FREE), right.get(i, FREE), children.get(p, FREE))
        if kind == 2:
            first = next_sector
            assert first+8 <= len(fat), 'fixture too large'
            for k in range(first, first+8):
                fat[k] = k+1 if k < first+7 else END
            next_sector += 8
            payload += b'\0' * 4096
            struct.pack_into('<IQ', d, off+116, first, 4096)
        else:
            struct.pack_into('<IQ', d, off+116, END, 0)
    h = bytearray(512)
    h[:8] = CFB_MAGIC
    struct.pack_into('<HHHHH', h, 24, 0x3e, 3, 0xfffe, 9, 6)
    struct.pack_into('<IIIIIIIII', h, 40, 0, 1, 1, 0, 4096, END, 0, END, 0)
    struct.pack_into('<109I', h, 76, 0, *([FREE]*108))
    return bytes(h) + struct.pack('<128I', *fat) + bytes(d) + bytes(payload)


def package(typ, part, *, extra=(), duplicate_manifest=False, omit_main=False, manifest=None):
    s = io.BytesIO()
    manifest = manifest or (f'<Types xmlns="{CT_NS}"><Override PartName="/{part}" ContentType="{typ}"/></Types>').encode()
    with zipfile.ZipFile(s, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', manifest)
        if duplicate_manifest:
            z.writestr('[content_types].xml', manifest)
        if not omit_main:
            z.writestr(part, '<root/>')
        for n,b in extra:
            z.writestr(n,b)
    return s.getvalue()


class Probe(unittest.TestCase):
    def test_legacy_families(self):
        rows = [
            ('doc', [('WordDocument',), ('1Table',)], 'docx'),
            ('doc', [('WordDocument',), ('0Table',)], 'docx'),
            ('xls', [('Workbook',)], 'xlsx'),
            ('xls', [('Book',)], 'xlsx'),
            ('ppt', [('PowerPoint Document',), ('Current User',)], 'pptx'),
            ('vsd', [('VisioDocument',)], 'vsdx'),
            ('mpp', [(' 114','TBkndTask','FixedData'), (' 114','TBkndTask','VarMeta')], 'mpp'),
        ]
        for typ, paths, target in rows:
            with self.subTest(typ=typ, paths=paths):
                d = make_cfb(paths)
                r = probe_bytes(d, 'test.'+typ)
                self.assertEqual((r.status, r.detected_format, r.target_hint), ('LEGACY_CANDIDATE', typ, target))
                self.assertTrue(r.reader_preflight_required)
                self.assertFalse(r.conversion_authorized)
                self.assertEqual(r.sha256, hashlib.sha256(d).hexdigest())

    def test_suffix_template_and_mismatch(self):
        d = make_cfb([('WordDocument',), ('1Table',)])
        self.assertEqual(probe_bytes(d, 'x.XLS').status, 'HOLD')
        self.assertEqual(probe_bytes(d, 'x').status, 'HOLD')
        t = probe_bytes(d, 'x.dot')
        self.assertEqual(t.detected_format,'doc')
        self.assertIsNone(t.target_hint)
        self.assertEqual(t.status,'LEGACY_CANDIDATE')

    def test_cfb_protected(self):
        rows = [
            ('doc', [('WordDocument',), ('1Table',), ('Macros', 'VBA', 'Module1')], 'PRESERVE_ONLY'),
            ('xls', [('Workbook',), ('_VBA_PROJECT_CUR', 'VBA', 'Module1')], 'PRESERVE_ONLY'),
            ('ppt', [('PowerPoint Document',), ('Current User',), ('\x05DigitalSignature',)], 'PRESERVE_ONLY'),
            ('docx', [('EncryptionInfo',), ('EncryptedPackage',)], 'HOLD'),
        ]
        for typ, paths, status in rows:
            with self.subTest(typ=typ):
                r = probe_bytes(make_cfb(paths), 'x.'+typ)
                self.assertEqual(r.status,status)
                self.assertIsNone(r.target_hint)

    def test_no_guessing_and_nested_ambiguity(self):
        for typ, paths in [('doc', [('WordDocument',)]), ('ppt', [('PowerPoint Document',)]), ('mpp', [('FixedData',), ('VarMeta',)]),
                           ('xls', [('Workbook',), ('WordDocument',), ('1Table',)]), ('vsd',[('Embedded', 'VisioDocument')]),
                           ('mpp',[(' 114','TBkndTask','FixedData')])]:
            self.assertEqual(probe_bytes(make_cfb(paths),'x.'+typ).status,'HOLD')
        e = make_cfb([('Workbook',), ('Embedded','WordDocument'), ('Embedded','1Table')])
        self.assertEqual(probe_bytes(e,'x.xls').detected_format,'xls')

    def test_malformed_cfb(self):
        src = make_cfb([('WordDocument',), ('1Table',)])
        def edit(at, value):
            d = bytearray(src)
            struct.pack_into('<I',d,at,value)
            return bytes(d)
        cases = [CFB_MAGIC, src[:-1], edit(44,10000000), edit(48,999), edit(512+4,1), edit(1024+76,0), edit(1024+128+76,1)]
        for d in cases:
            with self.subTest(digest=hashlib.sha256(d).hexdigest()[:8]):
                r=probe_bytes(d,'x.doc')
                self.assertEqual(r.status,'HOLD',r)
                self.assertEqual(r.detected_format,'unknown')

    def test_modern_exact_content(self):
        rows = [('docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml', 'word/document.xml'),
                ('xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml', 'xl/workbook.xml'),
                ('pptx', 'application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml', 'ppt/presentation.xml'),
                ('vsdx', 'application/vnd.ms-visio.drawing.main+xml', 'visio/document.xml')]
        for typ,mime,part in rows:
            with self.subTest(typ=typ):
                data=package(mime,part)
                self.assertEqual(probe_bytes(data,'x.'+typ).status,'MODERN_CANDIDATE')
                self.assertEqual(probe_bytes(data,'x.doc').status,'HOLD')

    def test_ooxml_signatures_macro_and_bad_manifests(self):
        doc='application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'
        part='word/document.xml'
        self.assertEqual(probe_bytes(package('application/vnd.ms-word.document.macroEnabled.main+xml',part),'x.docm').status,'PRESERVE_ONLY')
        for e in [[('word/vbaProject.bin',b'dummy')],[('_xmlsignatures/sig1.xml',b'dummy')]]:
            self.assertEqual(probe_bytes(package(doc,part,extra=e),'x.docx').status,'PRESERVE_ONLY')
        bad=[package(doc,part,duplicate_manifest=True),package(doc,part,omit_main=True),package(doc,part,extra=[('../bad',b'x')]),
             package(doc,part,manifest=b'<!DOCTYPE a [<!ENTITY x "a">]><a/>'),package(doc,part,manifest=b'\x00<bad>'),
             package(doc,part,manifest=f'<Types xmlns="{CT_NS}"><Override PartName="/{part}" ContentType="{doc}"/><Override PartName="/{part}" ContentType="{doc}"/></Types>'.encode()),
             package(doc,part)[:-15], b'PK\x03\x04bogus']
        for d in bad:
            self.assertEqual(probe_bytes(d,'x.docx').status,'HOLD')

    def test_misc(self):
        for d, fn, status in [(b'not an MPP','x.mpp','HOLD'),(b'%PDF-1.7\n','x.pdf','PRESERVE_ONLY'),(b'{\\rtf1','x.rtf','PRESERVE_ONLY'),
                             (f'<Project xmlns="{MSP_NS}"/>'.encode(),'x.xml','MODERN_CANDIDATE'),(b'<Project/>','x.xml','HOLD')]:
            self.assertEqual(probe_bytes(d,fn).status,status)

    def test_custody_and_limit(self):
        d=make_cfb([('Workbook',)])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'old.xls'
            p.write_bytes(d)
            snap=capture_source(p)
            self.assertEqual(snap.data,d)
            self.assertEqual(p.read_bytes(),d)
            self.assertTrue(verify_source(p,snap))
            with self.assertRaises(ProbeError): capture_source(p,limit=1)
            p.write_bytes(d+b'x')
            self.assertFalse(verify_source(p,snap))
            self.assertEqual(snap.data,d)
            q=Path(tmp)/'link.xls'
            try:
                q.symlink_to(p)
            except OSError:
                return # Windows runner may disallow symlinks.
            with self.assertRaises(ProbeError): capture_source(q)
            self.assertFalse(verify_source(q,snap))


if __name__ == '__main__':
    unittest.main(verbosity=2)
