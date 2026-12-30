from enum import Enum


class MSO_SHAPE(str, Enum):
    RECTANGLE = "rect"
    ROUNDED_RECTANGLE = "roundRect"
    OVAL = "ellipse"
    TRIANGLE = "triangle"
    DIAMOND = "diamond"
    RIGHT_ARROW = "rightArrow"
