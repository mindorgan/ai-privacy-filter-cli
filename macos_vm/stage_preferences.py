"""Project only portable preferences, never credentials, session DBs or env keys."""
import json,pathlib,shutil,sys,tomllib
HOME=pathlib.Path.home()
def read_json(p):
    if not p.is_file() or p.is_symlink():return {}
    try:
        d=json.loads(p.read_text())
        return d if isinstance(d,dict) else {}
    except (OSError,ValueError):return {}
def pick(d,names):
    return {k:v for k,v in d.items() if k in names and type(v) in (str,int,float,bool)}
def copy_doc(src,dest):
    if src.is_file() and not src.is_symlink() and src.stat().st_size<=1024*1024:
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,dest)
def copy_skills(root,dest):
    if not root.is_dir() or root.is_symlink():return
    # Only user skill descriptions, not shell scripts, packages, secrets, or linked vendor code.
    for file in root.rglob("SKILL.md"):
        rel=file.relative_to(root)
        if any(x.startswith(".") for x in rel.parts) or any(p.is_symlink() for p in [file,*file.parents] if p!=root.parent):continue
        copy_doc(file,dest/rel)
def stage(dest):
    dest.mkdir(mode=0o700,parents=True,exist_ok=False)
    claude=read_json(HOME/".claude/settings.json")
    c=pick(claude,{"model","theme","autoMemoryEnabled"})
    deny=claude.get("permissions",{}).get("deny",[]) if isinstance(claude.get("permissions"),dict) else []
    if isinstance(deny,list) and all(isinstance(x,str) for x in deny):c["permissions"]={"deny":deny}
    if isinstance(claude.get("sandbox"),dict) and claude["sandbox"].get("enabled") is True:
        c["sandbox"]={"enabled":True}
    (dest/"claude.json").write_text(json.dumps(c))
    src=HOME/".codex/config.toml"
    codex={}
    if src.is_file() and not src.is_symlink():
        try:codex=tomllib.loads(src.read_text())
        except (OSError,ValueError):pass
    c=pick(codex,{"model","model_reasoning_effort","model_verbosity"})
    if codex.get("sandbox_mode") in {"read-only","workspace-write"}:c["sandbox_mode"]=codex["sandbox_mode"]
    (dest/"codex-options.txt").write_text("".join(k+"="+json.dumps(v)+"\n" for k,v in c.items()))
    agy=read_json(HOME/".gemini/antigravity-cli/settings.json")
    a=pick(agy,{"model","effort","theme","mode"})
    (dest/"agy.json").write_text(json.dumps(a))
    claude_doc=HOME/".claude/CLAUDE.md"
    codex_doc=HOME/".codex/AGENTS.md"
    # The owner uses this exact shared instruction-file symlink.
    if claude_doc.is_symlink() and claude_doc.resolve()==codex_doc.resolve() and not codex_doc.is_symlink():
        claude_doc=codex_doc
    copy_doc(claude_doc,dest/"claude/CLAUDE.md")
    copy_doc(HOME/".codex/AGENTS.md",dest/"codex/AGENTS.md")
    for src,name in [(HOME/".claude/skills","claude"),(HOME/".codex/skills","codex"),(HOME/".gemini/config/skills","agy")]:
        copy_skills(src,dest/name/"skills")
if __name__=="__main__":stage(pathlib.Path(sys.argv[1]))
