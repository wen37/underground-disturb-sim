from pathlib import Path
import argparse, csv, json, hashlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Rectangle

def read_csv(path):
    # 功能：读取带表头CSV；输入路径；返回原始行字典。
    with path.open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))

def number(row,key):
    # 功能：转换可空数字；输入行和字段；返回浮点或NaN。
    try:
        return float(row[key])
    except (ValueError,TypeError,KeyError):
        return float('nan')

def read_center_csv(path):
    # 功能：流式筛选中心束；输入CSV路径；返回540号束记录，避免整表入内存。
    with path.open(encoding='utf-8-sig',newline='') as stream:
        return [row for row in csv.DictReader(stream) if row['beam_index']=='540']

def file_hash(path):
    # 功能：分块计算证据哈希；输入文件路径；返回SHA256字符串。
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            digest.update(block)
    return digest.hexdigest()

def save(fig,name,sources,description):
    # 功能：导出图片并登记来源；输入图、名称、源、说明；返回无。
    fig.savefig(OUT/(name+'.png'),dpi=180,bbox_inches='tight',facecolor='white')
    fig.savefig(OUT/(name+'.svg'),bbox_inches='tight',facecolor='white')
    fig.savefig(OUT/(name+'.pdf'),bbox_inches='tight',facecolor='white')
    plt.close(fig)
    MANIFEST[name]={'sources':[{'path':str(p),'sha256':file_hash(p)} for p in sources], 'description':description}

def flow(name,title,labels,note):
    # 功能：绘制明确标记的示意流程；输入标题节点与说明；返回无。
    fig,ax=plt.subplots(figsize=(11,4.3))
    ax.set(xlim=(0,1),ylim=(0,1)); ax.axis('off')
    xs=np.linspace(.1,.9,len(labels))
    for i,(x,label) in enumerate(zip(xs,labels)):
        ax.text(x,.53,label,ha='center',va='center',fontsize=11,bbox=dict(boxstyle='round,pad=.65',fc='#e6eff4',ec='#44758c'))
        if i:
            ax.annotate('',(x-.085,.53),(xs[i-1]+.085,.53),arrowprops={'arrowstyle':'->','color':'#44758c','lw':1.5})
    ax.text(.5,.9,title,ha='center',fontsize=18,weight='bold')
    ax.text(.5,.14,note,ha='center',va='center',fontsize=11,color='#555555')
    save(fig,name,[], '示意图；'+note)

# 使用显式输入目录和字体，避免脚本硬编码个人目录。
parser=argparse.ArgumentParser()
parser.add_argument('--root',type=Path,required=True)
parser.add_argument('--font',type=Path,required=True)
parser.add_argument('--fixed-run',type=Path,required=True,help='固定实验目录，相对root或绝对路径')
parser.add_argument('--scene-run',type=Path,required=True,help='场景实验目录，相对root或绝对路径')
args=parser.parse_args()
ROOT=args.root; OUT=ROOT/'docs'/'figs'; OUT.mkdir(parents=True,exist_ok=True)
font_manager.fontManager.addfont(str(args.font))
plt.rcParams.update({'font.family':font_manager.FontProperties(fname=str(args.font)).get_name(),'font.size':11,'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False,'svg.fonttype':'none','pdf.fonttype':3})
MANIFEST={}
FIXED=(args.fixed_run if args.fixed_run.is_absolute() else ROOT/args.fixed_run)/'measurements.csv'
SCENE=args.scene_run if args.scene_run.is_absolute() else ROOT/args.scene_run
PAPER=ROOT/'research/baseline_consistency_summary.csv'

# 总体技术路线及模块关系属于概念示意，不是实测曲线。
flow('01_route','技术路线｜示意图',['证据核查\n参数分类','独立模型\n解析验证','运动场景\n路径浓度','分层实验\n真实日志','复现交付\n适用边界'],'工程链路、数学一致性、文献依据分开检查；现场粉尘标定仍未完成。')
flow('02_dataflow','模块与数据流｜示意图',['Gazebo\n扫描＋位姿','时间对齐\n几何真值','浓度分区\n路径积分','lidar_dist\n衰减与门限','逐束日志\n统计与图表'],'运动通过几何与路径影响输入；工况标签不自动变为产尘模型。')
flow('05_model','扰动算法｜示意图',['输入检查\n单位与域','路径积分\nτ＝2α∫Cds','相对透射\nT＝exp(−τ)','阈值判断\nT＜0.8失效','有效距离\n或无回波'],'0.8为工程stress阈值；bias＝0、sigma＝0表示未加入未标定距离机制。')

# 坐标几何以场景配置说明，尺寸不是机器CAD。
fig,ax=plt.subplots(figsize=(10,5.8))
ax.add_patch(Rectangle((-1.6,62.2),3.2,11.6,fc='#efd9b3',ec='#8a6d3b',lw=1.4))
ax.add_patch(Rectangle((-.25,62.09),.5,.02,fc='#d67656',ec='#a64c32',lw=3))
ax.scatter([0],[57.1],s=75,color='#347a9c',zorder=5)
ax.plot([0,0],[57.1,62.09],'--',color='#347a9c',lw=2)
ax.annotate('固定雷达\n(0,57.1,1.934)m',(0,57.1),xytext=(1,57.1),arrowprops={'arrowstyle':'-'})
ax.annotate('机身靶板\n初始中心Y＝62.1m',(0,62.1),xytext=(-4,60.8),arrowprops={'arrowstyle':'-'})
ax.text(0,68,'简化外廓\n3.2 × 11.6 × 2.43 m\n初始机身中心Y＝68m',ha='center')
ax.annotate('沿＋Y运动\n至中心Y＝70m',(2.4,73),xytext=(2.4,69),ha='center',arrowprops={'arrowstyle':'->'})
ax.set(xlim=(-4.7,4.7),ylim=(55,76),xlabel='世界X / m',ylabel='世界Y / m',title='雷达、机身、靶板与传播路径｜俯视示意图')
ax.text(.02,.97,'示意图；非CAD、非现场测量\n靶板0.5×0.02×0.5m；光线命中前表面',transform=ax.transAxes,va='top',fontsize=10)
ax.grid(alpha=.15)
save(fig,'03_geometry',[],'按当前场景设计绘制俯视示意；非CAD。位置为配置值，不是现场实测。')

# 运动曲线来自实际仿真日志，首条速度缺失保留为NaN。
motion=read_csv(SCENE/'motion_truth.csv'); start=number(motion[0],'stamp_s')
t=np.array([number(r,'stamp_s')-start for r in motion])
fig,axes=plt.subplots(3,1,figsize=(10,8),sharex=True)
fig.subplots_adjust(hspace=.3,left=.12,right=.96,bottom=.08,top=.91)
axes[0].plot(t,[number(r,'body_y_m') for r in motion],color='#347a9c');axes[0].set_ylabel('机身Y / m')
axes[1].plot(t,[number(r,'actual_vy_m_s') for r in motion],label='位姿差分速度',color='#347a9c')
axes[1].plot(t,[number(r,'command_speed_m_s') for r in motion],'--',label='指令速度',color='#d67656');axes[1].set_ylabel('速度 / (m/s)');axes[1].legend(loc='upper right')
modes={'IDLE':0,'TRAVEL':1,'CUTTING_SIMULATED':2}
axes[2].step(t,[modes.get(r['work_mode'],np.nan) for r in motion],where='post',color='#647f66');axes[2].set_yticks([0,1,2],['静止','行走','模拟截割']);axes[2].set_ylim(-.3,2.4);axes[2].set_xlabel('相对首帧时间 / s')
for ax in axes: ax.grid(alpha=.2)
fig.suptitle('实际仿真记录｜轨迹、速度与工况（非现场实测）',fontsize=17)
save(fig,'04_motion',[SCENE/'motion_truth.csv'],'全部运动记录；时间减首帧stamp；实际速度字段为位姿差分，指令单独显示。')

# 浓度扫描真实输出，透射率与无回波不混为距离偏差。
fixed=read_csv(FIXED)
sweep=sorted([r for r in fixed if r['experiment']=='sweep' and r['mode']=='research'],key=lambda r:number(r,'concentration_mg_m3'))
fig,ax=plt.subplots(figsize=(10,5.3))
x=[number(r,'concentration_mg_m3') for r in sweep]; y=[number(r,'transmission') for r in sweep]
for distance in sorted(set(number(r,'raw_range_m') for r in sweep)):
    subset=[r for r in sweep if number(r,'raw_range_m')==distance]
    ax.plot([number(r,'concentration_mg_m3') for r in subset],[number(r,'transmission') for r in subset],'o-',label=f'距离 {distance:g} m')
ax.axhline(.8,ls='--',color='#d67656',label='工程stress阈值0.8')
invalid=[r for r in sweep if r['valid'].lower()!='true']
ax.scatter([number(r,'concentration_mg_m3') for r in invalid],[number(r,'transmission') for r in invalid],marker='x',s=85,color='#a44035',label='程序输出无回波')
ax.set(xlabel='合成浓度 / (mg/m³)',ylabel='相对透射率 T',title='真实程序输出｜各固定距离的浓度扫描（未经现场标定）');ax.legend(fontsize=9,ncol=2);ax.grid(alpha=.2)
save(fig,'06_sweep_results',[FIXED],f'仅展示sweep/research全部{len(sweep)}条；无回波{len(invalid)}条；没有删除异常或重绘理论数据冒充输出。')

# 取指定中心束的完整时间序列，空回波通过NaN显示断线。
beam=read_center_csv(SCENE/'beam_detail.csv')
fig,axes=plt.subplots(2,1,figsize=(10,7),sharex=True);fig.subplots_adjust(hspace=.3,left=.12,right=.96,top=.9,bottom=.1)
bt=[number(r,'elapsed_s') for r in beam]
axes[0].plot(bt,[number(r,'raw_range_m') for r in beam],label='原始中心束',color='#87949e')
axes[0].plot(bt,[number(r,'research_range_m') if r['observed_valid'].lower()=='true' else np.nan for r in beam],label='研究模型有效回波',color='#347a9c',lw=2)
axes[0].set_ylabel('距离 / m');axes[0].legend()
axes[1].plot(bt,[number(r,'transmission') for r in beam],color='#347a9c');axes[1].axhline(.8,ls='--',color='#d67656');axes[1].set(xlabel='相对首帧时间 / s',ylabel='相对透射率 T')
for ax in axes:ax.grid(alpha=.2)
fig.suptitle('实际仿真输出｜20mg/m³下运动中心光束',fontsize=17)
save(fig,'06b_motion_response',[SCENE/'beam_detail.csv'],f'选择beam_index=540的全部{len(beam)}条；observed_valid=false时距离断线，不填零；阈值为合成stress假设。')

# 论文数据仅比较同组无尘均值一致性，不称绝对精度。
paper=read_csv(PAPER);xx=np.arange(len(paper));fig,ax=plt.subplots(figsize=(11,5.8));fig.subplots_adjust(bottom=.2)
ax.bar(xx-.19,[number(r,'baseline_consistency_rmse_before_m')*1000 for r in paper],.38,label='原始读数相对本组无尘均值',color='#8fb0c2')
ax.bar(xx+.19,[number(r,'baseline_consistency_rmse_after_equation15_m')*1000 for r in paper],.38,label='按式15原符号校正后',color='#d89b80')
ax.set_xticks(xx,[r['particle_group'].replace('μm','') for r in paper]);ax.set(xlabel='原数据粒径分组 / μm',ylabel='相对基线 RMSE / mm',title='论文公开数据｜同组无尘基线一致性诊断')
ax.legend(fontsize=10);ax.grid(axis='y',alpha=.2)
fig.text(.5,.025,'无尘均值不是独立距离真值；此图不复现表5，也不证明设备真实准确度。',ha='center',fontsize=10)
save(fig,'07_paper_consistency',[PAPER],'八组全部展示；含尘有效记录相对各组无尘均值；不作表5复现或独立真值声明。')

# 完整保存每图数据来源和排除规则，便于复现追踪。
(OUT/'data_sources.json').write_text(json.dumps(MANIFEST,ensure_ascii=False,indent=2),encoding='utf-8')
print(f'Generated {len(MANIFEST)} figures in {OUT}')
