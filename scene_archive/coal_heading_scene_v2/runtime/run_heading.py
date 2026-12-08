#!/usr/bin/env python3
"""ROS2 adapter for the preserved dust interface; no localization algorithm."""
import argparse,csv,json,math,sys,time,copy,hashlib
from collections import deque,defaultdict
from datetime import datetime
from pathlib import Path
from random import Random
from zoneinfo import ZoneInfo
import yaml,rclpy
import xml.etree.ElementTree as ET
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from sensor_msgs.msg import LaserScan
from gazebo_msgs.msg import ModelStates
from nav_msgs.msg import Odometry
from geometry_msgs.msg import TransformStamped,PoseStamped
from std_msgs.msg import String,Float64
from tf2_ros import TransformBroadcaster,StaticTransformBroadcaster,Buffer,TransformListener
from rclpy.time import Time
from openpyxl import Workbook
from heading_math import path_concentration,route_pose,validate_zones
from paths import ROOT, DIST
sys.path.insert(0,str(DIST))
import dust_model

def rpy(q):
 """将四元数转为欧拉角；输入姿态q；返回滚转、俯仰、偏航弧度列表。"""
 return [math.atan2(2*(q.w*q.x+q.y*q.z),1-2*(q.x*q.x+q.y*q.y)),math.asin(max(-1.,min(1.,2*(q.w*q.y-q.z*q.x)))),math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))]
def quat(yaw):
 """构造平面姿态；输入偏航弧度；返回xyzw四元数。"""
 return (0.,0.,math.sin(yaw/2),math.cos(yaw/2))
def xyz(p):
 """提取位置；输入ROS Pose；返回以米为单位的xyz列表。"""
 return [p.position.x,p.position.y,p.position.z]

class Experiment(Node):
 def __init__(self,args):
  """建立实验节点；输入命令行配置；初始化模型、发布订阅和输出文件，无返回值。"""
  super().__init__('heading_experiment',parameter_overrides=[Parameter('use_sim_time',value=True)])
  # 固定本次模型参数并拒绝联调中无法逐束独立核对的随机配置。
  self.model_cfg=dust_model.load_config(args.model_config);self.model_meta=dust_model.model_parameters(self.model_cfg)
  if self.model_meta['noise_sigma_m']!=0:raise ValueError('联调独立验收仅支持确定性噪声零配置')
  self.args=args;self.scene=ROOT/'scenes/S01_subt_heading'
  self.cfg=yaml.safe_load((self.scene/'scenario.yaml').read_text());self.sem=yaml.safe_load((self.scene/'scene_semantics.yaml').read_text());self.route=yaml.safe_load((self.scene/'demo_route.yaml').read_text())
  # 无旋转场景的位置由配置取得，靶面半厚度由SDF取得。
  target_size=ET.parse(self.scene/'world/scene.sdf').find(".//model[@name='robot_01']/link[@name='target_link']/collision/geometry/box/size").text
  self.target_half_y=float(target_size.split()[1])/2
  self.bounds=validate_zones(self.sem['zones'])
  self.sensor_qos=QoSProfile(depth=256,reliability=ReliabilityPolicy.BEST_EFFORT)
  self.phase_qos=QoSProfile(depth=10,durability=DurabilityPolicy.TRANSIENT_LOCAL)
  self.phase_pub=self.create_publisher(String,'/heading/experiment_phase',self.phase_qos)
  self.first_scan=None;self.last_scan=None;self.stable_since=None;self.preheat_count=0;self.preheat_gaps=[];self.received=0;self.formal_gaps=[];self.last_formal=None;self.last_received=None;self.processing_times=[];self.max_pending=0;self.failure_reason=None
  self.out=Path(args.output_root)/'results'/datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%dT%H%M%S_%f')
  self.out.mkdir(parents=True,exist_ok=False)
  self.file=(self.out/'beam_detail.csv').open('w',newline='');self.writer=csv.writer(self.file)
  self.columns=['frame_id','stamp_s','elapsed_s','beam_index','angle_rad','raw_range_m','truth_range_m','baseline_range_m','mock_range_m','valid','state','zone_id','path_average_concentration_mg_m3','work_mode','body_x_m','body_y_m','body_z_m','body_roll_rad','body_pitch_rad','body_yaw_rad','target_x_m','target_y_m','target_z_m','pose_time_offset_s','center_theory_m','center_error_m']
  # 原始有效性与研究输出有效性分别存储，距离空值不冒充零误差。
  self.columns+=['research_range_m','observed_valid','research_state','transmission','optical_depth','bias_m','noise_m','pose_stamp_s','actual_vx_m_s','actual_vy_m_s','actual_vz_m_s','velocity_dt_s','command_speed_m_s','velocity_source']
  self.writer.writerow(self.columns);self.rows=0;self.frames=[];self.history=deque(maxlen=2000);self.pending=deque();self.start=None;self.last_control=-1;self.future=None;self.frame_count=0;self.dropped=0;self.done=False;self.last_record=-1;self.fixed_seen=[]
  self.baseline_fail=0;self.mock_fail=0;self.valid_beams=0;self.invalid_beams=0;self.sums=defaultdict(lambda:[0,0.,0.]);self.rng=Random(42);self.command_fail=[]
  self.research_valid=0;self.research_lost=0;self.motion=[];self.last_pose_sample=None
  self.tf=TransformBroadcaster(self);self.static_tf=StaticTransformBroadcaster(self);self.buffer=Buffer();self.listener=TransformListener(self.buffer,self);self.tf_checks={}
  self.pub_base=self.create_publisher(LaserScan,'/heading/scan_baseline',10);self.pub_mock=self.create_publisher(LaserScan,'/heading/scan_mock',10)
  self.pub_research=self.create_publisher(LaserScan,'/heading/scan_research',10);self.pub_diagnostic=self.create_publisher(String,'/heading/research_diagnostics',10)
  self.pub_truth=self.create_publisher(PoseStamped,'/heading/body_truth',10);self.pub_target=self.create_publisher(PoseStamped,'/heading/target_truth',10);self.pub_mode=self.create_publisher(String,'/heading/work_mode',10)
  self.command_pub=self.create_publisher(Float64,'/heading/trajectory_start',1)
  self.create_subscription(ModelStates,'/heading/model_states',self.states,self.sensor_qos)
  self.create_subscription(Odometry,'/heading/body_odometry',self.odometry,self.sensor_qos)
  self.create_subscription(LaserScan,'/heading/scan_raw',self.scan,self.sensor_qos)
  self.timer=self.create_timer(.01,self.tick)
  st=self.cfg['station'];li=self.cfg['sensors']['lidar'];ta=self.cfg['target']
  self.static_tf.sendTransform([self.transform('map','world',[0,0,0],0),self.transform('map','station_link',st['xyz_m'],0),self.transform('station_link','lidar_link',li['xyz_m'],li['rpy_rad'][2]),self.transform('roadheader_base_link','target_link',ta['xyz_m'],0)])
 def seconds(self):
  """读取仿真时钟；无额外输入；返回秒数。"""
  return self.get_clock().now().nanoseconds/1e9
 def transform(self,parent,child,pos,yaw,stamp=None):
  """构造TF变换；输入父子帧、位置米、偏航弧度和时间；返回TransformStamped。"""
  t=TransformStamped();t.header.stamp=stamp or self.get_clock().now().to_msg();t.header.frame_id=parent;t.child_frame_id=child
  t.transform.translation.x,t.transform.translation.y,t.transform.translation.z=map(float,pos)
  t.transform.rotation.x,t.transform.rotation.y,t.transform.rotation.z,t.transform.rotation.w=quat(yaw);return t
 def states(self,m):
  """采集固定站真值；输入Gazebo ModelStates；更新站点历史，无返回值。"""
  if 'robot_01' not in m.name:return
  t=self.seconds();p=m.pose[m.name.index('robot_01')]
  if t<=0:return

  for name in ['station_01']:
   if name in m.name:self.fixed_seen.append(xyz(m.pose[m.name.index(name)]))
 def odometry(self,m):
  """保存带原始时间的机身位姿；输入P3D Odometry；更新历史及TF，无返回值。"""
  t=m.header.stamp.sec+m.header.stamp.nanosec/1e9;p=m.pose.pose
  self.history.append((t,copy.deepcopy(p)))
  self.tf.sendTransform(self.transform('map','roadheader_base_link',xyz(p),rpy(p.orientation)[2],m.header.stamp))
 def phase(self,status):
  """广播实验窗口与实际模型参数；输入状态字符串；返回无。"""
  self.phase_pub.publish(String(data=json.dumps({'status':status,'run_id':self.out.name,'mode':self.args.mode,'start_s':self.start,'end_s':None if self.start is None else self.start+self.args.duration,'duration_s':self.args.duration,'model_config':self.model_meta,'concentration_override':self.args.concentration,'semantics':self.sem,'scenario':self.cfg})))
 def scan(self,m):
  """预热并接收扫描；输入LaserScan；满足窗口条件后入队，无返回值。"""
  ts=m.header.stamp.sec+m.header.stamp.nanosec/1e9
  if self.start is None:
   self.preheat_count+=1
   if self.first_scan is None:self.first_scan=ts;self.stable_since=ts
   if self.last_scan is not None and not .024-1e-9<=ts-self.last_scan<=.026+1e-9:
    self.preheat_gaps.append({'stamp_s':ts,'delta_s':ts-self.last_scan});self.stable_since=ts
   self.last_scan=ts
   ready=self.history and abs(self.history[-1][0]-ts)<=.025 and abs(self.seconds()-ts)<.05 and self.fixed_seen and self.command_pub.get_subscription_count()>0
   if not ready:self.stable_since=ts
   if not ready or ts-self.stable_since<2.:return
   self.start=ts;self.phase('MEASURING')
   if self.args.mode=='motion':self.command_pub.publish(Float64(data=ts))
  if ts>self.start+self.args.duration+1e-6:return
  if self.last_formal is not None and not .024-1e-9<=ts-self.last_formal<=.026+1e-9:self.formal_gaps.append({'stamp_s':ts,'delta_s':ts-self.last_formal})
  self.last_formal=ts;self.received+=1;self.last_received=time.monotonic()
  self.pending.append((m,time.monotonic()));self.max_pending=max(self.max_pending,len(self.pending))
 def tick(self):
  """对齐并处理一帧扫描；无额外输入；更新完成状态，无返回值。"""
  if self.start is None:return
  now=self.seconds();elapsed=now-self.start
  # 每次回调只处理一帧，让里程计、扫描接收与时钟都有执行机会。
  if self.pending and self.history:
   m,arrival=self.pending[0];ts=m.header.stamp.sec+m.header.stamp.nanosec/1e9
   if self.history[-1][0]>=ts or time.monotonic()-arrival>2.:
    self.pending.popleft();tp,p=min(self.history,key=lambda a:abs(a[0]-ts))
    if abs(tp-ts)>.025:self.dropped+=1
    else:
     began=time.perf_counter();self.process(m,ts,p,abs(tp-ts),tp);self.processing_times.append(time.perf_counter()-began)
  for frame in ['world','station_link','lidar_link','roadheader_base_link','target_link']:
   try:
    t=self.buffer.lookup_transform('map',frame,Time());self.tf_checks[frame]=[t.transform.translation.x,t.transform.translation.y,t.transform.translation.z]
   except Exception:pass
  if elapsed>=self.args.duration+.2 and not self.pending:self.done=True
 def process(self,m,ts,p,offset,tp):
  """生成三路观测和诊断；输入扫描、扫描时间、对齐位姿、时间偏差与位姿时间；写记录并发布，无返回值。"""
  elapsed=ts-self.start;mode=route_pose(elapsed,self.route)[1] if self.args.mode=='motion' else 'IDLE'
  self.frame_count+=1;body=xyz(p);angles=rpy(p.orientation);target=[a+b for a,b in zip(body,self.cfg['target']['xyz_m'])]
  lidar=[a+b for a,b in zip(self.cfg['station']['xyz_m'],self.cfg['sensors']['lidar']['xyz_m'])];theory=target[1]-self.target_half_y-lidar[1]
  # 用原始位姿时间差分计算实际速度，与路线指令分别记录。
  velocity=[None,None,None];dt=None
  if self.last_pose_sample is not None and tp>self.last_pose_sample[0]:
   dt=tp-self.last_pose_sample[0];velocity=[(a-b)/dt for a,b in zip(body,self.last_pose_sample[1])]
  self.last_pose_sample=(tp,body)
  command_speed=self.route['speed_m_s'] if mode=='TRAVEL' else 0.
  self.motion.append([ts,tp,offset,*body,*angles,*target,*velocity,dt,command_speed,mode,'P3D_pose_finite_difference'])
  center=len(m.ranges)//2;err=abs(m.ranges[center]-theory)
  self.frames.append([ts,elapsed,mode,len(m.ranges),m.ranges[center],theory,err,offset,*body,*target])
  for pub,pos in [(self.pub_truth,body),(self.pub_target,target)]:
   pm=PoseStamped();pm.header.stamp=m.header.stamp;pm.header.frame_id='map';pm.pose.position.x,pm.pose.position.y,pm.pose.position.z=pos;pm.pose.orientation=p.orientation;pub.publish(pm)
  self.pub_mode.publish(String(data=mode))
  # 三条分支均从同一原始扫描起步，避免重复注入扰动。
  baseline=copy.deepcopy(m);mock=copy.deepcopy(m);research=copy.deepcopy(m);diagnostics=[];record=True
  if record:self.last_record=elapsed
  for i,raw in enumerate(m.ranges):
   valid=math.isfinite(raw) and m.range_min<=raw<=m.range_max;angle=m.angle_min+i*m.angle_increment
   if valid:
    endpoint=[lidar[0]-raw*math.sin(angle),lidar[1]+raw*math.cos(angle),lidar[2]]
    data=path_concentration(lidar,endpoint,self.sem['zones'],self.sem['background_concentration_mg_m3'],prepared_bounds=self.bounds);c=data['path_average_concentration_mg_m3'];zone=data['zone_id']
    if self.args.concentration is not None:c=self.args.concentration;zone='FIXED_CONCENTRATION'
    b=dust_model.measure(raw_range_m=float(raw),concentration_mg_m3=c,enabled=False,rng=self.rng,mode='baseline',config=self.model_cfg);v=dust_model.measure(raw_range_m=float(raw),concentration_mg_m3=c,enabled=True,rng=self.rng,mode='mock',config=self.model_cfg)
    result=dust_model.measure(raw_range_m=float(raw),concentration_mg_m3=c,enabled=True,rng=self.rng,mode='research',config=self.model_cfg)
    observed=result.observed_range_m;observed_valid=result.valid;research.ranges[i]=observed if observed is not None else math.inf
    extra=[observed,observed_valid,result.state,result.transmission,result.optical_depth,result.bias_m,result.noise_m]
    self.research_valid+=observed_valid;self.research_lost+=not observed_valid
    baseline.ranges[i]=b.observed_range_m;mock.ranges[i]=v.observed_range_m;state=v.state;self.valid_beams+=1
    self.baseline_fail+=b.observed_range_m!=raw;self.mock_fail+=abs(v.observed_range_m-raw-.02)>1e-9
    key=(mode,zone);self.sums[key][0]+=1;self.sums[key][1]+=v.observed_range_m-raw;self.sums[key][2]+=(v.observed_range_m-raw)**2
   else:
    c=None;zone='NO_RETURN';state='NO_RETURN';self.invalid_beams+=1;extra=[None,False,'RAW_NO_RETURN',None,None,None,None]
   # 每束诊断只存三个字符；完整数值诊断保留于全帧CSV。
   diagnostics.append(('1' if valid else '0','1' if extra[1] else '0',{'RAW_NO_RETURN':'R','RESEARCH_VALID':'V','RESEARCH_BELOW_THRESHOLD':'T','RESEARCH_OUT_OF_RANGE':'O'}[extra[2]]))
   if record:
    self.writer.writerow([self.frame_count,ts,elapsed,i,angle,raw,raw,baseline.ranges[i],mock.ranges[i],valid,state,zone,c,mode,*body,*angles,*target,offset,theory if i==center else '',err if i==center else '']+extra+[tp,*velocity,dt,command_speed,'P3D_pose_finite_difference']);self.rows+=1
  self.pub_base.publish(baseline);self.pub_mock.publish(mock);self.pub_research.publish(research)
  self.pub_diagnostic.publish(String(data=json.dumps({'stamp_s':ts,'raw_valid':''.join(d[0] for d in diagnostics),'observed_valid':''.join(d[1] for d in diagnostics),'state_codes':''.join(d[2] for d in diagnostics),'codebook':{'R':'RAW_NO_RETURN','V':'RESEARCH_VALID','T':'RESEARCH_BELOW_THRESHOLD','O':'RESEARCH_OUT_OF_RANGE'}})))
 def finish(self):
  """执行验收并保存CSV、Excel及摘要；无额外输入；返回是否通过。"""
  self.file.close();hz=(len(self.frames)-1)/(self.frames[-1][0]-self.frames[0][0]) if len(self.frames)>1 else 0
  mode_set=sorted(set(f[2] for f in self.frames));maxerr=max((f[6] for f in self.frames),default=math.inf)
  summary={'mode':self.args.mode,'frames':len(self.frames),'scan_hz_sim_time':hz,'all_beam_count_1081':all(f[3]==1081 for f in self.frames),'max_center_error_m':maxerr,'max_pose_time_offset_s':max((f[7] for f in self.frames),default=None),'dropped_unaligned_frames':self.dropped,'valid_beams_checked':self.valid_beams,'invalid_beams_preserved':self.invalid_beams,'baseline_failures':self.baseline_fail,'mock_failures':self.mock_fail,'csv_rows':self.rows,'csv_record_hz':hz,'logging_mode':'full_frames','csv_saved_frames':len(self.frames),'csv_beams_per_frame':1081,'processed_scan_hz':40,'work_modes':mode_set,'body_start_y_m':self.frames[0][9] if self.frames else None,'body_end_y_m':self.frames[-1][9] if self.frames else None,'station_fixed':all(math.dist(v,self.cfg['station']['xyz_m'])<1e-9 for v in self.fixed_seen) and bool(self.fixed_seen),'tf_map_lookup':self.tf_checks,'command_failures':self.command_fail,'truth_definition':'Noise-free Gazebo ray first-return is per-beam truth; center ray independently checked analytically; Gazebo P3D native simulation timestamp, nearest pose sample within25ms; map and world identity.','dust_basis':self.sem['concentration_basis']}
  summary.update(warmup={'frames':self.preheat_count,'first_stamp_s':self.first_scan,'formal_start_s':self.start,'gaps':self.preheat_gaps,'stable_required_sim_s':2.0},formal_received_frames=self.received,formal_interval_jitter_count=len(self.formal_gaps),formal_interval_jitter=self.formal_gaps,max_pending_frames=self.max_pending,processing_wall_ms_max=max(self.processing_times,default=0)*1000,processing_wall_ms_mean=sum(self.processing_times)/max(1,len(self.processing_times))*1000,expected_frames=round(self.args.duration*40)+1,failure_reason=self.failure_reason)
  summary['passed']=len(self.frames)>=80 and abs(hz-40)<1 and maxerr<.01 and self.baseline_fail==0 and self.mock_fail==0 and len(self.tf_checks)==5 and summary['station_fixed'] and not self.command_fail
  summary['expected_frame_count_range']=[summary['expected_frames']-1,summary['expected_frames']]
  summary['source_long_gap_count']=sum(g['delta_s']>=.05-1e-9 for g in self.formal_gaps)
  summary['missing_expected_frames']=max(0,summary['expected_frames']-1-self.received)
  summary['passed'] &= self.dropped==0 and self.received==len(self.frames) and summary['expected_frames']-1<=self.received<=summary['expected_frames'] and summary['source_long_gap_count']==0 and self.failure_reason is None
  if self.args.mode=='motion':summary['passed'] &= set(mode_set)=={'IDLE','TRAVEL','CUTTING_SIMULATED'} and summary['body_end_y_m'] is not None and abs(summary['body_end_y_m']-self.route['segments'][-1]['end_y_m'])<.01
  failures=[]
  checks={'frequency_40hz':abs(hz-40)<1,'center_error_under_1cm':maxerr<.01,'beam_count_1081':summary['all_beam_count_1081'],'baseline_values':self.baseline_fail==0,'mock_values':self.mock_fail==0,'tf_frames':len(self.tf_checks)==5,'station_fixed':summary['station_fixed'],'motion_commands':not self.command_fail,'zero_alignment_drops':self.dropped==0,'all_received_processed':self.received==len(self.frames),'window_frame_count':summary['expected_frames']-1<=self.received<=summary['expected_frames'],'no_source_long_gap':summary['source_long_gap_count']==0,'no_runtime_error':self.failure_reason is None}
  if self.args.mode=='motion':checks.update(work_modes=set(mode_set)=={'IDLE','TRAVEL','CUTTING_SIMULATED'},final_position=summary['body_end_y_m'] is not None and abs(summary['body_end_y_m']-self.route['segments'][-1]['end_y_m'])<.01)
  # 速度验收只比较同一工况内部差分，边界时间窗单独计数。
  motion_errors=[];boundary_count=0;missing_velocity=0
  boundaries=[seg['start_s'] for seg in self.route['segments']]+[self.route['segments'][-1]['end_s']]
  for before,row in zip(self.motion,self.motion[1:]):
   if row[15] is None:missing_velocity+=1;continue
   a,b=before[1]-self.start,row[1]-self.start
   if self.args.mode=='motion' and any(a-.05<=edge<=b+.05 for edge in boundaries):boundary_count+=1;continue
   expected=self.route['speed_m_s'] if self.args.mode=='motion' and route_pose((a+b)/2,self.route)[1]=='TRAVEL' else 0.
   motion_errors.append(max(abs(row[12]),abs(row[13]-expected),abs(row[14])))
  summary['motion_validation']={'source':'P3D_pose_finite_difference','checked_intervals':len(motion_errors),'boundary_intervals_excluded':boundary_count,'missing_velocity_intervals':missing_velocity,'max_component_speed_error_m_s':max(motion_errors,default=None),'tolerance_m_s':.001,'boundary_guard_s':.05,'criterion_basis':'既定匀速运动插件内部应恒速；1mm/s为数值一致性门槛，边界±50ms不检验瞬时速度，仍检查端点与几何'}
  checks['actual_velocity_matches_command']=bool(motion_errors) and max(motion_errors)<.001 and missing_velocity==0
  # 每个已处理帧必须完整持久化1081束，不能用在线通过替代记录覆盖。
  checks['full_frame_csv_coverage']=self.rows==len(self.frames)*1081
  summary['failed_checks']=[name for name,ok in checks.items() if not ok]
  summary['passed']=summary['passed'] and not summary['failed_checks']
  if summary['failed_checks'] and not summary['failure_reason']:summary['failure_reason']=', '.join(summary['failed_checks'])
  summary.update(model_name=dust_model.MODEL_NAME,model_version=dust_model.MODEL_VERSION,model_source=dust_model.DATA_SOURCE,model_file=str(Path(dust_model.__file__).resolve()),model_sha256=hashlib.sha256(Path(dust_model.__file__).read_bytes()).hexdigest(),model_config=self.model_meta,model_parameters=self.model_meta,research_valid_beams=self.research_valid,research_lost_beams=self.research_lost,seed=42)
  (self.out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));(self.out/'config_snapshot.yaml').write_text(yaml.safe_dump({'scenario':self.cfg,'semantics':self.sem,'route':self.route,'model_config':self.model_meta,'concentration_override':self.args.concentration,'logging':{'mode':'full_frames','time_gate':False,'expected_beams_per_frame':1081}},allow_unicode=True))
  wb=Workbook();ws=wb.active;ws.title='验收摘要';ws.append(['项目','值'])
  for k,v in summary.items():ws.append([k,json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v])
  ws=wb.create_sheet('逐帧真值');ws.append(['stamp_s','elapsed_s','work_mode','beam_count','center_raw_m','center_theory_m','center_error_m','pose_time_offset_s','body_x_m','body_y_m','body_z_m','target_x_m','target_y_m','target_z_m'])
  for f in self.frames:ws.append(f)
  # 本表仅统计固定偏差Mock，不能解释为研究模型精度。
  ws=wb.create_sheet('分区工况统计');ws.append(['work_mode','zone_id','mock_valid_beam_count','mock_mean_bias_m','mock_RMSE_m'])
  for (mode,zone),(n,total,ss) in sorted(self.sums.items()):ws.append([mode,zone,n,total/n,math.sqrt(ss/n)])
  for ws in wb:
   ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
   for col in ws.columns:ws.column_dimensions[col[0].column_letter].width=24
  # 同一运动记录输出到CSV和Excel，供独立逐项回读。
  ws=wb.create_sheet('运动真值');motion_columns=['stamp_s','pose_stamp_s','pose_time_offset_s','body_x_m','body_y_m','body_z_m','roll_rad','pitch_rad','yaw_rad','target_x_m','target_y_m','target_z_m','actual_vx_m_s','actual_vy_m_s','actual_vz_m_s','velocity_dt_s','command_speed_m_s','work_mode','velocity_source'];ws.append(motion_columns)
  for row in self.motion:ws.append(row)
  with (self.out/'motion_truth.csv').open('w',newline='') as f:
   w=csv.writer(f);w.writerow(motion_columns);w.writerows(self.motion)
  ws=wb.create_sheet('研究汇总');ws.append(['有效回波数','模型失效数','模型版本']);ws.append([self.research_valid,self.research_lost,dust_model.MODEL_VERSION])
  wb.save(self.out/'场景实验报表.xlsx')
  self.phase('COMPLETE' if summary['passed'] else 'FAILED')
  print(json.dumps(summary,ensure_ascii=False,indent=2));print('RESULT',self.out);return summary['passed']

def main():
 """运行扫描实验；输入来自命令行；返回0表示通过、1表示失败。"""
 parser=argparse.ArgumentParser();parser.add_argument('--mode',choices=['static','motion'],default='static');parser.add_argument('--duration',type=float,default=3);parser.add_argument('--output-root',required=True);parser.add_argument('--model-config');parser.add_argument('--concentration',type=float);args=parser.parse_args()
 if args.concentration is not None and (not math.isfinite(args.concentration) or args.concentration<0):parser.error('concentration必须非负且有限')
 # 接收阶段与报表阶段分开，异常后最多调用一次finish。
 rclpy.init();node=None;ok=False
 try:
  node=Experiment(args);deadline=time.monotonic()+180
  try:
   while not node.done and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.1)
   if not node.done:node.failure_reason='wall-clock deadline exceeded; inspect warmup and received counts'
  except Exception as exc:node.failure_reason=type(exc).__name__+': '+str(exc)
  node.timer.cancel()
  try:ok=node.finish()
  except Exception as exc:
   node.failure_reason='report_failure: '+type(exc).__name__+': '+str(exc)
   (node.out/'report_failure.json').write_text(json.dumps({'passed':False,'error':node.failure_reason},ensure_ascii=False))
   node.phase('FAILED')
 finally:
  if node is not None:
   node.file.close();node.destroy_node()
  rclpy.shutdown()
 return 0 if ok else 1
if __name__=='__main__':raise SystemExit(main())
