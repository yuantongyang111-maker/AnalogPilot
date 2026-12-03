"""Deliberately limited deterministic parser, with explicit defaults and units."""
import re
from .schemas import DesignIntent


def parse_request(text,budget=16,seed=42):
    text=text.replace('−','-')
    text=re.sub(r'不低于|不小于|不少于','至少',text)
    text=re.sub(r'no less than','at least',text,flags=re.I)
    if re.search(r'LDO|CFCC|amp_cfcc|稳压器|布局布线|版图|\blayout\b',text,re.I):
        raise ValueError('Only the verified SMC amplifier workflow is enabled')
    if re.search(r'(?:增益|gain|带宽|bandwidth|UGBW|GBW|相位裕度|phase\s*margin|\bPM)[^\d+-]{0,16}(?:低于|小于|不超过|不高于|至多|最多|at\s+most|no\s+more\s+than|less\s+than|below|[<≤])',text,re.I):
        raise ValueError('This parser supports minimum gain/bandwidth/phase-margin requirements; use structured intent for other requests')
    extra={}
    for key,pattern,scale in [
       ('power_mw_max',r'(?:功耗|power)[^\d+-]{0,16}([+-]?\d+(?:\.\d+)?)\s*(mW|uW|µW|μW|W)(?![a-zA-Z])',{'mw':1,'uw':.001,'µw':.001,'μw':.001,'w':1000}),
       ('offset_abs_max_v',r'(?:失调|偏差|offset)[^\d+-]{0,16}([+-]?\d+(?:\.\d+)?)\s*(mV|uV|µV|μV|V)(?![a-zA-Z])',{'mv':.001,'uv':1e-6,'µv':1e-6,'μv':1e-6,'v':1})]:
        match=re.search(pattern,text,re.I)
        if match:
            context=text[max(0,match.start()-10):match.start(1)]
            if not re.search(r'最大|maximum|不超过|不高于|至多|最多|at\s+most|no\s+more\s+than|[<≤]',context,re.I):
                raise ValueError('Explicit power/offset values require an unambiguous upper-bound phrase')
            extra[key]=float(match.group(1))*scale[match.group(2).lower()]
    patterns={
      'gain_db_min':r'(?:增益|gain)[^\d+-]{0,12}([+-]?\d+(?:\.\d+)?)\s*dB',
      'phase_margin_min':r'(?:相位裕度|phase\s*margin|\bPM)[^\d+-]{0,12}([+-]?\d+(?:\.\d+)?)',
      'voltage':r'(?:VDD|供电|电压)[^\d+-]{0,12}([+-]?\d+(?:\.\d+)?)\s*V',
      'temperature_c':r'(?:温度|temperature)\D{0,12}?(-?\d+(?:\.\d+)?)\s*(?:℃|°C|C)'}
    values={'budget':budget,'seed':seed,**extra}
    calls=re.search(r'(?:最多|不超过|上限|at\s+most)\s*(\d+)\s*(?:次\s*)?(?:真实\s*)?(?:SPICE|仿真|simulations)',text,re.I)
    if calls:values['max_real_calls']=int(calls.group(1))
    for key,pattern in patterns.items():
        match=re.search(pattern,text,re.I)
        if match: values[key]=float(match.group(1))
    bandwidth=re.search(r'(?:带宽|bandwidth|UGBW|GBW)[^\d+-]{0,12}([+-]?\d+(?:\.\d+)?)\s*(GHz|MHz|kHz|Hz)',text,re.I)
    if bandwidth:
        values['ugbw_hz_min']=float(bandwidth.group(1))*{'hz':1,'khz':1e3,'mhz':1e6,'ghz':1e9}[bandwidth.group(2).lower()]
    process=re.search(r'(?:工艺角|process)\D{0,8}?(tt|ss|ff|sf|fs)\b',text,re.I)
    if process: values['process']=process.group(1).lower()
    intent=DesignIntent(**values)
    defaults=[key for key in ('gain_db_min','ugbw_hz_min','phase_margin_min','offset_abs_max_v',
                              'process','voltage','temperature_c') if key not in values]
    return intent,defaults
