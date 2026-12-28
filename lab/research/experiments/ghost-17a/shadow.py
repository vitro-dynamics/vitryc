"""Advisory batch triage. No authority API, generation, or evidence modification."""
from collections import defaultdict
from statistics import fmean
import numpy as np

FIELDS = ('error', 'action', 'amount')
REVIEW, PROBE = 256, 320


def profile(records):
    """Input: (invoice, observable class, labeled development outcome)."""
    grouped = defaultdict(lambda: defaultdict(list))
    for invoice, task, outcome in records:
        grouped['all'][invoice].append(outcome)
        grouped[task][invoice].append(outcome)
    result = {}
    for task, invoices in grouped.items():
        rates = {k: fmean(fmean(x[k] for x in rows) for rows in invoices.values())
                 for k in FIELDS}
        n = len(invoices)
        estimates = {k: (rates[k] * n + 4 * result['all']['estimate'][k]) / (n + 4)
                     for k in FIELDS} if task != 'all' else rates
        result[task] = dict(invoices=n, raw=rates, estimate=estimates)
    return result


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def context(card, tasks):
    if any(t == 'all' or t not in card for t in tasks):
        raise ValueError('No profile for this task; request separate validation')
    prior = np.array([card[t]['estimate']['error'] for t in tasks])
    return prior, .5 * (logit(prior) - logit(card['all']['estimate']['error']))


def checked(values, n):
    a = np.asarray(values, dtype=float)
    if a.shape != (n,) or not np.isfinite(a).all() or (a < 0).any() or (a > 1).any():
        raise ValueError('Expected one finite risk in [0,1] per row')
    return a


def adjust(score, offset):
    return 1 / (1 + np.exp(-(logit(score) + offset)))


def order(score, tie):
    return np.lexsort((tie, -score))


def select(conf, offset, tie, random_key, mode):
    if mode == 'random':
        return np.argsort(random_key, kind='stable')[:PROBE]
    ranked = order(adjust(conf, offset), tie)
    if mode == 'highest':
        return ranked[:PROBE]
    if mode != 'boundary':
        raise ValueError('Unknown route')
    return ranked[REVIEW-PROBE//2:REVIEW+PROBE//2]


def route(conf, offset, tie, random_key, fetch, mode='boundary'):
    """Only fetch(indices) can obtain the expensive score for selected positions."""
    n = len(conf)
    if n != 1280 or any(np.shape(x) != (n,) or not np.isfinite(x).all()
                        for x in (offset, tie, random_key)):
        raise ValueError('17A requires a 1,280-row batch with valid routing vectors')
    conf = checked(conf, n)
    picks = select(conf, offset, tie, random_key, mode)
    result = conf.copy()
    result[picks] = checked(fetch(picks), PROBE)
    return adjust(result, offset), picks
