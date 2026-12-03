"""Optional local model bridge; imports no model framework into the main runtime."""
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import time


class LocalChatClient:
    def __init__(self,python_executable,output,root=None,model_size='1.5B'):
        if model_size not in ('1.5B','7B'): raise ValueError('Unsupported pinned local model')
        from analogpilot.circuits.registry import PROJECT_ROOT
        root=Path(root or PROJECT_ROOT)
        out=Path(output)
        out.mkdir(parents=True,exist_ok=False)
        self.log=(out/'worker_stderr.txt').open('w',encoding='utf-8')
        env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
        self.process=subprocess.Popen([str(python_executable),'-u',str(root/'scripts/local_llm_worker.py'),model_size],
              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,
              encoding='utf-8',env=env,cwd=root)
        self.responses=queue.Queue()
        def consume():
            for line in self.process.stdout: self.responses.put(line)
            self.responses.put(None)
        self.reader=threading.Thread(target=consume,daemon=True)
        self.reader.start()
        self.calls=0
        startup=time.perf_counter()
        try:
            self.metadata=self._receive(120)
            if not self.metadata.get('ready'): raise RuntimeError('Local worker failed setup')
            (out/'model_runtime.json').write_text(json.dumps(self.metadata,indent=2),encoding='utf-8')
            (out/'setup_status.json').write_text(json.dumps({'status':'ready','startup_wait_s':time.perf_counter()-startup}),encoding='utf-8')
        except Exception as exc:
            self.close()
            (out/'setup_status.json').write_text(json.dumps({'status':'failed','startup_wait_s':time.perf_counter()-startup,
                'error_type':type(exc).__name__,'worker_returncode':self.process.returncode,
                'error':'Inspect worker_stderr.txt; no inference or SPICE success claimed'}),encoding='utf-8')
            raise

    def _receive(self,timeout):
        try: line=self.responses.get(timeout=timeout)
        except queue.Empty: raise TimeoutError('Local worker response timeout') from None
        if line is None: raise RuntimeError('Local worker exited; inspect worker_stderr.txt')
        value=json.loads(line)
        if 'error' in value: raise RuntimeError(value['error_type'])
        return value

    def complete(self,messages,tools):
        self.calls+=1
        self.process.stdin.write(json.dumps({'messages':messages,'tools':tools,
                    'request_id':self.calls,'seed':0},ensure_ascii=False)+'\n')
        self.process.stdin.flush()
        response=self._receive(90)
        return response['message'],response['usage']

    def close(self):
        if getattr(self,'process',None) is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try: self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=10)
            for stream in (self.process.stdin,self.process.stdout):
                if stream: stream.close()
        if getattr(self,'log',None): self.log.close()

    def __enter__(self): return self
    def __exit__(self,*args): self.close()
