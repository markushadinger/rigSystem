from maya.api import OpenMaya

ATTR_T = "tx", "ty", "tz"
ATTR_R = "rx", "ry", "rz"
ATTR_S = "sx", "sy", "sz"
ATTR_V = ("v",)
ATTR_TRF = ATTR_T + ATTR_R + ATTR_S
ATTR_TRFV = ATTR_T + ATTR_R + ATTR_S + ATTR_V

IDENTITY_MATRIX = OpenMaya.MMatrix()
MIRROR_MATRIX = OpenMaya.MMatrix([
    -1, 0, 0, 0,
    0, 1, 0, 0,
    0, 0, 1, 0,
    0, 0, 0, 1
])

# attribute settings shortcuts, unpacked into add_attribute / register_input / register_output
FLOAT = {"at": "float"}
MATRIX = {"dt": "matrix"}
BOOL = {"at": "bool", "dv": True}
INT8 = {"at": "byte"}
INT16 = {"at": "short"}
INT32 = {"at": "long"}
