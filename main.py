#!/usr/bin/env python3
"""Read-only inspection of common shell startup files."""
import argparse, json, re, sys
from pathlib import Path
SOURCE=re.compile(r"""^\s*(?:source|\.)\s+["']?([^"'#\s;]+)""")
PATH_ASSIGN=re.compile(r"""(?:^|\s)PATH\s*=\s*["']?([^"'\n;]+)""")
def inspect_files(paths):
    graph={}; missing=[]; entries=[]; duplicates=[]
    home=str(Path.home())
    for path in paths:
        try: text=path.read_text(encoding="utf-8",errors="replace")
        except OSError: continue
        targets=[]
        for line_no,line in enumerate(text.splitlines(),1):
            m=SOURCE.match(line)
            if m:
                raw=m.group(1).replace("$HOME",home).replace("\${HOME}",home).replace("~",home,1)
                target=Path(raw).expanduser()
                if not target.is_absolute(): target=(path.parent/target).resolve()
                if target.exists(): targets.append(str(target))
                else: missing.append({"file":str(path),"line":line_no,"target":raw})
            pm=PATH_ASSIGN.search(line)
            if pm:
                raw=pm.group(1).replace("\${HOME}",home).replace("$HOME",home).replace("\${PATH}","").replace("$PATH","")
                seen=set()
                for part in (x for x in raw.split(":") if x):
                    normalized=str(Path(part).expanduser())
                    if normalized in seen: duplicates.append({"file":str(path),"line":line_no,"entry":normalized})
                    seen.add(normalized); entries.append({"file":str(path),"line":line_no,"entry":normalized})
        graph[str(path.resolve())]=targets
    cycles=[]
    def visit(node,stack,done):
        if node in stack:
            cycle=stack[stack.index(node):]+[node]
            if cycle not in cycles: cycles.append(cycle)
            return
        if node in done: return
        for child in graph.get(node,[]): visit(child,stack+[node],done)
        done.add(node)
    done=set()
    for node in graph: visit(node,[],done)
    return {"files":list(graph),"source_graph":graph,"missing_sources":missing,"duplicate_path_entries":duplicates,"path_entries":entries,"source_cycles":cycles}
def self_test():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        root=Path(d); a=root/"a"; b=root/"b"
        a.write_text('. "$HOME/not-a-real-startup-file"\nPATH="/bin:/usr/bin:/bin"\n')
        b.write_text('source a\n')
        result=inspect_files([a,b])
        assert result["missing_sources"] and result["duplicate_path_entries"]
        assert result["source_graph"][str(b.resolve())]
    print("shellstart self-test: OK")
def main():
    p=argparse.ArgumentParser(description="Map shell startup sourcing and PATH issues; no shell is executed.")
    p.add_argument("files",nargs="*"); p.add_argument("--json",action="store_true"); p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test: self_test(); return 0
    candidates=[Path(x).expanduser() for x in a.files] if a.files else [Path.home()/x for x in (".profile",".bash_profile",".bashrc",".zshrc")]
    existing=[x for x in candidates if x.is_file()]
    if not existing: print("No readable startup files found.",file=sys.stderr); return 2
    result=inspect_files(existing)
    if a.json: print(json.dumps(result,indent=2))
    else:
        print(f"Inspected {len(result['files'])} file(s)")
        for key,label in (("missing_sources","Missing source targets"),("duplicate_path_entries","Repeated PATH entries"),("source_cycles","Source cycles")):
            print(f"\n{label}:")
            for item in result[key]: print("  "+json.dumps(item,ensure_ascii=False))
            if not result[key]: print("  none")
    return 1 if result["source_cycles"] else 0
if __name__=="__main__": raise SystemExit(main())
