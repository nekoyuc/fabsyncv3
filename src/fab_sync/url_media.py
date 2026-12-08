"""Untrusted document/media decoding, invoked only inside the networkless worker."""
import base64
from io import BytesIO
import json
import os
from pathlib import Path
import resource
import subprocess
import tempfile
import warnings

from PIL import Image, ImageSequence, ImageOps

Image.MAX_IMAGE_PIXELS=40000000
warnings.simplefilter('error',Image.DecompressionBombWarning)
resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,2*1024**3))


def command(args,timeout=15):
    environment={**os.environ,'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'2'}
    result=subprocess.run(args,capture_output=True,timeout=timeout,env=environment)
    if result.returncode:raise ValueError('Media decoder could not inspect this file: '+result.stderr.decode('utf8','replace')[-500:])
    return result.stdout


def preview(image,options,kind,label,position,base_scale=1):
    image=ImageOps.exif_transpose(image)
    if 'A' in image.getbands() or 'transparency' in image.info:
        rgba=image.convert('RGBA');image=Image.new('RGB',rgba.size,'white');image.paste(rgba,mask=rgba.getchannel('A'))
    else:image=image.convert('RGB')
    source_width,source_height=image.width/base_scale,image.height/base_scale
    region=options.get('region')
    if region:
        x,y,w,h=(region[k] for k in ('x','y','width','height'))
        if x+w>source_width+1 or y+h>source_height+1:raise ValueError('The region leaves the source image or page.')
        image=image.crop((round(x*base_scale),round(y*base_scale),round((x+w)*base_scale),round((y+h)*base_scale)))
    zoom=options.get('zoom',1)
    if base_scale==1 and zoom!=1:
        factor=min(zoom,3072/max(image.size))
        image=image.resize((max(1,round(image.width*factor)),max(1,round(image.height*factor))))
    image.thumbnail((3072,3072))
    stream=BytesIO();image.save(stream,format='PNG')
    encoded=base64.b64encode(stream.getvalue()).decode()
    if len(encoded)>4*1024*1024:raise ValueError('The visual preview exceeds its output limit; request a smaller region.')
    return {'kind':kind,'label':label,**position,'source_width':source_width,'source_height':source_height,
            'width':image.width,'height':image.height,'region':region,'image_base64':encoded}


def inspect(data,kind,options):
    images=[];metadata={};text=''
    if kind=='image':
        with Image.open(BytesIO(data)) as source:
            durations=[];count=getattr(source,'n_frames',1)
            if count>1000:raise ValueError('The animation has too many frames for bounded inspection.')
            for frame in ImageSequence.Iterator(source):durations.append(max(1,frame.info.get('duration',100))/1000)
            duration=sum(durations)
            animated=count>1
            times=options.get('timestamps') or ([0,duration/3,2*duration/3] if animated else [0])
            for at in times:
                if animated and at>=duration:raise ValueError('A requested timestamp is outside the animation.')
                if not animated and at!=0:raise ValueError('A static image has only timestamp zero.')
                elapsed=0;index=0
                for index,delay in enumerate(durations):
                    elapsed+=delay
                    if at<elapsed:break
                source.seek(index)
                images.append(preview(source.copy(),options,'animation_frame' if animated else 'image',
                    f'Frame {index} at {at:.3f}s' if animated else 'Original image',{'timestamp':at,'frame_index':index}))
            metadata={'format':source.format,'animated':animated,'frame_count':count,'duration_seconds':duration if animated else None,
                      'coordinate_space':'Original image pixels, before zoom.'}
    else:
        with tempfile.TemporaryDirectory(dir='/tmp') as directory:
            source=Path(directory)/('source.pdf' if kind=='pdf' else 'source.media');source.write_bytes(data)
            if kind=='pdf':
                info=command(['/usr/bin/pdfinfo',str(source)]).decode('utf8','replace')
                import re
                match=re.search(r'^Pages:\s+(\d+)',info,re.M)
                if not match:raise ValueError('PDF page count is unavailable.')
                count=int(match[1]);pages=options.get('pages') or [1]
                for page in pages:
                    if page>count:raise ValueError('A requested PDF page does not exist.')
                    text+=command(['/usr/bin/pdftotext','-f',str(page),'-l',str(page),'-layout',str(source),'-']).decode('utf8','replace')[:60000-len(text)]
                    output=Path(directory)/'page'
                    zoom=options.get('zoom',1)
                    page_info=command(['/usr/bin/pdfinfo','-f',str(page),'-l',str(page),'-box',str(source)]).decode('utf8','replace')
                    size=re.search(r'Page(?:\s+\d+)?\s+size:\s*([\d.]+)\s+x\s+([\d.]+)',page_info)
                    if not size:raise ValueError('The PDF page dimensions are unavailable.')
                    width,height=(float(v)*2 for v in size.groups())
                    rotation=re.search(r'Page(?:\s+\d+)?\s+rot:\s*(\d+)',page_info)
                    if rotation and int(rotation[1])%180:width,height=height,width
                    region=options.get('region');crop=[]
                    if region:
                        if region['x']+region['width']>width+1 or region['y']+region['height']>height+1:raise ValueError('The region leaves the PDF page.')
                        crop=['-x',str(round(region['x']*zoom)),'-y',str(round(region['y']*zoom)),
                              '-W',str(round(region['width']*zoom)),'-H',str(round(region['height']*zoom))]
                    elif width*height*zoom**2>24000000:raise ValueError('PDF page exceeds the pixel bound; request a region or lower zoom.')
                    command(['/usr/bin/pdftoppm','-f',str(page),'-l',str(page),'-r',str(144*zoom),
                             '-cropbox',*crop,'-singlefile','-png',str(source),str(output)],timeout=25)
                    with Image.open(str(output)+'.png') as raster:
                        visual=preview(raster,{**options,'region':None},'pdf_page',f'PDF page {page}',{'page':page},base_scale=zoom)
                        visual.update(source_width=width,source_height=height,region=region)
                        images.append(visual)
                metadata={'page_count':count,'pages_inspected':pages,'coordinate_space':'Page pixels at 144 DPI, before zoom.',
                    'coverage':'Only the listed pages were inspected.'}
            else:
                info=json.loads(command(['/usr/bin/ffprobe','-v','error','-protocol_whitelist','file,pipe',
                    '-show_format','-show_streams','-of','json',str(source)]))
                formats=info.get('format',{}).get('format_name','').split(',')
                if not set(formats)&{'mov','mp4','matroska','webm','avi','ogg','mpeg','gif'}:
                    raise ValueError('Streaming manifests and this media container are not supported; use a direct public media file.')
                duration=float(info.get('format',{}).get('duration',0))
                if not 0<duration<86400:raise ValueError('A finite media duration is required.')
                times=options.get('timestamps') or [0,duration/3,2*duration/3]
                for at in times:
                    if at>=duration:raise ValueError('A requested timestamp is outside the video.')
                    output=Path(directory)/'frame.png'
                    command(['/usr/bin/ffmpeg','-v','error','-nostdin','-protocol_whitelist','file,pipe','-threads','2',
                        '-i',str(source),'-ss',str(at),'-frames:v','1','-vf',"scale='min(3072,iw)':'min(3072,ih)':force_original_aspect_ratio=decrease",
                        '-threads','2','-y',str(output)])
                    with Image.open(output) as raster:
                        images.append(preview(raster,options,'video_frame',f'Video frame at {at:.3f}s',{'timestamp':at}))
                metadata={'duration_seconds':duration,'timestamps_inspected':times,
                    'coordinate_space':'Decoded frame pixels bounded to a 3072-pixel edge, before zoom.',
                    'coverage':'Sparse sampled frames, not continuous playback. Audio has not been transcribed.',
                    'timestamp_basis':'Requested seek time; actual frame is quantized to the source frame interval.',
                    'has_audio':any(s.get('codec_type')=='audio' for s in info.get('streams',[]))}
    return {'text':text,'visuals':images,**metadata}


if __name__=='__main__':
    try:
        request=json.load(__import__('sys').stdin)
        result=inspect(base64.b64decode(request['body'],validate=True),request['kind'],request['options'])
        print(json.dumps(result))
    except Exception as exc:
        print(json.dumps({'error':str(exc)[:500]}))
        raise SystemExit(1)
