"""Bounded TTL cache and opt-in session transition predictor."""
from collections import OrderedDict,Counter
import time
class Cache:
    def __init__(self,ttl,capacity=128):
        self.ttl=ttl;self.capacity=capacity;self.entries=OrderedDict()
    def get(self,key):
        item=self.entries.get(key)
        if not item:return None
        at,value=item;age=time.monotonic()-at
        if age>=self.ttl:
            self.entries.pop(key,None);return None
        self.entries.move_to_end(key);return value,int(age*1000)
    def put(self,key,value):
        if not self.ttl:return
        self.entries[key]=(time.monotonic(),value);self.entries.move_to_end(key)
        while len(self.entries)>self.capacity:self.entries.popitem(last=False)

class Predictor:
    def __init__(self):self.last=OrderedDict();self.edges=OrderedDict()
    def observe(self,session,key):
        prev=self.last.get(session)
        self.last[session]=key;self.last.move_to_end(session)
        if len(self.last)>1024:self.last.popitem(last=False)
        if prev is not None and prev!=key:
            row=self.edges.setdefault(prev,Counter());row[key]+=1
            if len(row)>8:del row[min(row,key=row.get)]
            self.edges.move_to_end(prev)
            if len(self.edges)>2048:self.edges.popitem(last=False)
        row=self.edges.get(key,Counter())
        return [k for k,n in row.most_common(2) if n>=3 and k!=key]
