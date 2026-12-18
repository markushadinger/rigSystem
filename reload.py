import sys

from src.lib.logger import logger


def reload_modules(mods_to_clear=("src",)):
    keys = list(sys.modules.keys())
    logger.info("Reloading modules:")
    for each in keys:
        for x in mods_to_clear:
            if each.startswith(x):
                sys.modules.pop(each)
                logger.debug(f"- {each}")
