from collections.abc import Sequence

from src.architecture import builder
from src.components.control import FkControls
from src.components.group import Group
from src.components.matricesMult import MatricesMult
from src.components.offset_systems.tPoseOffset import FkTPoseOffset
from src.components.ribbon import Ribbon, TransformUvSampler
from src.lib.naming import Name
from src.lib.nodes import Node
from src.lib.sampler import Sampler
from src.rig.controls import shape


class BipedSpine(builder.Builder):

    def __init__(
            self,
            name: Name,
            spine_indices: Sequence[str],
            hip_indices: Sequence[str],
            spine_sampler: Sequence[Sampler],
            hip_sampler: Sequence[Sampler],
            spine_t_pose_sampler: Sampler
    ):
        super().__init__(name)

        self.group = Group(self.name)
        self.control_node = self.group.add_sub_node("control")
        self.logic_node = self.group.add_sub_node("logic")
        self.add_module(self.group)

        # ----- io
        self.in_localize = self.group.register_input("in_localize", dt="matrix")
        self.in_parent = self.group.register_input("in_parent", dt="matrix")

        self.out_control_start_mtx = self.group.register_output("out_start", dt="matrix")
        self.out_control_end_mtx = self.group.register_output("out_end", dt="matrix")
        self.out_local_start_mtx = self.group.register_output("out_local_start", dt="matrix")
        self.out_local_end_mtx = self.group.register_output("out_local_end", dt="matrix")
        self.out_local_mtxs = self.group.register_output("out_local_mtxs", dt="matrix", multi=True)

        # ----- settings
        self.color = shape.SIDE_COLOR[self.name.side]
        self.spine_shape = shape.ShapeData(points=shape.scale(shape.CIRCLE, 20), color=self.color, degree=1)
        self.hip_shape = shape.ShapeData(points=shape.scale(shape.CIRCLE, 20), color=shape.COLOR_GREEN, degree=1)

        self.color = shape.SIDE_COLOR[self.name.side]
        self.ik_shape = shape.ShapeData(points=shape.scale(shape.CUBE, 5), color=self.color, degree=1)

        self.spine_fk = FkControls(self.name(extra="spine"), spine_indices, spine_sampler)
        self.spine_fk.parent_node = self.control_node
        self.spine_fk.default_shape = self.spine_shape
        self.spine_fk.tip_has_shape = False
        self.spine_fk.in_parent_mtx.connect_deferred(self.in_parent)
        self.spine_fk.offset_system = FkTPoseOffset(
            controls=self.spine_fk.controls[:-1],
            zeros=self.spine_fk.zeros[:-1],
            sampler=spine_sampler,
            world_sampler=spine_t_pose_sampler,
        )
        self.add_module(self.spine_fk)

        self.hip_fk = FkControls(self.name(extra="hip"), hip_indices, hip_sampler)
        self.hip_fk.parent_node = self.control_node
        self.hip_fk.default_shape = self.hip_shape
        self.hip_fk.tip_has_shape = False
        self.hip_fk.in_parent_mtx.connect_deferred(self.in_parent)
        self.add_module(self.hip_fk)

        fk_plugs = []
        for i in reversed(range(len(hip_indices))):
            fk_plugs.append(self.hip_fk.out_world_mtx[i])

        for i, _ in enumerate(spine_indices[1:], start=1):
            fk_plugs.append(self.spine_fk.out_world_mtx[i])

        self.localize_joints = MatricesMult(self.name(extra="local"), b_is_multi=False)
        self.localize_joints.in_a_mtx.connect_deferred(*fk_plugs)
        self.localize_joints.in_b_mtx.connect_deferred(self.in_localize)
        self.add_module(self.localize_joints)

        uv_sampler = TransformUvSampler([*hip_sampler, *spine_sampler])
        self.ribbon = Ribbon(self.name(extra="ribbon"), uv_sampler)
        self.ribbon.in_mtxs.connect_deferred(self.localize_joints.out_mtx)
        self.ribbon.flip_indices = list(range(len(hip_indices)))
        self.ribbon.degree = 2
        self.ribbon.parent_node = self.logic_node
        self.add_module(self.ribbon)

        self.out_local_start_mtx.connect_deferred(self.ribbon.out_mtxs[0])
        self.out_local_end_mtx.connect_deferred(self.ribbon.out_mtxs[len(uv_sampler.sampler) - 1])
        self.out_control_start_mtx.connect_deferred(self.hip_fk.out_world_mtx[len(hip_indices) - 1])
        self.out_control_end_mtx.connect_deferred(self.spine_fk.out_world_mtx[len(spine_indices) - 1])

        for i in range(len(uv_sampler.sampler)):
            self.out_local_mtxs[i].connect_deferred(self.ribbon.out_mtxs[i])

    @property
    def parent_node(self) -> Node | None:
        return self.group.parent

    @parent_node.setter
    def parent_node(self, parent: Node):
        self.group.parent = parent
