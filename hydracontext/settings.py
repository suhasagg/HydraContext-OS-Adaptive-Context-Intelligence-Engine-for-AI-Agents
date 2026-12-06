from dataclasses import dataclass
import os
from urllib.parse import urlsplit
import re

def origin(value):
    u=urlsplit(value)
    if u.username or u.password or u.query or u.fragment or u.path not in ("","/"):
        raise ValueError("expected a bare origin")
    if u.scheme!="https" and not (u.scheme=="http" and u.hostname in ("127.0.0.1","localhost","::1")):
        raise ValueError("HTTPS required except loopback development")
    if not u.hostname:raise ValueError("missing hostname")
    return value.rstrip("/")

@dataclass(frozen=True)
class Settings:
    hydra_url:str
    hydra_token:str
    api_token:str
    graph:str="default"
    namespace:str="default"
    cell:str="cell-0"
    db_path:str="./context.db"
    model:str="gpt-4o-mini"
    tokenizer_model:str="gpt-4o-mini"
    llm_url:str=""
    llm_token:str=""
    embedding_model:str=""
    max_concurrency:int=16
    cache_ttl_seconds:int=10
    auto_tune:bool=False
    max_context_tokens:int=8192

    def __post_init__(self):
        origin(self.hydra_url)
        if self.llm_url:origin(self.llm_url)
        if len(self.api_token)<32 or not self.hydra_token:raise ValueError("missing/short credential")
        if self.llm_url and not self.llm_token:raise ValueError("LLM token required")
        for v in (self.graph,self.namespace,self.cell):
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",v):raise ValueError("invalid graph scope")
        if not 1<=self.max_concurrency<=64 or not 0<=self.cache_ttl_seconds<=60 or not 512<=self.max_context_tokens<=32768:
            raise ValueError("invalid resource budget")
    @classmethod
    def from_env(cls):
        return cls(hydra_url=os.getenv("HYDRA_URL","http://127.0.0.1:8443"),
          hydra_token=os.environ["HYDRA_TOKEN"],api_token=os.environ["CONTEXT_API_TOKEN"],
          graph=os.getenv("HYDRA_GRAPH","default"),namespace=os.getenv("HYDRA_NAMESPACE","default"),
          cell=os.getenv("HYDRA_CELL","cell-0"),db_path=os.getenv("STATE_DB","./context.db"),
          model=os.getenv("LLM_MODEL","gpt-4o-mini"),tokenizer_model=os.getenv("TOKENIZER_MODEL","gpt-4o-mini"),
          llm_url=os.getenv("LLM_URL",""),llm_token=os.getenv("LLM_TOKEN",""),
          embedding_model=os.getenv("EMBEDDING_MODEL",""),max_concurrency=int(os.getenv("MAX_CONCURRENCY","16")),
          cache_ttl_seconds=int(os.getenv("CACHE_TTL_SECONDS","10")),auto_tune=os.getenv("AUTO_TUNE","false").lower()=="true",
          max_context_tokens=int(os.getenv("MAX_CONTEXT_TOKENS","8192")))
