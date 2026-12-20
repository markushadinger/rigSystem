from typing import Sequence

from maya.api.OpenMaya import MVector

from src.architecture import builder
# from src.assembly.basic.fk_chain import FkChain
from src.components import control, ik
from src.components.footRoll import FootRoll
from src.components.group import Group
from src.components.line import Line
from src.components.mathFloat import OneMinus, Max
from src.components.matricesMult import MatricesMult, MatrixMult
from src.components.matricesSwitch import MatricesSwitch
from src.components.offset_systems.tPoseOffset import FkTPoseOffset, IkTPoseOffset
from src.components.offset_systems.poleVectorOffsetSystem import PoleVectorOffsetSystem
from src.components.piston import Piston
from src.components.spaceSwitch import SpaceSwitch, SpaceSwitchData
from src.lib import constants
from src.lib.naming import Name
from src.lib.nodes import Node
from src.lib.sampler import Sampler
from src.rig.controls import shape
from src.lib.constants import MATRIX


class BipedLeg(builder.Builder):
    INDICES = ["leg", "knee", "ankle", "ball", "toe"]

    def __init__(
            self,
            name: Name,
            sampler: Sequence[Sampler],
            upper_sampler: Sequence[Sampler],
            lower_sampler: Sequence[Sampler],
            bank_in_sampler: Sampler,
            bank_out_sampler: Sampler,
            ball_twist_sampler: Sampler,
            heel_sampler: Sampler,
            tip_sampler: Sampler,
            t_pose_sampler: Sampler,
            fk_spsw_data: SpaceSwitchData,
            ik_spsw_data: SpaceSwitchData,
    ):
        super().__init__(name)

        self.color = shape.SIDE_COLOR[self.name.side]
        self.ik_shape = shape.ShapeData(
            points=shape.scale(shape.CUBE, 5),
            color=self.color,
            degree=1
        )

        self.pole_shape = shape.ShapeData(
            points=shape.rotate(shape.scale(shape.translate(shape.PYRAMID, [0, -1, 0]), [2, 2, 2]), [-90, 0, 0]),
            color=self.color,
            degree=1
        )

        self.switch_shape = shape.ShapeData(
            points=shape.translate(shape.scale(shape.DROPLET, [3, 3, 3]), [0, 0, -10]),
            color=self.color,
            degree=1)

        self.fk_shape = shape.ShapeData(
            points=shape.rotate(shape.scale(shape.CIRCLE, 10), [0, 0, 90]),
            color=self.color,
            degree=1)

        self.group = Group(self.name)
        self.control_node = self.group.add_sub_node("control")
        self.logic_node = self.group.add_sub_node("logic")
        self.add_module(self.group)

        self.in_localize = self.group.register_input("in_localize", **MATRIX)
        self.in_parent = self.group.register_input("in_parent", **MATRIX)
        self.out_mtxs = self.group.register_output("out_mtx", **MATRIX, multi=True)
        self.out_upper_mtxs = self.group.register_output("out_upper_mtx", **MATRIX, multi=True)
        self.out_lower_mtxs = self.group.register_output("out_lower_mtx", **MATRIX, multi=True)
        self.out_ws_mtxs = self.group.register_output("out_ws_mtx", **MATRIX, multi=True)

        self.switch = control.Control(self.name(extra="switch"))
        self.switch.parent_node = self.control_node
        self.switch.default_shape = self.switch_shape
        self.switch.remove_attribute(*constants.ATTR_TRF)
        self.fk_ik_attr = self.switch.add_attribute("fk_ik", at="short", min=0, max=1, k=True, dv=1)
        self.show_fk = self.switch.add_attribute("show_fk", at="bool", k=False, dv=0)
        self.show_ik = self.switch.add_attribute("show_ik", at="bool", k=False, dv=0)
        self.add_module(self.switch)

        self.fk_vis_invert = OneMinus(self.name(extra="fkVisInvert"))
        self.fk_vis_invert.in_flt.connect_deferred(self.fk_ik_attr)
        self.add_module(self.fk_vis_invert)

        self.fk_vis = Max(self.name(extra="fkVis"))
        self.fk_vis.in_flt[0].connect_deferred(self.fk_vis_invert.out_flt)
        self.fk_vis.in_flt[1].connect_deferred(self.show_fk)
        self.add_module(self.fk_vis)

        self.ik_vis = Max(self.name(extra="ikVis"))
        self.ik_vis.in_flt[0].connect_deferred(self.fk_ik_attr)
        self.ik_vis.in_flt[1].connect_deferred(self.show_ik)
        self.add_module(self.ik_vis)

        self.fk_spsw = SpaceSwitch(self.name(extra="fkSpSw"), sampler[0])
        self.fk_spsw.in_parent_mtx.connect_deferred(self.in_parent)
        self.fk_spsw.rotation = True
        self.fk_spsw.data = fk_spsw_data
        self.add_module(self.fk_spsw)

        # --- fk

        self.fk = control.FkControls(self.name(extra="fk"), self.INDICES, sampler)
        self.fk.in_parent_mtx.connect_deferred(self.fk_spsw.out_mtx)
        self.fk.in_visibility.connect_deferred(self.fk_vis.out_flt)
        self.fk.parent_node = self.control_node
        self.fk.default_shape = self.fk_shape
        self.fk.tip_has_shape = False
        self.fk.offset_system = FkTPoseOffset(
            controls=self.fk.controls,
            zeros=self.fk.zeros,
            sampler=sampler[:-2],  # ignore the ball
            world_sampler=t_pose_sampler,
        )
        self.add_module(self.fk)

        self.fk_spsw_attr = self.fk.add_attribute(0, **fk_spsw_data.attribute_kwargs())
        self.fk_spsw.in_switch_int.connect_deferred(self.fk_spsw_attr)

        # --- ik
        self.ik_spsw = SpaceSwitch(self.name(extra="ikSpSw"), sampler[2])
        self.ik_spsw.in_parent_mtx.connect_deferred(self.in_parent)
        self.ik_spsw.rotation = True
        self.ik_spsw.translation = True
        self.ik_spsw.data = ik_spsw_data
        self.add_module(self.ik_spsw)

        self.ik_handle = control.Control(self.name(extra="ik"))
        self.ik_handle.sampler = sampler[2]
        self.ik_handle.offset_system = IkTPoseOffset(
            control=self.ik_handle.control,
            zero=self.ik_handle.zero,
            sampler=sampler[:3],
            t_pose_vector=MVector(0, -1, 0),
            flip_aim=True,
            aim_axis="x",
            up_axis="y",
            world_aim_axis="y",
            world_up_axis="z",
            world_up_vector=MVector(0, 0, 1),
        )
        self.ik_handle.in_parent_mtx.connect_deferred(self.ik_spsw.out_mtx)
        self.ik_handle.in_visibility.connect_deferred(self.ik_vis.out_flt)
        self.ik_handle.parent_node = self.control_node
        self.ik_handle.default_shape = self.ik_shape
        self.ik_spsw_attr = self.ik_handle.add_attribute(**ik_spsw_data.attribute_kwargs())
        self.ik_handle.add_seperator("Stretch")
        self.upper_stretch = self.ik_handle.add_attribute("upperStretch", at="float", k=True, dv=1, min=0.01)
        self.lower_stretch = self.ik_handle.add_attribute("lowerStretch", at="float", k=True, dv=1, min=0.01)
        self.ik_handle.add_seperator("Roll")
        self.roll_attr = self.ik_handle.add_attribute("roll", at="float", k=True)
        self.bank_attr = self.ik_handle.add_attribute("bank", at="float", k=True)
        self.ik_handle.add_seperator("Twist")
        self.heel_twist = self.ik_handle.add_attribute("heelTwist", at="float", k=True)
        self.ball_twist = self.ik_handle.add_attribute("ballTwist", at="float", k=True)
        self.toe_twist = self.ik_handle.add_attribute("toeTwist", at="float", k=True)
        self.ball_roll_compensate = self.ik_handle.add_attribute("ballRollCompensate", at="float", k=False, dv=5)
        self.tip_start_rise = self.ik_handle.add_attribute("tipStartRise", at="float", k=False, dv=30)
        self.tip_end_rise = self.ik_handle.add_attribute("tipEndRise", at="float", k=False, dv=60)
        self.soft_radius = self.ik_handle.add_attribute("softRadius", at="float", k=False, dv=0.4)
        self.add_module(self.ik_handle)

        self.ik_spsw.in_switch_int.connect_deferred(self.ik_spsw_attr)

        self.foot_roll = FootRoll(
            self.name(extra="roll"),
            foot_sampler=sampler[2:],
            bank_in_sampler=bank_in_sampler,
            bank_out_sampler=bank_out_sampler,
            ball_twist_sampler=ball_twist_sampler,
            heel_sampler=heel_sampler,
            tip_sampler=tip_sampler
        )
        self.foot_roll.parent_node = self.logic_node
        self.foot_roll.in_roll_flt.connect_deferred(self.roll_attr)
        self.foot_roll.in_parent_mtx.connect_deferred(self.ik_handle.out_world_mtx)
        self.foot_roll.in_bank_flt.connect_deferred(self.bank_attr)
        self.foot_roll.in_ball_roll_compensate.connect_deferred(self.ball_roll_compensate)
        self.foot_roll.in_tip_start_rise.connect_deferred(self.tip_start_rise)
        self.foot_roll.in_tip_end_rise.connect_deferred(self.tip_end_rise)
        self.foot_roll.in_heel_twist.connect_deferred(self.heel_twist)
        self.foot_roll.in_ball_twist.connect_deferred(self.ball_twist)
        self.foot_roll.in_toe_twist.connect_deferred(self.toe_twist)
        self.add_module(self.foot_roll)

        pole_spsw_data = SpaceSwitchData()
        pole_spsw_data.targets = [("ankle", self.ik_handle.out_world_mtx), *ik_spsw_data.targets]
        pole_spsw_data.default = ik_spsw_data.default

        self.pole_spsw = SpaceSwitch(self.name(extra="poleSpSw"), sampler[1])
        self.pole_spsw.in_parent_mtx.connect_deferred(self.in_parent)
        self.pole_spsw.data = pole_spsw_data
        self.pole_spsw.rotation = True
        self.pole_spsw.translation = True
        self.add_module(self.pole_spsw)

        self.ik_pole = control.Control(self.name(extra="ik", index="pole"))
        self.ik_pole.in_parent_mtx.connect_deferred(self.pole_spsw.out_mtx)
        self.ik_pole.in_visibility.connect_deferred(self.ik_vis.out_flt)
        self.ik_pole.parent_node = self.control_node
        self.ik_pole.sampler = sampler[1]
        self.ik_pole.offset_system = PoleVectorOffsetSystem(
            zero=self.ik_pole.zero,
            control=self.ik_pole.control,
            start=sampler[0],
            pole=sampler[1],
            end=sampler[2],
            distance=20,
            t_pose_match_axis="x"
        )
        self.ik_pole.orient_to_world = True
        self.ik_pole.default_shape = self.pole_shape
        self.pole_spsw_attr = self.ik_pole.add_attribute(**pole_spsw_data.attribute_kwargs())
        self.ik_pole.remove_attribute(*constants.ATTR_R, *constants.ATTR_S)
        self.add_module(self.ik_pole)

        self.pole_spsw.in_switch_int.connect_deferred(self.pole_spsw_attr)

        ik_stretch = ik.Stretch(self.name(extra="ikStretch"), sampler[:3])
        ik_stretch.in_start_mtx.connect_deferred(self.in_parent)
        ik_stretch.in_inv_scale_mtx.connect_deferred(self.in_localize)
        ik_stretch.in_end_mtx.connect_deferred(self.foot_roll.out_mtxs[0])
        ik_stretch.in_custom_stretch[0].connect_deferred(self.upper_stretch)
        ik_stretch.in_custom_stretch[1].connect_deferred(self.lower_stretch)
        ik_stretch.in_soft_radius.connect_deferred(self.soft_radius)
        self.ik_stretch = self.add_module(ik_stretch)

        self.ik = ik.IK(self.name(extra="ik"), sampler[:3])
        self.ik.in_stretch_flt.connect_deferred(ik_stretch.out_length_flts)
        self.ik.in_pole_mtx.connect_deferred(self.ik_pole.out_world_mtx)
        self.ik.in_driver_mtx.connect_deferred(self.foot_roll.out_mtxs[0])
        self.ik.in_parent_mtx.connect_deferred(self.in_parent)
        self.ik.parent_node = self.logic_node
        self.add_module(self.ik)

        self.ik_line = Line(self.name(extra="ikLine"))
        self.ik_line.parent_node = self.control_node
        self.ik_line.in_a_mtx.connect_deferred(self.ik_pole.out_world_mtx)
        self.ik_line.in_b_mtx.connect_deferred(self.ik.out_mtx[1])
        self.ik_line.in_visibility.connect_deferred(self.ik_vis.out_flt)
        self.add_module(self.ik_line)

        self.blend = MatricesSwitch(self.name(extra="blend"))
        self.blend.in_a_mtxs.connect_deferred(self.fk.out_world_mtx)
        self.blend.in_b_mtxs[0].connect_deferred(self.ik.out_mtx[0])
        self.blend.in_b_mtxs[1].connect_deferred(self.ik.out_mtx[1])
        self.blend.in_b_mtxs[2].connect_deferred(self.foot_roll.out_mtxs[0])
        self.blend.in_b_mtxs[3].connect_deferred(self.foot_roll.out_mtxs[1])
        self.blend.in_b_mtxs[4].connect_deferred(self.foot_roll.out_mtxs[2])
        self.blend.in_switch_bool.connect_deferred(self.fk_ik_attr)
        self.add_module(self.blend)

        self.switch.in_parent_mtx.connect_deferred(self.blend.out_mtxs[2])

        self.localize_joints = MatricesMult(self.name(extra="local"))
        self.localize_joints.in_a_mtx.connect_deferred(self.blend.out_mtxs)
        self.localize_joints.in_b_mtx.connect_deferred(self.in_localize)
        self.add_module(self.localize_joints)

        self.localize_parent = MatrixMult(self.name(extra="localParent"))
        self.localize_parent.in_mtx[0].connect_deferred(self.in_parent)
        self.localize_parent.in_mtx[1].connect_deferred(self.in_localize)
        self.add_module(self.localize_parent)

        # --------- twist
        upper_twist = Piston(self.name(extra="upperTwist"), sampler[0], sampler[1])
        upper_twist.input_a.connect_deferred(self.localize_parent.out_mtx)
        upper_twist.input_b.connect_deferred(self.localize_joints.out_mtx[1])
        self.upper_twist = self.add_module(upper_twist)

        lower_twist = Piston(self.name(extra="lowerTwist"), sampler[1], sampler[2])
        lower_twist.input_a.connect_deferred(self.localize_joints.out_mtx[1])
        lower_twist.input_b.connect_deferred(self.localize_joints.out_mtx[2])
        self.lower_twist = self.add_module(lower_twist)

        # --- output
        for i in range(len(upper_sampler)):
            self.out_upper_mtxs[i].connect_deferred(upper_twist.output_mtxs[i])

        for i in range(len(lower_sampler)):
            self.out_lower_mtxs[i].connect_deferred(lower_twist.output_mtxs[i])

        for i in range(len(sampler)):
            self.out_mtxs[i].connect_deferred(self.localize_joints.out_mtx[i])
            self.out_ws_mtxs[i].connect_deferred(self.blend.out_mtxs[i])

    @property
    def parent_node(self) -> Node | None:
        return self.group.parent

    @parent_node.setter
    def parent_node(self, node: Node) -> None:
        self.group.parent = node
