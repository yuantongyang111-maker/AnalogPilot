"""Workspace-only GPU inference worker; JSON lines on stdin/stdout, no HTTP server."""
import contextlib
import json
import os
from pathlib import Path
import re
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'tools/local_llm_py39'))
os.environ['HF_HUB_OFFLINE']='1'
os.environ['HF_HOME']=str(ROOT.parent/'tools/hf_cache')
os.environ['TOKENIZERS_PARALLELISM']='false'


def emit(value):
    print(json.dumps(value,ensure_ascii=False),flush=True)


def main():
    started=time.perf_counter()
    # Keep diagnostics off the machine-readable stdout channel.
    with contextlib.redirect_stdout(sys.stderr):
        import torch
        import transformers
        from transformers import AutoTokenizer,AutoModelForCausalLM,LogitsProcessor,BitsAndBytesConfig
        class FiniteLogits(LogitsProcessor):
            def __call__(self,input_ids,scores):
                if torch.isnan(scores).any() or torch.isposinf(scores).any() or not torch.isfinite(scores).any(dim=-1).all():
                    raise ValueError('Non-finite model logits; refuse invalid generation')
                return scores
        torch.set_num_threads(4)
        size=sys.argv[1] if len(sys.argv)>1 else '1.5B'
        if size not in ('1.5B','7B'): raise ValueError('Unsupported pinned local model')
        model_path=ROOT.parent/'tools/models'/f'Qwen2.5-{size}-Instruct'
        manifest=json.loads((model_path/'download_manifest.json').read_text(encoding='utf-8'))
        tokenizer=AutoTokenizer.from_pretrained(model_path,local_files_only=True,trust_remote_code=False)
        loading={'device_map':{'':0},'low_cpu_mem_usage':True} if size=='7B' else {}
        quantization=None
        if size=='7B':
            import bitsandbytes
            loading['quantization_config']=BitsAndBytesConfig(load_in_4bit=True,
                    bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,
                    bnb_4bit_compute_dtype=torch.bfloat16)
            quantization={'type':'nf4','double_quant':True,'compute_dtype':'bfloat16',
                          'bitsandbytes':bitsandbytes.__version__}
        attention='sdpa' if size=='7B' else 'eager'
        model=AutoModelForCausalLM.from_pretrained(model_path,local_files_only=True,
                trust_remote_code=False,use_safetensors=True,torch_dtype=torch.bfloat16,
                attn_implementation=attention,**loading).eval()
        if size=='7B':
            if not getattr(model,'is_loaded_in_4bit',False): raise RuntimeError('NF4 profile not applied')
        else:
            model=model.to('cuda')
        if size=='7B':
            # Greedy generation consumes only the final position's vocabulary logits.
            # Keep the full decoder/KV computation; project only that last hidden state.
            model.lm_head.register_forward_pre_hook(lambda module,args:(args[0][:,-1:,:],))
        input_limit=12000
    emit({'ready':True,'repo':manifest['repo'],'revision':manifest['revision'],
          'torch':torch.__version__,'transformers':transformers.__version__,
          'device':torch.cuda.get_device_name(0),'dtype':'bfloat16','load_s':time.perf_counter()-started,
          'gpu_allocated_bytes':torch.cuda.memory_allocated(),
          'attention':attention,'input_token_limit':input_limit,'streamed_loading':size=='7B',
          'last_position_logits_only':size=='7B',
          'quantization':quantization,'model_memory_footprint_bytes':model.get_memory_footprint(),
          'protocol':'Qwen native chat template with tool_call blocks; greedy decoding'})
    for line in sys.stdin:
        try:
            request=json.loads(line)
            if request.get('command')=='close': return
            messages=request['messages']
            # HF chat templates expect argument objects; API envelopes use strings.
            for message in messages:
                for call in message.get('tool_calls',[]) or []:
                    arguments=call['function']['arguments']
                    if isinstance(arguments,str): call['function']['arguments']=json.loads(arguments)
            started=time.perf_counter()
            prompt=tokenizer.apply_chat_template(messages,tools=request['tools'],
                       add_generation_prompt=True,tokenize=False)
            inputs=tokenizer(prompt,return_tensors='pt').to('cuda')
            input_n=inputs['input_ids'].shape[-1]
            if input_n>input_limit: raise ValueError('Local input token budget exceeded')
            torch.manual_seed(request.get('seed',0))
            with torch.inference_mode():
                generated=model.generate(**inputs,max_new_tokens=512,do_sample=False,
                    max_time=45,pad_token_id=tokenizer.eos_token_id,
                    temperature=None,top_p=None,top_k=None,logits_processor=[FiniteLogits()])
            new_tokens=generated[0,input_n:]
            text=tokenizer.decode(new_tokens,skip_special_tokens=True)
            calls=[]
            parse_error=None
            for index,block in enumerate(re.findall(r'<tool_call>\s*(.*?)\s*</tool_call>',text,re.S)):
                try:
                    item=json.loads(block)
                    if not isinstance(item['name'],str) or not isinstance(item['arguments'],dict):
                        raise ValueError('Invalid function call object')
                    calls.append({'id':f"local_{request['request_id']}_{index}",'type':'function',
                                  'function':{'name':item['name'],
                                              'arguments':json.dumps(item['arguments'],ensure_ascii=False)}})
                except (ValueError,KeyError,TypeError):
                    calls=[]
                    parse_error='Malformed generated function call; no tools dispatched'
                    break
            message={'role':'assistant','content':text if not calls else None}
            if calls: message['tool_calls']=calls
            emit({'message':message,'usage':{'prompt_tokens':input_n,
                  'completion_tokens':len(new_tokens),'total_tokens':input_n+len(new_tokens),
                  'inference_s':time.perf_counter()-started,'raw_output':text,
                  'gpu_peak_allocated_bytes':torch.cuda.max_memory_allocated(),
                  'generation_token_limit':512,'input_token_limit':input_limit,
                  'tool_parse_error':parse_error}})
        except Exception as exc:
            emit({'error_type':type(exc).__name__,'error':'Local inference/protocol failed'})


if __name__=='__main__': main()
