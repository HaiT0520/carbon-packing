"""Read-only startup check. Never changes the Move or driver timeout settings."""
import time

DISCOVERY_S = 5.0
RESPONSE_S = 2.0


def query(service, request, spin, check, clock=time.monotonic):
    """One request. While discovering or waiting, surface any earlier Move fault."""
    def wait(ready, timeout, reason):
        end = clock() + timeout
        while True:
            check()
            left = end - clock()
            if left <= 0:
                raise TimeoutError(reason)
            if ready():
                return
            spin(min(.05, left))

    wait(service.service_is_ready, DISCOVERY_S, '未发现原厂 motion_server 参数服务')
    check()
    future = service.call_async(request)
    wait(future.done, RESPONSE_S, '读取运行参数超时')
    check()
    return future.result()


def read_startup_params(names, check):
    import rclpy
    from rcl_interfaces.srv import GetParameters
    from rcl_interfaces.msg import ParameterType
    from rclpy.qos import qos_profile_sensor_data
    from move_msgs.msg import MoveStatus

    rclpy.init(args=[])
    node = None
    failure = []

    def observe(msg):
        if not failure and msg.state_name in ('ERROR', 'FAULT', 'SUSPENDED'):
            failure.append(f'{msg.state_name} · {msg.state_detail}')

    def guard():
        check()
        if failure:
            raise RuntimeError(failure[0])

    try:
        node = rclpy.create_node('console_gripper_profile', enable_rosout=False,
                                 start_parameter_services=False)
        node.create_subscription(MoveStatus, '/lite_move_controller/status',
                                 observe, qos_profile_sensor_data)
        srv = node.create_client(GetParameters, '/motion_server/get_parameters')
        result = query(srv, GetParameters.Request(names=list(names)),
                       lambda dt: rclpy.spin_once(node, timeout_sec=dt), guard)
        return {k: v.double_value for k,v in zip(names, result.values, strict=True)
                if v.type == ParameterType.PARAMETER_DOUBLE}
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.shutdown()
