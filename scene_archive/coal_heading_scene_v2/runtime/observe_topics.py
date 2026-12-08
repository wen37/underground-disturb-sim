"""Independent ROS subscriber: check every formal frame, including missing frames."""
import json,math,sys,time
from pathlib import Path
from collections import defaultdict
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String
from tf2_ros import Buffer,TransformListener
from audit_reports import concentration, expected_research
from rclpy.time import Time

def main():
    """独立订阅四路扫描及诊断；输入命令行结果路径；写验收摘要并返回退出码。"""
    rclpy.init();node=Node('heading_independent_observer')
    qos=QoSProfile(depth=256,reliability=ReliabilityPolicy.BEST_EFFORT)
    phase_qos=QoSProfile(depth=10,durability=DurabilityPolicy.TRANSIENT_LOCAL)
    samples=defaultdict(dict);stamps=defaultdict(list);phase={};lookups={};diagnostics={}
    buffer=Buffer();listener=TransformListener(buffer,node)
    def scan(m,key):
        """缓存独立订阅的扫描；输入LaserScan及主题标签；更新配对记录，无返回值。"""
        ts=m.header.stamp.sec+m.header.stamp.nanosec/1e9
        samples[ts][key]=list(m.ranges);stamps[key].append(ts)
    def state(m):
     """保存实验阶段；输入JSON字符串消息；更新阶段快照，无返回值。"""
     phase.update(json.loads(m.data))
    for key in ['raw','baseline','mock','research']:
        node.create_subscription(LaserScan,'/heading/scan_'+key,lambda m,k=key:scan(m,k),qos)
    node.create_subscription(String,'/heading/experiment_phase',state,phase_qos)
    # 诊断与扫描按原始时间戳配对，不导入生产模型。
    def diagnostic(message):
        """缓存每帧状态位串；输入诊断消息；返回无。"""
        data=json.loads(message.data);diagnostics[data['stamp_s']]=data
    node.create_subscription(String,'/heading/research_diagnostics',diagnostic,qos)
    deadline=time.monotonic()+190;done_at=None;last_tf=0
    while time.monotonic()<deadline:
        rclpy.spin_once(node,timeout_sec=.02)
        if time.monotonic()-last_tf>.1:
            last_tf=time.monotonic()
            for frame in ['world','station_link','lidar_link','roadheader_base_link','target_link']:
                try:
                    t=buffer.lookup_transform('map',frame,Time());lookups[frame]=[t.transform.translation.x,t.transform.translation.y,t.transform.translation.z]
                except Exception:pass
        if phase.get('status') in ['COMPLETE','FAILED']:
            if done_at is None:done_at=time.monotonic()
            if time.monotonic()-done_at>1.:break
    start=phase.get('start_s');end=phase.get('end_s')
    formal={t:v for t,v in samples.items() if start is not None and start-1e-6<=t<=end+1e-6}
    rates={};gaps={};counts={};long_gaps={}
    for key in ['raw','baseline','mock','research']:
        ts=[t for t in stamps[key] if start is not None and start-1e-6<=t<=end+1e-6]
        counts[key]=len(ts);rates[key]=(len(ts)-1)/(ts[-1]-ts[0]) if len(ts)>1 else 0
        long_gaps[key]=sum(b-a>=.05-1e-9 for a,b in zip(ts,ts[1:]))
        gaps[key]=sum(not .024-1e-9<=b-a<=.026+1e-9 for a,b in zip(ts,ts[1:]))
    # 独立复算研究公式，并核对失效状态与有效性位串。
    paired=[(t,v) for t,v in formal.items() if len(v)==4];bf=mf=rf=df=lost=valid=length_fail=0;maxerr=0.
    for stamp,f in paired:
        diag=diagnostics.get(stamp)
        if diag is None or any(len(diag.get(k,''))!=1081 for k in ['raw_valid','observed_valid','state_codes']):df+=1;continue
        if not len(f['raw'])==len(f['baseline'])==len(f['mock'])==len(f['research'])==1081:length_fail+=1;continue
        for i,(raw,base,mock,research) in enumerate(zip(f['raw'],f['baseline'],f['mock'],f['research'])):
            cfg=phase['scenario']['sensors']['lidar']
            raw_valid=math.isfinite(raw) and cfg['range_min_m']<=raw<=cfg['range_max_m']
            df+=diag['raw_valid'][i]!=('1' if raw_valid else '0')
            if raw_valid:
                cfg=phase['scenario']['sensors']['lidar'];c=concentration(raw,cfg['angle_min_rad']+i*(cfg['angle_max_rad']-cfg['angle_min_rad'])/(cfg['beam_count']-1),phase);want,trans,tau=expected_research(raw,c,phase['model_config']);lost+=want is None;rf+=(not math.isinf(research) or research<0) if want is None else (not math.isfinite(research) or abs(research-want)>1e-6)
                code='V' if want is not None else ('T' if trans<phase['model_config']['detection_ratio_threshold'] else 'O')
                df+=diag['state_codes'][i]!=code or diag['observed_valid'][i]!=('1' if want is not None else '0')
                valid+=1;bf+=raw!=base;error=abs(mock-raw-.02);maxerr=max(maxerr,error);mf+=not math.isfinite(error) or error>1e-6
            else:
                for observed,key in [(base,'base'),(mock,'mock'),(research,'research')]:
                    same=(math.isnan(raw) and math.isnan(observed)) or raw==observed
                    if key=='base':bf+=not same
                    elif key=='mock':mf+=not same
                    else:rf+=not same
                df+=diag['state_codes'][i]!='R' or diag['observed_valid'][i]!='0'
    expected=round(phase.get('duration_s',0)*40)+1
    result={'phase':phase,'expected_frame_count_range':[expected-1,expected],'source_long_gap_counts':long_gaps,'topic_frame_counts':counts,'paired_frames':len(paired),'topic_rates_sim_hz':rates,'topic_interval_jitter_counts':gaps,'valid_beams':valid,'baseline_failures':bf,'mock_failures':mf,'research_failures':rf,'diagnostic_failures':df,'research_lost_beams':lost,'length_failures':length_fail,'max_float32_mock_residual_m':maxerr,'tf_map_lookup':lookups}
    result['passed']=phase.get('status')=='COMPLETE' and expected-1<=counts['raw']<=expected and all(v==counts['raw'] for v in counts.values()) and len(paired)==counts['raw'] and not any(long_gaps.values()) and all(abs(h-40)<1 for h in rates.values()) and bf==mf==rf==df==length_fail==0 and len(lookups)==5
    Path(sys.argv[1]).write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
    node.destroy_node();rclpy.shutdown();return 0 if result['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
