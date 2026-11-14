import pytest
from index_toml_contracts import IndexValidationError, loads, validate

pytestmark = pytest.mark.planned_index_feature


def index_for(version="1.1.0"):
    return {
        "schema_version": version,
        "layers": [{"id": "base", "order": 0}],
        "packages": [
            {"id": "a", "layer": "base", "order": 0, "path": "pkgs/base/a"},
            {"id": "b", "layer": "base", "order": 1, "path": "pkgs/base/b", "dependencies": ["a"]},
        ],
    }


def test_optional_records_and_metadata():
    index = index_for()
    index["layers"][0].update(path="pkgs/base", metadata={"example": {"owner": "platform"}})
    index["metadata"] = {"example": {"ticket": 3}}
    index["packages"][1].update(
        order_source="explicit", order_reason="Architecture decision",
        metadata={"example": {"exports": ["b"]}},
    )
    index["groups"] = [{"id": "build", "kind": "domain", "packages": ["a", "b"]}]
    validate(index)


@pytest.mark.parametrize("version", ["1.0.0", "1.1.0"])
def test_dispatches_exact_declared_version(version):
    document = loads(f'schema_version = "{version}"\nlayers = []\npackages = []\n')
    assert document["schema_version"] == version


@pytest.mark.parametrize("members", [["missing"], ["a", "a"]])
def test_group_members_must_exist_and_be_unique(members):
    index = index_for()
    validate(index)
    index["groups"] = [{"id": "build", "kind": "domain", "packages": members}]
    with pytest.raises(IndexValidationError):
        validate(index)


def test_layer_path_and_unknown_standard_fields_are_checked():
    index = index_for()
    validate(index)
    index["layers"][0]["path"] = "../outside"
    with pytest.raises(IndexValidationError):
        validate(index)
    index["layers"][0]["path"] = "pkgs/base"
    index["packages"][0]["unknown_field"] = True
    with pytest.raises(IndexValidationError):
        validate(index)


@pytest.mark.parametrize(("mode", "target_order", "allowed"), [
    ("ordered", 0, True),
    ("ordered", 1, False),
    ("allowed", 1, True),
    ("forbidden", 0, False),
])
def test_same_layer_dependency_modes(mode, target_order, allowed):
    index = index_for()
    validate(index)
    index["layers"][0]["same_layer_dependencies"] = mode
    index["packages"][0]["order"] = target_order
    if allowed:
        validate(index)
    else:
        with pytest.raises(IndexValidationError):
            validate(index)


def test_dependency_depth_uses_the_deepest_parent():
    index = index_for()
    index["layers"][0]["order_strategy"] = "dependency_depth"
    index["packages"].append({
        "id": "c", "layer": "base", "path": "pkgs/base/c",
        "dependencies": ["a", "b"], "order": 2,
    })
    validate(index)
    index["packages"][2]["order"] = 3
    with pytest.raises(IndexValidationError):
        validate(index)


def test_exceptions_do_not_hide_cycles():
    index = index_for()
    index["layers"][0]["same_layer_dependencies"] = "forbidden"
    index["packages"][1]["dependency_exceptions"] = ["a"]
    validate(index)
    index["packages"][0].update(dependencies=["b"], dependency_exceptions=["b"])
    with pytest.raises(IndexValidationError, match="cycle"):
        validate(index)


@pytest.mark.parametrize("version", ["1.0.0", "1.1.0"])
def test_default_same_layer_policy_preserves_baseline(version):
    index = index_for(version)
    validate(index)
    index["packages"][1]["order"] = 0
    with pytest.raises(IndexValidationError):
        validate(index)
