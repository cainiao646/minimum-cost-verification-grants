"""Independent finite checks for the proposed exact-count observation lemma.
Python 3.10+, standard library, no datasets required. Run without -O.
"""
from collections import Counter
from itertools import product
from pathlib import Path
import json
if not __debug__:
    raise RuntimeError("Assertions must be enabled")

def all_matchings(n):
    for assignment in product(range(-1,n),repeat=n):
        used = [c for c in assignment if c>=0]
        if len(used)==len(set(used)):
            yield sum(1<<(n*i+j) for i,j in enumerate(assignment) if j>=0)
def union_bits(masks):
    bits=0
    for m in masks:
        bits|=m
    return bits
def projected(keys, observations):
    return len({k & observations for k in keys})
def negative_only(n):
    # Purely combinatorial subclaim: every cardinality p and p-1 matching
    # of N is uniquely identified by its restriction to max-allowed edges.
    ms=list(all_matchings(n))
    count=Counter()
    for graph in range(1<<(n*n)):
        sub=[m for m in ms if m & graph == m]
        p=max(m.bit_count() for m in sub)
        allowed=union_bits(m for m in sub if m.bit_count()==p)
        near=[m for m in sub if m.bit_count()>=p-1]
        count['graphs']+=1
        count['near_matchings']+=len(near)
        count['with_omitted_negative_edges']+=bool(graph & ~allowed)
        assert projected(near,allowed)==len(near), (graph,allowed,p)
    return dict(count)
def weighted_three():
    # 0 absent, 1 weight -1, 2 unjudged, 3 weight +1.
    n=3
    ms=list(all_matchings(n))
    stats=Counter()
    for types in product(range(4),repeat=n*n):
        graph=neg=pos=0
        for k,label in enumerate(types):
            if label:
                graph |= 1<<k
            if label==1:
                neg |= 1<<k
            if label==3:
                pos |= 1<<k
        H=[m for m in ms if m & graph == m]
        costs={m:(neg & ~m).bit_count() + (pos & m).bit_count() for m in H}
        low=min(costs.values())
        maxima=[m for m in H if m & ~neg == 0 and costs[m]==low]
        allowed=union_bits(maxima)
        assert maxima and neg.bit_count()-maxima[0].bit_count()==low
        stats['graphs']+=1
        for d in range(low,(neg|pos).bit_count()+1):
            eta=d-low
            W={m for m in H if costs[m]<=d}
            # Exact-count queries must include every edge whose deletion
            # changes count while retaining feasibility. Test that smallest
            # forced set itself distinguishes all feasible worlds at eta>=1.
            mandatory=0
            for m in W:
                t=m
                while t:
                    bit=t & -t
                    if (m^bit) in W:
                        mandatory |= bit
                    t ^= bit
            appearing=union_bits(W)
            assert mandatory & ~neg == appearing & ~neg
            if eta>=1:
                assert mandatory & neg == (allowed if eta==1 else neg)
                assert projected(W,mandatory)==len(W), (types,d,mandatory)
                stats['positive_slack']+=1
                stats['unit_slack']+=eta==1
                stats['nontrivial_omission']+=bool(appearing & ~mandatory)
            else:
                assert all(m.bit_count()==maxima[0].bit_count()+(m&mandatory).bit_count() for m in W)
                assert (projected(W,mandatory)==len(W))==(len(maxima)==1)
                stats['zero_slack_multiple_maxima']+=len(maxima)>1
    return dict(stats)

if __name__=='__main__':
    evidence={'negative_4_by_4':negative_only(4),'mixed_3_by_3':weighted_three()}
    print(evidence)
    Path('results').mkdir(exist_ok=True)
    assert evidence['negative_4_by_4']['near_matchings'] == 1202185
    assert evidence['mixed_3_by_3']['nontrivial_omission'] == 52407
    (Path('results')/'lemma_checks.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
