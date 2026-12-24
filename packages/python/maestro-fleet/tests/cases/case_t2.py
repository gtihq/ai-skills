import sys,pathlib,tempfile,time,threading,json
sys.path.insert(0,sys.argv[1]); import council,fleet
def new(state,first=(),agents=2,tasks=()):
    f=fleet.Fleet.__new__(fleet.Fleet); f.dir=pathlib.Path(tempfile.mkdtemp()); f.reports=f.dir; f.state=state; f.project="p"
    f.config={"base":"b","first":list(first),"council":["x/"+i for i in "abcde"],"hosts":{"h":{"agents":agents,"lanes":[{"model":"m","agents":9}]}}}
    (f.dir/"rules.md").write_text(""); f.saving=threading.Lock()
    f.tasks=lambda:{n:{"brief":"","deps":[]} for n in list(state)+list(tasks)}
    f.save=lambda n,**k:f.state.setdefault(n,{}).update(k); f.sent=[]; f.send=lambda n,t:(f.sent.append(n),f.save(n,status="running"))
    f.sh=lambda *a:(0,"9999" if "free -m" in a[1] else "s1 -"); f.began=[]
    def start(n,h,m,ws=None,prefix=""): f.began.append((n,prefix)); f.save(n,status="running",host=h,model=m); return True
    f.start=start; return f
T=lambda st,**k:{"status":st,"host":"h","model":"x/a","agent":"x","ws":"w","dir":"d",**k}
# waiting frees the slot, and the list decides who comes first
f=new({"w1":T("waiting"),"w2":T("waiting"),"old":T("held"),"star":T("held",note="N")},["new","star"],tasks=["z","new"]); f.fill()
names=[n for n,_ in f.began]; assert names==["new","star"],names
assert f.began[1][1].endswith("N") and f.state["star"]["note"] is None
f=new({'old':T('held')},tasks=['z']); f.fill(); assert [n for n,_ in f.began]==['old','z']
f=new({'r1':T('running'),'r2':T('running'),'old':T('held')},tasks=['z']); f.fill(); assert not f.began
# full host: notes wait; free host: notes are sent
f=new({"r1":T("running"),"r2":T("running"),"t":T("waiting")}); c=council.Conductor(f); c.back("t","council","FIX"); assert f.state["t"]["status"]=="held" and f.state["t"]["note"]=="FIX" and not f.sent
f=new({"r1":T("running"),"t":T("waiting")}); c=council.Conductor(f); c.back("t","council","FIX"); assert f.sent==["t"]
# parallel votes, decided without the slow one
f=new({"t":T("waiting")}); c=council.Conductor(f)
def ask(n,m): time.sleep({"b":.3,"c":.3,"d":3,"e":0}[m[-1]]); return {"model":m,"verdict":"approve","problems":[],"notes":[],"summary":""}
c.ask=ask; t=time.time(); v=c.review("t"); assert len(v)==2 and "x/d" not in {x["model"] for x in v} and time.time()-t<1.5,(v,time.time()-t)
F=council.family
assert F("bifrost/gwth/deepseek-v4.1-flash:free")==F("opencode/deepseek-v4.1-flash-free")==F("bifrost/gwfreepi/deepseek-v4.1-flash")=="deepseek-v4.1-flash"
assert F("bifrost/gwci/ci/free")==F("opencode/nemotron-3.5-lightning-free")==F("bifrost/gwfreeai/auto/coding:free")
assert F("bifrost/gwcrow/deepseek-v4-flash-0731:free")==F("bifrost/gwth/deepseek-v4-flash:free")!=F("opencode/deepseek-v4.1-flash-free")
f=new({"t":T("waiting",model="bifrost/gwci/ci/free")}); f.config["council"]=["opencode/nemotron-3.5-lightning-free","bifrost/gwth/mimo-v2.6-flash:free","opencode/mimo-v2.6-flash-free"]; c=council.Conductor(f)
c.ask=lambda n,m:{"model":m,"verdict":"approve","problems":[],"notes":[],"summary":""}
v=c.review("t"); assert len(v)==1 and "mimo" in v[0]["model"],v
f=new({"t":T("waiting")}); f.config["quotas"]={"q":["x/c","x/d"]}; c=council.Conductor(f); left=lambda m:c.resting.get(m,0)-time.time()
c.rest("x/b","overloaded"); c.rest("x/c","usage limit reached"); assert left("x/b")<700 and left("x/c")>3000 and left("x/d")>3000 and "x/e" not in c.resting
c.resting.clear(); c.rest("x/c","model deprecated"); assert "x/d" not in c.resting and left("x/c")>3000
P=council.pause; assert P("daily cap; resets at UTC midnight",86400*5+80000)==6460 and P("usage limit. Try again in 2h 5m",0)==7560 and P("usage limit. Try again in 9 minutes",0)==600
assert P("is used up. It comes back on 30 Dec 2026 at 17:56 UTC.",1798653360-100)==160,P("is used up. It comes back on 30 Dec 2026 at 17:56 UTC.",0)
assert P("Please try again in a few moments",0)==600 and P("usage limit. Try again in a while",0)==3600
f.sh=lambda *a:(1,"retrying: ECONNREFUSED: Unable to connect"); assert council.Conductor(f).ask("t","x/b") is None
f.sh=lambda *a:(1,"Free usage limit reached"); assert council.Conductor(f).ask("t","x/b") is None
print("tests2 ok")
import threading as _t
seen=[];now=[0]
def slow(n):
    now[0]+=1; seen.append(now[0]); time.sleep(.2); now[0]-=1; return "RESULT conflict"
f=new({"a":T("running"),"b":T("running")}); c=council.Conductor(f); f.verify=slow; c.back=lambda *a:None
c.queue("a"); c.queue("b"); c.reviewer.shutdown(wait=True); assert seen==[1,1] and not c.reviewing
gate=_t.Barrier(2,timeout=3); f=new({"a":T("running"),"b":T("running")}); c=council.Conductor(f); f.verify=lambda n:"RESULT checks-pass\n## forbidden\nRESULT checks-pass"
got=[]; c.review=lambda n:(gate.wait(),got.append(n),[])[2]; c.log=lambda *a,**k:None
c.queue("a"); c.queue("b"); c.reviewer.shutdown(wait=True); assert sorted(got)==["a","b"]
print("tests3 ok")
said=[]; answers=["Read .reference/review.diff",'{"verdict":"approve","summary":"ok"}']
f=new({"t":T("waiting")}); f.sh=lambda h,cmd,p,t:(said.append((cmd,p)),(0,answers[len(said)-1]))[1]
assert council.Conductor(f).ask("t","x/b")["verdict"]=="approve" and said[1][1]==council.FINISH
key=__import__("re").search(r"--title (\S+)",said[0][0]).group(1); assert "--session" in said[1][0] and key in said[1][0]
said.clear(); answers[:]=["Free usage limit reached"]*2; assert council.Conductor(f).ask("t","x/b") is None and len(said)==1
said.clear(); answers[:]=["Read README",'{"verdict":"approve"}']; assert council.Conductor(f).ask("t","x/b") is None and len(said)==1
said.clear(); answers[:]=["Read .reference/review.diff",'{"verdict":"abstain"}']; assert council.Conductor(f).ask("t","x/b") is None and len(said)==2
print("tests4 ok")
