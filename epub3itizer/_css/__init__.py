"""Unicode CSS subset of tinycss2 1.5.1. See LICENSE for attribution."""

_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def ascii_lower(value):
    return value.translate(_ASCII_LOWER)


from .parser import parse_stylesheet, parse_rule_list
from .serializer import serialize
from .tokenizer import parse_component_value_list
