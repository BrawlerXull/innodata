from vtf.generators.bar_chart import BarChart
from vtf.generators.base import QA, Generator, Verdict
from vtf.generators.clock import Clock
from vtf.generators.crowd import Crowd
from vtf.generators.graph import Graph
from vtf.generators.shapes import Shapes
from vtf.generators.table import Table
from vtf.generators.wires import Wires

REGISTRY: dict[str, Generator] = {g.name: g for g in (BarChart(), Shapes(), Clock(), Graph(), Table(), Crowd(), Wires())}

__all__ = ["REGISTRY", "QA", "Generator", "Verdict"]
