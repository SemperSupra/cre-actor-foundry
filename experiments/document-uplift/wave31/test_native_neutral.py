"""Public-safe neutral witness fixture/negative controls. No Studio files."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import unittest
from native_neutral import V,P,R,PR,CT,visio,project,compare,q

def vpackage(path, *, change=None):
    ports='<Section N="Connection"><Row IX="0"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row></Section>'
    endpoints=''.join(f'<Cell N="{side}{axis}" V="0" F="PAR(PNT(Sheet.{n}!Connections.X1,Sheet.{n}!Connections.Y1))"/>' for side,n in [('Begin',1),('End',2)] for axis in ['X','Y'])
    connect='<Connect FromSheet="3" FromCell="BeginX" FromPart="9" ToSheet="1" ToCell="Connections.X1" ToPart="100"/><Connect FromSheet="3" FromCell="EndX" FromPart="12" ToSheet="2" ToCell="Connections.X1" ToPart="100"/>'
    page=f'<PageContents xmlns="{V}"><Shapes><Shape ID="1" NameU="same">{ports}<Text>alpha</Text></Shape><Shape ID="2" NameU="same">{ports}<Text>beta</Text></Shape><Shape ID="3">{endpoints}</Shape></Shapes><Connects>{connect}</Connects></PageContents>'
    rels=f'<Relationships xmlns="{PR}"><Relationship Id="r1" Type="http://schemas.microsoft.com/visio/2010/relationships/page" Target="page1.xml"/></Relationships>'
    parts={'[Content_Types].xml':f'<Types xmlns="{CT}"/>',
           'visio/pages/pages.xml':f'<Pages xmlns="{V}" xmlns:r="{R}"><Page ID="0"><Rel r:id="r1"/></Page></Pages>',
           'visio/pages/_rels/pages.xml.rels':rels,
           'visio/pages/page1.xml':page,'visio/embeddings/generic.bin':b'present'}
    if change:change(parts)
    with ZipFile(path,'w') as z:
        for k,b in parts.items():z.writestr(k,b)
def pdoc(path, *, change=None):
    p=f'''<Project xmlns="{P}"><Name>synthetic</Name><Tasks>
    <Task><UID>11</UID><ID>1</ID><Name>duplicated label</Name><Start>2030-01-02T08:00:00</Start><Finish>2030-01-03T17:00:00</Finish><ConstraintType>4</ConstraintType><ConstraintDate>2030-01-02T08:00:00</ConstraintDate><Baseline><Number>0</Number><Start>2030-01-01T08:00:00</Start></Baseline></Task>
    <Task><UID>12</UID><ID>2</ID><Name>duplicated label</Name><PredecessorLink><PredecessorUID>11</PredecessorUID><Type>1</Type><LinkLag>4800</LinkLag><LagFormat>7</LagFormat></PredecessorLink></Task>
    </Tasks><Resources><Resource><UID>7</UID><Name>tester</Name></Resource></Resources><Assignments><Assignment><UID>8</UID><TaskUID>11</TaskUID><ResourceUID>7</ResourceUID><Units>0.5</Units></Assignment></Assignments></Project>'''
    if change:p=change(p)
    path.write_text(p)
class NeutralTest(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name);self.va=self.root/'va.vsdx';self.vb=self.root/'vb.vsdx';self.pa=self.root/'pa.xml';self.pb=self.root/'pb.xml';vpackage(self.va);pdoc(self.pa)
    def tearDown(self):self.tmp.cleanup()
    def test_exact_vsdx(self):
        vpackage(self.vb)
        a,b=visio(self.va),visio(self.vb)
        self.assertEqual(a.counts['glue'],2);self.assertEqual(a.fingerprint(),b.fingerprint())
        self.assertEqual(compare(a,b)['status'],'PASS_BOUNDED')
    def test_visio_loss_and_labels(self):
        cases=[
            ('text',lambda p:p.update({'visio/pages/page1.xml':p['visio/pages/page1.xml'].replace('>alpha<','>changed<')})),
            ('unknown part removed',lambda p:p.pop('visio/embeddings/generic.bin')),
            ('unknown part changed',lambda p:p.update({'visio/embeddings/generic.bin':b'changed'})),
            ('identity changed',lambda p:p.update({'visio/pages/page1.xml':p['visio/pages/page1.xml'].replace('ID="3"','ID="4"').replace('FromSheet="3"','FromSheet="4"')}))]
        for name,f in cases:
            with self.subTest(name=name):
                vpackage(self.vb,change=f)
                self.assertEqual(compare(visio(self.va),visio(self.vb))['status'],'HOLD')
    def test_visio_invalid_relationship_and_glue(self):
        page='visio/pages/page1.xml';r='visio/pages/_rels/pages.xml.rels'
        cases=[
            ('dangling',lambda p:p.update({r:p[r].replace('page1.xml','missing.xml')})),
            ('escaping target',lambda p:p.update({r:p[r].replace('page1.xml','../../../../outside.xml')})),
            ('wrong reference',lambda p:p.update({page:p[page].replace('Sheet.1!Connections.X1','Sheet.2!Connections.X1')})),
            ('arithmetic perturbation',lambda p:p.update({page:p[page].replace('Connections.Y1))"','Connections.Y1))+1"')})),
            ('id duplicate',lambda p:p.update({page:p[page].replace('ID="2"','ID="1"')})),
            ('lost glue',lambda p:p.update({page:p[page].replace('FromSheet="3" FromCell="EndX"','FromSheet="3" FromCell="BeginX"')})),
            ('partial endpoint',lambda p:p.update({page:p[page].replace('N="EndY"','N="X"')})),
            ('doctype',lambda p:p.update({page:'<!DOCTYPE a>'+p[page]}))]
        for name,f in cases:
            with self.subTest(name=name):
                vpackage(self.vb,change=f)
                with self.assertRaises((ValueError,ET.ParseError)):visio(self.vb)
    def test_project_exact_duplicate_labels(self):
        pdoc(self.pb)
        a,b=project(self.pa),project(self.pb)
        self.assertEqual(a.counts,{'tasks':2,'summary':0,'links':1,'baselines':1,'resources':1,'assignments':1})
        self.assertEqual(compare(a,b)['status'],'PASS_BOUNDED')
    def test_project_losses(self):
        cases=[
            ('timestamp',lambda p:p.replace('2030-01-02T08:00:00','2030-01-02T09:00:00')),
            ('baseline',lambda p:p.replace('<Baseline><Number>0</Number><Start>2030-01-01T08:00:00</Start></Baseline>','')),
            ('resource',lambda p:p.replace('<Resource><UID>7</UID><Name>tester</Name></Resource>','')),
            ('units',lambda p:p.replace('<Units>0.5</Units>','<Units>1</Units>')),
            ('lag',lambda p:p.replace('<LinkLag>4800</LinkLag>','<LinkLag>0</LinkLag>')),
            ('lag format',lambda p:p.replace('<LagFormat>7</LagFormat>','<LagFormat>5</LagFormat>')),
            ('unexplained new default',lambda p:p.replace('<Name>synthetic</Name>','<Name>synthetic</Name><MinutesPerDay>480</MinutesPerDay>'))]
        for name,f in cases:
            with self.subTest(name=name):
                pdoc(self.pb,change=f)
                self.assertEqual(compare(project(self.pa),project(self.pb))['status'],'HOLD')
    def test_project_invalid(self):
        cases=[
            ('ambiguous uid',lambda p:p.replace('<UID>12</UID>','<UID>11</UID>')),
            ('dangling link',lambda p:p.replace('<PredecessorUID>11</PredecessorUID>','<PredecessorUID>99</PredecessorUID>')),
            ('dated constraint missing',lambda p:p.replace('<ConstraintDate>2030-01-02T08:00:00</ConstraintDate>','')),
            ('invalid enum',lambda p:p.replace('<ConstraintType>4</ConstraintType>','<ConstraintType>10</ConstraintType>')),
            ('reversed date',lambda p:p.replace('2030-01-03T17:00:00','2030-01-01T17:00:00')),
            ('self link',lambda p:p.replace('<PredecessorUID>11</PredecessorUID>','<PredecessorUID>12</PredecessorUID>'))]
        for name,f in cases:
            with self.subTest(name=name):
                pdoc(self.pb,change=f)
                with self.assertRaises(ValueError):project(self.pb)
    def test_explicit_addition_policy(self):
        pdoc(self.pb,change=lambda p:p.replace('<Name>synthetic</Name>','<Name>synthetic</Name><MinutesPerDay>480</MinutesPerDay>'))
        a,b=project(self.pa),project(self.pb)
        self.assertEqual(compare(a,b)['status'],'HOLD')
        self.assertEqual(compare(a,b,allow_added=lambda k:k==('project','MinutesPerDay'))['status'],'PASS_BOUNDED')
if __name__=='__main__':unittest.main(verbosity=2)
