import sys, unittest, tempfile, json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import export, destination
from PIL import Image

class SavingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=self.temp.name
        self.image=Image.new('RGBA',(23,17),(17,64,203,128))
        self.meta={'workflow':{'nodes':[]},'prompt':{'1':{'inputs':{'seed':42}}}}
    def tearDown(self):self.temp.cleanup()
    def test_formats_and_metadata(self):
        png=export(self.image,self.meta,self.root,png_metadata='Full workflow')
        tif=export(self.image,self.meta,self.root,format='TIFF')
        with Image.open(png['path']) as p,Image.open(tif['path']) as t:
            self.assertEqual(p.tobytes(),t.tobytes());self.assertEqual(p.size,t.size)
            self.assertEqual(json.loads(p.info['prompt']),self.meta['prompt'])
            self.assertEqual(t.tag_v2[258],(8,8,8,8));self.assertEqual(t.tag_v2[259],8)
            self.assertNotIn(270,t.tag_v2);self.assertNotIn('workflow',t.info)
        self.assertEqual(Path(tif['path']).parent.name,'TIFF')
    def test_none_and_override(self):
        for disabled in (False,True):
            r=export(self.image,self.meta,self.root,png_metadata='Full workflow' if disabled else 'None',disabled=disabled)
            with Image.open(r['path']) as im:self.assertNotIn('workflow',im.info)
            self.assertEqual(bool(r['warning']),disabled)
    def test_missing_workflow(self):
        with self.assertRaises(ValueError):export(self.image,{},self.root,png_metadata='Full workflow')
    def test_collisions(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:export(self.image,{},self.root),range(12)))
        self.assertEqual(len({r['path'] for r in results}),12)
        self.assertFalse((Path(self.root)/'TIFF').exists())
    def test_paths(self):
        for sub,prefix in [('../bad','good'),('','CON'),('','a/b'),('','bad.')]:
            with self.assertRaises(ValueError):destination(self.root,sub,prefix)
        r=export(self.image,{},self.root,subfolder='Images ü',filename_prefix='Jeff photo')
        self.assertTrue(Path(r['path']).is_file())
if __name__=='__main__':unittest.main()
