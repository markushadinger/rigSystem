from typing import Protocol


class OffsetSystem(Protocol):

    def build(self):
        ...
