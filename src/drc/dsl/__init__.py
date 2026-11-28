"""Предметно-ориентированный язык контрактов."""

from drc.dsl.ast import DSLContract
from drc.dsl.parser import DSLError, parse_dsl

__all__ = ["DSLContract", "DSLError", "parse_dsl"]
