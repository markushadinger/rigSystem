from pathlib import Path

from maya import cmds

from src.components.component import Component
from src.lib import tree
from src.lib import version
from src.lib.naming import Name
from src.lib.nodes import Node
from src.lib.constants import MATRIX


class MayaFileImport(Component):

    def __init__(self, name: Name, path: Path):
        super().__init__(name)
        # --- inputs
        self.version: int = -1
        self.path: Path = path
        self.parent_node: Node | None = None

        # storage
        self.root_nodes = []
        self.imported_nodes: list[Node] = []

    def load_files(self):
        file_path = version.get_version_path(self.path, self.version)

        self.imported_nodes = [Node(n.split("|")[-1]) for n in cmds.file(str(file_path), i=True, returnNewNodes=True)]
        self.root_nodes = [n for n in self.imported_nodes if tree.is_root_node(n) and n.is_a_type("transform")]

        if self.parent_node:
            tree.parent(self.root_nodes, self.parent_node)


class ModelFileImport(MayaFileImport):

    def __init__(self, name: Name, path: Path):
        super().__init__(name, path)
        self.in_parent_mtx = self.register_input("in_parent_mtx", **MATRIX)
        self.meshes = []

    def load_files(self):
        super().load_files()
        imported_shapes = [node for node in self.imported_nodes if node.type == "mesh"]
        self.meshes.extend([tree.get_parent(shape) for shape in imported_shapes])

        for root in self.root_nodes:
            root.offsetParentMatrix.connect(self.in_parent_mtx)
