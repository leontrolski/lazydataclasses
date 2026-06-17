"""Dataclass constructor, but with lazy fields.

This module exposes a decorator `@dataclass` that should return a class that
looks like, smells like, behaves like a `dataclasses.dataclass`. The difference
(for our purposes) is that its `__dataclass_fields__` are loaded lazily rather
than at import time, dramatically speeding up imports.
"""

from __future__ import annotations

import dataclasses
from typing import (
    TYPE_CHECKING,
    Callable,
    ClassVar,
    Literal,
    Mapping,
    TypeVar,
    dataclass_transform,
    get_origin,
)


if TYPE_CHECKING:
    from _typeshed import DataclassInstance


T = TypeVar("T")


def _make_field(
    name: str,
    type: type[T] | str,
    default: T | dataclasses._MISSING_TYPE,
    default_factory: Callable[[], T] | dataclasses._MISSING_TYPE,
    init: bool,
    repr: bool,
    hash: bool | None,
    compare: bool,
    metadata: Mapping[object, object],
    kw_only: bool,
) -> dataclasses.Field[T]:
    f = dataclasses.field(
        default=default,  # type: ignore[arg-type]
        default_factory=default_factory,  # type: ignore[arg-type]
        init=init,
        repr=repr,
        hash=hash,
        compare=compare,
        metadata=metadata,
        kw_only=kw_only,
    )
    f.name = name
    f.type = type
    f._field_type = dataclasses._FIELD  # type: ignore[attr-defined]
    return f


class _FieldsLazy:
    def __init__(self, t: type[object]):
        self.t = t
        self.fields: dict[str, dataclasses.Field[object]] | None = None

    def __get__(self, obj: object, owner: object) -> object:
        if self.fields is None:
            self.fields = {}

            # not object, ..., grandparent_cls, parent_cls, not self
            for u in self.t.__mro__[-2:0:-1]:
                if dataclasses.is_dataclass(u):
                    self.fields |= {field.name: field for field in dataclasses.fields(u)}

            for k, u in self.t.__annotations__.items():
                if get_origin(u) is dataclasses.InitVar:  # type: ignore[comparison-overlap]
                    raise NotImplementedError("InitVars not implemented yet")
                if (
                    get_origin(u) is ClassVar   # type: ignore[comparison-overlap]
                    or isinstance(u, str) and "ClassVar[" in u
                ):  # string comparison is gross, but ah well
                    continue

                field = dataclasses.field()
                if hasattr(self.t, k):
                    default_or_field = getattr(self.t, k)
                    field = dataclasses.field(default=default_or_field)
                    if isinstance(default_or_field, dataclasses.Field):
                        field = default_or_field

                field.name = k
                field.type = u
                field.kw_only = True
                field._field_type = dataclasses._FIELD  # type: ignore[attr-defined]
                self.fields[k] = field

        return self.fields


def __init__(self: DataclassInstance, **kwargs: object) -> None:
    fields = {field.name: field for field in dataclasses.fields(self) if field.init}

    for k, v in kwargs.items():
        if k not in fields:
            raise TypeError(f"{self.__class__.__name__}.__init__() got an unexpected keyword argument {k!r}")
        setattr(self, k, v)
        fields.pop(k)

    missing = list[str]()
    for field in fields.values():
        if field.default is not dataclasses.MISSING:
            setattr(self, field.name, field.default)
        elif field.default_factory is not dataclasses.MISSING:
            setattr(self, field.name, field.default_factory())
        else:
            missing.append(field.name)

    if missing:
        suffix = "s" if len(missing) > 1 else ""
        first, *middle = missing
        args = f"{first!r}"
        if middle:
            final = middle.pop()
            for arg in middle:
                args = f"{args}, {arg!r}"
            args = f"{args} and {final!r}"
        raise TypeError(
            f"{self.__class__.__name__}.__init__() missing {len(missing)} required positional argument{suffix}: {args}"
        )

    if hasattr(self, "__post_init__"):
        self.__post_init__()


def __repr__(self: DataclassInstance) -> str:
    values = ", ".join(
        f"{field.name}={getattr(self, field.name)!r}" for field in dataclasses.fields(self) if field.repr
    )
    return f"{self.__class__.__name__}({values})"


def __eq__(self: DataclassInstance, other: object) -> bool:
    if not isinstance(other, self.__class__):
        return False
    for field in dataclasses.fields(self):
        if not field.compare:
            continue
        a, b = getattr(self, field.name), getattr(other, field.name)
        if a != b:
            return False
    return True


@dataclass_transform()
def dataclass(
    kw_only: Literal[True],  # implement False case
    init: bool = True,
    repr: bool = True,
    eq: bool = True,
    order: Literal[False] = False,  # implement True case
    unsafe_hash: Literal[False] = False,  # implement True case
    frozen: Literal[False] = False,  # implement True case
    match_args: Literal[True] = True,  # *implement True case
    slots: Literal[False] = False,  # implement True case
    weakref_slot: Literal[False] = False,  # implement False case
) -> Callable[[type[T]], type[T]]:
    def inner(cls: type[T]) -> type[T]:
        setattr(cls, "__dataclass_fields__", _FieldsLazy(cls))
        if init:
            setattr(cls, "__init__", __init__)
        if repr:
            setattr(cls, "__repr__", __repr__)
        if eq:
            setattr(cls, "__eq__", __eq__)
        return cls

    return inner
