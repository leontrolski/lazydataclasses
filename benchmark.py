from datetime import datetime
from pathlib import Path

N_CLASSES = 30_000
N_INITS = 100_000

define = """
@dataclass
class MyCls{n}:
    a: int
    b: int | str
    c: float = 3.14
"""

for kind in ["dataclasses", "lazydataclasses"]:
    p = Path(f"tests/big_module_{kind}.py")
    source = "\n".join(
        [f"from {kind} import dataclass"] + [define.format(n=n) for n in range(N_CLASSES)]
    )
    p.write_text(source)



s = datetime.now()
from tests import big_module_dataclasses
print(f"dataclasses import: {datetime.now() - s}s")

s = datetime.now()
from tests import big_module_lazydataclasses
print(f"lazydataclasses import: {datetime.now() - s}s")

# import cProfile
# with cProfile.Profile() as pr:
#     from tests import big_module_lazydataclasses
# pr.dump_stats()

for kind in ["dataclasses", "lazydataclasses"]:
    p = Path(f"tests/big_module_{kind}.py")
    p.unlink()


s = datetime.now()
for _ in range(N_INITS):
    big_module_dataclasses.MyCls0(1, b=2)
print(f"dataclasses init: {datetime.now() - s}s")

s = datetime.now()
for _ in range(N_INITS):
    big_module_lazydataclasses.MyCls0(1, b=2)
print(f"lazydataclasses init: {datetime.now() - s}s")
