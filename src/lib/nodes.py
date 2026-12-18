from typing import Iterable, Callable, Any

from maya import cmds
from maya.api import OpenMaya

from src.lib.logger import logger
from src.lib.math import matrix
from src.lib.naming import Name


class Plug(str):

    def __new__(cls, node: "Node", name: str) -> "Plug":
        obj = super().__new__(cls, f"{node}.{name}")
        obj._node = node
        obj._name = name
        return obj

    @classmethod
    def from_string(cls, plug: str) -> "Plug":
        node, attr = plug.split(".", 1)
        return Plug(Node(node), attr)

    @property
    def name(self) -> str:
        return self._name

    @property
    def node(self) -> "Node":
        return self._node

    @property
    def value(self) -> Any:
        return cmds.getAttr(str(self))

    @value.setter
    def value(self, v: Any) -> None:
        if isinstance(v, str):
            cmds.setAttr(self, v, type="string")
            return

        if matrix.is_matrix_value(v):
            cmds.setAttr(self, *v, type="matrix")
            return

        if isinstance(v, OpenMaya.MVector):
            cmds.setAttr(self, *list(v))
            return

        if isinstance(v, OpenMaya.MPoint):
            cmds.setAttr(self, *list(v)[:3])
            return

        if isinstance(v, (list, tuple)):
            if all(isinstance(i, (int, float)) for i in v):
                cmds.setAttr(self, *v)
                return

        cmds.setAttr(self, v)

    def get_in_connection(self) -> "Plug":
        """
        returns the src plug connected to this Plug
        :return:
        """

        plug: str | None = (cmds.listConnections(self, source=True, destination=False, plugs=True) or [None])[0]

        if plug is None:
            return

        return self.from_string(plug)

    def get_out_connections(self) -> list["Plug"]:
        """
        returns the dst plugs connected to this Plug
        :return:
        """

        plugs: list[str] = cmds.listConnections(self, source=False, destination=True, plugs=True) or []
        return [self.from_string(p) for p in plugs]

    def connect(self, other: "Plug") -> None:
        """
        Connect other plug to this plug.
        :param other:
        :return:
        """
        if not isinstance(other, Plug):
            raise TypeError(f"Can only connect Plug to Plug. {other} -> {self}")
        cmds.connectAttr(other, self, force=True)

    def connect_deferred(self, *plug: "Plug"):
        if len(plug) == 1:
            self.node._deferred_connect[str(self)] = str(plug[0])
            return

        for i, p in enumerate(plug):
            self.node._deferred_connect[str(self[i])] = str(p)

    def set_deferred(self, value):
        self.node._deferred_value[str(self)] = value

    def exists(self) -> bool:
        return cmds.objExists(self)

    def connected_indices(self) -> list[int]:
        return cmds.getAttr(self, multiIndices=True) or []

    def disconnect_in(self):
        if input_plug := self.get_in_connection():
            cmds.disconnectAttr(input_plug, self)

    def disconnect_out(self):
        for plug in self.get_out_connections():
            cmds.disconnectAttr(self, plug)

    def is_element(self) -> bool:
        return self.endswith("]")

    def is_multi(self) -> bool:
        if self.is_element():
            return False

        return cmds.attributeQuery(self.name, node=self.node, multi=True)

    def get_index(self) -> int | None:
        if not self.is_element():
            return None

        return int(self.name.split("[")[-1][:-1])

    def get_length(self) -> int:
        return cmds.getAttr(self, size=True)

    def __setattr__(self, key, value):
        if key.startswith("_"):
            super().__setattr__(key, value)
            return

        if key == "value":
            super().__setattr__(key, value)
            return

        cmds.setAttr(self, **{key: value})

    def __getitem__(self, index: int) -> "Plug":
        return Plug(self.node, f"{self.name}[{index}]")

    def __getattr__(self, item: str) -> "Plug":
        if item.startswith("__"):
            raise AttributeError(item)
        return Plug(self.node, f"{self.name}.{item}")

    def __hash__(self) -> int:
        return hash(str(self))


class Node(str):

    def __init__(self, node: str | Name):
        self._deferred_connect: dict[str, str] = {}
        self._deferred_value: dict = {}
        self._deferred_attributes: list[dict] = []
        self._deferred_removed_attribute: list[str] = []

    def __new__(cls, node: str | Name):
        obj = super().__new__(cls, str(node))
        return obj

    def __hash__(self) -> int:
        return hash(str(self))

    def __eq__(self, other):
        return str(self) == str(other)

    def __getattr__(self, item: str) -> Plug:
        if item.startswith("__"):
            raise AttributeError(item)
        return Plug(self, item)

    def create(self, node_type: str, **kwargs) -> "Node":
        """
        Create a new node of the given type, named after this instance.
        :param node_type: Type of the node to create (e.g. "transform", "multMatrix", etc.)
        :param kwargs: Additional keyword arguments to pass to cmds.createNode (e.g. parent, etc.)
        :return: The created node as a Node instance
        """
        return Node(cmds.createNode(node_type, name=str(self), **kwargs))

    def create_if_unique(self, node_type: str, **kwargs) -> "Node":
        if not self.exists():
            return self.create(node_type, **kwargs)

        return self

    @classmethod
    def generate(cls, generator: Callable, name: str | Name, **kwargs) -> "Node":
        """
        Generate a node using the given generator function and name.
        The generator function should take a name and return the name of the created node.
        :param generator: A function that generates a node and returns its name
        :param name: Name to pass to the generator function
        :param kwargs: Additional keyword arguments to pass to the generator function
        :return: The generated node as a Node instance
        """
        kwargs["name"] = str(name)
        return cls(generator(**kwargs))

    def add_attribute(self, name: str, **kwargs) -> Plug:
        plug = Plug(self, name)

        if not plug.exists():
            cmds.addAttr(self, longName=name, **kwargs)

        return plug

    def add_attribute_deferred(self, name: str, **kwargs) -> Plug:
        self._deferred_attributes.append({"name": name, **kwargs})
        return Plug(self, name)

    def remove_attribute_deferred(self, name: str):
        self._deferred_removed_attribute.append(name)

    def exists(self) -> bool:
        return cmds.objExists(self)

    def remove_attribute(self, attribute: str):
        plug = Plug(self, attribute)
        plug.lock = True
        plug.k = False
        plug.cb = False

    @property
    def type(self) -> str:
        return str(cmds.nodeType(str(self)))

    def is_a_type(self, t: str) -> bool:
        return bool(cmds.objectType(self, isAType=t))

    def resolve_deferred(self):
        for attr in self._deferred_attributes:
            self.add_attribute(**attr)

        for attr in self._deferred_removed_attribute:
            self.remove_attribute(attr)

        for src, value in self._deferred_value.items():
            Plug.from_string(src).value = value

        for src, plug in self._deferred_connect.items():
            Plug.from_string(src).connect(Plug.from_string(plug))
