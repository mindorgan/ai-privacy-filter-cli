"""Host-only workspace share configuration; never expose filter infrastructure."""
import hashlib,json,os,pathlib,stat,re
HOME=pathlib.Path.home().resolve()
BASE=pathlib.Path(__file__).resolve().parent.parent
STATE=BASE/"macos_vm/build/persistent"
ROOT_CONFIG=STATE/"project-root.json"
CONFIG=STATE/"vm-shares.json"
def check_root(path):
    given=pathlib.Path(path).expanduser().absolute()
    p=given.resolve(strict=True)
    if given!=p or not p.is_dir():raise ValueError("Choose a real directory, not a symlink")
    try:
        r=p.relative_to(HOME)
        if not r.parts or r.parts[0].startswith(".") or r.parts[0] in {"Library","Applications"}:raise ValueError("Refusing private or broad directory")
    except ValueError:
        if p.is_relative_to(HOME):raise
        r=p.relative_to("/Volumes")
        if len(r.parts)<2:raise ValueError("Choose a directory within a volume")
    if p==BASE or p.is_relative_to(BASE):raise ValueError("Do not share the filter installation")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]*",p.name):raise ValueError("Unsupported project-root name")
    return p
def read_root():
    st=ROOT_CONFIG.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError("Unsafe project-root file")
    return check_root(json.loads(ROOT_CONFIG.read_text())["path"])
def save_root(path):
    p=check_root(path)
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    tmp=ROOT_CONFIG.with_suffix(".tmp")
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,"w") as f:json.dump({"path":str(p)},f)
        os.replace(tmp,ROOT_CONFIG)
    finally:tmp.unlink(missing_ok=True)
    return p
def protected(p):
    if p==HOME or p in HOME.parents or p==BASE or p.is_relative_to(BASE) or BASE.is_relative_to(p):return True
    try:root=read_root()
    except FileNotFoundError:return False
    if p==root:return True
    try:r=p.relative_to(root)
    except ValueError:return False
    return not r.parts or r.parts[0].casefold().startswith("ai-privacy-filter")
def safe_extra(path):
    p=pathlib.Path(path).expanduser().resolve(strict=True)
    if not p.is_dir() or protected(p):raise ValueError("Refusing protected or broad directory")
    try:
        r=p.relative_to(HOME)
        if not r.parts or r.parts[0].startswith(".") or r.parts[0] in {"Library","Applications"}:
            raise ValueError("Refusing private configuration or application directory")
    except ValueError as e:
        if p.is_relative_to(HOME):raise
        r=p.relative_to("/Volumes")
        if len(r.parts)<2:raise ValueError("Select a specific directory within a volume, not the whole volume") from e
    if p.is_relative_to(read_root()):raise ValueError("Projects inside llm-workspace are shared automatically")
    return p

def load_extras():
    try:s=CONFIG.lstat()
    except FileNotFoundError:return []
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:raise ValueError("Unsafe extra share configuration")
    raw=json.loads(CONFIG.read_text())
    if not isinstance(raw,list):raise ValueError("Invalid shares config")
    result=[]
    for x in raw:
        if not isinstance(x,dict) or type(x.get("read_only")) is not bool:raise ValueError("Invalid share entry")
        p=safe_extra(x["path"])
        if any(p==v[0] or p.is_relative_to(v[0]) or v[0].is_relative_to(p) for v in result):
            raise ValueError("Overlapping extra share paths are not allowed")
        result.append((p,x["read_only"]))
    return sorted(result,key=lambda x:str(x[0]))

def save_extras(items):
    CONFIG.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    tmp=CONFIG.with_name(CONFIG.name+".tmp")
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,"w") as f:json.dump([{"path":str(p),"read_only":ro} for p,ro in items],f,indent=2)
        os.replace(tmp,CONFIG)
    finally:tmp.unlink(missing_ok=True)

def manifest():
    root=read_root()
    projects={}
    for p in sorted(root.iterdir()):
        if p.name.startswith(".") or protected(p) or p.is_symlink() or not p.is_dir():continue
        if p.resolve()!=p:raise ValueError("Unexpected project path")
        projects[p.name]={"path":str(p),"read_only":False}
    extras={}
    for p,ro in load_extras():
        name="share-"+hashlib.sha256(str(p).encode()).hexdigest()[:16]
        extras[name]={"path":str(p),"read_only":ro}
    if not projects:raise ValueError("No eligible projects under configured project root")
    return {"root":str(root),"guest_name":root.name if root.name != "workspace" else "projects","projects":projects,"extras":extras}

def guest_path(cwd, shares):
    cwd=pathlib.Path(cwd).resolve()
    root=pathlib.Path(shares["root"])
    guest="/data/home/"+shares["guest_name"]
    if cwd==root:return guest
    for name,v in shares["projects"].items():
        p=pathlib.Path(v["path"])
        if cwd.is_relative_to(p):return str(pathlib.PurePosixPath(guest,name,*cwd.relative_to(p).parts))
    if cwd.is_relative_to(root):raise ValueError("This project is excluded or was added after VM startup; restart if it is an eligible new project")
    for name,v in shares["extras"].items():
        p=pathlib.Path(v["path"])
        if cwd.is_relative_to(p):return str(pathlib.PurePosixPath("/mnt/host-extra",name,*cwd.relative_to(p).parts))
    return "/data/home/workspace"
