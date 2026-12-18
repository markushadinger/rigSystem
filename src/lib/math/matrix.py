from numbers import Number
from typing import Iterable

from maya.api.OpenMaya import MMatrix, MVector, MTransformationMatrix, MSpace, MPoint


def get_point(mtx: MMatrix) -> MPoint:
    return MPoint(MTransformationMatrix(mtx).translation(MSpace.kWorld))


def get_matrix_from_axis(x: MVector, y: MVector, z: MVector, p: MPoint) -> MMatrix:
    data = [*list(x), 0, *list(y), 0, *list(z), 0, *list(p)]
    return MMatrix(data)


def get_axis(matrix: MMatrix, axis: str) -> MVector:
    index = "xyz".index(axis.lower())
    return MVector(
        matrix[4 * index + 0],
        matrix[4 * index + 1],
        matrix[4 * index + 2],
    )


def set_axis(matrix, axis: str, value: MVector) -> MMatrix:
    index = "xyz".index(axis.lower())

    mtx = MMatrix(matrix)
    mtx[index * 4 + 0] = value[0]
    mtx[index * 4 + 1] = value[1]
    mtx[index * 4 + 2] = value[2]
    return mtx


def get_matrix_from_aim_up_pos(
        aim_vector: MVector,
        up_vector: MVector,
        pos: MPoint,
        up_axis: str,
        aim_axis: str
) -> MMatrix:
    aim_vector = aim_vector.normal()
    up_vector = up_vector.normal()

    side_vector = (aim_vector ^ up_vector).normal()
    up_vector = (side_vector ^ aim_vector).normal()

    aim_row = "xyz".index(aim_axis.lower())
    up_row = "xyz".index(up_axis.lower())
    side_row = ({0, 1, 2} - {aim_row, up_row}).pop()

    rows = [None, None, None]

    rows[aim_row] = aim_vector
    rows[up_row] = up_vector
    rows[side_row] = side_vector

    return get_matrix_from_axis(rows[0], rows[1], rows[2], pos)


def set_point(matrix: MMatrix, pos: MPoint | MVector) -> MMatrix:
    ret_mtx = MMatrix(matrix)
    ret_mtx[12] = pos[0]
    ret_mtx[13] = pos[1]
    ret_mtx[14] = pos[2]
    return ret_mtx


def reorder_axis(matrix: MMatrix, x: str, y: str, z: str) -> MMatrix:
    return get_matrix_from_axis(
        get_axis(matrix, x),
        get_axis(matrix, y),
        get_axis(matrix, z),
        get_point(matrix)
    )


def is_matrix_value(value) -> bool:
    if isinstance(value, MMatrix):
        return True

    if isinstance(value, Iterable):
        if len(value) != 16:
            return False

        return all(isinstance(v, (int, float)) for v in value)

    return False
