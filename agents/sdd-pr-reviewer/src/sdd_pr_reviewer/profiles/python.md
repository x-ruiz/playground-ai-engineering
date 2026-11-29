# Profile: `python`

Apply Staff Python review criteria to `*.py` and `pyproject.toml` changes:

1. **Typing & Contract Validation:** Verify public APIs carry accurate type annotations, validate boundary inputs eagerly (e.g. Pydantic models), and avoid mutable default arguments.
2. **Resource & Context Safety:** Ensure file handles, HTTP clients, and subprocesses use context managers (`with`) and explicit timeouts so resources never leak.
3. **Error Propagation:** Flag bare `except:` or broad `except Exception:` blocks that swallow errors silently; ensure re-raised exceptions chain causes (`raise ... from exc`) and never leak secrets.
4. **Test Determinism:** Flag flaky wall-clock sleeps, live network calls in unit tests, hardcoded user-specific absolute paths, or missing assertions on error types/messages.
