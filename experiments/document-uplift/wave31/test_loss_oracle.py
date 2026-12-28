"""Public-safe semantic negative controls independent of LibreOffice."""
from pathlib import Path
import tempfile
import unittest
import zipfile

import loss_oracle as o

class OracleTests(unittest.TestCase):
    def package(self, parts, kind):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'synthetic.zip'
            with zipfile.ZipFile(p,'w') as z:
                for name, body in parts.items(): z.writestr(name,body)
            return o.witness(p,kind,False)

    def test_classifier(self):
        o.negative_controls()

    def test_word_table_vs_text(self):
        ns=o.N['w']
        p=lambda text:f'<w:p><w:r><w:t>{text}</w:t></w:r></w:p>'
        mk=lambda body:f'<w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>'
        rows=''.join('<w:tr>'+''.join('<w:tc>'+p(c)+'</w:tc>' for c in r)+'</w:tr>' for r in o.CELLS)
        valid=mk(p(o.PREFIX)+'<w:tbl>'+rows+'</w:tbl>')
        lossy=mk(p(o.PREFIX)+''.join(p(c) for r in o.CELLS for c in r))
        self.assertEqual(self.package({'word/document.xml':valid},'word'),o.cases()[0].expected)
        loss=self.package({'word/document.xml':lossy},'word')
        self.assertTrue(loss['prefix'])
        self.assertEqual(loss['tables'],[])
        # Replacing a table by its same text must not pass.
        self.assertNotEqual(loss,o.cases()[0].expected)

    def test_word_flat_reader_detects_table_loss(self):
        from xml.etree import ElementTree as ET
        good=o.read_word_flat(ET.fromstring(o.word(False)))
        bad=o.read_word_flat(ET.fromstring(o.odf('text','<text:p>'+o.PREFIX+'</text:p>'+''.join('<text:p>'+v+'</text:p>' for row in o.CELLS for v in row))))
        self.assertEqual(good,o.cases()[0].expected)
        self.assertEqual(bad,{'prefix':True,'tables':[]})

    def test_sheet_flat_deletion_and_cached_formula(self):
        from xml.etree import ElementTree as ET
        s=o.sheet();good=o.read_sheet_flat(ET.fromstring(s))
        self.assertEqual(good,o.cases()[2].expected)
        self.assertFalse(o.read_sheet_flat(ET.fromstring(s.replace('table:display="false"','table:display="true"')))['hidden'])
        self.assertEqual(o.read_sheet_flat(ET.fromstring(s.replace('of:=SUM([.A1:.A2])','of:=SUM([.A1])')))['formula'],'SUM(A1)')
        self.assertEqual(o.read_sheet_flat(ET.fromstring(s.replace('office:value="7"','office:value="6"')))['cache'],'6')

    def test_slides_zip_missing_notes(self):
        ns=o.N['a'];p=o.N['p']
        slide=lambda text:f'<p:root xmlns:p="{p}" xmlns:a="{ns}"><a:t>{text}</a:t></p:root>'
        rels=f'<Relationships xmlns="{o.N['pr']}"><Relationship Id="rId1" Type="{o.N['r']}/notesSlide" Target="../notesSlides/notesSlide1.xml"/></Relationships>'
        parts={'ppt/slides/slide1.xml':slide(o.SLIDE),'ppt/notesSlides/notesSlide1.xml':slide(o.NOTE),'ppt/slides/_rels/slide1.xml.rels':rels}
        self.assertEqual(self.package(parts,'slides'),o.cases()[3].expected)
        del parts['ppt/notesSlides/notesSlide1.xml']
        bad=self.package(parts,'slides')
        self.assertTrue(bad['slide_marker'])
        self.assertFalse(bad['notes_marker'])

if __name__=='__main__': unittest.main()
