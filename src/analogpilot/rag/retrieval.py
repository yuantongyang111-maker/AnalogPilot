"""Local BM25 + sparse-vector retrieval and separate structured SPICE history."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from analogpilot.circuits.registry import PROJECT_ROOT,PINNED_SHA


def tokens(text):
    return re.findall(r'[a-z0-9_]+|[\u4e00-\u9fff]',text.lower())


class KnowledgeIndex:
    def __init__(self,root=PROJECT_ROOT):
        self.root=Path(root)
        self.chunks=[]
        historical={'acceptance_audit.md','final_product_gap_analysis.md','final_technical_report.md','resume_project.md','interview_questions.md'}
        manifest=self.root/'configs/rag_corpus_v1_0.json'
        if manifest.exists():
            files=[(self.root/p).resolve() for p in json.loads(manifest.read_text(encoding='utf-8'))['sources']]
            if any(not p.is_relative_to(self.root.resolve()) or not p.is_file() for p in files):raise ValueError('Invalid source in knowledge corpus manifest')
        else:
            files=[p for p in sorted((self.root/'docs').glob('*.md'))
                   if not p.name.startswith(('resume_','interview_')) and p.name not in historical]
            files+=sorted((self.root/'knowledge').glob('*.md'))
        for path in files:
            text=path.read_text(encoding='utf-8')
            for start in range(0,len(text),700):
                content=text[start:start+850]
                if not content.strip(): continue
                relative=path.relative_to(self.root).as_posix()
                line=text[:start].count('\n')+1
                self.chunks.append({'id':hashlib.sha256(f'{relative}:{line}:{content}'.encode()).hexdigest()[:16],
                                    'source':relative,'line':line,'text':content})
        self.documents=[tokens(c['text']) for c in self.chunks]
        self.corpus_sha256=hashlib.sha256(''.join(c['id'] for c in self.chunks).encode()).hexdigest()
        self.counts=[Counter(d) for d in self.documents]
        self.lengths=np.array([len(d) for d in self.documents])
        self.average_length=max(1.,float(self.lengths.mean()))
        self.df=Counter(t for d in self.documents for t in set(d))
        self.vectorizer=TfidfVectorizer(analyzer='char',ngram_range=(2,4),min_df=1,max_features=30000)
        self.matrix=self.vectorizer.fit_transform(c['text'] for c in self.chunks)

    def search(self,query,limit=4,mode='hybrid'):
        if mode not in ('bm25','vector','hybrid') or not 1<=limit<=10:
            raise ValueError('Invalid retrieval mode or limit')
        bm=np.zeros(len(self.chunks))
        for term in tokens(query):
            idf=np.log1p((len(self.chunks)-self.df[term]+.5)/(self.df[term]+.5))
            frequency=np.array([c[term] for c in self.counts])
            bm+=idf*frequency*2.5/(frequency+1.5*(.25+.75*self.lengths/self.average_length))
        vector=(self.matrix@self.vectorizer.transform([query]).T).toarray().ravel()
        if mode=='bm25': scores=bm
        elif mode=='vector': scores=vector
        else:
            scores=np.zeros(len(self.chunks))
            for values in (bm,vector):
                for rank,index in enumerate(np.argsort(-values)):
                    if values[index]>0: scores[index]+=1/(60+rank+1)
        indices=np.argsort(-scores)[:limit]
        return [{**self.chunks[i],'corpus_sha256':self.corpus_sha256,'score':float(scores[i]),'citation':f'{self.chunks[i]["source"]}:{self.chunks[i]["line"]}'}
                for i in indices if scores[i]>0]


class DesignHistory:
    """Only locally generated, versioned SKY130 rows; never upstream 22/180 nm data."""
    def __init__(self,root=PROJECT_ROOT):
        self.root=Path(root)

    def search(self,specification,conditions,limit=5,include_failures=False,failures_only=False):
        from analogpilot.circuits import CircuitSpec
        expected=CircuitSpec(specification.config['circuit'])
        sources=list((self.root/'datasets').glob('*/records.jsonl'))
        new_training=self.root/'datasets/v1_0/training/records.jsonl'
        if new_training.exists():sources.append(new_training)
        sources+=list((self.root/'experiments/optimization').glob('*/*/records.jsonl'))
        sources+=list((self.root/'experiments/optimization').glob('pilot_*/records.jsonl'))
        sources+=list((self.root/'experiments').glob('pvt_v3/records.jsonl'))
        rows={}
        for source in sources:
            for line in source.read_text( encoding='utf-8').splitlines():
                record=json.loads(line)
                if (record.get('adapter')!='single_condition_v3_400ppd' or record.get('ac_points_per_decade')!=400 or record['conditions']!=conditions
                    or record['circuit']!=specification.config['circuit'] or record.get('upstream_sha')!=PINNED_SHA
                    or not expected.assets_match(record)):
                    continue
                try: expected.validate(record['params'])
                except ValueError: continue
                feasible=specification.is_feasible(record)
                if failures_only and feasible: continue
                if not feasible and not include_failures: continue
                record={**record,'history_source':source.relative_to(self.root).as_posix(),
                        'feasible_for_requested_spec':feasible,
                        'nonfeasible_reason':None if feasible else 'performance_constraints' if record['status']=='ok' else 'measurement_or_execution_invalid'}
                rows[record['design_id']]=record
        return sorted(rows.values(),key=lambda r:(not r['feasible_for_requested_spec'],
                      r.get('metrics',{}).get('power_mw',float('inf'))))[:limit]
