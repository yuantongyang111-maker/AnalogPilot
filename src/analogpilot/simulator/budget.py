"""Persistent attempt accounting, shared by parallel campaign processes."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sqlite3


class BudgetExhausted(RuntimeError): pass


def reserve_attempt(run_id,run_dir):
    location=os.getenv('ANALOGPILOT_CAMPAIGN_DIR')
    if not location: return None
    root=Path(location).resolve()
    cfg=json.loads((root/'baseline.json').read_text(encoding='utf-8'))
    start=datetime.fromisoformat(cfg['started_utc'])
    now=datetime.now(timezone.utc)
    if (now-start).total_seconds()>=cfg['max_wall_seconds']:
        raise BudgetExhausted('Campaign wall budget exhausted; no new simulation submitted')
    final=os.getenv('ANALOGPILOT_FINAL_EVALUATION')=='1'
    with sqlite3.connect(root/'attempts.sqlite',timeout=30) as db:
        db.execute('CREATE TABLE IF NOT EXISTS attempts (run_id TEXT PRIMARY KEY, run_dir TEXT, started_utc TEXT, stage TEXT, final INTEGER)')
        db.execute('BEGIN IMMEDIATE')
        count=db.execute('SELECT COUNT(*) FROM attempts').fetchone()[0]
        developmental=db.execute('SELECT COUNT(*) FROM attempts WHERE final=0').fetchone()[0]
        if count>=cfg['max_attempts'] or (not final and developmental>=cfg['max_attempts']-cfg['reserved_final_attempts']):
            raise BudgetExhausted('Campaign attempt budget/reserved-final allocation exhausted')
        db.execute('INSERT INTO attempts VALUES (?,?,?,?,?)',
                   (run_id,str(run_dir),now.isoformat(),os.getenv('ANALOGPILOT_STAGE','unspecified'),int(final)))
    return {'campaign':str(root),'attempt_number':count+1,'stage':os.getenv('ANALOGPILOT_STAGE','unspecified')}
