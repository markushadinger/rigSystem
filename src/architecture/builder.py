from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import as_completed
from typing import Protocol, runtime_checkable

from src.architecture.signal import Signal
from src.lib.naming import Name
from src.rig.context import Context


@runtime_checkable
class Buildable(Protocol):
    name: Name


class Builder:

    def __init__(self, name, context: Context | None = None):
        self.name = name
        self.context: Context | None = context
        self.modules: list[Buildable] = list()
        self.stages: list[str] = list()
        self.parallel_stages: list[str] = list()

        self.signal_module_started = Signal()
        self.signal_module_ended = Signal()
        self.signal_stage_started = Signal()
        self.signal_stage_ended = Signal()
        self.signal_build_started = Signal()
        self.signal_build_ended = Signal()

    def add_module(self, module: Buildable):
        if module in self.modules:
            return self.modules.index(module)

        self.modules.append(module)
        return module

    def run(self):
        """
        Runs the builder, executing all stages for all modules.
        :return:
        """
        self.populate_context(self.context)

        self.signal_build_started.emit(self.name)

        for stage in self.stages:
            self.run_stage(stage)

        self.signal_build_ended.emit(self.name)

    def run_stage(self, stage: str):
        """
        Runs a specific stage for all modules that implement it.
        :param stage: the name of the stage
        """
        modules = self.get_modules_with_stage(stage)
        self.signal_stage_started.emit(stage)

        for module in modules:
            self.signal_module_started.emit(stage, str(module.name))
            self.run_stage_function(module, stage)
            self.signal_module_ended.emit(stage, str(module.name))

        self.signal_stage_ended.emit(stage)

    @staticmethod
    def run_stage_function(module: Buildable, stage: str):
        """
        Runs a stage on a single module. Nested builders run the stage on their own modules.
        :param module: the module to run the stage on
        :param stage: the name of the stage
        """
        if isinstance(module, Builder):
            module.run_stage(stage)
        else:
            getattr(module, stage)()

    def has_stage(self, stage: str) -> bool:
        """
        A builder has a stage if any of its modules has it.
        :param stage: name of the stage
        """
        return any(self.module_has_stage(module, stage) for module in self.modules)

    @staticmethod
    def module_has_stage(module: Buildable, stage: str) -> bool:
        """
        Returns whether a module implements a specific stage.
        :param module: the module to check
        :param stage: name of the stage
        """
        if isinstance(module, Builder):
            return module.has_stage(stage)
        return callable(getattr(module, stage, None))

    def get_modules_with_stage(self, stage: str) -> list[Buildable]:
        """
        Returns all modules that have a specific stage.
        :param stage: name of the stage
        :return:
        """
        return [module for module in self.modules if self.module_has_stage(module, stage)]

    def populate_context(self, context: Context):
        for module in self.modules:
            try:
                setattr(module, "context", context)

                if hasattr(module, "populate_context"):
                    getattr(module, "populate_context")(context)
            except RuntimeError:
                continue
