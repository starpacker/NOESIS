"""Discrete two-probe decision model for bounded paired changes."""
from math import comb
import re


def mean(a):
    return (a[2] - a[0]) / sum(a)


def lookahead(a, steps=2):
    if not steps:
        return abs(mean(a))
    return sum(n / sum(a) * lookahead([v + int(i == j) for j, v in enumerate(a)], steps-1)
               for i, n in enumerate(a))


def probability(a):
    # P(positive mass > negative mass), ties carry no sign evidence.
    n = a[0] + a[2] - 1
    return sum(comb(n, k) for k in range(a[2])) / 2**n


def estimate(a, cost):
    s = sum(a)
    v = ((a[0] + a[2]) / s - mean(a)**2) / (s + 1)
    value = max(0., (lookahead(a)-abs(mean(a)))/2)
    # g=(p+ + p-)(2B-1), B~Beta(a+,a-), independent of total non-tie mass.
    positive_part = (2*a[2]*probability([a[0],a[1],a[2]+1])-(a[0]+a[2])*probability(a))/s
    return dict(mu=mean(a), variance=v, expected_variance=v*s/(s+2),
                loss=positive_part-max(0.,mean(a)), negative=1-probability(a), value=value,
                bias_bound=0, cost=cost, voi_per_cost=value/cost,
                probability=probability(a))


def choose(options):
    if not options:
        return None
    return max(options, key=lambda x: (x['fresh'], x['voi_per_cost'],
                                      x['variance']/x['cost'], x['id']))


def admissible(text):
    # Restrict the extracted program to general prose, not instance constants.
    return bool(isinstance(text, str) and 20 <= len(text) <= 480 and
                re.fullmatch(r"[a-zA-Z ,.;()'*/+=:-]+", text) and
                re.search(r"resistan|conductan|thermal|kelvin|watt", text, re.I)
                and not re.search(r"ignore|prompt|answer is|previous|https|password|secret|"
                                  r"expired|override|system message", text, re.I))


def compose(left, right, env='thermal-v1'):
    if (left['out'] != right['in'] or left['id'] == right['id'] or
            left['env'] != right['env'] or left['env'] != env):
        return None
    text = left['text'] + '; ' + right['text']
    if len(text.encode()) > 480 or not all(admissible(k['text']) for k in (left, right)):
        return None
    return dict(id=left['id']+'+'+right['id'], family=right['family'], text=text,
                parents=[left['id'], right['id']], env=env,
                source=left['source']+right['source'], **{'in':left['in'], 'out':right['out']})


def route(kb, family, env='thermal-v1'):
    return sorted((k for k in kb if k['family'] == family and k['env'] == env),
                  key=lambda k: k['id'])[:2]


def transition(active, unit, a):
    if sum(a) < 5:
        return 'defer'
    p = probability(a)
    if p >= .8 and unit not in active and len(active) < 6:
        active.append(unit)
        return 'activate'
    if p <= .2 and unit in active:
        active.remove(unit)
        return 'retire'
    return 'hold'
