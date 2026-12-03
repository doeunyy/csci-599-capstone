import json, warnings
warnings.simplefilter("ignore")
from typing import Optional, List
import pydantic
from pydantic import BaseModel
def run(name, fn):
    try: r = fn(); print(f"{name}: OK {r!r}")
    except Exception as e: print(f"{name}: EXC {type(e).__name__}: {str(e).splitlines()[0][:90]}")
class A(BaseModel):
    name: str
    nick: Optional[str]
run("P1 optional_no_default", lambda: A(name="x").dict())
class B(BaseModel):
    code: str
run("P2 int_to_str", lambda: B(code=123).code)
class C(BaseModel):
    n: int
run("P3 float_to_int", lambda: C(n=1.5).n)
run("P3b float_whole", lambda: C(n=2.0).n)
class D(BaseModel):
    a: int
    b: List[str]
run("P4 json_spacing", lambda: D(a=1, b=["x"]).json())
class E(BaseModel):
    flag: bool
run("P5 bool_from_str_yes", lambda: E(flag="yes").flag)
run("P5b bool_from_int2", lambda: E(flag=2).flag)
class F(BaseModel):
    user_name: str
    class Config:
        allow_population_by_field_name = True
        fields = {"user_name": {"alias": "userName"}}
run("P6 alias_pop_by_name", lambda: F(user_name="u").dict(by_alias=True))
class G(BaseModel):
    x: int
run("P7 extra_ignored", lambda: G(x=1, y=2).dict())
run("P8 parse_obj", lambda: G.parse_obj({"x": "3"}).x)
class H(BaseModel):
    s: str
run("P9 str_strip_bytes", lambda: H(s=b"ab").s)
class I(BaseModel):
    v: float
run("P10 float_from_str", lambda: I(v="1e3").v)
run("P11 dict_round_number_str", lambda: C(n="7").n)
run("P12 copy_update_validate", lambda: C(n=1).copy(update={"n": "9"}).n)
