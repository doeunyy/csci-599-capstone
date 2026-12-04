"""TraceLock recorder: note the calls a running application makes, so that an upgrade can be checked against real use.

Copy this one file into the application (standard library only, Python 3.9 or newer) and start it first:

    import tracelock_recorder
    tracelock_recorder.start("shop", "calls.jsonl")

Personal data is replaced before anything is written. Upload the file on the project's page.
"""
import contextvars
import functools
import hashlib
import importlib
import inspect
import json
import pkgutil
import re
import secrets
import threading

PRIVATE_NAMES = re.compile(
    r"passw|secret|token|api_?key|auth|cookie|session|credential|e?mail|phone|mobile|address|street|zip|postal|birth|ssn|passport"
    r"|card|iban|account_?n|first_?name|last_?name|full_?name|surname|user_?name|customer_?name|patient|latitude|longitude", re.I)
PRIVATE_VALUES = re.compile(
    r"[\w.+-]+@[\w-]+\.[\w.-]+"  # mail address
    r"|\beyJ[\w-]+\.[\w-]+\.[\w-]+"  # JSON web token
    r"|\b(?=[\w-]*\d)(?=[\w-]*[A-Za-z])[A-Za-z0-9_-]{24,}\b"  # keys and other long random text
    r"|(?<![\w.])\+?\d[\d ()-]{7,}\d(?![\w.])"  # phone, card and account numbers
    r"|\b\d{1,3}(?:\.\d{1,3}){3}\b")  # network address
DATE = re.compile(r"\d{4}-\d\d-\d\d([ T][\d:.+Z-]*)?")


class Mask:
    """Replaces private text by text of the same shape. The same value gets the same replacement within one recording."""

    def __init__(self):
        self.key = secrets.token_bytes(32)  # never written, so replacements cannot be traced back

    def scramble(self, text: str) -> str:
        noise = hashlib.shake_256(self.key + text.encode()).digest(len(text))
        out = []
        for char, byte in zip(text, noise):
            if char.isdigit():
                out.append(str(byte % 9 + 1))
            elif char.isalpha():
                letter = chr(97 + byte % 26)
                out.append(letter.upper() if char.isupper() else letter)
            else:
                out.append(char)
        return "".join(out)

    def clean(self, value, name: str = ""):
        private = bool(PRIVATE_NAMES.search(name))
        if isinstance(value, str):
            if private:
                return self.scramble(value)
            return value if DATE.fullmatch(value) else PRIVATE_VALUES.sub(lambda m: self.scramble(m[0]), value)
        if private and isinstance(value, int) and not isinstance(value, bool):
            return int(self.scramble(str(value)))
        if private and isinstance(value, float):
            return float(self.scramble(f"{value:f}"))
        if isinstance(value, dict):
            return {k: self.clean(v, k if isinstance(k, str) else "") for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.clean(v, name) for v in value]
        return value


def _encode(value):
    if type(value).__module__ == "numpy" and hasattr(value, "tolist") and value.dtype.kind in "biuf" and value.size <= 2000:
        return {"__array__": value.tolist(), "dtype": str(value.dtype)}
    raise TypeError


class Recorder:
    def __init__(self, path: str, per_function: int):
        self.path, self.per_function, self.mask = path, per_function, Mask()
        self.seen, self.counts, self.lock = set(), {}, threading.Lock()
        self.inside = contextvars.ContextVar("tracelock_inside", default=False)

    def note(self, call: str, names: list, args: tuple, kwargs: dict) -> None:
        """Never disturbs the application: whatever cannot be stored is skipped."""
        try:
            names = names + [""] * len(args)
            clean = [self.mask.clean(a, n) for a, n in zip(args, names)], {k: self.mask.clean(v, k) for k, v in kwargs.items()}
            line = json.dumps({"call": call, "args": clean[0], "kwargs": clean[1]}, sort_keys=True, default=_encode, allow_nan=False)
            with self.lock:
                if line in self.seen or self.counts.get(call, 0) >= self.per_function:
                    return
                self.seen.add(line)
                self.counts[call] = self.counts.get(call, 0) + 1
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
        except Exception:
            pass

    def wrap(self, function, call: str, skip: int):
        try:
            names = list(inspect.signature(function).parameters)[skip:]
        except (TypeError, ValueError):
            names = []

        @functools.wraps(function)
        def recorded(*args, **kwargs):
            if self.inside.get():  # only calls that come from outside the package
                return function(*args, **kwargs)
            if self.counts.get(call, 0) < self.per_function:
                self.note(call, names, args[skip:], kwargs)
            token = self.inside.set(True)
            try:
                return function(*args, **kwargs)
            finally:
                self.inside.reset(token)
        return recorded


def start(package: str, path: str, per_function: int = 30) -> Recorder:
    """Record calls to the public functions and classes of a package. Call this before the application uses them."""
    recorder, root = Recorder(path, per_function), importlib.import_module(package)
    modules = [root]
    for found in pkgutil.walk_packages(getattr(root, "__path__", []), package + "."):
        try:
            modules.append(importlib.import_module(found.name))
        except Exception:
            continue
    replaced = {}
    for module in modules:
        for name, member in list(vars(module).items()):
            if name.startswith("_") or getattr(member, "__module__", None) != module.__name__:
                continue
            try:
                if inspect.isfunction(member) and not inspect.iscoroutinefunction(member) and not inspect.isgeneratorfunction(member):
                    replaced[member] = recorder.wrap(member, f"{module.__name__}:{name}", 0)
                elif inspect.isclass(member) and not inspect.isabstract(member) and "__init__" in dir(member):
                    member.__init__ = recorder.wrap(member.__init__, f"{module.__name__}:{name}", 1)
            except (AttributeError, TypeError):
                continue
    for module in modules:  # also where a function was imported by name
        for name, member in list(vars(module).items()):
            if inspect.isfunction(member) and member in replaced:
                setattr(module, name, replaced[member])
    return recorder
