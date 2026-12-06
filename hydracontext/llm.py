"""Optional OpenAI-compatible provider; no tools or arbitrary endpoint input."""
from .hydra import bounded_json,UpstreamError
from .retrieval import cosine

class Provider:
    def __init__(self,s,client):self.s=s;self.client=client
    def headers(self):return {"Authorization":"Bearer "+self.s.llm_token}
    async def rerank(self,question,evidence):
        if not self.s.llm_url or not self.s.embedding_model:raise ValueError("semantic ranking is not configured")
        if not evidence:return []
        # Limit provider input and candidate count. These texts leave the deployment.
        items=evidence[:32]
        p=await bounded_json(self.client,"POST",self.s.llm_url.rstrip("/")+"/v1/embeddings",
            headers=self.headers(),json={"model":self.s.embedding_model,"input":[question]+[e.text[:4000] for e in items]})
        rows=p.get("data")
        if not isinstance(rows,list) or len(rows)!=len(items)+1:raise UpstreamError("unexpected embeddings")
        try:
            vectors={r["index"]:r["embedding"] for r in rows}
            ids=[e.id for _,e in sorted([(cosine(vectors[0],vectors[i+1]),e) for i,e in enumerate(items)],key=lambda x:(-x[0],x[1].id))]
        except (KeyError,TypeError,ValueError,OverflowError) as e:raise UpstreamError("invalid embedding response") from e
        return ids
    async def generate(self,messages,max_output):
        if not self.s.llm_url:raise ValueError("LLM provider not configured")
        p=await bounded_json(self.client,"POST",self.s.llm_url.rstrip("/")+"/v1/chat/completions",
            headers=self.headers(),json={"model":self.s.model,"messages":messages,"max_tokens":max_output,"temperature":0})
        try:answer=p["choices"][0]["message"]["content"]
        except (KeyError,IndexError,TypeError) as e:raise UpstreamError("invalid completion") from e
        if not isinstance(answer,str):raise UpstreamError("non-text completion")
        usage=p.get("usage") or {};details=usage.get("prompt_tokens_details") or {}
        return {"answer":answer,"usage":usage,"cached_prompt_tokens":details.get("cached_tokens")}
