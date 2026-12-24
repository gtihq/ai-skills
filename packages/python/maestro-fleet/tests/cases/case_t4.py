
import sys,json,pathlib,tempfile,os
sys.path.insert(0,sys.argv[1]); os.environ["FLEET_STATE"]=tempfile.mkdtemp()
import fleet,council
def run(votes,ballots):
    """Runs one decision and returns what happened to the branch."""
    f=fleet.Fleet("sample",pathlib.Path(".")); f.config=dict(f.config); f.config.pop("votes",None)
    if votes: f.config["votes"]=votes
    f.config["council"]=[f"p/m{i}" for i in range(len(ballots))]
    f.state={"t":{"status":"waiting","host":"worker-1","dir":"/w","model":"q/author"}}
    f.tasks=lambda:{"t":{"brief":"b","deps":[]}}; f.sh=lambda *a,**k:(0,"abc -"); f.verify=lambda n:"## forbidden\nRESULT checks-pass"
    c=council.Conductor(f); c.log=lambda *a,**k:None; got=[]
    f.land=lambda *a:got.append("land"); c.back=lambda n,r,t:got.append("back")
    def ask(n,m):
        v=ballots[int(m[-1])]
        return v and {"model":m,"verdict":v,"problems":[{"problem":"p"}] if v=="reject" else [],"summary":"","notes":[]}
    c.ask=ask; c.decide("t"); return got[0] if got else f.state["t"]["status"]
y,n,z="approve","reject",None; F={"approve":3,"reject":1}
for votes,b,want in [(None,[y,y],"land"),(None,[n,n],"back"),(None,[y,n],"back"),(None,[y,z],"waiting"),(None,[n,z],"waiting"),(None,[],"waiting"),
    (F,[y,y,y],"land"),(F,[y,y,z],"waiting"),(F,[n,z,z],"back"),(F,[z,z,z],"waiting")]:
    got=run(votes,b); assert got==want,(votes,b,got,want)
print("tests6 ok")
