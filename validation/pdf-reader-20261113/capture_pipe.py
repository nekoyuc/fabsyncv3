import runpy,json,sys
from pathlib import Path
ROOT=Path('/home/yucblob/src/fab_sync_v3');sys.path.insert(0,str(ROOT/'src'))
from fab_sync import url_reader
real_popen=url_reader.subprocess.Popen
observed=[]
class Captured:
 def __init__(self,stream):self.stream=stream
 def readline(self,limit):
  data=self.stream.readline(limit)
  entry={'line_bytes':len(data),'newline_terminated':data.endswith(b'\n'),'prefix':data[:80].decode('utf8','replace')}
  observed.append(entry)
  if data:Path(__file__).with_name('worker-line-'+str(len(observed))+'.bin').write_bytes(data)
  return data
 def __getattr__(self,key):return getattr(self.stream,key)
def traced(*args,**kwargs):
 process=real_popen(*args,**kwargs)
 if process.stdout is not None:process.stdout=Captured(process.stdout)
 return process
url_reader.subprocess.Popen=traced
try:runpy.run_path(str(Path(__file__).with_name('reproduce.py')),run_name='__main__')
except Exception as error:print('CAPTURED_ERROR',type(error).__name__,str(error))
finally:
 Path(__file__).with_name('pipe-before.json').write_text(json.dumps(observed,indent=2)+'\n')
 print('PIPE_OBSERVATIONS',json.dumps(observed))
