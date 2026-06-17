# lazydataclasses

Dataclass constructor, but with lazy fields.

This module exposes a decorator `@dataclass` that should return a class that looks like, smells like, behaves like a `dataclasses.dataclass`. The difference (for our purposes) is that its `__dataclass_fields__` are loaded lazily rather than at import time, dramatically speeding up imports.

```shell
pip install lazydataclasses
```

## Development

```shell
uv run pytest
uv run mypy src tests --strict
```

### Updating test suite

```shell
rm -r tests/test_dataclasses
curl 'https://github.com/python/cpython/archive/refs/tags/v3.14.0b3.zip'
unzip ...
cp -r ../cpython/Lib/test/test_dataclasses tests/
mv tests/test_dataclasses/__init__.py tests/test_dataclasses/test_stdlib.py
```
