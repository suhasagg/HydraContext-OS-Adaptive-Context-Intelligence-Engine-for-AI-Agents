"""Seed a tiny dedicated HydraDB graph; never run against production."""
import asyncio,os,argparse
import httpx
from hydracontext.settings import Settings
from hydracontext.hydra import bounded_json

async def seed(s,offset):
    rows=[
      {"id":offset+1,"text":"Service A uses Redis to cache dependency lookups.","source":"architecture-v1","valid_from":"2025-01-01T00:00:00Z","valid_to":"2099-01-01T00:00:00Z","claim_key":"cache","claim_value":"Redis"},
      {"id":offset+2,"text":"Service A depends on HydraDB for knowledge retrieval.","source":"architecture-v2","valid_from":"2025-01-01T00:00:00Z","valid_to":"2099-01-01T00:00:00Z","claim_key":"graph","claim_value":"HydraDB"},
      {"id":offset+3,"text":"An alternative design claims the cache is local memory.","source":"design-proposal","valid_from":"2025-01-01T00:00:00Z","valid_to":"2099-01-01T00:00:00Z","claim_key":"cache","claim_value":"local memory"},
      {"id":offset+4,"text":"The previous cache was Memcached.","source":"legacy-doc","valid_from":"2020-01-01T00:00:00Z","valid_to":"2024-01-01T00:00:00Z","claim_key":"cache","claim_value":"Memcached"}]
    async with httpx.AsyncClient(timeout=30,trust_env=False,follow_redirects=False) as client:
        async def q(query,params):
            return await bounded_json(client,"POST",s.hydra_url.rstrip("/")+"/v1/graphs/"+s.graph+"/query",
                headers={"Authorization":"Bearer "+s.hydra_token,"X-Graph-Namespace":s.namespace},
                json={"cell_id":s.cell,"query":query,"parameters":params})
        await q("UNWIND $rows AS row MERGE (n {id: row.id}) SET n:ContextEvidence, n.text = row.text, n.source = row.source, n.valid_from = row.valid_from, n.valid_to = row.valid_to, n.claim_key = row.claim_key, n.claim_value = row.claim_value",{"rows":rows})
        await q("UNWIND $rows AS row CREATE (a {id: row.src})-[:CONTEXT_LINK]->(b {id: row.dst})",
            {"rows":[{"src":offset,"dst":offset+1},{"src":offset,"dst":offset+2},{"src":offset+1,"dst":offset+3},{"src":offset,"dst":offset+4}]})
    print("Seed submitted; root:",offset)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--confirm-dedicated-graph",action="store_true",required=True);p.add_argument("--offset",type=int,default=1000000);a=p.parse_args()
    if not 0<=a.offset<=2**63-5:p.error("invalid offset")
    asyncio.run(seed(Settings.from_env(),a.offset))
