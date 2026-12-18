from src.architecture import builder
from src.components.control import Control
from src.components.group import Group
from src.lib.naming import Name
from src.lib.nodes import Node
from src.lib.sampler import MatrixSampler
from src.rig.context import Context
from src.rig.module.deferred_plug import MATRIX, BOOL


class FkChain(builder.Builder):
    def __init__(self, name: Name, context: Context):
        super().__init__(name, context)

        self.group = Group(self.name)
        self.add_module(self.group)
        self._matcher: list[tuple[str, MatrixSampler]] = []

        self.default_shape = None
        self.indices_without_shape = []
        self.indices = []

        self.fk_modules: list[Control] = []

        self.in_mtx = self.group.register_input("in_mtx", **MATRIX)
        self.in_visibility = self.group.register_input("in_visibility", **BOOL)
        self.out_mtx = self.group.register_output("out_mtx", **MATRIX, multi=True)

    @property
    def parent_node(self) -> Node | None:
        return self.group.parent

    @parent_node.setter
    def parent_node(self, node: Node | None):
        self.group.parent = node

    @property
    def matcher(self) -> list[tuple[str, MatrixSampler]]:
        return []

    @matcher.setter
    def matcher(self, matcher: list[tuple[str, MatrixSampler]]):
        for m in self.fk_modules:
            self.modules.remove(m)
        self.fk_modules = []

        parent_plug = self.in_mtx
        for i, (index, matcher) in enumerate(matcher):
            fk = Control(self.name.replace(index=index))
            fk.default_shape = self.default_shape
            fk.sampler = matcher
            fk.index = index
            fk.has_shape = index not in self.indices_without_shape
            fk.in_parent_mtx.connect_deferred(parent_plug)
            fk.in_visibility.connect_deferred(self.in_visibility)
            fk.parent_node = self.group.node
            self.add_module(fk)
            self.fk_modules.append(fk)

            parent_plug = fk.out_world_mtx
            self.out_mtx[i].connect_deferred(fk.out_world_mtx)
