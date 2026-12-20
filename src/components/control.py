import dataclasses
from collections.abc import Sequence

from maya.api.OpenMaya import MMatrix

from src.components.component import Component
from src.components.offset_systems import OffsetSystem
from src.lib import constants
from src.lib import tags
from src.lib import transform
from src.lib import tree
from src.lib.math import matrix
from src.lib.naming import Name
from src.lib.nodes import Node, Plug
from src.lib.sampler import Sampler
from src.rig.controls import control
from src.rig.controls import shape
from src.lib.constants import MATRIX, BOOL

ZERO = "zero"


class Control(Component):

    def __init__(self, name: Name):
        super().__init__(name)

        # ---- io
        self.in_parent_mtx = self.register_input("in_parent_mtx", **MATRIX)
        self.in_visibility = self.register_input("in_visibility", **BOOL)
        self.out_local_mtx = self.register_output("out_local_mtx", **MATRIX)
        self.out_struct_mtx = self.register_output("out_struct_mtx", **MATRIX)
        self.out_world_mtx = self.register_output("out_world_mtx", **MATRIX)

        # ---- settings
        self.parent_node: Node | None = None
        self.attributes = constants.ATTR_TRF
        self.sampler: Sampler = Sampler()
        self.default_shape: shape.ShapeData | None = None
        self.offset_system: OffsetSystem | None = None
        self.orient_to_world: bool = False
        self.match_output_to_sampler = False

        # ------- data
        self._custom_plugs: list[tuple] = []
        self._control: Node = Node(self.name(suffix=control.SUFFIX))
        self._zero: Node = Node(self.name(suffix=ZERO))

        # pre data
        self._control.remove_attribute_deferred("v")

    @property
    def control(self) -> Node:
        return self._control

    @property
    def zero(self) -> Node:
        return self._zero

    def add_attribute(self, name: str, **kwargs) -> Plug:
        return add_attribute(self, self._control, name, **kwargs)

    def add_seperator(self, label: str):
        add_seperator(self._control, label)

    def remove_attribute(self, *attr: str):
        for a in attr:
            self._control.remove_attribute_deferred(a)

    def set_offset_system(self, system: OffsetSystem):
        self.offset_system = system

    def build(self):

        build_control(self._control, self._zero, self.name)

        for ctrl_plug, out_plug in self._custom_plugs:
            out_plug.connect(ctrl_plug)

        if self.parent_node:
            tree.parent(self._zero, self.parent_node)

        self._zero.offsetParentMatrix.connect(self.in_parent_mtx)
        transform.set_matrix(self._zero, self.sampler.sample())

        if self.orient_to_world:
            transform.reset_matrix(self._zero)
            transform.set_position(self._zero, matrix.get_point(self.sampler.sample()))

        if self.offset_system:
            self.offset_system.build()

        control_out_mtx = self.control.worldMatrix[0]
        if self.match_output_to_sampler:
            current = MMatrix(control_out_mtx.value)
            bind = self.sampler.sample()
            offset = bind * current.inverse()

            offset_mmlt = Node(self.name(suffix="mmlt")).create("multMatrix")
            offset_mmlt.matrixIn[0].value = offset
            offset_mmlt.matrixIn[1].connect(self.control.worldMatrix[0])
            control_out_mtx = offset_mmlt.matrixSum

        add_shape(self.control, self.default_shape)
        connect_visibility_plug(self.control, self.in_visibility)

        struct_mmlt = Node(self.name(suffix="mmlt")).create("multMatrix")
        struct_mmlt.matrixIn[0].connect(self.control.worldMatrix[0])
        struct_mmlt.matrixIn[1].connect(self.zero.worldInverseMatrix[0])

        self.out_local_mtx.connect(self.control.matrix)
        self.out_struct_mtx.connect(struct_mmlt.matrixSum)
        self.out_world_mtx.connect(control_out_mtx)

    def tpose(self):

        mtx = self.sampler.sample()
        if self.orient_to_world:
            transform.reset_matrix(self._zero)
            transform.set_position(self._zero, matrix.get_point(mtx))

        if self.offset_system:
            self.offset_system.build()

        transform.reset_matrix(self.control, world_space=False)


class FkControls(Component):

    def __init__(self, name: Name, indices: Sequence[str], sampler: Sequence[Sampler]):
        super().__init__(name)

        # -------- io
        self.in_parent_mtx = self.register_input("in_parent_mtx", **MATRIX)
        self.in_visibility = self.register_input("in_visibility", **BOOL)
        self.out_local_mtx = self.register_output("out_local_mtxs", **MATRIX, multi=True)
        self.out_struct_mtx = self.register_output("out_struct_mtxs", **MATRIX, multi=True)
        self.out_world_mtx = self.register_output("out_world_mtxs", **MATRIX, multi=True)

        # ---------- settings
        self.offset_system: OffsetSystem | None = None
        self.parent_node: Node | None = None
        self.tip_has_shape = True
        self.default_shape: shape.ShapeData | None = None

        # -------- data
        self.sampler: Sequence[Sampler] = sampler
        self.indices = indices
        self._custom_plugs: list[tuple] = []
        self._controls: list[Node] = [Node(self.name(index=i, suffix=control.SUFFIX)) for i in indices]
        self._zeros: list[Node] = [Node(self.name(index=i, suffix=ZERO)) for i in indices]

    @property
    def controls(self):
        return self._controls

    @property
    def zeros(self):
        return self._zeros

    def get_control(self, index: int) -> Node:
        return self._controls[index]

    def get_zero(self, index: int) -> Node:
        return self._zeros[index]

    def add_attribute(self, index: int, name: str, **kwargs) -> Plug:
        return add_attribute(self, self.get_control(index), name, **kwargs)

    def add_seperator(self, index: int, label: str):
        add_seperator(self.get_control(index), label)

    def remove_attribute(self, index: int, *attr: str):
        for a in attr:
            self.get_control(index).remove_attribute_deferred(a)

    def build(self):
        mtx_plug = self.in_parent_mtx

        for i, (ctrl, zero, match) in enumerate(zip(self._controls, self._zeros, self.sampler, strict=True)):
            build_control(ctrl, zero, self.name)

            if self.tip_has_shape or i < len(self._controls) - 1:
                add_shape(ctrl, self.default_shape)
                connect_visibility_plug(ctrl, self.in_visibility)

            if self.parent_node:
                tree.parent(zero, self.parent_node)

            zero.offsetParentMatrix.connect(mtx_plug)
            mtx_plug = ctrl.worldMatrix[0]

            transform.set_matrix(zero, match.sample())

            self.out_local_mtx[i].connect(ctrl.matrix)
            self.out_world_mtx[i].connect(ctrl.worldMatrix[0])

        for ctrl_plug, out_plug in self._custom_plugs:
            out_plug.connect(ctrl_plug)

        if self.offset_system:
            self.offset_system.build()

    def tpose(self):

        if self.offset_system:
            self.offset_system.build()

        for c in self.controls:
            transform.reset_matrix(c, world_space=False)


def build_control(ctrl: Node, zero: Node, component_name: str):
    ctrl.create("transform")
    zero.create("transform")

    tree.parent(ctrl, zero)
    tags.add_tag(ctrl, control.CONTROL_TAG)
    tags.add_component_tag(ctrl, component_name)

    ctrl.resolve_deferred()


def add_shape(ctrl: Node, default_shape: shape.ShapeData):
    """
    Adds a shape to the control
    :return:
    """
    default_data = dataclasses.asdict(default_shape)
    control.add_shape_from_dict(ctrl, default_data)


def add_attribute(component: Component, ctrl_node: Node, name: str, **kwargs) -> Plug:
    out_plug = component.register_output(name, **kwargs)
    ctrl_plug = ctrl_node.add_attribute_deferred(name, **kwargs)
    component._custom_plugs.append((ctrl_plug, out_plug))
    return out_plug


def add_seperator(ctrl_node: Node, label: str):
    ctrl_node.add_attribute_deferred(
        name=f"sep_{len(ctrl_node._deferred_attributes)}",
        nn=" ",
        at="enum",
        en=label,
        k=True,
    )


def connect_visibility_plug(ctrl: Node, plug: Plug):
    shp = tree.get_shape(ctrl)

    if not shp:
        return

    shp.visibility.connect(plug)
