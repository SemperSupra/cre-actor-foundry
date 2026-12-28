"""Original synthetic fixtures only. No inputs from outside this directory."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
from xml.etree import ElementTree as ET
from zipfile import ZipFile


def inventory():
    trials = 0
    for size in (499, 500, 501, 1001):
        for width in (100, 500):
            expected = {2*i+1: ('doc' if i%2 else 'xls') for i in range(size)}
            data = [(j, 'xls' if j%4 == 1 else 'doc') for j in range(1, size*2, 2)]
            for fault in ('none', 'missing', 'repeat', 'type', 'extra'):
                stream = data.copy()
                if fault == 'missing':
                    stream.pop(size//2)
                if fault == 'repeat':
                    stream.append(data[0])
                if fault == 'type':
                    stream[0] = (1, 'ppt')
                if fault == 'extra':
                    stream.append((2*size+1, 'xls'))
                actual = {}
                repeated = False
                for start in range(0, len(stream), width):
                    for key, kind in stream[start:start+width]:
                        repeated |= key in actual
                        actual[key] = kind
                assert (actual == expected and not repeated) == (fault == 'none')
                trials += 1
    print('Exact manifest controls passed', trials)


def workbook(mode):
    seed = """<office:document xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
 xmlns:of="urn:oasis:names:tc:opendocument:xmlns:of:1.2"
 office:mimetype="application/vnd.oasis.opendocument.spreadsheet" office:version="1.3">
 <office:body><office:spreadsheet><table:table table:name="Sample"><table:table-row>
 <table:table-cell office:value-type="float" office:value="13"/>
 <table:table-cell office:value-type="float" office:value="29"/>
 <table:table-cell table:formula="of:=SUM([.A1:.B1])" office:value-type="float" office:value="42"/>
 </table:table-row></table:table></office:spreadsheet></office:body></office:document>"""
    if mode == 'negative':
        seed = seed.replace('table:formula="of:=SUM([.A1:.B1])"', '')
    elif mode == 'substitute':
        seed = seed.replace('SUM([.A1:.B1])', '[.A1]+29')
    elif mode == 'changed':
        seed = seed.replace('office:value="29"', 'office:value="31"')
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        source = root/'sample.ods'
        mime = 'application/vnd.oasis.opendocument.spreadsheet'
        with ZipFile(source,'w') as archive:
            archive.writestr('mimetype',mime)
            archive.writestr('content.xml',seed.replace('office:document','office:document-content'))
            archive.writestr('META-INF/manifest.xml',f"""<manifest:manifest
 xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.3">
 <manifest:file-entry manifest:full-path="/" manifest:media-type="{mime}"/>
 <manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>
 </manifest:manifest>""")
        for ext in ('xls', 'xlsx'):
            original = source.read_bytes()
            subprocess.run(['libreoffice', '-env:UserInstallation='+(root/'profile').as_uri(),
                            '--headless', '--convert-to', 'xls:MS Excel 97' if ext=='xls' else 'xlsx',
                            '--outdir', d, str(source)],
                           check=True, timeout=90)
            assert source.read_bytes() == original
            source = source.with_suffix('.'+ext)
            raw = source.read_bytes()
            print(ext, hashlib.sha256(raw).hexdigest())
            if ext == 'xls':
                assert raw.startswith(bytes.fromhex('d0cf11e0a1b11ae1'))
        with ZipFile(source) as z:
            assert z.testzip() is None
            xml = ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
            cells = {c.get('r'): c for c in xml.iterfind('.//{*}c')}
            values = [float(cells[k].findtext('{*}v')) for k in ('A1','B1','C1')]
            print('Observed numeric cells', values)
            assert values == ([13,31,44] if mode == 'changed' else [13,29,42])
            formula = cells['C1'].findtext('{*}f')
            print('Observed formula', formula)
            if mode == 'substitute':
                assert formula == 'A1+29'
            if mode == 'negative':
                assert formula is None
            matches = formula == 'SUM(A1:B1)'
            assert matches == (mode in ('positive','changed'))
            print('PASS exact formula and cached total' if matches else 'HELD formula mismatch')


if __name__ == '__main__':
    mode = sys.argv[1]
    assert mode in ('inventory','positive','negative','changed','substitute')
    if mode == 'inventory':
        inventory()
    else:
        workbook(mode)
