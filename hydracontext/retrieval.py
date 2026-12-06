"""Lexical ranking, optional semantic fusion, temporal validity and conflicts."""
import math,re
from collections import Counter,defaultdict

def words(s):return re.findall(r"\w+",s.casefold())

def bm25(question,evidence):
    if not evidence:return []
    docs=[Counter(words(e.text)) for e in evidence]
    avg=max(1,sum(sum(d.values()) for d in docs)/len(docs))
    q=set(words(question));df={w:sum(w in d for d in docs) for w in q}
    out=[]
    for e,d in zip(evidence,docs):
        length=sum(d.values());score=0.
        for w in q:
            tf=d[w];idf=math.log(1+(len(docs)-df[w]+.5)/(df[w]+.5))
            score+=idf*(tf*2.2)/(tf+1.2*(.25+.75*length/avg)) if tf else 0.
        out.append(e.model_copy(update={"score":score}))
    return sorted(out,key=lambda e:(-e.score,e.id))

def cosine(a,b):
    if not a or len(a)!=len(b):raise ValueError("invalid embedding dimensions")
    if not all(math.isfinite(x) for x in a+b):raise ValueError("invalid vector")
    dot=sum(x*y for x,y in zip(a,b));den=math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
    return dot/den if den else 0.

def fuse(lexical,semantic_ids):
    rank=defaultdict(float)
    for i,e in enumerate(lexical):rank[e.id]+=1/(60+i+1)
    for i,id in enumerate(semantic_ids):rank[id]+=1/(60+i+1)
    return sorted([e.model_copy(update={"score":rank[e.id]}) for e in lexical],key=lambda e:(-e.score,e.id))

def conflicts(evidence):
    claims=defaultdict(lambda:defaultdict(list))
    for e in evidence:
        if e.claim_key and e.claim_value is not None:claims[e.claim_key][e.claim_value].append(e.id)
    return [{"key":key,"alternatives":[{"value":value,"evidence_ids":sorted(ids)}
            for value,ids in sorted(values.items())]} for key,values in sorted(claims.items()) if len(values)>1]
