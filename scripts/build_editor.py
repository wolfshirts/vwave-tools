#!/usr/bin/env python3
"""Embed stub/stub.bin into editor/src/vwave-editor.template.html -> editor/index.html."""
import base64, pathlib
root = pathlib.Path(__file__).resolve().parent.parent
tpl = (root / "editor/src/vwave-editor.template.html").read_text()
stub = base64.b64encode((root / "stub/stub.bin").read_bytes()).decode()
assert tpl.count("__STUB__") == 1
out = root / "editor/index.html"
out.write_text(tpl.replace("__STUB__", stub))
print(f"wrote {out.relative_to(root)} (stub {(root / "stub/stub.bin").stat().st_size} bytes)")
