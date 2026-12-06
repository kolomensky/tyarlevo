import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rbx import Studio
s = Studio()
for f in sys.argv[1:]:
    err, out = s.luau(open(f).read())
    print(("ERROR " if err else "") + f + ":\n" + "\n".join(str(o) for o in out))
s.close()
