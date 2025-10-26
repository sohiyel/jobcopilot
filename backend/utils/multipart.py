"""Ensure python_multipart registers using the legacy import path.

This workaround addresses compatibility issues with python-multipart v0.0.9+
where the package was renamed from 'multipart' to 'python_multipart'.
Some FastAPI internals and Starlette's FormParser still reference the old
'multipart' module name. This ensures backward compatibility by aliasing
the new module name to the legacy import path.

Note: python-multipart v0.0.12+ properly supports the new module name.
This compatibility shim remains to ensure stability across versions.

See: https://github.com/tiangolo/fastapi/issues/11011
"""

import sys

import python_multipart  # type: ignore[import]

sys.modules.setdefault("multipart", python_multipart)
