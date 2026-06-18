"""Dataclass constructor, but with lazy fields.

This module exposes a decorator `@dataclass` that should return a class that
looks like, smells like, behaves like a `dataclasses.dataclass`. The difference
(for our purposes) is that its `__dataclass_fields__` are loaded lazily rather
than at import time, dramatically speeding up imports.
"""

from __future__ import annotations

import abc
from contextvars import ContextVar
from copy import copy
import dataclasses
import reprlib
from types import FunctionType
from typing import (
    TYPE_CHECKING,
    Callable,
    ClassVar,
    Literal,
    TypeVar,
    dataclass_transform,
    get_origin,
)


if TYPE_CHECKING:
    from _typeshed import DataclassInstance


T = TypeVar("T")


def _looks_like_class_var(t: object) -> bool:
    return (
        t is ClassVar
        or get_origin(t) is ClassVar
        or isinstance(t, str)
        and "ClassVar[" in t
    )


def _looks_like_kw_only(t: object) -> bool:
    return t is dataclasses.KW_ONLY or isinstance(t, str) and "KW_ONLY" in t


class _FieldsLazy:
    def __init__(
        self,
        t: type[object],
        defaults: dict[str, dataclasses.Field[object]],
        kw_only_global: bool,
    ):
        self.t = t
        self.defaults = defaults
        self.kw_only_global = kw_only_global
        self.fields_cache: dict[str, dataclasses.Field[object]] | None = None

    def __get__(self, obj: object, owner: object) -> object:
        if self.fields_cache is None:
            self.fields_cache = {}

            # not object, ..., grandparent_cls, parent_cls, not self
            for u in self.t.__mro__[-2:0:-1]:
                if dataclasses.is_dataclass(u):
                    self.fields_cache |= {
                        field.name: field for field in dataclasses.fields(u)
                    }

            annotations = self.t.__annotations__
            kw_only_global = self.kw_only_global
            if any(_looks_like_kw_only(u) for u in annotations.values()):
                kw_only_global = False

            saw_kw_only = False
            for k, u in annotations.items():
                if get_origin(u) is dataclasses.InitVar:  # type: ignore[comparison-overlap]
                    raise NotImplementedError("InitVars not implemented yet")
                if _looks_like_class_var(u):
                    if (
                        f := self.defaults.get(k)
                    ) is not None and f.kw_only is not dataclasses.MISSING:
                        raise TypeError(
                            f"field {k} is a ClassVar but specifies kw_only"
                        )
                    continue
                if _looks_like_kw_only(u):
                    if saw_kw_only:
                        raise TypeError(
                            f"{k!r} is KW_ONLY, but KW_ONLY has already been specified"
                        )
                    saw_kw_only = True
                    continue

                if k in self.defaults:
                    field = self.defaults[k]
                elif hasattr(self.t, k):
                    field = dataclasses.field(default=getattr(self.t, k))
                else:
                    field = dataclasses.field()

                field.name = k
                field.type = u
                field._field_type = dataclasses._FIELD  # type: ignore[attr-defined]
                if (kw_only_global or saw_kw_only) and not field.kw_only is False:
                    field.kw_only = True
                elif field.kw_only is dataclasses.MISSING:
                    field.kw_only = False

                self.fields_cache[k] = field

            # In stdlib dataclasses, these are raise at class-construction time instead
            seen_default = None
            for field in self.fields_cache.values():
                if (
                    field.default is not dataclasses.MISSING
                    and field.default.__class__.__hash__ is None
                ):
                    raise ValueError(
                        f"mutable default {type(field.default)} for field "
                        f"{field.name} is not allowed: use default_factory"
                    )
                if not field.init:
                    continue

                if field.kw_only:
                    seen_default = None

                if not (
                    field.default is dataclasses.MISSING
                    and field.default_factory is dataclasses.MISSING
                ):
                    seen_default = field
                elif seen_default:
                    raise TypeError(
                        f"non-default argument {field.name!r} "
                        f"follows default argument {seen_default.name!r}"
                    )

        return self.fields_cache


class MatchArgsLazy:
    def __init__(self, t: type[object]):
        self.t = t

    def __get__(self, obj: object, owner: object) -> object:
        return tuple(
            f.name
            for f in dataclasses.fields(self.t)  # type: ignore[arg-type]
            if f.init and not f.kw_only
        )


# Set of ids of objects that are currently being initialised
_DURING_INIT: ContextVar[set[int]] = ContextVar("_DURING_INIT", default=set())


def __init__(__self: DataclassInstance, *args: object, **kwargs: object) -> None:
    self = __self
    _DURING_INIT.get().add(id(self))
    method_str = f"{self.__class__.__qualname__}.__init__()"

    fields = {field.name: field for field in dataclasses.fields(self)}
    fields_positional = tuple(
        field for field in fields.values() if field.init and not field.kw_only
    )
    if len(args) > len(fields_positional):
        suffix = "" if len(fields_positional) == 1 else "s"
        raise TypeError(
            f"{method_str} takes {len(fields_positional)} positional argument{suffix} but {len(args)} were given"
        )
    for v, field in zip(args, fields_positional):
        setattr(self, field.name, v)
        fields.pop(field.name)

    for k, v in kwargs.items():
        if k not in fields or not fields[k].init:
            raise TypeError(f"{method_str} got an unexpected keyword argument {k!r}")
        setattr(self, k, v)
        fields.pop(k)

    missing = list[str]()
    for field in fields.values():
        if field.default is not dataclasses.MISSING:
            if field.init:
                setattr(self, field.name, field.default)
        elif field.default_factory is not dataclasses.MISSING:
            setattr(self, field.name, field.default_factory())
        elif field.init:
            missing.append(field.name)

    if missing:
        suffix = "" if len(missing) == 1 else "s"
        first, *middle = missing
        arg_strs = f"{first!r}"
        if middle:
            final = middle.pop()
            for arg in middle:
                arg_strs = f"{arg_strs}, {arg!r}"
            arg_strs = f"{arg_strs} and {final!r}"
        raise TypeError(
            f"{method_str} missing {len(missing)} required positional argument{suffix}: {arg_strs}"
        )
    _DURING_INIT.get().remove(id(self))

    if hasattr(self, "__post_init__"):
        self.__post_init__()


@reprlib.recursive_repr()
def __repr__(self: DataclassInstance) -> str:
    joined = ", ".join(
        f"{field.name}={getattr(self, field.name)!r}"
        for field in dataclasses.fields(self)
        if field.repr
    )
    return f"{self.__class__.__qualname__}({joined})"


def __eq__(self: DataclassInstance, other: object) -> bool:
    if self is other:
        return True
    if not isinstance(other, self.__class__):
        return False
    for field in dataclasses.fields(self):
        if not field.compare:
            continue
        a, b = getattr(self, field.name), getattr(other, field.name)
        if a != b:
            return False
    return True


def _as_tuple(self: DataclassInstance) -> tuple[object, ...]:
    return tuple(getattr(self, field.name) for field in dataclasses.fields(self))


def __lt__(self: DataclassInstance, other: object) -> bool:
    if not isinstance(other, self.__class__):
        raise ValueError("FILL ME IN")
    return _as_tuple(self) < _as_tuple(other)


def __gt__(self: DataclassInstance, other: object) -> bool:
    return not self < other and self != other  # type: ignore[operator]


def __le__(self: DataclassInstance, other: object) -> bool:
    return self < other or self == other  # type: ignore[operator]


def __ge__(self: DataclassInstance, other: object) -> bool:
    return not self < other  # type: ignore[operator]


def __hash__(self: DataclassInstance) -> int:
    return hash(
        tuple(
            getattr(self, field.name)
            for field in dataclasses.fields(self)
            if field.hash or field.hash is None and field.compare
        )
    )


def __hash_error__(self: object) -> int:
    raise TypeError("unhashable type")


def _frozen(self: DataclassInstance, k: str) -> bool:
    if id(self) in _DURING_INIT.get():
        return False
    if "__dataclass_params__" not in self.__class__.__dict__:
        if k not in {field.name for field in dataclasses.fields(self)}:
            return False
    return self.__class__.__dataclass_params__.frozen  # type: ignore[attr-defined,no-any-return]


def __setattr__(self: DataclassInstance, k: str, v: object, skip: bool = False) -> None:
    if _frozen(self, k):
        raise dataclasses.FrozenInstanceError(f"cannot assign to field {k!r}")
    object.__setattr__(self, k, v)


def __delattr__(self: DataclassInstance, k: str) -> None:
    if _frozen(self, k):
        raise dataclasses.FrozenInstanceError(f"cannot delete field {k!r}")
    object.__delattr__(self, k)


def add_method(cls: type[object], name: str, f: Callable[..., object]) -> None:
    f = copy(f)
    f.__name__ = name
    f.__qualname__ = f"{cls.__qualname__}.{name}"
    setattr(cls, name, f)


@dataclass_transform()
def dataclass(
    cls: type[object] | None = None,
    *,
    kw_only: bool = False,
    init: bool = True,
    repr: bool = True,
    eq: bool | None = None,
    order: bool = False,
    unsafe_hash: bool = False,
    frozen: bool = False,
    match_args: bool = True,
    # Not implemented yet!
    slots: Literal[False] = False,
    weakref_slot: Literal[False] = False,
) -> Callable[[type[T]], type[T]]:
    original_eq = eq
    if eq is None:
        eq = True

    def inner(cls: type[T]) -> type[T]:
        setattr(
            cls,
            "__dataclass_params__",
            dataclasses._DataclassParams(  # type: ignore[attr-defined]
                init,
                repr,
                eq,
                order,
                unsafe_hash,
                frozen,
                match_args,
                kw_only,
                slots,
                weakref_slot,
            ),
        )
        overwritten_fields = dict[str, dataclasses.Field[object]]()
        for k, v in tuple(cls.__dict__.items()):
            if isinstance(v, dataclasses.Field):
                overwritten_fields[k] = v
                if v.default is dataclasses.MISSING:
                    delattr(cls, k)
                else:
                    setattr(cls, k, v.default)

        setattr(
            cls,
            "__dataclass_fields__",
            _FieldsLazy(cls, overwritten_fields, kw_only),
        )

        if init and "__init__" not in cls.__dict__:
            add_method(cls, "__init__", __init__)
        if repr and "__repr__" not in cls.__dict__:
            add_method(cls, "__repr__", __repr__)
        if eq and "__eq__" not in cls.__dict__:
            add_method(cls, "__eq__", __eq__)
        if order:
            if not eq:
                raise ValueError("eq must be true if order is true")
            if "__lt__" in cls.__dict__:
                raise TypeError(
                    "Cannot overwrite attribute __lt__. Consider using functools.total_ordering"
                )
            if "__gt__" in cls.__dict__:
                raise TypeError(
                    "Cannot overwrite attribute __gt__. Consider using functools.total_ordering"
                )
            if "__le__" in cls.__dict__:
                raise TypeError(
                    "Cannot overwrite attribute __le__. Consider using functools.total_ordering"
                )
            if "__ge__" in cls.__dict__:
                raise TypeError(
                    "Cannot overwrite attribute __ge__. Consider using functools.total_ordering"
                )
            add_method(cls, "__lt__", __lt__)
            add_method(cls, "__gt__", __gt__)
            add_method(cls, "__le__", __le__)
            add_method(cls, "__ge__", __ge__)

        has_explicit_hash = (unsafe_hash or frozen) and not (
            (not "__hash__" in cls.__dict__)
            or (cls.__hash__ is None and "__eq__" in cls.__dict__)
        )

        if unsafe_hash:
            if has_explicit_hash:
                raise TypeError(
                    f"Cannot overwrite attribute __hash__ in class {cls.__name__}"
                )
            else:
                add_method(cls, "__hash__", __hash__)

        if frozen:
            if "__setattr__" in cls.__dict__:
                raise TypeError("Cannot overwrite attribute __setattr__")
            if "__delattr__" in cls.__dict__:
                raise TypeError("Cannot overwrite attribute __delattr__")
            if not has_explicit_hash and original_eq is not False:
                add_method(cls, "__hash__", __hash__)
            add_method(cls, "__setattr__", __setattr__)
            add_method(cls, "__delattr__", __delattr__)
        if not frozen and eq and not unsafe_hash:
            add_method(cls, "__hash__", __hash_error__)

        if match_args:
            if "__match_args__" not in cls.__dict__:
                cls.__match_args__ = MatchArgsLazy(cls)  # type: ignore[attr-defined,misc]

        abc.update_abstractmethods(cls)
        return cls

    if cls is None:
        return inner
    return inner(cls)  # type: ignore[arg-type]
