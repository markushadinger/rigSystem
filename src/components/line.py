from maya import cmds

from src.components.component import Component
from src.lib import tree
from src.lib.naming import Name
from src.lib.nodes import Node
from src.rig.module.deferred_plug import MATRIX, BOOL


class Line(Component):

    def __init__(self, name: Name):
        super().__init__(name)

        # --- io
        self.in_a_mtx = self.register_input("in_a_mtx", **MATRIX)
        self.in_b_mtx = self.register_input("in_b_mtx", **MATRIX)
        self.in_visibility = self.register_input("in_visibility", **BOOL)

        # --- settings
        self.parent_node: Node | None = None

        self.template: bool = True

    def build(self):
        curve = Node.generate(cmds.curve, name=str(self.name.replace(suffix="crv")), point=[(0, 0, 0)] * 2, degree=1)
        shape = Node(cmds.listRelatives(curve, shapes=True, children=True)[0])
        shape.template.value = self.template

        if self.parent_node:
            tree.parent(curve, self.parent_node)

        curve.visibility.connect(self.in_visibility)

        start_pnt = Node(self.name.replace(index="start", suffix="tmtx")).create("translationFromMatrix")
        start_pnt.input.connect(self.in_a_mtx)

        end_pnt = Node(self.name.replace(index="end", suffix="tmtx")).create("translationFromMatrix")
        end_pnt.input.connect(self.in_b_mtx)

        shape.controlPoints[0].connect(start_pnt.output)
        shape.controlPoints[1].connect(end_pnt.output)
