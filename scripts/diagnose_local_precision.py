"""Bounded real forward-pass diagnostic after failed FP16 compatibility smoke."""
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'tools/local_llm_py39'))
os.environ['HF_HUB_OFFLINE']='1'
os.environ['HF_HOME']=str(ROOT.parent/'tools/hf_cache')
os.environ['TOKENIZERS_PARALLELISM']='false'
import torch
from transformers import AutoTokenizer,AutoModelForCausalLM


def main():
    out=ROOT/'experiments/local_precision_v1'
    out.mkdir(exist_ok=False)
    torch.set_num_threads(4)
    path=ROOT.parent/'tools/models/Qwen2.5-1.5B-Instruct'
    tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True,trust_remote_code=False)
    messages=[{'role':'system','content':'You are a helpful assistant.'},
              {'role':'user','content':'Say hello in English.'}]
    inputs=tokenizer(tokenizer.apply_chat_template(messages,tokenize=False,add_generation_prompt=True),
                     return_tensors='pt').to('cuda')
    report={'hypothesis':'FP16 non-finite logits may explain repeated token0 in compatibility smoke',
            'torch':torch.__version__,'bf16_supported':torch.cuda.is_bf16_supported(),
            'messages':messages,'spice_calls':0,'results':[]}
    for label,dtype in [('float16',torch.float16),('bfloat16',torch.bfloat16)]:
        t=time.perf_counter()
        model=AutoModelForCausalLM.from_pretrained(path,local_files_only=True,trust_remote_code=False,
                    use_safetensors=True,torch_dtype=dtype,attn_implementation='eager').to('cuda').eval()
        with torch.inference_mode():
            logits=model(**inputs).logits[0,-1].float()
            finite=torch.isfinite(logits)
            result={'dtype':label,'vocab_logits':logits.numel(),
                    'finite_logits':int(finite.sum()),'nan_logits':int(torch.isnan(logits).sum()),
                    'next_argmax_token':int(logits.argmax())}
            if bool(finite.all()):
                generated=model.generate(**inputs,max_new_tokens=24,do_sample=False,
                         temperature=None,top_p=None,top_k=None,pad_token_id=tokenizer.eos_token_id)
                result['generated_text']=tokenizer.decode(generated[0,inputs['input_ids'].shape[-1]:],skip_special_tokens=True)
                result['generated_tokens']=len(generated[0])-inputs['input_ids'].shape[-1]
        result['elapsed_s']=time.perf_counter()-t
        report['results'].append(result)
        (out/'diagnostic.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(result),flush=True)
        del model,logits,finite
        torch.cuda.empty_cache()


if __name__=='__main__': main()
