"""Audit completeness/arithmetic of explicit review; never auto-grade factual truth."""
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]


def main():
    out=ROOT/'experiments/knowledge_diagnosis_local_v1'
    data=json.loads((out/'summary.json').read_text(encoding='utf-8'))
    review=json.loads((out/'review_v1.json').read_text(encoding='utf-8'))
    gold={(r['id'],r['mode']):r for r in data['results']}
    labels={(r['id'],r['mode']):r for r in review['rows']}
    assert len(gold)==len(labels)==len(review['rows'])==24
    assert set(gold)==set(labels)
    citation_labels={(r['id'],r['mode'],r['citation']):r for r in review['citations']}
    observed=set()
    in_context=0
    for key,row in gold.items():
        grade=labels[key]
        assert len(grade['facts'])==len(row['required_facts'])==2
        assert all(v in (0,1) for v in grade['facts'])
        refs=set(row['citations']+re.findall(r'(?:docs|knowledge)/[A-Za-z0-9_./-]+:\d+',row['answer']))
        available={hit['citation'] for hit in row['context']}
        for ref in refs:
            observed.add((*key,ref))
            in_context+=int(ref in available)
    assert observed==set(citation_labels),'Every observed reference must be reviewed, including unsupported ones'
    report={'scope':review['reviewer'],'original_results_unchanged':True,
            'answers_reviewed':len(gold),'distinct_citations_reviewed':len(observed),
            'citations_in_supplied_context':in_context,
            'citations_supporting_associated_claims':sum(c['supported'] for c in review['citations']),
            'all_answers_have_two_fact_labels':True,
            'warning':'Context membership is not factual support; fact-requirement coverage is not overall answer correctness or independent blinded accuracy.',
            'by_mode':{mode:{'answers':len(rows),'fact_requirements_satisfied':sum(sum(r['facts']) for r in rows),
                'fact_requirements_total':2*len(rows),'answers_with_incorrect_extras':sum(r['incorrect_extra'] for r in rows),
                'structured_answer_format_passes':sum(gold[(r['id'],r['mode'])]['valid_answer_format'] for r in rows)}
                for mode in ('plain','rag') for rows in [[r for r in review['rows'] if r['mode']==mode]]}}
    (out/'review_audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
