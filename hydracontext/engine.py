import asyncio
from .models import CompileRequest
from .cache import Cache,Predictor
from .retrieval import bm25,fuse,conflicts
from .compiler import compile_context,tokenizer

class Busy(RuntimeError):pass

class Engine:
    def __init__(self,s,hydra,provider,policy):
        self.s=s;self.hydra=hydra;self.provider=provider;self.policy=policy
        self.count=tokenizer(s.tokenizer_model)
        self.cache=Cache(s.cache_ttl_seconds);self.predictor=Predictor()
        self.active=0;self.tasks=set();self.prefetch_keys=set()
    async def retrieve(self,root,hops,mode,bookmark=None):
        if self.active>=self.s.max_concurrency:raise Busy("upstream concurrency limit")
        self.active+=1
        try:return await self.hydra.retrieve(root,hops,mode,bookmark)
        finally:self.active-=1
    async def warm(self,key):
        try:
            if self.active>=max(1,self.s.max_concurrency-1) or self.cache.get(key):return
            value=await self.retrieve(*key,"causal")
            if value[1].get("bookmark"):self.cache.put(key,value)
        except Exception:
            # Speculation never fails the foreground request.
            pass
        finally:self.prefetch_keys.discard(key)
    def schedule(self,keys):
        for key in keys:
            if len(self.tasks)>=2:break
            if key in self.prefetch_keys or self.cache.get(key):continue
            self.prefetch_keys.add(key);t=asyncio.create_task(self.warm(key));self.tasks.add(t)
            t.add_done_callback(self.tasks.discard)
    async def compile(self,r:CompileRequest):
        if r.budget>self.s.max_context_tokens:raise ValueError("budget exceeds deployment limit")
        hops=r.hops or await asyncio.to_thread(self.policy.choose)
        key=(r.root,hops);hit=self.cache.get(key) if r.consistency=="bounded_stale" else None
        if hit:(items,meta),age=hit
        else:
            items,meta=await self.retrieve(r.root,hops,r.consistency,r.bookmark)
            age=0
            if r.consistency=="bounded_stale" and meta.get("bookmark"):self.cache.put(key,(items,meta))
        eligible=[e for e in items if e.active(r.as_of)]
        ranked=bm25(r.question,eligible)
        if r.semantic:ranked=fuse(ranked,await self.provider.rerank(r.question,ranked))
        packed=compile_context(r.question,ranked,r.budget,self.count)
        packed.update({"context_id":await asyncio.to_thread(self.policy.record,hops),"hops":hops,
            "source":"cache" if hit else "hydradb","cache_age_ms":age,"snapshot":meta,
            "as_of":r.as_of.isoformat(),"retrieval_candidates":len(items),
            "temporal_excluded":len(items)-len(eligible),"semantic":r.semantic})
        if r.prefetch:self.schedule(self.predictor.observe(r.session_id,key))
        return packed
    async def close(self):
        for t in list(self.tasks):t.cancel()
        await asyncio.gather(*self.tasks,return_exceptions=True)
