from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

class CompileRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    root:int=Field(ge=0,le=2**63-1)
    question:str=Field(min_length=1,max_length=4096)
    budget:int=Field(default=2048,ge=256,le=32768)
    hops:int|None=Field(default=None,ge=1,le=3)
    consistency:Literal["strong","causal","bounded_stale"]="strong"
    bookmark:str|None=Field(default=None,min_length=1,max_length=4096)
    as_of:datetime=Field(default_factory=lambda:datetime.now(timezone.utc))
    session_id:str|None=Field(default=None,min_length=1,max_length=128,pattern=r"^[A-Za-z0-9_-]+$")
    prefetch:bool=False
    semantic:bool=False
    @field_validator("as_of")
    @classmethod
    def aware(cls,v):
        if v.tzinfo is None:raise ValueError("as_of requires a timezone")
        return v.astimezone(timezone.utc)
    @model_validator(mode="after")
    def check(self):
        if self.bookmark and self.consistency=="bounded_stale":raise ValueError("bookmark requires uncached read")
        if self.prefetch and (self.consistency!="bounded_stale" or not self.session_id):
            raise ValueError("prefetch requires bounded_stale and session_id")
        return self

class Evidence(BaseModel):
    id:int
    text:str
    source:str
    valid_from:datetime|None=None
    valid_to:datetime|None=None
    claim_key:str|None=None
    claim_value:str|None=None
    score:float=0
    @field_validator("valid_from","valid_to")
    @classmethod
    def aware(cls,v):
        if v is None:return v
        if v.tzinfo is None:raise ValueError("evidence time must be timezone-aware")
        return v.astimezone(timezone.utc)
    def active(self,t):
        return (self.valid_from is None or self.valid_from<=t) and (self.valid_to is None or t<self.valid_to)

class Feedback(BaseModel):
    model_config=ConfigDict(extra="forbid")
    context_id:str=Field(pattern=r"^[a-f0-9]{32}$")
    helpful:bool
    latency_ms:float=Field(ge=0,le=120000,allow_inf_nan=False)

class GenerateRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    context:CompileRequest
    max_output_tokens:int=Field(default=512,ge=32,le=2048)
