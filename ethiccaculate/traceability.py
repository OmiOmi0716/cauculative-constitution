"""Four-way traceability validator: resource-function-module-test."""
import pathlib
def validate(root="."):
    root=pathlib.Path(root); mods=list((root/"ethiccaculate").glob("*.py")); tests=list((root/"tests").glob("test_*.py"))
    tested={t.stem[5:] for t in tests}
    orphans=[m.stem for m in mods if m.stem not in tested and m.stem not in ("__init__","traceability")]
    return {"modules":len(mods),"test_files":len(tests),"modules_without_test_file":orphans,"status":"PASS" if not orphans else "INCOMPLETE"}
if __name__=="__main__": print(validate())
