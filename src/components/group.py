from src.components.component import Component
from src.lib import tree
from src.lib.naming import Name
from src.lib.nodes import Node


class Group(Component):

    def __init__(self, name: Name):
        super().__init__(name)
        self._node: Node = Node(self.name)
        self.parent: Node | None = None

        self._deferred_nodes: list[Node] = []

    def add_sub_node(self, suffix: str):
        sub_node = Node(self.name.replace(suffix=suffix))
        self._deferred_nodes.append(sub_node)
        return sub_node

    @property
    def node(self) -> Node:
        return self._node

    def prepare(self):
        super().prepare()

        self._node.create("transform")
        if self.parent:
            tree.parent(self._node, self.parent)

        for sub in self._deferred_nodes:
            sub.create("transform")
            tree.parent(sub, self._node)

    def build(self):

        for sub in self._deferred_nodes:
            sub.resolve_deferred()
