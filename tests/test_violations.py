from app.execution.violations import violate

MODELS_V1 = '''
from pydantic import BaseModel, Field, Extra, constr, validator

class Station(BaseModel):
    code: constr(regex=r"^[A-Z]{3}$")
    name: str = Field(..., min_length=2, alias="stationName")
    height: float = Field(0.0, ge=-500.0, le=9000.0)
    tags: list = Field(default_factory=list, min_items=1)

    class Config:
        extra = Extra.forbid

    @validator("tags", each_item=True)
    def clean(cls, v):
        return v.strip()
'''

MODELS_V2 = '''
from pydantic import BaseModel, ConfigDict, Field

class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str = Field(pattern=r"^S-\\d+$")
    count: int = Field(gt=0)
'''

STATION = {"code": "ABC", "stationName": "Peak", "height": 10.0, "tags": ["snow"]}


def _case(record, call="app.service:register"):
    return {"id": "call-1", "call": call, "args": [record]}


def _by_id(found):
    return {c["id"]: c["args"][0] for c in found}


def test_each_input_breaks_exactly_one_rule_of_a_pydantic_1_model():
    found = _by_id(violate({"app/models.py": MODELS_V1}, [_case(STATION)]))
    assert found["call-1: code breaks pattern"] == {**STATION, "code": "ABC!"}
    assert found["call-1: stationName breaks min_length 2"] == {**STATION, "stationName": "P"}
    assert found["call-1: height breaks ge -500.0"] == {**STATION, "height": -501.0}
    assert found["call-1: height breaks le 9000.0"] == {**STATION, "height": 9001.0}
    assert found["call-1: tags breaks min_items 1"] == {**STATION, "tags": []}
    assert found["call-1: tags with a blank item for its validator"] == {**STATION, "tags": ["snow", " "]}
    assert found["call-1: extra field unexpected_field"] == {**STATION, "unexpected_field": 1}


def test_pydantic_2_rules_and_nested_records():
    case = {"id": "c", "call": "app.service:order", "args": ["note", {"items": [{"sku": "S-1", "count": 2}]}]}
    found = violate({"app/models.py": MODELS_V2}, [case])
    assert {c["id"] for c in found} == {"c: sku breaks pattern", "c: count breaks gt 0", "c: extra field unexpected_field"}
    count = next(c for c in found if c["id"] == "c: count breaks gt 0")
    assert count["args"] == ["note", {"items": [{"sku": "S-1", "count": 0}]}]
    assert case["args"][1]["items"][0]["count"] == 2  # the recorded call is not changed


def test_records_of_other_classes_tests_and_unknown_keys_are_left_alone():
    files = {"app/models.py": MODELS_V2, "tests/test_models.py": MODELS_V1}
    other = {"sku": "S-1", "count": 2, "colour": "red"}  # a key Item does not have: not an Item
    assert violate(files, [_case(other), _case(STATION)]) == []


def test_one_recorded_call_per_rule_and_a_limit():
    cases = [{**_case(STATION), "id": f"call-{i}"} for i in range(3)]
    found = violate({"app/models.py": MODELS_V1}, cases)
    assert len(found) == len({c["id"].split(": ", 1)[1] for c in found}) == 7
