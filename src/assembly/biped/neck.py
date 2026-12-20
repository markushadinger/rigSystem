from typing import Sequence

from src.architecture import builder
from src.components import control
from src.components.group import Group
from src.components.matricesMult import MatricesMult
from src.components.matrixBlend import MatrixBlend
from src.components.offset_systems.tPoseOffset import MatchOrientationOffset
from src.components.piston import Piston
from src.components.ribbon import RibbonSkin, TransformUvSampler
from src.components.spaceSwitch import SpaceSwitch, SpaceSwitchData
from src.lib.naming import Name
from src.lib.nodes import Node
from src.lib.sampler import Sampler
from src.rig.controls import shape
from src.lib.constants import MATRIX


class BipedNeck(builder.Builder):
    INDICES = ["0", "end"]

    def __init__(
            self,
            name: Name,
            sampler: Sequence[Sampler],
            twist_sampler: Sequence[Sampler],
            space_switch_data: SpaceSwitchData,
            tpose_sampler: Sampler
    ):
        super().__init__(name)

        self.group = Group(self.name)
        self.control_node = self.group.add_sub_node("control")
        self.logic_node = self.group.add_sub_node("logic")
        self.add_module(self.group)

        # --- io
        self.in_localize = self.group.register_input("in_localize", **MATRIX)
        self.in_parent = self.group.register_input("in_parent", **MATRIX)
        self.in_target_mtxs = self.group.register_input("in_target", **MATRIX, multi=True)
        self.out_twist_mtxs = self.group.register_output("out_twist_mtx", **MATRIX, multi=True)
        self.out_head_mtx = self.group.register_output("out_head", **MATRIX)
        self.out_neck_ctrl_mtx = self.group.register_output("out_neck_ctrl_mtx", **MATRIX)
        self.out_head_ctrl_mtx = self.group.register_output("out_head_ctrl_mtx", **MATRIX)

        # ---- shapes
        self.neck_shape = shape.ShapeData(
            points=shape.translate(shape.rotate(shape.scale(shape.CIRCLE, 12), [0, 0, 0]), [0, 5, 0]),
            color=shape.SIDE_COLOR[self.name.side],
            degree=1)

        self.head_shape = shape.ShapeData(
            points=shape.translate(shape.rotate(shape.scale(shape.CUBE, 10), [0, 0, 0]), [0, 5, 0]),
            color=shape.SIDE_COLOR[self.name.side],
            degree=1)

        # ---- logic
        self.neck_spsw = SpaceSwitch(self.name(extra=f"startSpsw"), sampler[0])
        self.neck_spsw.data = space_switch_data
        self.neck_spsw.in_parent_mtx.connect_deferred(self.in_parent)
        self.neck_spsw.rotation = True
        self.add_module(self.neck_spsw)

        self.neck_ctrl = control.Control(self.name(extra=self.INDICES[0]))
        self.neck_ctrl.sampler = sampler[0]
        self.neck_ctrl.in_parent_mtx.connect_deferred(self.neck_spsw.out_mtx)
        self.neck_ctrl.parent_node = self.control_node
        self.neck_ctrl.default_shape = self.neck_shape
        self.neck_ctrl.offset_system = MatchOrientationOffset(
            control=self.neck_ctrl.control,
            zero=self.neck_ctrl.zero,
            sampler=sampler[0],
            orientation_sampler=tpose_sampler,
            aim_axis="x",
            up_axis="y",
            orientation_aim_axis="x",
            orientation_up_axis="y"
        )
        neck_spsw_plug = self.neck_ctrl.add_attribute(**space_switch_data.attribute_kwargs())
        self.add_module(self.neck_ctrl)

        self.neck_spsw.in_switch_int.connect_deferred(neck_spsw_plug)

        # ----- head
        head_spsw_data = SpaceSwitchData()
        head_spsw_data.targets = [("neck", self.neck_ctrl.out_world_mtx), *space_switch_data.targets]
        head_spsw_data.default = space_switch_data.default

        self.head_spsw = SpaceSwitch(self.name(extra=f"endSpsw"), sampler[-1])
        self.head_spsw.in_parent_mtx.connect_deferred(self.neck_ctrl.out_world_mtx)
        self.head_spsw.data = head_spsw_data
        self.head_spsw.rotation = True
        self.add_module(self.head_spsw)

        self.head_ctrl = control.Control(self.name(extra=self.INDICES[-1]))
        self.head_ctrl.orient_to_world = True
        self.head_ctrl.sampler = sampler[-1]
        self.head_ctrl.parent_node = self.control_node
        self.head_ctrl.in_parent_mtx.connect_deferred(self.head_spsw.out_mtx)
        self.head_ctrl.default_shape = self.head_shape
        head_spsw_plug = self.head_ctrl.add_attribute(**head_spsw_data.attribute_kwargs())
        follow_plug = self.head_ctrl.add_attribute("neck_follow", at="float", k=True, dv=0.2, min=0, max=1)
        self.add_module(self.head_ctrl)

        self.head_spsw.in_switch_int.connect_deferred(head_spsw_plug)

        self.localize_joints = MatricesMult(self.name(extra="local"), b_is_multi=False)
        self.localize_joints.in_a_mtx.connect_deferred(
            self.in_parent, self.neck_ctrl.out_world_mtx, self.head_ctrl.out_world_mtx)
        self.localize_joints.in_b_mtx.connect_deferred(self.in_localize)
        self.add_module(self.localize_joints)

        # twist
        self.twist = Piston(self.name(extra="twist"), sampler[0], sampler[-1])
        self.twist.sample_count = 2
        self.twist.aim_axis = "y"
        self.twist.up_axis = "x"
        self.twist.end_up_axis = "x"
        self.twist.start_up_axis = "x"
        self.twist.input_a.connect_deferred(self.localize_joints.out_mtx[0])
        self.twist.input_b.connect_deferred(self.localize_joints.out_mtx[2])
        self.twist.input_a_up.connect_deferred(self.in_parent)
        self.add_module(self.twist)

        self.head_blend = MatrixBlend(self.name(extra="headBlend"))
        self.head_blend.in_a.connect_deferred(self.twist.output_mtxs[self.twist.sample_count - 1])
        self.head_blend.in_b.connect_deferred(self.localize_joints.out_mtx[2])
        self.head_blend.in_blend_rotate.connect_deferred(follow_plug)
        self.head_blend.sampler = sampler[-1]
        self.add_module(self.head_blend)

        self.ribbon = RibbonSkin(self.name(extra="ribbon"), TransformUvSampler(twist_sampler))
        self.ribbon.in_mtxs[0].connect_deferred(self.twist.output_mtxs[0])
        self.ribbon.in_mtxs[1].connect_deferred(self.head_blend.out)
        self.ribbon.parent_node = self.logic_node
        self.ribbon.u_knot_count = 5
        self.ribbon.degree = 2
        self.add_module(self.ribbon)

        # --- outputs
        self.out_head_mtx.connect_deferred(self.localize_joints.out_mtx[2])
        self.out_neck_ctrl_mtx.connect_deferred(self.neck_ctrl.out_world_mtx)
        self.out_head_ctrl_mtx.connect_deferred(self.head_ctrl.out_world_mtx)

        for i in range(len(twist_sampler)):
            self.out_twist_mtxs[i].connect_deferred(self.ribbon.out_mtxs[i])

    @property
    def parent_node(self) -> Node | None:
        return self.group.parent

    @parent_node.setter
    def parent_node(self, parent: Node):
        self.group.parent = parent
