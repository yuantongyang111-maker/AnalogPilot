"""Validate a generation-only last-position vocabulary projection on real weights."""
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'tools/local_llm_py39'))
os.environ['HF_HUB_OFFLINE']='1'
os.environ['HF_HOME']=str(ROOT.parent/'tools/hf_cache')
import torch
from transformers import AutoTokenizer,AutoModelForCausalLM


def main():
    out=ROOT/'experiments/local_last_logits_v1'
    out.mkdir(exist_ok=False)
    path=ROOT.parent/'tools/models/Qwen2.5-1.5B-Instruct'
    tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True,trust_remote_code=False)
    model=AutoModelForCausalLM.from_pretrained(path,local_files_only=True,trust_remote_code=False,
                  use_safetensors=True,torch_dtype=torch.bfloat16,attn_implementation='sdpa').to('cuda').eval()
    prompt='calibration '*1024+'\nSay hello.'
    inputs=tokenizer(prompt,return_tensors='pt').to('cuda')
    result={'model':'Qwen/Qwen2.5-1.5B-Instruct','dtype':'bfloat16','attention':'sdpa',
            'input_tokens':inputs['input_ids'].shape[-1],'spice_calls':0,
            'scope':'Single real-weight diagnostic; generation reads only the last logits position. No training behavior changed.'}
    with torch.inference_mode():
        torch.cuda.reset_peak_memory_stats()
        t=time.perf_counter()
        original=model(**inputs,use_cache=False).logits
        reference=original[:,-1].clone()
        result['original_output_shape']=list(original.shape)
        result['original_peak_allocated_bytes']=torch.cuda.max_memory_allocated()
        result['original_forward_s']=time.perf_counter()-t
        del original
        hook=model.lm_head.register_forward_pre_hook(lambda module,args:(args[0][:,-1:,:],))
        torch.cuda.reset_peak_memory_stats()
        t=time.perf_counter()
        optimized=model(**inputs,use_cache=False).logits
        result['optimized_output_shape']=list(optimized.shape)
        result['optimized_peak_allocated_bytes']=torch.cuda.max_memory_allocated()
        result['optimized_forward_s']=time.perf_counter()-t
        result['max_abs_last_logit_difference']=float((optimized[:,-1]-reference).abs().max())
        result['same_argmax']=bool((optimized[:,-1].argmax(-1)==reference.argmax(-1)).all())
        result['all_finite']=bool(torch.isfinite(optimized).all())
        hook.remove()
        del optimized,reference
        messages=[{'role':'user','content':'Say hello in English.'}]
        short=tokenizer(tokenizer.apply_chat_template(messages,tokenize=False,add_generation_prompt=True),return_tensors='pt').to('cuda')
        kwargs={'max_new_tokens':24,'do_sample':False,'temperature':None,'top_p':None,'top_k':None,'pad_token_id':tokenizer.eos_token_id}
        a=model.generate(**short,**kwargs)
        hook=model.lm_head.register_forward_pre_hook(lambda module,args:(args[0][:,-1:,:],))
        b=model.generate(**short,**kwargs)
        result['same_greedy_tokens']=bool(torch.equal(a,b))
        result['generated_text']=tokenizer.decode(b[0,short['input_ids'].shape[-1]:],skip_special_tokens=True)
        result['diagnostic_generated_tokens_total']=int(a.shape[-1]+b.shape[-1]-2*short['input_ids'].shape[-1])
        hook.remove()
    (out/'diagnostic.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2),flush=True)
    if not(result['same_argmax'] and result['all_finite'] and result['same_greedy_tokens']):
        raise RuntimeError('Last-position projection diagnostic failed')


if __name__=='__main__': main()
