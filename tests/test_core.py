from datetime import datetime,timezone
from hydracontext.models import Evidence,CompileRequest
from hydracontext.compiler import compile_context
from hydracontext.retrieval import bm25,conflicts
from hydracontext.hydra import query_for,decode,UpstreamError
from hydracontext.policy import Policy
from hydracontext.cache import Cache,Predictor
import pytest

def ev(i,text,key=None,value=None):
    return Evidence(id=i,text=text,source="fixture",claim_key=key,claim_value=value)
def test_rank_and_conflicts():
    e=[ev(1,"Redis cache","cache","redis"),ev(2,"cache is memory","cache","memory"),ev(3,"Hydra graph")]
    assert bm25("Redis",e)[0].id==1
    assert len(conflicts(e))==1
def test_budget_and_prefix():
    count=lambda s:len(s.encode())
    e=[ev(1,"Redis cache","cache","redis"),ev(2,"memory cache","cache","memory")]
    a=compile_context("cache?",e,2000,count)
    b=compile_context("other?",e,2000,count)
    assert a["prefix_sha256"]==b["prefix_sha256"]
    assert a["content_tokens"]<=2000 and set(a["evidence_ids"])=={1,2}
    assert a["detected_conflict_count"]==1
def test_temporal_and_bookmark():
    e=Evidence(id=1,text="old",source="fixture",valid_to="2020-01-01T00:00:00Z")
    assert not e.active(datetime.now(timezone.utc))
    with pytest.raises(ValueError):CompileRequest(root=1,question="q",consistency="bounded_stale",bookmark="b")
def test_typed_rows():
    cols=["id","text","source","valid_from","valid_to","claim_key","claim_value"]
    row=[{"type":"vertex_id","value":1},{"type":"string","value":"x"},{"type":"string","value":"s"}]+[{"type":"null"}]*4
    assert decode({"columns":cols,"rows":[row],"next_cursor":None})[0].id==1
    with pytest.raises(UpstreamError):decode({"next_cursor":"more"})
    with pytest.raises(ValueError):query_for(9)
def test_feedback_idempotency(tmp_path):
    p=Policy(str(tmp_path/"test.db"),True)
    try:
        id=p.record(2);assert p.feedback(id,True,100)=="accepted"
        assert p.feedback(id,True,100)=="duplicate"
        assert p.stats()[1]["feedback"]==1
    finally:p.close()
def test_cache_predictor():
    c=Cache(10,1);c.put("x",1);c.put("y",2)
    assert c.get("x") is None and c.get("y")[0]==2
    p=Predictor()
    for _ in range(4):p.observe("s",(1,2));p.observe("s",(2,2))
    assert (2,2) in p.observe("s",(1,2))
