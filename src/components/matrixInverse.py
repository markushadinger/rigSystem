from src.components.component import Component
from src.lib.naming import Name
from src.lib.nodes import Node


class MatrixInverse(Component):

    def __init__(self, name: Name):
        super().__init__(name)
        self.in_mtx = self.register_input("in", dt="matrix")
        self.out_mtx = self.register_output("out", dt="matrix")

    def build(self):
        inverse = Node(self.name.replace(suffix="minv")).create("inverseMatrix")
        inverse.inputMatrix.connect(self.in_mtx)
        self.out_mtx.connect(inverse.outputMatrix)
