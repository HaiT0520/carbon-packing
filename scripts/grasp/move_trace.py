"""Passive MoveStatus and JointState timing for an authorized console session."""
import contextlib
import json
import math
import time
from pathlib import Path

VECTORS = ('q_desired','q_measured','tau_model','tau_measured','stiffness','damping')
COUNTERS = ('limit_clamped','frames_published','frames_rejected','target_timeouts','filter_resets')
JOINT_TOPIC='/joint_states'


def joint_publishers(node,topic=JOINT_TOPIC):
    """Discovered endpoints, not proof that each sent a sample."""
    publishers=node.get_publishers_info_by_topic(topic)
    return sorted((dict(node=p.node_namespace.rstrip('/')+'/'+p.node_name,
                        gid=bytes(p.endpoint_gid).hex(),type=p.topic_type,
                        reliability=p.qos_profile.reliability.name)
                   for p in publishers),key=lambda p:p['gid'])


def record(msg):
    names=list(msg.joint_names)
    stamp=msg.header.stamp
    row=dict(host_ns=time.time_ns(), monotonic_ns=time.monotonic_ns(),
             stamp_ns=stamp.sec*10**9+stamp.nanosec, state=msg.state_name,
             detail=msg.state_detail, source=msg.bridge_active_source,
             authorized=msg.bridge_authorized, names=names,
             saturated=list(msg.ik_saturated_joints), dynamics=msg.dynamics_model)
    row.update({key:int(getattr(msg,key)) for key in COUNTERS})
    for key in ('ik_status','ik_status_name','ik_action'):
        row[key]=list(getattr(msg,key,()))
    for key in ('ik_residual_pos','ik_residual_rot'):
        row[key]=[float(x) if math.isfinite(x) else None for x in getattr(msg,key,())]
    for key in VECTORS:
        row[key]=[float(x) if math.isfinite(x) else None for x in getattr(msg,key)]
    row['complete']=(len(set(names))==len(names)==16 and
                     all(len(row[k])==16 and None not in row[k] for k in VECTORS))
    return row


class Trace:
    """Use in the same process as Session, around activate through shutdown."""
    def __init__(self, folder):
        self.folder=Path(folder)
        self.latest=None
        self.failure=None

    def collect(self,msg):
        try:
            row=record(msg)
            self.file.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n')
            self.latest=row
        except Exception as e:
            self.failure=str(e)

    def graph_sample(self,node):
        start=time.time_ns()
        try:
            pub=joint_publishers(node,JOINT_TOPIC)
            row=dict(host_ns=start,done_ns=time.time_ns(),topic=JOINT_TOPIC,publishers=pub)
        except Exception as e:
            row=dict(host_ns=start,topic=JOINT_TOPIC,error=str(e))
            self.failure=str(e)
        self.graph.write(json.dumps(row,ensure_ascii=False)+'\n')

    def joint_clock(self,msg,info):
        # Arrival here is independent of the Move node, not its receive time.
        try:
            stamp=msg.header.stamp
            sent=info.get('source_timestamp') or 0
            received=info.get('received_timestamp') or 0
            seq=info.get('publication_sequence_number') or 0
            self.joints.write(f'{time.time_ns()},{time.monotonic_ns()},'
                              f'{stamp.sec*10**9+stamp.nanosec},'
                              f'{sent},{received},{seq},'
                              f'{len(msg.name)},{len(msg.position)}\n')
        except Exception as e:
            self.failure=str(e)

    @contextlib.contextmanager
    def listen(self):
        import rclpy
        from rclpy.context import Context
        from rclpy.executors import SingleThreadedExecutor
        from rclpy.qos import qos_profile_sensor_data
        from move_msgs.msg import MoveStatus
        from sensor_msgs.msg import JointState
        from threading import Thread,Event
        # Independent context, no global rclpy.init/shutdown or signal handler.
        with contextlib.ExitStack() as stack:
            self.file=stack.enter_context((self.folder/'move-status.jsonl').open('x',buffering=1))
            self.joints=stack.enter_context((self.folder/'joint-times.csv').open('x'))
            self.joints.write('host_ns,monotonic_ns,stamp_ns,dds_send_ns,dds_receive_ns,sequence,names,positions\n')
            self.graph=stack.enter_context((self.folder/'joint-publishers.jsonl').open('x',buffering=1))
            context=Context()
            context.init(args=[])
            stack.callback(context.try_shutdown)
            node=rclpy.create_node('pepper_status_trace',context=context,
                                   enable_rosout=False,start_parameter_services=False)
            stack.callback(node.destroy_node)
            node.create_subscription(MoveStatus,'/lite_move_controller/status',
                                     self.collect,qos_profile_sensor_data)
            node.create_subscription(JointState,JOINT_TOPIC,self.joint_clock,
                                     qos_profile_sensor_data)
            node.create_timer(.25,lambda:self.graph_sample(node))
            ex=SingleThreadedExecutor(context=context)
            stack.callback(ex.shutdown)
            ex.add_node(node)
            stop=Event()
            def spin():
                try:
                    while not stop.is_set():
                        ex.spin_once(timeout_sec=.05)
                except Exception as e:
                    self.failure=str(e)
            worker=Thread(target=spin,name='move-status-subscription')
            worker.start()
            try:
                yield self
            finally:
                stop.set()
                worker.join()


def changes(rows):
    previous=None
    for row in rows:
        if previous is not None and row['limit_clamped']!=previous['limit_clamped']:
            yield dict(before=previous,after=row,delta=row['limit_clamped']-previous['limit_clamped'],
                       cause='not reported by this counter')
        previous=row
