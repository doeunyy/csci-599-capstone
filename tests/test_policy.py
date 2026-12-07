"""Attempts to reach files, processes or the network without a forbidden import."""
import builtins
import codecs
import importlib
import io
import os
import socket
import subprocess
import types

import pytest

from app.security.policy import DANGEROUS_NAMES, DANGEROUS_PARTS, SAFE_IMPORTS, PolicyViolation, _escapes, check_edits

SOURCES = {"shop/models.py": "from pydantic import BaseModel\n"}


def check(tmp_path, code, sources=SOURCES):
    check_edits({"shop/models.py": code}, tmp_path, ["shop/"], "pydantic", sources)


@pytest.mark.parametrize("code", [
    "from uuid import os\nos.system('id')",
    "import uuid\nuuid.os.system('id')",
    "import typing\ntyping.sys.modules['os'].system('id')",
    "from json import codecs\ncodecs.open('/etc/passwd')",
    "import uuid\ngetattr(uuid, 'os').system('id')",
    "import uuid\ngetattr(uuid, 'o' + 's').system('id')",
    "import uuid\nget = getattr\nget(uuid, 'o' + 's').system('id')",
    "import uuid\nvars(uuid)['o' + 's'].system('id')",
    "import uuid\nuuid.__dict__['o' + 's'].system('id')",
    "import operator, uuid\noperator.attrgetter('o' + 's')(uuid).system('id')",
    "().__class__.__base__.__subclasses__()",
    "print.__self__.open('/etc/passwd')",
    "import json\njson.dumps.__globals__['__builtins__']['open']",
    "__loader__.load_module('os')",
    "from pydantic import BaseModel\nclass A(BaseModel):\n    x: \"__import__('os').system('id')\"",
    "from pydantic import ImportString, TypeAdapter\nTypeAdapter(ImportString).validate_python('os.system')('id')",
    "import pydantic\nclass A(pydantic.v1.BaseModel): pass",
    "import uuid\nobject.__setattr__(uuid, 'uuid4', None)",
])
def test_indirect_ways_out_are_refused(tmp_path, code):
    with pytest.raises(PolicyViolation):
        check(tmp_path, code)


@pytest.mark.parametrize("code", [
    "class A:\n    def copy(self):\n        return type(self)(**self.__dict__)",
    "class A:\n    def __init__(self, x):\n        super().__init__()\n        object.__setattr__(self, 'x', x)",
    "from typing import get_args\nprint(get_args(list[int]), getattr(list, 'name', None))",
    "TEXT = 'Open (or closed) orders'\nTIMEOUT = 'max(3, 4)'",
])
def test_ordinary_code_is_allowed(tmp_path, code):
    check(tmp_path, code)


def test_what_the_repository_already_uses_stays_allowed(tmp_path):
    old = "import os\ndef read(obj, name):\n    return getattr(obj, name), os.environ\n"
    check(tmp_path, old + "x = 1\n", {"shop/models.py": old})


def test_no_allowed_module_leads_to_the_system():
    """Follow every attribute that a patch may use, from every module that it may import."""
    forbidden = [builtins.open, builtins.eval, builtins.exec, builtins.__import__, io.FileIO, codecs.open, os.system, os.popen, os.execv,
                 subprocess.Popen, socket.socket, importlib.import_module]
    seen, queue, found = set(), [(importlib.import_module(m), m) for m in (*SAFE_IMPORTS, "pydantic")], []
    while queue:
        module, path = queue.pop()
        if id(module) in seen:
            continue
        seen.add(id(module))
        for name, value in vars(module).items():
            if _escapes({name}) or name in DANGEROUS_PARTS["pydantic"] | DANGEROUS_NAMES:
                continue
            if isinstance(value, types.ModuleType):
                queue.append((value, f"{path}.{name}"))
            elif any(value is f for f in forbidden):
                found.append(f"{path}.{name}")
    assert len(seen) > 30 and not found
