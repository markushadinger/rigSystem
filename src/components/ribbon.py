from typing import Callable, Protocol, Sequence

from maya import cmds
from maya.api import OpenMaya

from src.components.component import Component
from src.lib import naming
from src.lib import tree
from src.lib.math import matrix
from src.lib.nodes import Node
from src.lib.sampler import MatrixSampler
from src.rig.snippets import pins
from src.rig.snippets import surface

UV = tuple[float, float]


class UvSampler(Protocol):

    def sample(self, ribbon: Node) -> list[UV]:
        ...


class TransformUvSampler:
    def __init__(self, sampler: Sequence[MatrixSampler]):
        self.sampler = sampler

    def sample(self, ribbon: Node) -> list[UV]:
        ribbon_fn = OpenMaya.MFnNurbsSurface(tree.get_dag_path(ribbon))
        out = []

        for s in self.sampler:
            p = matrix.get_point(s.sample())
            _, u, v = ribbon_fn.closestPoint(p, space=OpenMaya.MSpace.kWorld)
            out.append((u, v))

        return out


class Ribbon(Component):

    def __init__(self, name: naming.Name, sampler: UvSampler):
        super().__init__(name)

        # ------- io
        self.in_mtxs = self.register_input("in_mtxs", dt="matrix", multi=True)
        self.out_mtxs = self.register_output("out_mtxs", dt="matrix", multi=True)

        # ---------- settings
        self.sampler = sampler
        self.parent_node: Node | None = None
        self.degree: int = 3
        self.flip_indices: list[int] = []
        self.normal_axis = "z"
        self.tangent_axis = "y"
        self.alpha = 0.3

    def build(self):
        super().build()
        connected_plugs = self.in_mtxs.connected_indices()
        matrix_plugs = [self.in_mtxs[i] for i in connected_plugs]

        # build surface
        surface_transform, surface_shape = self._build_ribbon(matrix_plugs)
        self._build_uv_pins(surface_shape)

        if self.parent_node:
            tree.parent(surface_transform, self.parent_node)

    def _build_uv_pins(self, surface_shape: Node):
        """
        create uv pins on the surface
        :param surface_shape:
        :return:
        """
        uv_pin_builder = pins.UvPinBuilder(self.name)
        uv_pin_builder.surface_shape = surface_shape
        uv_pin_builder.build()

        pin = uv_pin_builder.out_pin

        pin.normalAxis.value = "xzy".index(self.normal_axis)
        pin.tangentAxis.value = "xzy".index(self.tangent_axis)

        uvs = self.sampler.sample(surface_shape)
        for i, uv in enumerate(uvs):
            pin.coordinate[i].value = uv
            self.out_mtxs[i].connect(pin.outputMatrix[i])

        return pin

    # def _distribute_uv_pins_even(self, pin: Node):
    #     """
    #     Iterate over the pin position and smooth their distance till they are even spaced
    #     :param pin:
    #     :return:
    #     """
    #     for _iter in range(self.uv_smoothing_iterations):
    #         points = [OpenMaya.MPoint(pin.outputMatrix[i].value[12:-1]) for i in range(self.sample_points)]
    #         distances = [p1.distanceTo(p2) for p1, p2 in zip(points[:-1], points[1:])]
    #         current_us = [pin.coordinate[i].value[0][0] for i in range(self.sample_points)]
    #
    #         for i in range(1, self.sample_points - 1):
    #             u_prev = current_us[i - 1]
    #             u_curr = current_us[i]
    #             u_next = current_us[i + 1]
    #
    #             d_left = distances[i - 1]
    #             d_right = distances[i]
    #             denom = d_left + d_right
    #
    #             if denom < 1e-8:
    #                 continue
    #
    #             error = (d_right - d_left) / denom
    #             step = (u_next - u_prev) * error * self.alpha
    #             new_u = u_curr + step
    #             pin.coordinate[i].value = [new_u, 0.5]

    def _build_ribbon(self, matrix_plugs) -> tuple[Node, Node]:
        """
        Build the surface
        :param matrix_plugs:
        :return:
        """
        surface_builder = surface.MatrixRibbonBuilder()
        surface_builder.surface_name = self.name.replace(suffix="surf")
        surface_builder.in_matrix_plugs = matrix_plugs
        surface_builder.degree = self.degree
        surface_builder.flip_indices = self.flip_indices
        surface_builder.build()

        return surface_builder.out_surface_transform, surface_builder.out_surface_shape


class RibbonSkin(Ribbon):

    def __init__(self, name: naming.Name, sampler: UvSampler):
        super().__init__(name, sampler)
        self.u_knot_count: int = 10

    def _build_ribbon(self, matrix_plugs) -> tuple[Node, Node]:
        matrix_values = [p.value for p in matrix_plugs]
        points = surface.get_points(matrix_values, 1, self.flip_indices)

        transform, shape = surface.build_nurbs_surface(
            name=self.name.replace(suffix="surf"),
            knot_u_count=len(matrix_values),
            degree=min(self.degree, len(matrix_plugs) - 1)
        )
        surface.set_points_on_surface(shape, points)

        cmds.rebuildSurface(
            shape,
            ch=1,
            rpo=1,
            rebuildType=0,
            endKnots=1,
            keepControlPoints=0,
            keepCorners=1,
            spansU=self.u_knot_count - self.degree,
            degreeU=self.degree,
            spansV=1,
            degreeV=1,
            fitRebuild=0,
            dir=2)

        points = [OpenMaya.MPoint(shape.controlPoints[i].value[0]) for i in range(self.u_knot_count * 2)]

        joints = []
        for i, plug in enumerate(matrix_plugs):
            jnt = Node(self.name.replace(index=i, suffix="jnt")).create("joint")
            jnt.offsetParentMatrix.connect(plug)
            joints.append(jnt)

        skc = cmds.skinCluster(joints, transform, toSelectedBones=True)[0]
        skin_points_based_on_matrix(points, transform, joints, skc, linear)

        if self.parent_node:
            tree.parent(joints, self.parent_node)

        return transform, shape


def skin_points_based_on_matrix(
        points: list[OpenMaya.MPoint],
        transform: Node,
        influences: list[Node],
        skin_cluster: str,
        weight_function: Callable[[float], float] | None = None
):
    transform_matrix = OpenMaya.MMatrix(transform.worldMatrix[0].value)
    world_points = [p * transform_matrix for p in points]
    influence_matrices = [OpenMaya.MMatrix(i.worldMatrix[0].value) for i in influences]

    weight_function = weight_function or linear

    weights: list = [(influences[0], 1)] * len(world_points)
    for inf_a, inf_b, jnt_a, jnt_b in zip(influence_matrices, influence_matrices[1:], influences, influences[1:]):
        pnt_a = OpenMaya.MPoint(list(inf_a)[12:])
        pnt_b = OpenMaya.MPoint(list(inf_b)[12:])

        aim = (pnt_b - pnt_a)
        aim_n = aim.normal()

        for i, p in enumerate(world_points):
            local_p = (p - pnt_a) / aim.length()
            value = round((aim_n * local_p), 5)

            if value >= 0:
                weight = weight_function(value)
                weights[i] = ((jnt_a, 1 - weight), (jnt_b, weight))

    for i, w in enumerate(weights):
        cv = f"{transform}.cv[{int(i / 2)}][{i % 2}]"
        cmds.skinPercent(skin_cluster, cv, transformValue=w)


def linear(v: float) -> float:
    return v


def smoothstep(x: float) -> float:
    """
    Classic smoothstep.
    Input/output range: 0..1
    """
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def smootherstep(x: float) -> float:
    """
    Higher-order smoothstep with smoother derivatives.
    Input/output range: 0..1
    """
    x = max(0.0, min(1.0, x))
    return x * x * x * (x * (x * 6.0 - 15.0) + 10.0)
