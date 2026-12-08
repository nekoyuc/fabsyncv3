"""Visual evidence reaches the model; format, custody and read-only boundaries hold."""
from io import BytesIO
from pathlib import Path
import base64
import json
import os
import random
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw
from fab_sync.public_web import PublicReader, Response, WebAccessError,validate_url
from fab_sync.url_reader import open_url,options
from fab_sync.url_extract import extract
from fab_sync.capability_mcp import web_tool


def pdf_fixture():
    # Two complete synthetic pages, without optional authoring dependencies.
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] /Resources << /Font << /F1 5 0 R >> >> /Contents 6 0 R >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] /Resources << /Font << /F1 5 0 R >> >> /Contents 7 0 R >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    for label in [b'FIRST PAGE: 42 mm',b'SECOND PAGE: 73 mm']:
        stream=b'BT /F1 18 Tf 25 350 Td ('+label+b') Tj ET\n0 0 1 rg 30 30 120 100 re f'
        objects.append(b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream')
    data=b'%PDF-1.4\n';offsets=[]
    for i,obj in enumerate(objects,1):offsets.append(len(data));data+=str(i).encode()+b' 0 obj\n'+obj+b'\nendobj\n'
    start=len(data);data+=b'xref\n0 8\n0000000000 65535 f \n'
    data+=b''.join(f'{n:010d} 00000 n \n'.encode() for n in offsets)
    return data+b'trailer << /Size 8 /Root 1 0 R >>\nstartxref\n'+str(start).encode()+b'\n%%EOF'


class VisualOptionsTests(unittest.TestCase):
    def test_closed_bounded_read_options(self):
        for extra in [{'zoom':float('nan')},{'zoom':True},{'zoom':5},{'pages':[0]},
                      {'timestamps':[-1]},{'pages':[1]*5},{'full_page':'yes'},
                      {'region':{'x':0,'y':0,'width':100000,'height':100000}},
                      {'selector':'img','full_page':True},{'click':'button'},{'javascript':'run()'}]:
            with self.subTest(extra=extra),self.assertRaises(ValueError):options({'url':'https://example.org/',**extra})
        self.assertTrue(options({'url':'https://example.org/'})['screenshot'])
        self.assertFalse(options({'url':'https://example.org/','render':'never'})['screenshot'])

    def test_static_media_discovery_and_priority_documents(self):
        html=''.join(f'<a href="/nav/{i}">Navigation</a>' for i in range(210))
        html+='<a href="/drawing.pdf">Drawing</a><img src="/size.jpg" alt="Mounting drawing"><video><source src="/demo.mp4"><track src="/captions.vtt"></video>'
        result=extract(html,'https://example.org/')
        self.assertEqual(result['links'][0]['url'],'https://example.org/drawing.pdf')
        self.assertEqual({m['kind'] for m in result['media']},{'img','source','track'})
        self.assertEqual(result['media'][0]['alt'],'Mounting drawing')

    def test_visual_content_is_not_hidden_in_structured_text(self):
        data=base64.b64encode(b'png').decode()
        result={'visuals':[{'kind':'pdf_page','page':2,'image_base64':data}],'screenshot_base64':data}
        with patch('fab_sync.url_reader.open_url',return_value=result):response=web_tool().handler({'url':'https://example.org/a.pdf'})
        self.assertEqual(response.content,[{'type':'image','mimeType':'image/png','data':data}])
        self.assertNotIn('image_base64',response.structured['visuals'][0])
        self.assertNotIn('screenshot_base64',response.structured)


@unittest.skipUnless(os.environ.get('FABSYNC_RUN_SANDBOX_TESTS')=='1','Real isolated document/browser decoder opt-in.')
class VisualWorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary=tempfile.TemporaryDirectory();root=Path(cls.temporary.name)
        image=Image.new('RGB',(800,500),'white');draw=ImageDraw.Draw(image)
        draw.rectangle((400,200,799,499),fill='blue');draw.text((80,80),'MOUNTING DRAWING 42 mm',fill='black')
        png=BytesIO();image.save(png,format='PNG')
        gif=BytesIO();Image.new('RGB',(160,100),'red').save(gif,format='GIF',save_all=True,
            append_images=[Image.new('RGB',(160,100),'blue')],duration=[500,500],loop=0)
        video=root/'demo.mp4'
        subprocess.run(['/usr/bin/ffmpeg','-v','error','-f','lavfi','-i','color=c=red:s=320x180:d=1',
            '-f','lavfi','-i','color=c=blue:s=320x180:d=1','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]',
            '-map','[v]','-c:v','libx264','-threads','2','-y',str(video)],check=True,timeout=20)
        # Unlike a tiny vector fixture, raster-heavy pages exceed the stdout
        # pipe buffer and expose premature worker exit before its result drains.
        raster=Image.frombytes('RGB',(256,256),random.Random(41).randbytes(256*256*3))
        second=raster.copy()
        ImageDraw.Draw(raster).rectangle((0,0,63,63),fill='red')
        ImageDraw.Draw(second).rectangle((0,0,63,63),fill='blue')
        large_pdf=BytesIO();raster.save(large_pdf,format='PDF',resolution=72,save_all=True,append_images=[second])
        assets={'/figure.png':('image/png',png.getvalue()),'/animation.gif':('image/gif',gif.getvalue()),
            '/drawing.pdf':('application/pdf',pdf_fixture()),'/demo.mp4':('video/mp4',video.read_bytes()),
            '/large.pdf':('application/pdf',large_pdf.getvalue()),
            '/shape.svg':('image/svg+xml',b'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100"><rect width="200" height="100" fill="blue"/></svg>')}
        html=b'''<html><head><title>Visual fixture</title></head><body style="margin:0"><h1>Fixture page</h1>
<div style="height:1600px">Scroll to inspect the drawing</div><img id="drawing" src="/figure.png" width="800" height="500" alt="42 mm mounting drawing">
<a href="/drawing.pdf">Dimensioned PDF</a><video poster="/figure.png"><source src="/demo.mp4"><track src="/captions.vtt"></video></body></html>'''
        class Reader(PublicReader):
            def fetch(self,url,method='GET',*,follow_redirects=True):
                url,_,_=validate_url(url)
                if url=='https://example.org/':return Response(url,200,{'content-type':'text/html'},html)
                path=url.removeprefix('https://example.org')
                if path not in assets:raise WebAccessError('Unknown fixture resource.')
                mime,body=assets[path];return Response(url,200,{'content-type':mime},body)
        cls.reader=Reader

    @classmethod
    def tearDownClass(cls):cls.temporary.cleanup()

    def read(self,path,**options):return open_url({'url':'https://example.org'+path,**options},reader_factory=self.reader)

    def pixels(self,result,index=0):return Image.open(BytesIO(base64.b64decode(result['visuals'][index]['image_base64']))).convert('RGB')

    def test_direct_drawing_and_zoomed_region_retain_original_and_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            result=open_url({'url':'https://example.org/figure.png','region':{'x':450,'y':250,'width':200,'height':100},'zoom':2},
                output_root=directory,reader_factory=self.reader)
            self.assertEqual(result['kind'],'image');self.assertEqual(self.pixels(result).size,(400,200))
            self.assertEqual(self.pixels(result).getpixel((50,50)),(0,0,255))
            self.assertTrue(Path(result['original_path']).is_file());self.assertTrue(Path(result['visuals'][0]['image_path']).is_file())
            source=json.loads(Path(result['evidence_path']).read_text())
            self.assertNotIn('image_base64',source['visuals'][0]);self.assertEqual(source['source_sha256'],result['source_sha256'])

    def test_pdf_pages_text_pixels_and_region(self):
        result=self.read('/drawing.pdf',pages=[2],region={'x':50,'y':550,'width':300,'height':200},zoom=2)
        self.assertEqual(result['page_count'],2);self.assertEqual(result['pages_inspected'],[2])
        self.assertIn('SECOND PAGE',result['text']);self.assertNotIn('FIRST PAGE',result['text'])
        self.assertEqual(self.pixels(result).size,(600,400))
        with self.assertRaises(WebAccessError):self.read('/drawing.pdf',pages=[3])

    def test_large_pdf_page_images_finish_sending_before_worker_shutdown(self):
        result=self.read('/large.pdf',pages=[1,2])
        self.assertEqual(result['status'],'ok')
        self.assertEqual(result['pages_inspected'],[1,2])
        self.assertEqual([v['page'] for v in result['visuals']],[1,2])
        self.assertGreater(sum(len(v['image_base64']) for v in result['visuals']),256*1024)
        first,second=self.pixels(result,0),self.pixels(result,1)
        self.assertEqual(first.size,(512,512));self.assertEqual(second.size,(512,512))
        self.assertGreater(first.getpixel((20,20))[0],245)
        self.assertLess(first.getpixel((20,20))[2],10)
        self.assertGreater(second.getpixel((20,20))[2],245)
        self.assertLess(second.getpixel((20,20))[0],10)

    def test_animation_and_video_return_distinct_sampled_frames(self):
        for path,times in [('/animation.gif',[0,.6]),('/demo.mp4',[0,1.2])]:
            with self.subTest(path=path):
                result=self.read(path,timestamps=times)
                a,b=self.pixels(result).getpixel((20,20)),self.pixels(result,1).getpixel((20,20))
                self.assertGreater(a[0],180);self.assertLess(a[2],40)
                self.assertGreater(b[2],180);self.assertLess(b[0],40)
                self.assertEqual(len(result['visuals']),2)
        self.assertIn('Sparse sampled',result['coverage']);self.assertIn('not been transcribed',result['coverage'])

    def test_svg_and_scrolled_selected_page_image(self):
        svg=self.read('/shape.svg');self.assertGreater(self.pixels(svg).getpixel((20,20))[2],200)
        page=self.read('/',selector='#drawing',zoom=1)
        self.assertTrue(page['rendered']);self.assertGreater(page['scroll_y'],900)
        self.assertEqual(self.pixels(page).width,800)
        self.assertIn(self.pixels(page).height,(500,501))  # Fractional CSS positions round outwards.
        self.assertTrue(any(m['url'].endswith('/figure.png') for m in page['media']))
        self.assertTrue(any(m['kind']=='track' for m in page['media']))

    def test_page_tiles_and_format_specific_options_are_explicit(self):
        result=self.read('/',full_page=True)
        self.assertGreater(len(result['visuals']),1);self.assertFalse(result['coverage']['partial'])
        with self.assertRaises(WebAccessError):self.read('/',timestamps=[0])
        with self.assertRaises(WebAccessError):self.read('/',render='never',selector='#drawing')
        with self.assertRaises(WebAccessError):self.read('/',selector='img >> text=invalid')
        with self.assertRaises(WebAccessError):self.read('/figure.png',pages=[1])

    def test_redirected_page_renders_the_hashed_root_bytes_without_refetching(self):
        base_reader=self.reader
        class RedirectedReader(base_reader):
            def fetch(self,url,method='GET',*,follow_redirects=True):
                if url=='https://example.org/start':
                    return super().fetch('https://example.org/',method,follow_redirects=follow_redirects)
                if url=='https://example.org/':raise WebAccessError('The root must reuse the first, hashed response.')
                return super().fetch(url,method,follow_redirects=follow_redirects)
        result=open_url({'url':'https://example.org/start','selector':'#drawing'},reader_factory=RedirectedReader)
        self.assertEqual(result['url'],'https://example.org/')
        self.assertIn('Fixture page',result['text']);self.assertTrue(result['visuals'])
