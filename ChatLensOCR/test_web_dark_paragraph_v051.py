import unittest
from PIL import Image, ImageDraw, ImageOps
from test_web_paragraph_v051 import page, box
from web_paragraph_v051 import dark_paragraph_image,rescue_dark

class DarkTests(unittest.TestCase):
    def setUp(self): self.dark=ImageOps.invert(page())
    def never(self,*a,**k): self.fail('OCR must not run')
    def test_invert(self): self.assertEqual(dark_paragraph_image(self.dark).tobytes(),page().tobytes())
    def test_bright(self): self.assertIsNone(rescue_dark(page(),'한국어',[],self.never))
    def test_blank(self): self.assertIsNone(rescue_dark(Image.new('RGB',(640,60),'black'),'한국어',[],self.never))
    def test_border(self):
        im=self.dark.copy();ImageDraw.Draw(im).line((0,0,639,0),fill='white');self.assertIsNone(rescue_dark(im,'한국어',[],self.never))
    def test_gray_background(self):
        im=self.dark.point(lambda v:40 if v==0 else v);self.assertIsNone(rescue_dark(im,'한국어',[],self.never))
    def test_wrong_language(self): self.assertIsNone(rescue_dark(self.dark,'영어',[],self.never))
    def test_good_existing(self): self.assertIsNone(rescue_dark(self.dark,'한국어',[box((0,0,640,60))],self.never))
    def test_coordinates(self):
        def reader(im,*a,**k):
            self.assertEqual(im.size,(1980,240));self.assertEqual(im.getpixel((0,0)),(255,255,255));self.assertEqual(k['psm'],6)
            return '검증용 문장',[box((30,30,1950,210))],95.
        t,b,m=rescue_dark(self.dark,'한국어',[],reader);self.assertEqual(b[0]['box'],(0.,0.,640,60));self.assertEqual(m['type'],'paragraph_dark_pixel_rescue');self.assertFalse(m['human_verified'])
    def test_low_conf(self): self.assertIsNone(rescue_dark(self.dark,'한국어',[],lambda *a,**k:('검증',[box((30,30,1950,210))],70.)))
    def test_incomplete(self): self.assertIsNone(rescue_dark(self.dark,'한국어',[],lambda *a,**k:('검증',[box((30,30,1950,100))],95.)))
    def test_fail(self):
        def fail(*a,**k):raise RuntimeError('synthetic failure')
        self.assertIsNone(rescue_dark(self.dark,'한국어',[],fail))
    def test_size(self): self.assertIsNone(rescue_dark(self.dark.resize((640,400)),'한국어',[],self.never))
if __name__=='__main__':unittest.main()
