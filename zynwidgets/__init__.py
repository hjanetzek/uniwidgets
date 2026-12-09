# SPDX-License-Identifier: GPL-3.0-or-later
"""zynwidgets: the old name of uniwidgets, kept as an alias for a transition period.

`import zynwidgets` (and every zynwidgets.X) gives the uniwidgets modules themselves (the same
objects, so isinstance and module state are shared): sys.modules["zynwidgets"] is uniwidgets, and
a finder maps zynwidgets.X to uniwidgets.X. Warns once (DeprecationWarning). Declarations,
zynthian-ui's widget shim loader and apps that still import zynwidgets keep working; new code
imports uniwidgets. To be removed once they have moved (see README.md, "The rename")."""

import importlib
import importlib.abc
import importlib.util
import sys
import warnings

OLD, NEW = "zynwidgets", "uniwidgets"


def _new_name(name):
    return NEW + name[len(OLD):]


class _AliasFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """zynwidgets.X -> the module uniwidgets.X (imported if needed)"""

    def find_spec(self, name, path=None, target=None):
        if not name.startswith(OLD + "."):
            return None
        real = importlib.util.find_spec(_new_name(name))
        if real is None:
            return None
        # (origin: python -m sets sys.argv[0] from it)
        return importlib.util.spec_from_loader(name, self, origin=real.origin,
                                               is_package=real.submodule_search_locations is not None)

    def create_module(self, spec):
        # the existing module object: importlib keeps its attributes (__name__, __spec__) as they are
        return importlib.import_module(_new_name(spec.name))

    def exec_module(self, module):
        pass

    # python -m zynwidgets.standalone (runpy asks the loader for the code)
    def get_code(self, name):
        real = importlib.util.find_spec(_new_name(name))
        return real.loader.get_code(real.name)

    def is_package(self, name):
        real = importlib.util.find_spec(_new_name(name))
        return real is not None and real.submodule_search_locations is not None


if not any(isinstance(f, _AliasFinder) for f in sys.meta_path):
    sys.meta_path.insert(0, _AliasFinder())

warnings.warn("zynwidgets is now uniwidgets: import uniwidgets (the zynwidgets alias will be removed)",
              DeprecationWarning, stacklevel=2)

sys.modules[__name__] = importlib.import_module(NEW)
