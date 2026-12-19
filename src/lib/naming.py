class Name(str):
    """
    A node name built from its parts: component_side_extra_index_suffix.
    Behaves like a plain string. Parts are read-only; call the name to get a copy with parts replaced:

        name = Name("arm", side="l")
        name(suffix="ctrl")             # arm_l_ctrl
        name(index=2, suffix="jnt")     # arm_l_2_jnt
        name(suffix="ctrl")(side="")    # arm_ctrl
    """

    def __new__(cls, component: str, side: str | None = None, index: str | None = None,
                extra: str | None = None, suffix: str | None = None) -> "Name":
        parts = (component, side, extra, index, suffix)
        obj = super().__new__(cls, "_".join(str(p) for p in parts if p not in (None, "")))
        obj._component = component
        obj._side = side
        obj._index = index
        obj._extra = extra
        obj._suffix = suffix
        return obj

    def __call__(
            self, *,
            component: str | None = None,
            side: str | None = None,
            index: str | None = None,
            extra: str | None = None,
            suffix: str | None = None
    ) -> "Name":
        """
        Returns a new Name with the given parts replaced. Pass "" to remove a part.
        """
        return Name(
            component=self._component if component is None else component,
            side=self._side if side is None else side,
            index=self._index if index is None else index,
            extra=self._extra if extra is None else extra,
            suffix=self._suffix if suffix is None else suffix,
        )

    def __getnewargs_ex__(self):
        # copy/deepcopy/pickle rebuild from the parts, not the joined string
        return (), self._parts()

    def __repr__(self) -> str:
        return "Name(" + ", ".join(f"{k}={v!r}" for k, v in self._parts().items() if v not in (None, "")) + ")"

    def _parts(self) -> dict:
        return dict(component=self._component, side=self._side, index=self._index,
                    extra=self._extra, suffix=self._suffix)

    @property
    def component(self) -> str:
        return self._component

    @property
    def side(self) -> str | None:
        return self._side

    @property
    def index(self) -> str | None:
        return self._index

    @property
    def extra(self) -> str | None:
        return self._extra

    @property
    def suffix(self) -> str | None:
        return self._suffix

    @property
    def component_name(self) -> "Name":
        return Name(self._component, side=self._side)

    def replace(self, *args, **kwargs):
        """
        replace(component=..., side=...) is the same as calling the name.
        replace(old, new[, count]) keeps the normal str behaviour and returns a str.
        """
        if args:
            return str.replace(self, *args, **kwargs)
        return self(**kwargs)


def strip_suffix(name: str) -> str:
    """
    Strip the last "_" separated part from a name.
    :param name: Name to strip suffix from
    :return: Name without suffix
    """
    return name.rsplit("_", 1)[0]
