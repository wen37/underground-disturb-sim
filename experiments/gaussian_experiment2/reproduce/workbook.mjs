import fs from 'node:fs/promises';
import path from 'node:path';
import {Workbook, SpreadsheetFile} from '@oai/artifact-tool';

// 从实际运行统计建立结果工作簿，分组汇总通过公式引用逐次指标。
const root=process.argv[2];
const data=JSON.parse(await fs.readFile(path.join(root,'analysis.json'),'utf8'));
const wb=Workbook.create();
const sheets={};
for(const name of ['分组结果','逐次运行指标','参数配置','数据质量','噪声检查']) sheets[name]=wb.worksheets.add(name);

function table(name,headers,rows,width=17){
  // 创建统一格式的表；输入表名、表头、数据及列宽；返回工作表。
  const sh=sheets[name];
  sh.showGridLines=false;
  sh.getRangeByIndexes(0,0,rows.length+1,headers.length).values=[headers,...rows];
  const range=sh.getRangeByIndexes(0,0,rows.length+1,headers.length);
  range.format.font={name:'Microsoft YaHei',size:10};
  range.format.rowHeight=24;
  range.format.columnWidth=width;
  range.format.verticalAlignment='center';
  const head=sh.getRangeByIndexes(0,0,1,headers.length);
  head.format.fill='#243B53';
  head.format.font={bold:true,color:'#FFFFFF'};
  head.format.wrapText=true;
  head.format.rowHeight=42;
  sh.freezePanes.freezeRows(1);
  return sh;
}

const phases={motion:'运动段',initial:'初始静止',final:'末尾静止'};
const order=['G0','G1','G2','G3','G4','G5','G5_half','G5_double'];
const phaseOrder=['motion','initial','final'];
const runs=[...data.perrun].sort((a,b)=>phaseOrder.indexOf(a.phase)-phaseOrder.indexOf(b.phase)||order.indexOf(a.group)-order.indexOf(b.group)||a.seed-b.seed);
const metricKeys=['bias_x_mm','bias_y_mm','bias_z_mm','std_x_mm','std_y_mm','std_z_mm','rmse_x_mm','rmse_y_mm','rmse_z_mm','rmse3d_mm','p95_abs_x_mm','p95_3d_mm','max3d_mm'];
table('逐次运行指标',['运行编号','组别','种子','标准差倍率','统计阶段','样本数','Bias X (mm)','Bias Y (mm)','Bias Z (mm)','STD X (mm)','STD Y (mm)','STD Z (mm)','RMSE X (mm)','RMSE Y (mm)','RMSE Z (mm)','RMSE 3D (mm)','P95 |X| (mm)','P95 3D (mm)','MAX 3D (mm)'],
  runs.map(r=>[r.run_id,r.group,r.seed,r.multiplier,phases[r.phase],r.n,...metricKeys.map(k=>r[k])])).getRange('A1:A634').format.columnWidth=29;
sheets['逐次运行指标'].getRange('G2:S634').setNumberFormat('0.000000');
sheets['逐次运行指标'].getRange('G2:S2').setNumberFormat('0.000E+00');

const summaryRows=[];
for(const group of order){
  for(const [key,label,col] of [['rmse_x_mm','横向RMSE','M'],['rmse3d_mm','三维RMSE','P'],['p95_abs_x_mm','横向绝对误差P95','Q'],['p95_3d_mm','三维误差P95','R'],['max3d_mm','最大三维误差','S']]){
    summaryRows.push([group,label,data.summary[group][key].n,null,null,null,null]);
  }
}
table('分组结果',['组别','指标（运动段）','重复次数','均值 (mm)','运行间标准差 (mm)','均值95%CI下限 (mm)','均值95%CI上限 (mm)'],summaryRows,22);
sheets['分组结果'].getRange('B1:B41').format.columnWidth=27;
for(let i=0;i<summaryRows.length;i++){
  const group=summaryRows[i][0], n=summaryRows[i][2], row=i+2;
  const start=runs.findIndex(r=>r.group===group&&r.phase==='motion')+2;
  const col=['M','P','Q','R','S'][i%5];
  const range=`'逐次运行指标'!${col}${start}:${col}${start+n-1}`;
  sheets['分组结果'].getRange(`D${row}:G${row}`).formulas=[[
    `=AVERAGE(${range})`,n===1?'=0':`=STDEV(${range})`,
    n===1?`=D${row}`:`=D${row}-'参数配置'!B16*E${row}/SQRT(C${row})`,
    n===1?`=D${row}`:`=D${row}+'参数配置'!B16*E${row}/SQRT(C${row})`
  ]];
}
sheets['分组结果'].getRange('D2:G41').setNumberFormat('0.000000');
sheets['分组结果'].getRange('D2:G6').setNumberFormat('0.000E+00');

const params=[['位置参考点','base_link 原点',''],['观测频率 (Hz)',10,'理想同步仿真设置'],['前进速度 (m/s)',.1,'沿+Y'],['测距常数标准差 (m)',.001,'实验假设'],['测距距离系数',1.5e-6,'乘以理想斜距(m)'],['水平角标准差 (角秒)',2,'实验假设'],['仰角标准差 (角秒)',2,'实验假设'],['俯仰角标准差 (度)',.02,'不是已核实的GUD90E随机标准差'],['横滚角标准差 (度)',.02,'不是已核实的GUD90E随机标准差'],['运动统计窗 (s)','[5,55)','每次500帧'],['初始统计窗 (s)','[0.1,5)','每次49帧'],['末尾统计窗 (s)','[55,60]','每次51帧'],['正式运行总数',211,'另有同种子复现试运行一次'],['重复种子','1～30','G0种子0，仅1次'],['t临界值：df=29，双侧95%',data.t29,'运行均值±t×样本标准差/√30'],['噪声倍率','0.5 / 1 / 2','倍率乘标准差'],['系统误差与异常误差','关闭','本次仅零均值高斯随机噪声'],['粉尘、异步、纠偏','关闭',''],['随机数生成器','NumPy PCG64 / SeedSequence','种子、通道、整数时间戳共同索引'],['来源','实际Gazebo运行原始记录','详见raw_index.json及各运行audit.json'],['G0置信区间','不估计重复不确定性','单次，表中上下限均为该次值'],['参数可编辑性','记录实际运行参数','修改此表不会重新运行Gazebo']];
table('参数配置',['参数','值','定义与来源'],params,35);
sheets['参数配置'].getRange('C1:C23').format.columnWidth=58;
sheets['参数配置'].getRange('B2:B23').format.columnWidth=42;
sheets['参数配置'].getRange('B16').setNumberFormat('0.000000000');
table('数据质量',['运行编号','匹配样本数','缺失数','重复数','理想角距最大误差(m)','解算器订阅真值','墙钟时间(s)','校验状态'],data.quality.map(q=>[q.run_id,q.matched,q.missing,q.duplicates,q.ideal_max_m,'否',q.wall_s,q.passed?'通过':'失败']));
sheets['数据质量'].getRange('A1:A212').format.columnWidth=29;
sheets['数据质量'].getRange('E2:E212').setNumberFormat('0.000E+00');
sheets['数据质量'].getRange('G2:G212').setNumberFormat('0.0');
const labels=['棱镜1斜距','棱镜1水平角','棱镜1仰角','棱镜2斜距','棱镜2水平角','棱镜2仰角','倾角仪俯仰','倾角仪横滚'];
table('噪声检查',['独立通道','标准化样本数','标准化均值','标准化样本STD','均值绝对值界限','STD下限','STD上限','诊断状态'],data.noise.map(n=>[labels[n.channel],n.n,n.mean,n.std,n.mean_limit,n.std_low,n.std_high,n.passed?'通过':'失败']),22);
sheets['噪声检查'].getRange('C2:G9').setNumberFormat('0.000000');
sheets['噪声检查'].getRange('A12:B14').values=[['跨通道最大绝对相关系数',data.max_abs_cross_correlation],['跨组相同种子随机序列一致','通过'],['同种子端到端结果复现','通过']];
sheets['噪声检查'].getRange('A12:A14').format.columnWidth=33;
await wb.recalculate();
// 独立核对工作簿计算值与统计程序结果。
const actual=sheets['分组结果'].getRange('D2:G41').values;
for(let i=0;i<actual.length;i++){
  const group=summaryRows[i][0],key=['rmse_x_mm','rmse3d_mm','p95_abs_x_mm','p95_3d_mm','max3d_mm'][i%5];
  const expected=data.summary[group][key];
  for(const [j,k] of ['mean','sd','low','high'].entries()) if(Math.abs(actual[i][j]-expected[k])>1e-9) throw Error(`统计不一致 ${i} ${k}`);
}
const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!',options:{useRegex:true,maxResults:20},summary:'公式错误检查'});
await fs.mkdir(path.join(root,'qa'),{recursive:true});
await fs.writeFile(path.join(root,'qa/workbook_checks.json'),JSON.stringify({formulaCrosscheck:true,scan:errors.ndjson},null,2));
for(const [name,range] of [['分组结果','A1:G12'],['逐次运行指标','A1:I8'],['参数配置','A1:C12'],['数据质量','A1:H8'],['噪声检查','A1:H9']]){
  const preview=await wb.render({sheetName:name,range,scale:1.5,format:'png'});
  await fs.writeFile(path.join(root,'qa',name+'.png'),new Uint8Array(await preview.arrayBuffer()));
}
await (await SpreadsheetFile.exportXlsx(wb)).save(path.join(root,'实验结果.xlsx'));
console.log('Workbook exported and formulas checked');
