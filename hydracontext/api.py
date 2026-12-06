from contextlib import asynccontextmanager
import asyncio,hmac,re
import httpx
from fastapi import FastAPI,Request,HTTPException,Depends
from fastapi.responses import JSONResponse,Response
from prometheus_client import Counter,Histogram,generate_latest,CONTENT_TYPE_LATEST,CollectorRegistry
from .settings import Settings
from .models import CompileRequest,Feedback,GenerateRequest
from .hydra import Hydra,UpstreamError
from .llm import Provider
from .policy import Policy
from .engine import Engine,Busy

def create_app(settings=None):
    registry=CollectorRegistry()
    requests=Counter("hydracontext_requests_total","Requests by outcome",["operation","status"],registry=registry)
    duration=Histogram("hydracontext_compile_seconds","Compile duration",registry=registry)
    @asynccontextmanager
    async def lifespan(app):
        s=settings or Settings.from_env()
        async with httpx.AsyncClient(timeout=httpx.Timeout(20),follow_redirects=False,
            limits=httpx.Limits(max_connections=s.max_concurrency+4,max_keepalive_connections=s.max_concurrency),trust_env=False) as client:
            policy=Policy(s.db_path,s.auto_tune);app.state.settings=s
            app.state.engine=Engine(s,Hydra(s,client),Provider(s,client),policy)
            app.state.admission=asyncio.Semaphore(s.max_concurrency)
            try:yield
            finally:
                await app.state.engine.close();policy.close()
    app=FastAPI(title="HydraContext OS",version="0.1.0",lifespan=lifespan)
    # Bounded body before parsing; reject both declared and streamed oversized requests.
    @app.middleware("http")
    async def body_limit(request,call_next):
        if request.method=="POST":
            body=bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body)>65536:return JSONResponse({"detail":"request too large"},status_code=413)
            async def receive():return {"type":"http.request","body":bytes(body),"more_body":False}
            request=Request(request.scope,receive)
        return await call_next(request)
    async def auth(request:Request):
        token=request.headers.get("authorization","")
        expected="Bearer "+request.app.state.settings.api_token
        if not hmac.compare_digest(token.encode(),expected.encode()):
            raise HTTPException(401,"unauthorized")
    async def admitted(request:Request):
        sem=request.app.state.admission
        if sem.locked():raise HTTPException(429,"gateway busy")
        await sem.acquire()
        try:yield
        finally:sem.release()
    @app.exception_handler(UpstreamError)
    async def upstream_error(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=502)
    @app.exception_handler(Busy)
    async def busy(request,exc):return JSONResponse({"detail":"busy"},status_code=429)
    @app.exception_handler(ValueError)
    async def invalid(request,exc):return JSONResponse({"detail":"invalid configuration or request budget"},status_code=400)
    @app.get("/healthz")
    async def health():return {"status":"ok"}
    @app.get("/readyz")
    async def ready(request:Request):
        e=request.app.state.engine
        try:
            r=await e.hydra.client.get(e.s.hydra_url.rstrip("/")+"/healthz",headers={"Authorization":"Bearer "+e.s.hydra_token})
            if r.status_code!=200:raise UpstreamError("upstream unavailable")
        except (httpx.HTTPError,UpstreamError):raise HTTPException(503,"upstream unavailable")
        return {"status":"reachable"}
    @app.post("/v1/context",dependencies=[Depends(auth),Depends(admitted)])
    async def context(r:CompileRequest,request:Request):
        with duration.time():
            result=await request.app.state.engine.compile(r)
        requests.labels("compile","ok").inc();return result
    @app.post("/v1/generate",dependencies=[Depends(auth),Depends(admitted)])
    async def generate(r:GenerateRequest,request:Request):
        e=request.app.state.engine
        result=await e.compile(r.context)
        answer=await e.provider.generate(result["messages"],r.max_output_tokens)
        ids={int(x) for x in re.findall(r"\[(\d{1,19})\]",answer["answer"])}
        answer["unknown_citation_ids"]=sorted(ids-set(result["evidence_ids"]))
        answer["citation_ids_present"]=sorted(ids)
        requests.labels("generate","ok").inc()
        return {"context":result,"completion":answer}
    @app.post("/v1/feedback",dependencies=[Depends(auth),Depends(admitted)])
    async def feedback(r:Feedback,request:Request):
        status=await asyncio.to_thread(request.app.state.engine.policy.feedback,r.context_id,r.helpful,r.latency_ms)
        if status=="unknown":raise HTTPException(404,"unknown context")
        return {"status":status}
    @app.get("/v1/policy",dependencies=[Depends(auth)])
    async def policy(request:Request):return {"arms":await asyncio.to_thread(request.app.state.engine.policy.stats)}
    @app.get("/metrics",dependencies=[Depends(auth)])
    async def metrics():return Response(generate_latest(registry),media_type=CONTENT_TYPE_LATEST)
    return app
app=create_app()
