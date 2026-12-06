"""Adapter for documented HydraDB HTTP query API; no arbitrary Cypher."""
import json
import httpx
from .models import Evidence

class UpstreamError(RuntimeError):pass

async def bounded_json(client,method,url,limit=2*1024*1024,**kwargs):
    try:
        async with client.stream(method,url,**kwargs) as r:
            if r.status_code>=300:raise UpstreamError(f"upstream HTTP {r.status_code}")
            chunks=[];size=0
            async for chunk in r.aiter_bytes():
                size+=len(chunk)
                if size>limit:raise UpstreamError("upstream body too large")
                chunks.append(chunk)
        obj=json.loads(b"".join(chunks))
    except (httpx.HTTPError,ValueError) as e:raise UpstreamError("invalid or unavailable upstream") from e
    if not isinstance(obj,dict) or "error" in obj:raise UpstreamError("upstream error envelope")
    return obj

def scalar(cell):
    if not isinstance(cell,dict) or "type" not in cell:raise UpstreamError("unexpected typed cell")
    return cell.get("value")

def decode(payload):
    if payload.get("next_cursor") is not None:raise UpstreamError("partial result; reduce candidate count")
    columns=payload.get("columns");rows=payload.get("rows")
    if not isinstance(columns,list) or not isinstance(rows,list):raise UpstreamError("missing rows or columns")
    if len(set(columns))!=len(columns) or set(columns)!={"id","text","source","valid_from","valid_to","claim_key","claim_value"}:
        raise UpstreamError("unexpected result columns")
    result={}
    for row in rows:
        if not isinstance(row,list) or len(row)!=len(columns):raise UpstreamError("invalid row")
        d=dict(zip(columns,map(scalar,row)))
        # Missing provenance is excluded, never invented.
        if not isinstance(d["text"],str) or not d["text"] or not isinstance(d["source"],str) or not d["source"]:continue
        if len(d["text"])>16384 or len(d["source"])>1024:continue
        try:e=Evidence.model_validate(d)
        except ValueError:continue
        result[e.id]=e
    return list(result.values())

def query_for(hops):
    if hops not in (1,2,3):raise ValueError("invalid depth")
    return (f"MATCH (a {{id: $root}})-[:CONTEXT_LINK*1..{hops}]->(b) "
            "RETURN DISTINCT b.id AS id, b.text AS text, b.source AS source, "
            "b.valid_from AS valid_from, b.valid_to AS valid_to, "
            "b.claim_key AS claim_key, b.claim_value AS claim_value ORDER BY id LIMIT $limit")

class Hydra:
    def __init__(self,s,client):
        self.s=s;self.client=client
    async def retrieve(self,root,hops,consistency,bookmark=None):
        body={"cell_id":self.s.cell,"query":query_for(hops),"parameters":{"root":root,"limit":128},
              "consistency":"strong" if consistency=="strong" else "causal","page_size":256}
        if bookmark:body["bookmark"]=bookmark
        p=await bounded_json(self.client,"POST",self.s.hydra_url.rstrip("/")+"/v1/graphs/"+self.s.graph+"/query",
             headers={"Authorization":"Bearer "+self.s.hydra_token,"X-Graph-Namespace":self.s.namespace},json=body)
        return decode(p),{"bookmark":p.get("bookmark"),"read_epoch":p.get("read_epoch"),"query_id":p.get("query_id")}
