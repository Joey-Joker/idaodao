"""Conditional native-path model for analysis only;not a motion policy.

3714F70..4FBE and3715552..5579 select one next path node per movement
GROUP,not one per compact Move atom. Actual11060..63 group counts are unknown
in currently saved scoped resources. No point-cardinality fix is authorized.
"""
from skill_movement_protocol import MovePoint


def group_endpoint_indexes(point_count,group_count,*,path_index=0):
    if any(type(v)is not int or v<0 for v in(point_count,group_count,path_index)):
        raise ValueError('bounded nonnegative native indexes')
    if point_count>17 or group_count>16:raise ValueError('native analysis bounds')
    return [index for i in range(group_count)if(index:=path_index+i+1)<point_count]


def one_group_endpoints(points,*,proved_native_group_count):
    """Only a caller's independently proved single group can use two nodes."""
    if proved_native_group_count!=1:raise ValueError('original single group must first be proved')
    if not 2<=len(points)<=17 or not all(isinstance(p,MovePoint)for p in points):raise ValueError('original validated points required')
    return [points[0],points[-1]]
