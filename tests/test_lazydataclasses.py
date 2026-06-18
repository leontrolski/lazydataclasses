import dataclasses
from typing import ClassVar

import pytest

import lazydataclasses


@dataclasses.dataclass(kw_only=True)
class ParentDataclass:
    x: str

    some_class_var: ClassVar[int]


for f in dataclasses.fields(ParentDataclass):
    print("\n\n", f)


@dataclasses.dataclass(kw_only=True)
class Dataclass(ParentDataclass):
    a: int
    b: "int" = 2
    c: list[int] = dataclasses.field(default_factory=list)


@lazydataclasses.dataclass(kw_only=True)
class ParentLazydataclass:
    x: str


@lazydataclasses.dataclass(kw_only=True)
class Lazydataclass(ParentLazydataclass):
    a: int
    b: "int" = 2
    c: list[int] = dataclasses.field(default_factory=list)


def test_init_errors() -> None:
    with pytest.raises(TypeError) as e:
        Lazydataclass()  # type: ignore[call-arg]
    e.match(
        r"Lazydataclass.__init__\(\) missing 2 required positional arguments: 'x' and 'a'"
    )
    with pytest.raises(TypeError) as e:
        Lazydataclass(a=1, c=[3, 4])  # type: ignore[call-arg]
    e.match(r"Lazydataclass.__init__\(\) missing 1 required positional argument: 'x'")
    with pytest.raises(TypeError) as e:
        Lazydataclass(a=1, c=[3, 4], x="hi", y=5)  # type: ignore[call-arg]
    e.match(r"Lazydataclass.__init__\(\) got an unexpected keyword argument 'y'")


def _field_tuple(f: dataclasses.Field[object]) -> tuple[object, ...]:
    return (
        f.name,
        f.type,
        f.default,
        f.default_factory,
        f.init,
        f.repr,
        f.hash,
        f.compare,
        f.metadata,
        f.kw_only,
    )


def test_fields() -> None:
    assert dataclasses.is_dataclass(Dataclass)
    assert dataclasses.is_dataclass(Lazydataclass)

    assert [_field_tuple(f) for f in dataclasses.fields(Dataclass)] == [
        _field_tuple(f) for f in dataclasses.fields(Lazydataclass)
    ]

    d = Dataclass(a=1, c=[3, 4], x="hi")
    assert dataclasses.is_dataclass(d)
    n = Lazydataclass(a=1, c=[3, 4], x="hi")  # type: ignore[call-arg]
    assert dataclasses.is_dataclass(n)


def test_repr() -> None:
    d = Dataclass(a=1, c=[3, 4], x="hi")
    n = Lazydataclass(a=1, c=[3, 4], x="hi")
    assert repr(d) == repr(n).replace("Lazyd", "D")


def test_eq() -> None:
    assert Lazydataclass(a=1, c=[3, 4], x="hi") == Lazydataclass(a=1, c=[3, 4], x="hi")
    assert Lazydataclass(a=1, c=[3, 4], x="hi") != Lazydataclass(a=1, c=[3], x="hi")


@lazydataclasses.dataclass(kw_only=True)
class WithStandardParent(ParentDataclass):
    a: int
    b: "int" = 2
    c: list[int] = dataclasses.field(default_factory=list)

    some_other_class_var: ClassVar[int]

    def __post_init__(self) -> None:
        self.a += 1


def test_fields_with_standard_parent() -> None:
    d = Dataclass(a=1, c=[3, 4], x="hi")
    n = WithStandardParent(a=1, c=[3, 4], x="hi")
    assert [_field_tuple(f) for f in dataclasses.fields(d)] == [
        _field_tuple(f) for f in dataclasses.fields(n)
    ]
    assert n.a == 2


# Postional


@dataclasses.dataclass
class DataclassPos:
    a: int
    b: "int" = 2


@lazydataclasses.dataclass
class LazydataclassPos:
    a: int
    b: "int" = 2


def test_postitional() -> None:
    assert [_field_tuple(f) for f in dataclasses.fields(DataclassPos)] == [
        _field_tuple(f) for f in dataclasses.fields(LazydataclassPos)
    ]

    d = DataclassPos(1)
    n = LazydataclassPos(1)
    assert repr(d) == repr(n).replace("Lazyd", "D")


def test_default_factory() -> None:
    @lazydataclasses.dataclass
    class C:
        x: list[int] = dataclasses.field(default_factory=list, init=False)

    assert C().x == []
