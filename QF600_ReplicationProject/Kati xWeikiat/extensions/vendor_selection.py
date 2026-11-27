"""Copy four method functions verbatim; exclude Kati paths, engine and results."""
from pathlib import Path
import ast
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent / 'Kati_tryout/scripts/active_validation.py'
NAMES = ('utility', 'bootstrap_utility', 'select_executed', 'replay_candidates')


def main():
    text = SOURCE.read_text(encoding='utf-8')
    tree = ast.parse(text)
    nodes = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    pieces = {name: ast.get_source_segment(text, nodes[name]) for name in NAMES}
    preamble = '''"""Kati selection/replay functions; exact copied definitions, Base engine imports."""
import logging
import numpy as np
import pandas as pd
from jkmp.portfolio.recursion import month_inputs
from jkmp.portfolio.portfolio_ml import model_columns
from jkmp.portfolio.trading_speed import trading_speed
MONTH = pd.offsets.MonthEnd(1)
log = logging.getLogger(__name__)

'''
    (ROOT/'extensions/kati_methods.py').write_text(preamble+'\n\n'.join(pieces.values())+'\n', encoding='utf-8')
    record = dict(source='Kati_tryout/scripts/active_validation.py',
                  source_sha256=hashlib.sha256(text.encode()).hexdigest(),
                  function_sha256={n: hashlib.sha256(s.encode()).hexdigest() for n,s in pieces.items()},
                  base_commit='862053e7d952b53138e416e96a38622300d62692',
                  imports='Combined folder src/jkmp only; no Kati engine or Kati results')
    (ROOT/'method_provenance.json').write_text(json.dumps(record, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
