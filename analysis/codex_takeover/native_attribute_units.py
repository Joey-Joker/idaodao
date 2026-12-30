"""Units consumed by this client build's 515 attribute cache.

Original XML precision is metadata, not a universal cache multiplier. Native
panel consumers divide these eight cache fields by10 to format a percentage.
That is a fraction unit of .001. Constants were verified by read-only process
snapshot in static/panel_attributes/runtime_20261031_*.json; source and receive
instructions are retained in consumer_audit*. Do not apply this exception to
unverified fields, including weak-rate45..48 or resource-enum ordinals.
Island profit limit117 is separately decoded as an integer divided by1000.
"""
from decimal import Decimal

PANEL_RATE_WIRES=frozenset(range(37,45))
POLICY='native-panel-rate37-44-fraction-0.001-v1'

def wire_precision(index,resource_precision):
    if type(index) is not int or not 0<=index<169:raise ValueError('Invalid native attribute wire index')
    precision=Decimal(str(resource_precision))
    if not precision.is_finite() or precision<=0:raise ValueError('Invalid original attribute precision')
    return Decimal('0.001') if index in PANEL_RATE_WIRES or index==117 else precision
