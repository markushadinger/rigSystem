from typing import Sequence

from maya.api.OpenMaya import MVector

from src.architecture import builder
from src.components import control, ik
from src.components.group import Group
from src.components.line import Line
from src.components.mathFloat import OneMinus, Max
from src.components.matricesMult import MatricesMult, OffsetMatrixMult
from src.components.matricesSwitch import MatricesSwitch
from src.components.offset_systems.ikTPoseOffset import IkTPoseOffset, FkTPoseOffset
from src.components.offset_systems.poleVectorOffsetSystem import PoleVectorOffsetSystem
from src.components.piston import Piston
from src.components.spaceSwitch import SpaceSwitch, SpaceSwitchData

from src.lib import constants
from src.lib.naming import Name
from src.lib.sampler import MatrixSampler
from src.rig.controls import shape
from src.rig.module.deferred_plug import MATRIX


class BipedArm(builder.Builder):
    INDICES = ["shoulder", "elbow", "wrist"]

    def __init__(
            self,
            name: Name,
            sampler: Sequence[MatrixSampler],
            upper_sampler: Sequence[MatrixSampler],
            lower_sampler: Sequence[MatrixSampler],
            fk_space_switch_data: SpaceSwitchData,
            ik_space_switch_data: SpaceSwitchData,
    ):
        super().__init__(name)

        self.color = shape.SIDE_COLOR[self.name.side]
        self.ik_shape = shape.ShapeData(
            points=shape.scale(shape.CUBE, 5),
            color=self.color,
            degree=1)

        self.switch_shape = shape.ShapeData(
            points=shape.translate(shape.scale(shape.DROPLET, [3, 3, -3]), [0, 0, 10]),
            color=self.color,
            degree=1)

        self.fk_shape = shape.ShapeData(
            points=shape.rotate(shape.scale(shape.CIRCLE, 10), [0, 0, 90]),
            color=self.color,
            degree=1)

        self.pole_shape = shape.ShapeData(
            points=shape.rotate(shape.scale(shape.translate(shape.PYRAMID, [0, -1, 0]), [2, 2, 2]), [90, 0, 0]),
            color=self.color,
            degree=1
        )

        self.group = Group(self.name)
        self.control_node = self.group.add_sub_node("control")
        self.logic_node = self.group.add_sub_node("logic")
        self.add_module(self.group)

        self.in_global = self.group.register_input("in_global", **MATRIX)
        self.in_localize = self.group.register_input("in_localize", **MATRIX)
        self.in_parent = self.group.register_input("in_parent", **MATRIX)
        self.in_local_parent = self.group.register_input("in_local_parent", **MATRIX)
        self.out_mtxs = self.group.register_output("out_mtx", **MATRIX, multi=True)
        self.out_upper_mtxs = self.group.register_output("out_upper_mtx", **MATRIX, multi=True)
        self.out_lower_mtxs = self.group.register_output("out_lower_mtx", **MATRIX, multi=True)
        self.out_ws_mtxs = self.group.register_output("out_ws_mtx", **MATRIX, multi=True)

        self.switch = control.Control(self.name.replace(extra="switch"))
        self.switch.parent_node = self.control_node
        self.switch.default_shape = self.switch_shape
        self.switch.remove_attribute(*constants.ATTR_TRF)
        self.fk_ik_attr = self.switch.add_attribute("fk_ik", at="short", min=0, max=1, k=True, dv=0)
        self.show_fk = self.switch.add_attribute("show_fk", at="bool", k=False, dv=0)
        self.show_ik = self.switch.add_attribute("show_ik", at="bool", k=False, dv=0)
        self.add_module(self.switch)

        self.fk_vis_invert = OneMinus(self.name.replace(extra="fkVisInvert"))
        self.fk_vis_invert.in_flt.connect_deferred(self.fk_ik_attr)
        self.add_module(self.fk_vis_invert)

        self.fk_vis = Max(self.name.replace(extra="fkVis"))
        self.fk_vis.in_flt[0].connect_deferred(self.fk_vis_invert.out_flt)
        self.fk_vis.in_flt[1].connect_deferred(self.show_fk)
        self.add_module(self.fk_vis)

        self.ik_vis = Max(self.name.replace(extra="ikVis"))
        self.ik_vis.in_flt[0].connect_deferred(self.fk_ik_attr)
        self.ik_vis.in_flt[1].connect_deferred(self.show_ik)
        self.add_module(self.ik_vis)

        # --- normalized_input
        self.mmlt = OffsetMatrixMult(self.name.replace(extra="offsetParent"), sampler[0])
        self.mmlt.in_mtx.connect_deferred(self.in_parent)
        self.add_module(self.mmlt)

        # ------- fk
        self.fk_spsw = SpaceSwitch(self.name.replace(extra="fkSpSw"), sampler[0])
        self.fk_spsw.in_parent_mtx.connect_deferred(self.mmlt.out_mtx)
        self.fk_spsw.data = fk_space_switch_data
        self.fk_spsw.rotation = True
        self.add_module(self.fk_spsw)

        self.fk = control.FkControls(self.name.replace(extra="fk"), self.INDICES, sampler)
        self.fk.in_parent_mtx.connect_deferred(self.fk_spsw.out_mtx)
        self.fk.in_visibility.connect_deferred(self.fk_vis.out_flt)
        self.fk.default_shape = self.fk_shape
        self.fk.parent_node = self.control_node
        self.fk.offset_system = FkTPoseOffset(
            controls=self.fk.controls,
            zeros=self.fk.zeros,
            sampler=sampler,
            aim_axis="x",
            up_axis="y",
            world_aim_vector=MVector(1, 0, 0),
            world_up_vector=MVector(0, 0, -1),
            flip_aim=name.side == "r"
        )
        self.add_module(self.fk)

        self.fk_spsw_attr = self.fk.add_attribute(0, **fk_space_switch_data.attribute_kwargs())
        self.fk_spsw.in_switch_int.connect_deferred(self.fk_spsw_attr)

        # ---------- ik
        self.ik_spsw = SpaceSwitch(self.name.replace(extra="ikSpSw"), sampler[-1])
        self.ik_spsw.in_parent_mtx.connect_deferred(self.mmlt.out_mtx)
        self.ik_spsw.data = fk_space_switch_data
        self.ik_spsw.rotation = True
        self.ik_spsw.translation = True

        self.add_module(self.ik_spsw)

        self.ik_handle = control.Control(self.name.replace(extra="ik", index=self.INDICES[-1]))
        self.ik_handle.sampler = sampler[-1]
        self.ik_handle.in_parent_mtx.connect_deferred(self.ik_spsw.out_mtx)
        self.ik_handle.in_visibility.connect_deferred(self.ik_vis.out_flt)
        self.ik_handle.parent_node = self.control_node
        self.ik_handle.default_shape = self.ik_shape
        # self.ik_handle.match_output_to_sampler = True
        # attributes
        self.ik_spsw_attr = self.ik_handle.add_attribute(**fk_space_switch_data.attribute_kwargs())
        self.ik_handle.add_seperator("Stretch")
        self.upper_stretch = self.ik_handle.add_attribute("upperStretch", at="float", k=True, dv=1, min=0.01)
        self.lower_stretch = self.ik_handle.add_attribute("lowerStretch", at="float", k=True, dv=1, min=0.01)
        self.soft_radius = self.ik_handle.add_attribute("softRadius", at="float", k=False, dv=0.4)
        self.add_module(self.ik_handle)

        ik_offset = IkTPoseOffset(
            control=self.ik_handle.control,
            zero=self.ik_handle.zero,
            sampler=sampler,
            t_pose_vector=MVector(1, 0, 0) if self.name.side == "l" else MVector(-1, 0, 0),
            flip_aim=self.name.side == "r",
            aim_axis="x",
            up_axis="z"
        )
        self.ik_handle.set_offset_system(ik_offset)

        self.ik_spsw.in_switch_int.connect_deferred(self.ik_spsw_attr)

        self.ik_handle_offset = OffsetMatrixMult(self.name.replace(extra="ikHandleOffset"), sampler[-1])
        self.ik_handle_offset.in_mtx.connect_deferred(self.ik_handle.out_world_mtx)
        self.add_module(self.ik_handle_offset)

        # --- pole
        pole_spsw_data = SpaceSwitchData()
        pole_spsw_data.targets = [("wrist", self.ik_handle_offset.out_mtx), *fk_space_switch_data.targets]

        self.pole_spsw = SpaceSwitch(self.name.replace(extra="poleSpSw"), sampler[1])
        self.pole_spsw.in_parent_mtx.connect_deferred(self.mmlt.out_mtx)
        self.pole_spsw.data = pole_spsw_data
        self.pole_spsw.rotation = True
        self.pole_spsw.translation = True
        self.add_module(self.pole_spsw)

        self.ik_pole = control.Control(self.name.replace(extra="ik", index="pole"))
        self.ik_pole.sampler = sampler[1]
        self.ik_pole.parent_node = self.control_node
        self.ik_pole.in_visibility.connect_deferred(self.ik_vis.out_flt)
        self.ik_pole.in_parent_mtx.connect_deferred(self.pole_spsw.out_mtx)
        self.ik_pole.orient_to_world = True
        self.ik_pole.default_shape = self.pole_shape
        self.ik_pole.remove_attribute(*constants.ATTR_R, *constants.ATTR_S)
        self.pole_spsw_attr = self.ik_pole.add_attribute(**pole_spsw_data.attribute_kwargs())
        self.add_module(self.ik_pole)

        # pole offset
        self.pole_offset = PoleVectorOffsetSystem(
            zero=self.ik_pole.zero,
            control=self.ik_pole.control,
            start=sampler[0],
            pole=sampler[1],
            end=sampler[2],
            distance=10,
            t_pose_match_axis="y"
        )
        self.ik_pole.set_offset_system(self.pole_offset)

        self.pole_spsw.in_switch_int.connect_deferred(self.pole_spsw_attr)

        ik_stretch = ik.Stretch(self.name.replace(extra="ikStretch"), sampler)
        ik_stretch.in_start_mtx.connect_deferred(self.mmlt.out_mtx)
        ik_stretch.in_inv_scale_mtx.connect_deferred(self.in_localize)
        ik_stretch.in_end_mtx.connect_deferred(self.ik_handle_offset.out_mtx)
        ik_stretch.in_custom_stretch[0].connect_deferred(self.upper_stretch)
        ik_stretch.in_custom_stretch[1].connect_deferred(self.lower_stretch)
        ik_stretch.in_soft_radius.connect_deferred(self.soft_radius)
        self.ik_stretch = self.add_module(ik_stretch)

        self.ik = ik.IK(self.name.replace(extra="ik"), sampler)
        self.ik.in_pole_mtx.connect_deferred(self.ik_pole.out_world_mtx)
        self.ik.in_stretch_flt.connect_deferred(ik_stretch.out_length_flts)
        self.ik.in_driver_mtx.connect_deferred(self.ik_handle_offset.out_mtx)
        self.ik.in_parent_mtx.connect_deferred(self.mmlt.out_mtx)
        self.ik.parent_node = self.logic_node
        self.add_module(self.ik)

        self.ik_line = Line(self.name.replace(extra="ikLine"))
        self.ik_line.in_visibility.connect_deferred(self.ik_vis.out_flt)
        self.ik_line.in_a_mtx.connect_deferred(self.ik_pole.out_world_mtx)
        self.ik_line.in_b_mtx.connect_deferred(self.ik.out_mtx[1])
        self.ik_line.parent_node = self.control_node
        self.add_module(self.ik_line)

        # ------ blend
        self.blend = MatricesSwitch(self.name.replace(extra="blend"))
        self.blend.in_a_mtxs.connect_deferred(self.fk.out_world_mtx)
        self.blend.in_b_mtxs[0].connect_deferred(self.ik.out_mtx[0])
        self.blend.in_b_mtxs[1].connect_deferred(self.ik.out_mtx[1])
        self.blend.in_b_mtxs[2].connect_deferred(self.ik_handle_offset.out_mtx)
        self.blend.in_switch_bool.connect_deferred(self.fk_ik_attr)
        self.add_module(self.blend)

        self.switch.in_parent_mtx.connect_deferred(self.blend.out_mtxs[2])

        self.localize_joints = MatricesMult(self.name.replace(extra="local"))
        self.localize_joints.in_a_mtx.connect_deferred(self.blend.out_mtxs)
        self.localize_joints.in_b_mtx.connect_deferred(self.in_localize)
        self.add_module(self.localize_joints)

        self.localize_parent = MatricesMult(self.name.replace(extra="localParent"), a_is_multi=False)
        self.localize_parent.in_a_mtx.connect_deferred(self.mmlt.out_mtx)
        self.localize_parent.in_b_mtx.connect_deferred(self.in_localize)
        self.add_module(self.localize_parent)

        # --------- twist
        upper_twist = Piston(self.name.replace(extra="upperTwist"))
        upper_twist.input_a.connect_deferred(self.localize_parent.out_mtx)
        upper_twist.input_b.connect_deferred(self.localize_joints.out_mtx[1])
        self.upper_twist = self.add_module(upper_twist)

        lower_twist = Piston(self.name.replace(extra="lowerTwist"))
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
    def parent_node(self):
        return self.group.parent

    @parent_node.setter
    def parent_node(self, value):
        self.group.parent = value
