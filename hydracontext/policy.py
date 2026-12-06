"""Durable idempotent feedback and opt-in bounded contextual policy selection."""
import sqlite3,threading,time,uuid,math
class Policy:
    def __init__(self,path,enabled=False):
        self.db=sqlite3.connect(path,check_same_thread=False,timeout=5)
        self.lock=threading.Lock();self.enabled=enabled
        with self.db:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("CREATE TABLE IF NOT EXISTS contexts(id TEXT PRIMARY KEY, arm INTEGER NOT NULL, created REAL NOT NULL, reward REAL)")
            self.db.execute("CREATE TABLE IF NOT EXISTS arms(arm INTEGER PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0, reward REAL NOT NULL DEFAULT 0)")
            for arm in (1,2,3):self.db.execute("INSERT OR IGNORE INTO arms(arm) VALUES(?)",(arm,))
    def choose(self):
        if not self.enabled:return 2
        with self.lock:
            rows=self.db.execute("SELECT arm,n,reward FROM arms ORDER BY arm").fetchall()
            total=sum(x[1] for x in rows)
            if total<12:return (1,2,3)[total%3]
            return max(rows,key=lambda x:(x[2]/max(1,x[1])+math.sqrt(2*math.log(total+1)/max(1,x[1])),-abs(x[0]-2)))[0]
    def record(self,arm):
        id=uuid.uuid4().hex
        with self.lock,self.db:
            self.db.execute("DELETE FROM contexts WHERE created<?",(time.time()-7*86400,))
            self.db.execute("DELETE FROM contexts WHERE id IN (SELECT id FROM contexts ORDER BY created DESC LIMIT -1 OFFSET 99999)")
            self.db.execute("INSERT INTO contexts(id,arm,created) VALUES(?,?,?)",(id,arm,time.time()))
        return id
    def feedback(self,id,helpful,latency):
        reward=max(0.,float(helpful)-min(.25,latency/40000))
        with self.lock,self.db:
            row=self.db.execute("SELECT arm,reward FROM contexts WHERE id=?",(id,)).fetchone()
            if row is None:return "unknown"
            if row[1] is not None:return "duplicate"
            self.db.execute("UPDATE contexts SET reward=? WHERE id=?",(reward,id))
            self.db.execute("UPDATE arms SET n=n+1,reward=reward+? WHERE arm=?",(reward,row[0]))
        return "accepted"
    def stats(self):
        with self.lock:return [{"hops":a,"feedback":n,"mean_reward":r/n if n else None} for a,n,r in self.db.execute("SELECT arm,n,reward FROM arms ORDER BY arm")]
    def close(self):
        with self.lock:self.db.close()
