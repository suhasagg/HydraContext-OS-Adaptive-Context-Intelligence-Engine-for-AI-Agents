"""Live retrieval evaluation. Results are measured, never fabricated."""
import argparse,asyncio,json,os,time,statistics
from pathlib import Path
import httpx
from hydracontext.hydra import bounded_json
from hydracontext.settings import origin

async def run(a):
    cases=[json.loads(l) for l in Path(a.cases).read_text().splitlines() if l.strip()]
    if not cases:raise ValueError("no cases")
    url=origin(os.environ.get("CONTEXT_URL","http://127.0.0.1:8080"))
    headers={"Authorization":"Bearer "+os.environ["CONTEXT_API_TOKEN"]}
    rows=[]
    async with httpx.AsyncClient(timeout=30,trust_env=False,follow_redirects=False) as c:
        for depth in (1,2,3):
            for case in cases:
                t=time.perf_counter()
                r=await bounded_json(c,"POST",url+"/v1/context",headers=headers,json={"root":case["root"],
                    "question":case["question"],"hops":depth,"budget":a.budget,"consistency":"strong"})
                expected=set(case["expected_ids"]);found=set(r["evidence_ids"])
                rows.append({"depth":depth,"case":case["id"],"recall":len(expected&found)/max(1,len(expected)),
                    "precision":len(expected&found)/max(1,len(found)),"tokens":r["content_tokens"],
                    "latency_ms":(time.perf_counter()-t)*1000,"conflicts":r["detected_conflict_count"]})
    report={"rows":rows,"summary":{str(d):{k:statistics.mean(x[k] for x in rows if x["depth"]==d)
      for k in ("recall","precision","tokens","latency_ms")} for d in (1,2,3)},
      "limitations":"Sequential strong reads; stable graph required. No inference cost or cache savings measured."}
    path=Path(a.output);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--cases",default="bench/cases.jsonl");p.add_argument("--budget",type=int,default=2048);p.add_argument("--output",default="results/eval.json")
    asyncio.run(run(p.parse_args()))
