from src.components.component import Component
from src.lib import naming
from src.lib.nodes import Node
from src.rig.module.deferred_plug import MATRIX, FLOAT


class MatricesSwitch(Component):

    def __init__(self, name: naming.Name):
        super().__init__(name)

        self.in_a_mtxs = self.register_input("in_a_mtx", **MATRIX, multi=True)
        self.in_b_mtxs = self.register_input("in_b_mtx", **MATRIX, multi=True)
        self.in_switch_bool = self.register_input("in_switch", **FLOAT)
        self.out_mtxs = self.register_output("output", **MATRIX, multi=True)

    def build(self):
        super().build()
        a_indices = set(self.in_a_mtxs.connected_indices())
        b_indices = set(self.in_b_mtxs.connected_indices())
        all_indices = a_indices & b_indices

        for index in all_indices:
            choice_node = Node(self.name.replace(suffix="choice", index=index)).create("choice")
            choice_node.selector.connect(self.in_switch_bool)

            choice_node.input[0].connect(self.in_a_mtxs[index])
            choice_node.input[1].connect(self.in_b_mtxs[index])
            self.out_mtxs[index].connect(choice_node.output)
