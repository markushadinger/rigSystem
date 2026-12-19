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


def _parse_axis(axis: str) -> tuple[int, float]:
    """
    Parses an axis string like "x", "+y" or "-z" into a row index and a sign.
    :param axis: axis name, optionally prefixed with "+" or "-"
    :return: (row index, sign)
    """
    axis = axis.lower().strip()
    sign = -1.0 if axis.startswith("-") else 1.0
    return "xyz".index(axis.lstrip("+-")), sign


def get_matrix_from_aim_up_pos(
        aim_vector: MVector,
        up_vector: MVector,
        pos: MPoint,
        up_axis: str,
        aim_axis: str
) -> MMatrix:
    """
    Builds a right-handed matrix whose aim_axis points along aim_vector and whose
    up_axis points as close as possible to up_vector.
    :param aim_vector: direction of the aim axis
    :param up_vector: approximate direction of the up axis, made perpendicular to aim_vector
    :param pos: translation of the matrix
    :param up_axis: axis to use as up, e.g. "y" or "-z"
    :param aim_axis: axis to use as aim, e.g. "x" or "-x"
    """
    aim_row, aim_sign = _parse_axis(aim_axis)
    up_row, up_sign = _parse_axis(up_axis)
    if aim_row == up_row:
        raise ValueError(f"aim_axis '{aim_axis}' and up_axis '{up_axis}' must be different axes.")

    aim_vector = aim_vector.normal()
    side_vector = (aim_vector ^ up_vector.normal()).normal()
    up_vector = (side_vector ^ aim_vector).normal()

    side_row = 3 - aim_row - up_row

    rows = [None, None, None]
    rows[aim_row] = aim_vector * aim_sign
    rows[up_row] = up_vector * up_sign
    # right-handed: x = y ^ z, y = z ^ x, z = x ^ y
    rows[side_row] = rows[(side_row + 1) % 3] ^ rows[(side_row + 2) % 3]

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
