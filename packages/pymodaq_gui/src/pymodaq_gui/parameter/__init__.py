from contextlib import contextmanager
from typing import Any

from pyqtgraph.parametertree import parameterTypes, Parameter
from .tree import ParameterTree  # before pymodaq_ptypes: it imports modules that import ParameterTree from here
from . import pymodaq_ptypes


__parameter_value_old_fun = Parameter.value
def __parameter_value_monkey_path(self):
    try:
        return __parameter_value_old_fun(self)
    except ValueError:
        return None

Parameter.value = __parameter_value_monkey_path
