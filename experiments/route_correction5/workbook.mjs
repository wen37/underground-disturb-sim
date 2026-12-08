import fs from 'node:fs/promises';
import path from 'node:path';
import {Workbook, SpreadsheetFile} from '@oai/artifact-tool';

// 读取评价器生成的数值，生成可追溯的七工况工作簿。
const root = process.argv[2];
const data = JSON.parse(await fs.readFile(path.join(root, '结果数据.json'), 'utf8'));
const wb = Workbook.create();
function sheet(name, rows) {
    // 输入表名和二维数值，返回格式化工作表。
    const sh = wb.worksheets.add(name);
    const all = sh.getRangeByIndexes(0, 0, rows.length, rows[0].length);
    all.values = rows;
    all.format.columnWidth = 23;
    const head = sh.getRangeByIndexes(0, 0, 1, rows[0].length);
    head.format.fill = '#204A56';
    head.format.font = {bold: true, color: '#FFFFFF'};
    head.format.rowHeight = 32;
    sh.freezePanes.freezeRows(1);
    sh.showGridLines = false;
    return sh;
}
const labels = {
    run:'工况与模式', x0_m:'初始真值X(m)', yaw0_deg:'初始真值航向(°)', x10_mm:'10m真值X(mm)',
    yaw10_deg:'10m真值航向(°)', converged:'收敛', entry_m:'收敛距离(m)', confirm_m:'确认距离(m)',
    next_exit_m:'再次越界(m)', tail_x_mm:'末段最大|X|(mm)', tail_yaw_deg:'末段最大|航向|(°)',
    max_x_mm:'全程最大|X|(mm)', growth_mm:'最大向外增量(mm)', overshoot_mm:'越线超调(mm)',
    rms_x_mm:'横向RMSE(mm)', rms_yaw_deg:'航向RMSE(°)', peak_deg_s:'峰值角速度(°/s)',
    saturated:'限幅指令数', commands:'运动段生效指令数', sat_fraction:'限幅占比',
    x5_mm:'5m真值X(mm)', yaw5_deg:'5m真值航向(°)', start_s:'开始生效(s)', end_s:'10m终点(s)',
    captured_arc_m:'采集总弧长(m)', captured_gt_n:'采集真值条数', analytic_x_m:'解析X最大残差(m)',
    analytic_y_m:'解析Y最大残差(m)', analytic_yaw_deg:'解析航向最大残差(°)', matched:'定位同戳配对数',
    missing_truth:'未匹配真值数', invalid:'全日志无效解算数', missing_estimate:'运动段缺失解算数',
    missing_input:'运动段缺失观测条数', invalid_motion:'运动段无效解算数', duplicates:'重复有效时间戳数',
    max_dt_ns:'最大配对时差(ns)', max_dx_mm:'定位最大|ΔX|(mm)', max_dyaw_deg:'定位最大|Δ航向|(°)',
    rejected:'控制拒绝更新数', unmatched_applied:'未核对生效指令数', watchdog:'超时停车次数', hz:'有效定位频率(Hz)',
    control_inputs:'控制订阅核验', command_match:'实际指令匹配', no_timeout:'无超时停车', within_limit:'角速度限幅',
    motion_inputs_complete:'运动段观测完整', exact_truth:'真值同戳配对', localization:'定位残差验收', analytic:'解析轨迹验收',
    pair:'工况对', mode:'模式', max_mirror_x_mm:'镜像X最大差(mm)', max_mirror_yaw_deg:'镜像航向最大差(°)'
};
function fromRecords(name, records) {
    // 输入记录列表，按原始顺序导出全部字段；返回表实例。
    const keys = Object.keys(records[0]);
    return sheet(name, [keys.map(k=>labels[k] ?? k), ...records.map(r=>keys.map(k=>r[k]))]);
}
const pair = sheet('开关配对', [['工况','关闭收敛','开启收敛','开启收敛距离(m)','关闭末段横向(mm)','开启末段横向(mm)','开启末段航向(°)'],
    ...Array.from({length:7},(_,i)=>['C'+i,null,null,null,null,null,null])]);
fromRecords('14次运行',data.rows);
for(let i=0; i<7; i++){
    const off=2+2*i, on=off+1;
    pair.getRange('B'+(2+i)+':G'+(2+i)).formulas=[['F'+off,'F'+on,'G'+on,'J'+off,'J'+on,'K'+on].map(ref=>"='14次运行'!"+ref)];
}
pair.getRange('D2:G8').setNumberFormat('0.0000');
fromRecords('定位与控制质量',data.quality);
fromRecords('程序验收',data.gates);
fromRecords('镜像响应',data.mirror);
sheet('检查点',[['工况','行驶距离(m)','真值X(mm)','真值航向(°)'],...data.rows.flatMap(r=>[[r.run,5,r.x5_mm,r.yaw5_deg],[r.run,10,r.x10_mm,r.yaw10_deg]])]);
sheet('配置',[['参数','实验值','单位'],['前进速度',.1,'m/s'],['前视距离',2,'m'],['增益',.5,'1/s'],['角速度限幅',3,'°/s'],
    ['横向容差',20,'mm'],['航向容差',.5,'°'],['持续保持距离',1,'m'],['运动评价窗',10,'m'],['起始Y',85,'m'],['定位与控制',10,'Hz'],['噪声与粉尘','关闭',''],['定位输入','同步双棱镜＋双轴倾角仪','']]);
const idx = sheet('逐帧索引',[['运行','原始观测与真值','定位估计与真值逐帧残差','指令生效核对'],...data.rows.map(r=>[r.run,...['raw.jsonl.gz','定位逐帧.csv','指令核对.csv'].map(f=>'runs/'+r.run+'/'+f)])]);
idx.getRange('B1:D15').format.columnWidth=35;
await wb.recalculate();
const expected=data.rows[11].entry_m;
if(Math.abs(pair.getRange('D7').values[0][0]-expected)>1e-9)throw Error('C5汇总不一致');
await (await SpreadsheetFile.exportXlsx(wb)).save(path.join(root,'实验结果.xlsx'));
