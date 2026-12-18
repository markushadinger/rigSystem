from src.components.component import Component
from src.lib import naming
from src.lib.naming import Name
from src.lib.nodes import Node
from src.rig.module.deferred_plug import FLOAT


class OneMinus(Component):

    def __init__(self, name: naming.Name):
        super().__init__(name)
        self.in_flt = self.register_input("input", **FLOAT)
        self.out_flt = self.register_output("input", **FLOAT)

    def build(self):
        invert = Node(self.name.replace(suffix="sub")).create("floatMath")
        invert.floatA.value = 1
        invert.floatB.connect(self.in_flt)
        invert.operation.value = 1  # sub

        self.out_flt.connect(invert.outFloat)


class BatchMath(Component):
    node_name = ""
    node_suffix = ""

    def __init__(self, name: Name):
        super().__init__(name)
        self.in_flt = self.register_input("input", **FLOAT, multi=True)
        self.out_flt = self.register_output("input", **FLOAT)

    def build(self):
        sum_node = Node(self.name.replace(suffix=self.node_suffix)).create(self.node_name)
        sum_node.input.connect(self.in_flt)
        self.out_flt.connect(sum_node.output)


class Sum(BatchMath):
    node_name = "sum"
    node_suffix = "sum"


class Mult(BatchMath):
    node_name = "multiply"
    node_suffix = "mlt"


class Average(BatchMath):
    node_name = "average"
    node_suffix = "avg"


class Min(BatchMath):
    node_name = "min"
    node_suffix = "min"


class Max(BatchMath):
    node_name = "max"
    node_suffix = "max"
