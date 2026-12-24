import sys,pathlib,tempfile
sys.path.insert(0,sys.argv[1]); import council
class F:
    config={"base":"b","council":["x/a","x/b","x/c","x/d"],"hosts":{"h":{}}}; dir=pathlib.Path(tempfile.mkdtemp()); reports=dir
    state={"t":{"host":"h","dir":"x","model":"x/a"}}; sha="s1"; code=0
    def tasks(s): return {"t":{"brief":""}}
    def sh(s,*a): return s.code,s.sha+"  -"
    def save(s,n,**k): s.state[n].update(k)
f=F(); (f.dir/"rules.md").write_text(""); c=council.Conductor(f); asked=[]
say={"b":None,"c":"approve","d":None}
def ask(n,m):
    m=m[-1]; asked.append(m); v=say[m]; m="x/"+m; v or c.rest(m,"usage limit"); return v and {"model":m,"verdict":v,"problems":[],"notes":[],"summary":""}
c.ask=ask
ids=lambda v:sorted(x["model"][-1] for x in v)
assert ids(c.review("t"))==["c"] and sorted(asked)==["b","c","d"]
asked.clear(); assert ids(c.review("t"))==["c"] and asked==[]                # rests and keeps
c.resting.clear(); say["b"]="approve"; assert ids(c.review("t"))==["b","c"] and "c" not in asked  # goes on, decides
asked.clear(); c.resting.clear(); f.sha="s2"; say["b"]=None; assert ids(c.review("t"))==["c"] and "c" in asked   # changed: old votes dropped
asked.clear(); c.resting.clear(); f.code=1; f.sha="fatal:"; c.review("t"); c.resting.clear(); asked.clear(); c.review("t"); assert "c" in asked  # unreadable: nothing reused
print("tests ok")
