"""Offline check of the confirmed H02 inputs, one Tripo job, deliverables and embedded GLB."""
from pathlib import Path
import ast,base64,hashlib,json,re,sys
from PIL import Image
D=Path(__file__).resolve().parents[1]
def load(path):return json.loads((D/path).read_text())
def record(key):return load("records/"+key+".json")
def digest(path):
    with path.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()
def check():
    a=record("intent")
    u=record("uploads")
    q=load("qa/input_check.json")
    sl=load("../stageC2-2/records/shortlist.json")["H02"]
    assert a["candidate"]==q["selection"]=="H02"
    assert list(a["approved_views"])==q["slot_order"]==[x["view"] for x in u]==["front","left","back","right"]
    for item in u:
        k=item["view"]
        ad=a["approved_views"][k]
        assert ad["file"]==f"H02/{k}/{sl[k]}.png"
        f=D/"../stageC2-2"/ad["file"]
        assert f.stat().st_size==item["bytes"] and item["http"]==200
        assert digest(f)==ad["sha256"]==item["sha256"]==q["checks"][k]["sha256"]
    model,asset,exp,credit=map(record,("model","asset","export","credits"))
    assert model["task_id"]==credit["task_id"]==record("creation")["task_id"]==asset["source_task_id"]
    assert model["status"]==exp["status"]=="success"
    assert asset["model_version"]==a["settings"]["model_version"]
    assert asset["model_id"]==credit["model_id"]==record("export_intent")["source_model_id"]==model["model_ids"][0]
    assert credit["studio_review"]["url"].rsplit("/",1)[1] not in {credit["task_id"],credit["model_id"]}
    assert credit["generation_count"]==credit["export_count"]==1
    jobs={json.loads(x)["task_id"] for x in (D/"records/progress.jsonl").read_text().splitlines() if x.strip()}
    assert jobs=={credit["task_id"],exp["task_id"]}
    assert credit["balance_before"]==record("balance_before")["credits"]==3375
    assert credit["balance_before"]-credit["balance_after_web_import"]==credit["net_credits_spent"]==70
    assert credit["authorized_for_C2"]-credit["net_credits_spent"]==credit["remaining_budget"]==630
    meta=record("original_glb")
    glb=D/"raw"/meta["file"]
    decoded=load("analysis/decoded.json")
    assert meta["sha256"]==digest(glb)==decoded["original_sha256"]
    assert digest(D/"compatible"/decoded["file"])==decoded["sha256"]==load("analysis/geometry.json")["sha256"]
    html=(D/"H02.html").read_bytes()
    assert base64.b64decode(html.split(b'type="text/plain">',1)[1].split(b'</script>',1)[0],validate=True)==glb.read_bytes()
    b=record("blender")
    assert b["triangles"]==decoded["triangles"]==credit["studio_review"]["faces_ui"]==4915652
    assert b["vertices"]==2486880 and len(b["maps"])==3 and all(m[1]==[4096,4096] for m in b["maps"])
    tests=load("analysis/intersections.json")
    assert tests["faces_tested"]==b["triangles"] and tests["vertex_coverage_verified"]
    assert all(sum(tests["counts_by_shared_positions_0_1_2"][s])==0 for s in ("extra_contact","coplanar_overlap","strict_crossing"))
    cameras=record("cameras")
    # esbuild stores non-ASCII characters as JS escapes. Decode the table as
    # literals so the angles, target coordinates and zoom are verified too.
    table=html.rsplit(b'</script><script>',1)[1].decode()
    at=table.index(r'[["\u624B\u80CC"')
    assert len(cameras)==14 and ast.literal_eval(table[at:table.index(']]',at)+2])==list(cameras.values())
    renders={D/"review/renders"/(k+"_"+m+".png") for m in ("pbr","clay") for k in cameras}
    assert renders==set((D/"review/renders").glob("*.png"))
    boards=list((D/"review").glob("*.png"))
    assert len(boards)==6
    for p in [*renders,*boards,D/"analysis/sections.png"]:
        with Image.open(p) as im:
            assert min(im.size)>=800
            im.verify()
    for p in D.rglob("*.py"):ast.parse(p.read_text())
    links=0
    for file in D.rglob("*.md"):
        for url in re.findall(r'\]\(([^)]+)\)',file.read_text()):
            if url.startswith("https://"):
                assert url==credit["studio_review"]["url"]
                continue
            p=(file.parent/url).resolve()
            assert p.is_relative_to(D.parent) and p.exists(),p
            links+=1
    assert not list(D.rglob("*.blend*"))
    manifest=D/"records/delivery.sha256"
    entries=manifest.read_text().splitlines()
    for line in entries:
        expected,local=line.split('  ',1)
        path=(D/local).resolve()
        assert path.is_relative_to(D) and digest(path)==expected,local
    print("H02 OK",{"inputs":len(u),"jobs":len(jobs),"credits":credit["net_credits_spent"],"triangles":b["triangles"],"renders":len(renders),"boards":len(boards),"local_links":links,"checked_files":len(entries),"viewer_matches_original":True})
if __name__=="__main__":check()
