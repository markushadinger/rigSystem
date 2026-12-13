from maya.OpenMaya import MVector

from src.lib import transform
from src.lib.math import matrix
from src.lib.math import vector
from src.lib.nodes import Node


def orient_ik_chain(start: Node, mid: Node, end: Node, aim_axis: str, up_axis: str):
    end_mtx = transform.get_matrix(end)

    start_point = transform.get_position(start)
    mid_point = transform.get_position(mid)
    end_point = transform.get_position(end)

    top_aim = (mid_point - start_point).normal()
    mid_aim = (end_point - mid_point).normal()
    up_vector = -vector.get_normal_from_triangle(start_point, mid_point, end_point)

    start_mtx = matrix.get_matrix_from_aim_up_pos(top_aim, up_vector, start_point, up_axis, aim_axis)
    mid_mtx = matrix.get_matrix_from_aim_up_pos(mid_aim, up_vector, mid_point, up_axis, aim_axis)

    transform.set_matrix(start, start_mtx)
    transform.set_matrix(mid, mid_mtx)
    transform.set_matrix(end, end_mtx)


def orient_fk_chain(joints: list[Node], up_vector: MVector, aim_axis: str, up_axis: str):
    points = [transform.get_position(node) for node in joints]

    for j, a_pos, b_pos in zip(joints, points[:-1], points[1:]):
        aim = (b_pos - a_pos).normalize()
        mtx = matrix.get_matrix_from_aim_up_pos(aim, up_vector, a_pos, up_axis, aim_axis)
        j.jo.value = [0,0,0]
        transform.set_matrix(j, mtx)
