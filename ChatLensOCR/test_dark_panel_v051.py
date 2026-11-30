import unittest
import numpy as np
from PIL import Image,ImageDraw,ImageOps
from test_web_paragraph_v051 import page,box
from dark_panel_v051 import normalize_dark_panel,rescue_panel

def panel(bg=36,fg=237,margin=1):
    a=np.array(page().convert('L'))
    a=np.where(a==255,bg,fg).astype(np.uint8)
    return ImageOps.expand(Image.fromarray(a).convert('RGB'),border=margin,fill='white')
class PanelTests(unittest.TestCase):
    def never(self,*a,**k):self.fail('Unexpected OCR')
    def test_gray(self):
        for bg in (16,24,36,56):
            im=panel(bg);out=normalize_dark_panel(im);self.assertIsNotNone(out);self.assertEqual(im.size,out.size);self.assertEqual(out.getpixel((0,0)),(255,255,255))
    def test_bright_preserved(self):self.assertIsNone(normalize_dark_panel(page()))
    def test_rc2_dark_preserved(self):self.assertIsNone(normalize_dark_panel(ImageOps.invert(page())))
    def test_blank(self):self.assertIsNone(normalize_dark_panel(Image.new('RGB',(640,60),(36,36,36))))
    def test_wide_border(self):self.assertIsNone(normalize_dark_panel(panel(margin=8)))
    def test_colored_border(self):
        im=panel();ImageDraw.Draw(im).line((0,0,im.width-1,0),fill=(0,128,255));self.assertIsNone(normalize_dark_panel(im))
    def test_nonuniform(self):
        im=panel();ImageDraw.Draw(im).rectangle((0,0,319,im.height-1),fill=(56,56,56));self.assertIsNone(normalize_dark_panel(im))
    def test_solid_graphic(self):
        im=panel();ImageDraw.Draw(im).rectangle((1,10,im.width-2,12),fill='white');self.assertIsNone(normalize_dark_panel(im))
    def test_language(self):self.assertIsNone(rescue_panel(panel(),'영어',[],self.never))
    def test_good_existing(self):
        im=panel();self.assertIsNone(rescue_panel(im,'한국어',[box((0,0,im.width,im.height))],self.never))
    def test_coordinate_restore(self):
        im=panel()
        def read(i,*a,**k):
            self.assertEqual(i.size,(im.width*3+60,im.height*3+60));return '검증 문장',[box((30,30,30+im.width*3,30+im.height*3))],95
        t,b,m=rescue_panel(im,'한국어',[],read);self.assertEqual(b[0]['box'],(0.,0.,im.width,im.height));self.assertEqual(m['type'],'paragraph_dark_panel_rescue')
    def test_low_conf(self):self.assertIsNone(rescue_panel(panel(),'한국어',[],lambda *a,**k:('검증',[box((30,30,1950,210))],70)))
if __name__=='__main__':unittest.main()
