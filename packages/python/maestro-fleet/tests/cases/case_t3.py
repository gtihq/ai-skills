
import sys,json,pathlib,tempfile,os
sys.path.insert(0,sys.argv[1]); os.environ["FLEET_STATE"]=tempfile.mkdtemp()
import fleet,council
def new(ok):
    f=fleet.Fleet("sample",pathlib.Path(".")); f.state={}; f.calls=[]
    f.tasks=lambda:{"t":{"brief":"b","deps":[]}}
    def sh(host,cmd,stdin=None,timeout=55):
        f.calls.append((cmd,stdin))
        if "auto_accept" in (stdin or ""): return (0 if ok else 1,"")
        return 0,'DIR=/w {"agentId": "A1"}'
    f.sh=sh; return f
f=new(True); assert f.start("t","worker-1","opencode/x","wks_1") and f.state["t"]["status"]=="running"
assert any(c.endswith("- A1") and "auto_accept" in s for c,s in f.calls if s)
f=new(False); assert not f.start("t","worker-1","opencode/x","wks_1") and "t" not in f.state
assert any("stop A1" in c and "archive A1" in c for c,_ in f.calls)
f=new(False); f.config=dict(f.config,auto_accept=False); assert f.start("t","worker-1","opencode/x","wks_1") and not any("auto_accept" in (s or "") for _,s in f.calls)
f=new(True); f.state={"t":{"status":"waiting","host":"worker-1","dir":"/w","model":"q/z"}}; seen=[]
f.sh=lambda h,c,p=None,t=55:(seen.append(p),(0,'{"verdict":"approve"}'))[1]
assert council.Conductor(f).ask("t","x/b")["verdict"]=="approve"
assert "sponsored listings" in seen[0] and "$PROJECT" not in seen[0]
for n in ("fleet.py","council.py","auto-accept.mjs"):
    t=(pathlib.Path(sys.argv[1])/n).read_text(encoding="utf-8").lower(); print(n,[l.strip()[:110] for l in t.splitlines() if "sample" in l or "fuzzly" in l])
print("tests5 ok")
