from fastapi.testclient import TestClient
from hydracontext.api import create_app
from hydracontext.settings import Settings
from hydracontext.models import Evidence

def test_api(tmp_path):
    s=Settings("http://127.0.0.1:8443","test","x"*32,db_path=str(tmp_path/"state.db"))
    app=create_app(s)
    with TestClient(app) as c:
        async def retrieve(*args,**kwargs):
            return [Evidence(id=7,text="HydraDB graph",source="fixture")],{"bookmark":"b","read_epoch":1}
        app.state.engine.hydra.retrieve=retrieve
        body={"root":1,"question":"graph","budget":2048}
        assert c.post("/v1/context",json=body).status_code==401
        h={"Authorization":"Bearer "+"x"*32}
        res=c.post("/v1/context",json=body,headers=h)
        assert res.status_code==200,res.text
        data=res.json()
        assert data["source"]=="hydradb" and data["evidence_ids"]==[7]
        body["consistency"]="bounded_stale"
        assert c.post("/v1/context",json=body,headers=h).json()["source"]=="hydradb"
        assert c.post("/v1/context",json=body,headers=h).json()["source"]=="cache"
        assert c.post("/v1/feedback",headers=h,json={"context_id":data["context_id"],"helpful":True,"latency_ms":1}).json()["status"]=="accepted"
        assert c.post("/v1/context",headers=h,content=b"x"*65537).status_code==413
