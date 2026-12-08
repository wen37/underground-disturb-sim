"""Independent saved-row checks; no ROS, production integration function not imported."""
import argparse,csv,json,math
from collections import Counter
from pathlib import Path
from openpyxl import load_workbook
import yaml


def concentration(raw, angle, cfg):
    """独立切分积分；输入距离、角度和快照；返回路径平均浓度。"""
    if cfg.get('concentration_override') is not None:return cfg['concentration_override']
    sem=cfg['semantics'];scene=cfg['scenario']
    origin=[a+b for a,b in zip(scene['station']['xyz_m'],scene['sensors']['lidar']['xyz_m'])]
    delta=[-raw*math.sin(angle),raw*math.cos(angle),0.]
    cuts={0.,1.};boxes=[]
    for z in sem['zones']:
        lo=[min(p[0] for p in z['polygon_xy_m']),min(p[1] for p in z['polygon_xy_m']),z['z_min_m']]
        hi=[max(p[0] for p in z['polygon_xy_m']),max(p[1] for p in z['polygon_xy_m']),z['z_max_m']]
        boxes.append((lo,hi,z['respirable_concentration_mg_m3']))
        for a,b,o,d in zip(lo,hi,origin,delta):
            if d:
                for edge in [a,b]:
                    t=(edge-o)/d
                    if 0<t<1:cuts.add(t)
    total=0.;cuts=sorted(cuts)
    for a,b in zip(cuts,cuts[1:]):
        mid=[o+(a+b)*d/2 for o,d in zip(origin,delta)];value=sem['background_concentration_mg_m3']
        for lo,hi,c in boxes:
            if all(l<=v<h for l,v,h in zip(lo,mid,hi)):value=c
        total+=(b-a)*value
    return total

def expected_research(raw, c, params):
    """独立计算确定性研究期望；输入距离、浓度和参数；返回距离或空、透射率、光学厚度。"""
    # v1独立复算交接幂律，不导入生产适配器，不施加丢点阈值。
    if params.get('model_kind') == 'peer_phase_distance_only':
        assert 0 < raw <= params['max_input_range_m']
        assert 0 <= c <= params['max_concentration_mg_m3']
        q = params['phase_b'] * max(c, 1e-9) ** params['phase_p']
        tau = 2.0 * params['extinction_per_mg_m3_m_inv'] * c * raw
        return raw * (1.0 + q), math.exp(-tau), tau
    assert params['noise_sigma_m']==0, '随机配置不支持逐束确定性验收'
    assert raw<=params['max_input_range_m'] and c<=params['max_concentration_mg_m3']
    tau=params['path_multiplier']*params['extinction_per_mg_m3_m_inv']*c*raw
    transmission=math.exp(-tau);observed=raw+params['bias_m']
    if transmission<params['detection_ratio_threshold'] or not 0<observed<=params['max_input_range_m']:observed=None
    return observed,transmission,tau


def check_frame_coverage(frame_beams, frame_stamps, row_count, summary, motion, beam_count=1081):
    """核对持久化覆盖；输入帧束集合、时间、行数、摘要、运动记录；返回追溯模式和实测频率。"""
    mode=summary.get('logging_mode','legacy_sampled_frames')
    assert all(beams==set(range(beam_count)) for beams in frame_beams.values()), 'CSV帧内缺束或束号异常'
    assert row_count==sum(len(beams) for beams in frame_beams.values()), 'CSV含重复帧束'
    stamps=[frame_stamps[k] for k in sorted(frame_stamps)]
    hz=(len(stamps)-1)/(stamps[-1]-stamps[0]) if len(stamps)>1 else 0.
    if mode=='full_frames':
        assert set(frame_beams)==set(range(1,summary['frames']+1)), 'CSV帧ID不连续或缺帧'
        assert len(frame_beams)==summary['frames'] and row_count==summary['frames']*beam_count
        assert len(motion)==len(stamps)
        for key,pose in enumerate(motion,1):assert abs(frame_stamps[key]-float(pose['stamp_s']))<1e-9
        assert abs(hz-summary['csv_record_hz'])<1e-9
    else:
        assert mode=='legacy_sampled_frames', '未知追溯模式'
    return mode,hz

def audit(folder):
    """独立复算保存的实验；输入结果目录；失败抛出断言，成功返回审计摘要。"""
    folder=Path(folder);summary=json.loads((folder/'summary.json').read_text())
    cfg=yaml.safe_load((folder/'config_snapshot.yaml').read_text());zones=cfg['semantics']['zones']
    origin=[a+b for a,b in zip(cfg['scenario']['station']['xyz_m'],cfg['scenario']['sensors']['lidar']['xyz_m'])]
    frame_beams={};frame_stamps={}
    rows=0;observed=set();modes=set();frame_ids=set();previous_y=None
    with (folder/'beam_detail.csv').open() as f:
        for r in csv.DictReader(f):
            rows+=1;raw=float(r['raw_range_m']);angle=float(r['angle_rad']);modes.add(r['work_mode']);frame_ids.add(r['frame_id'])
            # 在任何有效性分支之前计数，原始无回波也必须逐束保存。
            fid=int(r['frame_id']);beam=int(r['beam_index']);stamp=float(r['stamp_s'])
            beams=frame_beams.setdefault(fid,set());assert beam not in beams, '重复帧束记录';beams.add(beam)
            assert fid not in frame_stamps or frame_stamps[fid]==stamp
            frame_stamps[fid]=stamp
            if r['valid']=='False':
                # 原始无效值沿基线和Mock保留，研究CSV以空值和状态表示。
                assert r['zone_id']=='NO_RETURN' and r['observed_valid']=='False' and not r['research_range_m']
                assert r['research_state']=='RAW_NO_RETURN'
                for key in ['baseline_range_m','mock_range_m']:
                    value=float(r[key]);assert (math.isnan(raw) and math.isnan(value)) or raw==value
                continue
            assert float(r['baseline_range_m'])==raw
            assert abs(float(r['mock_range_m'])-raw-.02)<1e-6
            delta=[-raw*math.sin(angle),raw*math.cos(angle),0.]
            boxes=[];cuts={0.,1.}
            for z in zones:
                lo=[min(p[0] for p in z['polygon_xy_m']),min(p[1] for p in z['polygon_xy_m']),z['z_min_m']]
                hi=[max(p[0] for p in z['polygon_xy_m']),max(p[1] for p in z['polygon_xy_m']),z['z_max_m']]
                boxes.append((lo,hi,z['respirable_concentration_mg_m3'],z['zone_id']))
                for a,b,o,d in zip(lo,hi,origin,delta):
                    if abs(d)>1e-12:
                        for edge in [a,b]:
                            t=(edge-o)/d
                            if 0<t<1:cuts.add(t)
            total=0.;hit=set();cuts=sorted(cuts)
            for a,b in zip(cuts,cuts[1:]):
                mid=[o+(a+b)/2*d for o,d in zip(origin,delta)];c=cfg['semantics']['background_concentration_mg_m3']
                for lo,hi,value,name in boxes:
                    if all(l<=v<h for l,v,h in zip(lo,mid,hi)):c=value;hit.add(name)
                total+=(b-a)*c
            if cfg.get('concentration_override') is not None:total=cfg['concentration_override']
            assert abs(total-float(r['path_average_concentration_mg_m3']))<1e-8
            # 浓度mg/m³、距离m进入独立消光计算，透射率与光学厚度无量纲。
            want,trans,tau=expected_research(raw,total,cfg['model_config'])
            assert (r['observed_valid']=='True')==(want is not None)
            assert (not r['research_range_m']) if want is None else abs(float(r['research_range_m'])-want)<1e-9
            assert abs(float(r['transmission'])-trans)<1e-12 and abs(float(r['optical_depth'])-tau)<1e-12
            assert float(r['noise_m'])==0
            expected_state='RESEARCH_VALID' if want is not None else ('RESEARCH_BELOW_THRESHOLD' if trans<cfg['model_config']['detection_ratio_threshold'] else 'RESEARCH_OUT_OF_RANGE')
            assert r['research_state']==expected_state
            assert r['zone_id']=='FIXED_CONCENTRATION' if cfg.get('concentration_override') is not None else set(r['zone_id'].split('|'))==(hit or {'NONE'});observed.update(hit)
            for axis,offset in zip('xyz',cfg['scenario']['target']['xyz_m']):
                assert abs(float(r[f'target_{axis}_m'])-float(r[f'body_{axis}_m'])-offset)<1e-9
            assert float(r['pose_time_offset_s'])<=.025
            if r['beam_index']=='540':
                assert float(r['center_error_m'])<.01
                y=float(r['body_y_m'])
                if previous_y is not None:assert y>=previous_y-1e-9
                previous_y=y
    wb=load_workbook(folder/'场景实验报表.xlsx',read_only=True,data_only=True)
    assert wb['逐帧真值'].max_row==summary['frames']+1
    stats=list(wb['分区工况统计'].values)[1:]
    assert sum(row[2] for row in stats)==summary['valid_beams_checked']
    for row in stats:assert abs(row[3]-.02)<1e-9 and abs(row[4]-.02)<1e-9
    assert list(wb['研究汇总'].values)[1][:2]==(summary['research_valid_beams'],summary['research_lost_beams'])
    with (folder/'motion_truth.csv').open() as f:motion=list(csv.DictReader(f))
    assert len(motion)==summary['frames'] and wb['运动真值'].max_row==len(motion)+1
    for row,excel in zip(motion,list(wb['运动真值'].values)[1:]):
        assert abs(float(row['stamp_s'])-excel[0])<1e-9
        assert abs(float(row['pose_stamp_s'])-excel[1])<1e-9
        assert float(row['pose_time_offset_s'])<=.025
    # 从保存的原始位姿重新差分，速度单位为m/s。
    for prev,row in zip(motion,motion[1:]):
        dt=float(row['pose_stamp_s'])-float(prev['pose_stamp_s'])
        if dt>0:
            for axis in 'xyz':assert abs(float(row['actual_v'+axis+'_m_s'])-(float(row['body_'+axis+'_m'])-float(prev['body_'+axis+'_m']))/dt)<1e-9
        else:raise AssertionError('非首帧位姿时间未递增，不能得到有效差分速度')
        # 独立按路线区间判定指令，避免只核对生产方保存的数值。
        start=summary['warmup']['formal_start_s'];elapsed=float(row['stamp_s'])-start
        travel=next(seg for seg in cfg['route']['segments'] if seg['work_mode']=='TRAVEL')
        command=cfg['route']['speed_m_s'] if summary['mode']=='motion' and travel['start_s']<=elapsed<travel['end_s'] else 0.
        assert abs(float(row['command_speed_m_s'])-command)<1e-12
        a,b=float(prev['pose_stamp_s'])-start,float(row['pose_stamp_s'])-start
        edges=[seg['start_s'] for seg in cfg['route']['segments']]+[cfg['route']['segments'][-1]['end_s']]
        if summary['mode']=='static' or not any(a-.05<=edge<=b+.05 for edge in edges):
            expected=cfg['route']['speed_m_s'] if summary['mode']=='motion' and travel['start_s']<=(a+b)/2<travel['end_s'] else 0.
            assert max(abs(float(row['actual_vx_m_s'])),abs(float(row['actual_vy_m_s'])-expected),abs(float(row['actual_vz_m_s'])))<.001
    wb.close();assert rows==summary['csv_rows']
    traceability_mode,saved_hz=check_frame_coverage(frame_beams,frame_stamps,rows,summary,motion)
    result={'run':folder.name,'passed':True,'csv_rows_audited':rows,'saved_frames':len(frame_ids),'traceability_mode':traceability_mode,'full_frame_traceability':traceability_mode=='full_frames','saved_frame_hz':saved_hz,'observed_zones':sorted(observed),'unsampled_zones':sorted(set(z['zone_id'] for z in zones)-observed),'work_modes':sorted(modes),'excel_counts_match':True}
    (folder/'independent_audit.json').write_text(json.dumps(result,indent=2)+'\n');return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('results',type=Path,nargs='+');args=p.parse_args()
    print(json.dumps([audit(folder) for folder in args.results],indent=2))
