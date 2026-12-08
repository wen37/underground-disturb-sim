"""从指定运行快照和CSV生成可追溯报告，不重新进行实验计算。"""
import csv
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager


def read_rows(path):
    """读结果表；输入路径；返回行列表，缺文件返回空表。"""
    if not path.exists():
        return []
    with path.open(encoding='utf-8-sig') as stream:
        return list(csv.DictReader(stream))


def format_cell(value):
    """简化表格数字显示；输入单元格；返回六位有效数字文本。"""
    try:
        return format(float(value), '.6g') if value != '' else ''
    except (ValueError, TypeError):
        return str(value)


def table(rows, columns):
    """生成Markdown表；输入记录和字段；返回文本。"""
    return '\n'.join(['|'+'|'.join(columns)+'|','|'+'|'.join(['---']*len(columns))+'|',*['|'+'|'.join(format_cell(r.get(c,'')) for c in columns)+'|' for r in rows]])


def generate_report(run):
    """校验历史文件并制图；输入运行目录；返回新报告目录。"""
    manifest=json.loads((run/'manifest.json').read_text())
    # 对记录过的运行文件逐一校验；拒绝混用被改动的历史结果。
    checked=manifest.get('files_sha256',{})
    if not checked:
        raise ValueError('该旧运行没有完整快照哈希，请用新统一入口建立运行；不自动补造来源')
    for relative,digest in checked.items():
        if hashlib.sha256((run/relative).read_bytes()).hexdigest()!=digest:
            raise ValueError('运行文件哈希变化：'+relative)
    out=run/'reports'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:6])
    out.mkdir(parents=True,exist_ok=False)
    font=Path(__file__).resolve().parent.parent/'assets/chinese_font.ttc'
    font_manager.fontManager.addfont(str(font))
    family=font_manager.FontProperties(fname=str(font)).get_name()
    plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':[family], 'axes.unicode_minus':False,'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42,'svg.fonttype':'none'})
    params=json.loads((run/'tables_snapshot/coefficients.json').read_text())
    cfg=json.loads((run/'config_snapshot/analysis.json').read_text())
    images=[]

    def save(fig,name):
        """保存同一图形多格式；输入图和名称；返回无。"""
        for ext in ['png','pdf','svg']:
            fig.savefig(out/(name+'.'+ext),dpi=300,bbox_inches='tight')
        plt.close(fig)
        images.append(name+'.png')

    def curves(rows,x,y,title,ylabel,name,filter_fn=lambda r:True):
        """按粒径绘图；输入落盘数据、字段和标题；返回无。"""
        if not rows:
            return
        fig,ax=plt.subplots(figsize=(7.4,4.6),layout='constrained')
        for group in params['groups']:
            selected=sorted([r for r in rows if r['group']==group and filter_fn(r) and r.get(y) not in ['',None]],key=lambda r:float(r[x]))
            if selected:
                ax.plot([float(r[x]) for r in selected],[float(r[y]) for r in selected],label=group+' μm',marker='o' if name=='E2_difference' else None,markersize=4)
        ax.set(xlabel='质量浓度（mg/m³）',ylabel=ylabel,title=title)
        ax.legend(fontsize=8,ncol=2)
        save(fig,name)

    a=read_rows(run/'E1_results.csv')
    curves(a,'concentration_mg_m3','beta','论文参数复算：消光系数','β（1/m）','E1_beta')
    curves(a,'concentration_mg_m3','transmittance',f'论文参数复算：{cfg["comparison_path_length_m"]} m比较光程透射比','T=P/P0（无量纲）','E1_transmittance')
    curves(a,'concentration_mg_m3','physical_cutoff_m',f'论文参数复算：阈值{cfg["gamma0"]}截止长度','截止长度（m）','E1_cutoff')
    a=read_rows(run/'E3_results.csv')
    curves(a,'concentration_mg_m3','relative_index','论文参数复算：表3.4相对折射率','相对折射率（无量纲）','E3_index',lambda r:r['version']=='table3_4' and r['interpretation']=='ratio_is_nprime_over_n')
    curves(a,'concentration_mg_m3','relative_index','论文参数复算：其余7组放大（125–150组见全图）','相对折射率（无量纲）','E3_index_zoom',lambda r:r['group']!='125-150' and r['version']=='table3_4' and r['interpretation']=='ratio_is_nprime_over_n')
    for meaning in ['ratio_is_nprime_over_n','ratio_is_n_over_nprime']:
        curves(a,'concentration_mg_m3','correction_m_per_measured_m','论文参数复算：'+('r=n′/n' if meaning=='ratio_is_nprime_over_n' else 'r=n/n′'),'改正量（m/每米实测距离）','E3_'+meaning,lambda r:r['version']=='table3_4' and r['interpretation']==meaning)
    e2=read_rows(run/'E2_comparison.csv')
    curves(e2,'concentration_mg_m3','paper_minus_mie_T','论文经验式与合成Mie模型：可辨认观测支持内','T论文−T_Mie（无量纲）','E2_difference')
    residual=read_rows(run/'E4_power_residuals.csv')
    observed={p['point_id']:p for p in read_rows(run/'digitized_snapshot/figure3_10.csv')}
    for i,group in enumerate(params['groups']):
        selected=[r for r in residual if r['group']==group]
        if not selected:
            continue
        fig,ax=plt.subplots(figsize=(7.4,4.3),layout='constrained')
        for model,color in [('exponential','#216b9b'),('inverse_quadratic','#c67824')]:
            data=sorted([r for r in selected if r['model']==model],key=lambda r:float(r['concentration_mg_m3']))
            x=[float(r['concentration_mg_m3']) for r in data]
            if model=='exponential':
                ax.errorbar(x,[float(r['observed_T']) for r in data],xerr=[float(observed[r['point_id']]['concentration_uncertainty_mg_m3']) for r in data],yerr=[float(observed[r['point_id']]['value_uncertainty']) for r in data],fmt='o',ms=3,color='black',elinewidth=.6,capsize=2,label='图读观测及像素估读界')
            label='指数' if model=='exponential' else '倒二次'
            ax.plot(x,[float(r['fitted_T']) for r in data],color=color,label=label+'本次拟合')
            ax.plot(x,[float(r['paper_T']) for r in data],color=color,ls='--',label=label+'表3.2')
        ax.set(xlabel='质量浓度（mg/m³）',ylabel='T=P/P0',title=f'论文图像数字化拟合内复核：{group} μm')
        ax.legend(fontsize=8)
        save(fig,f'E4_power_D{i+1}')
    metrics=read_rows(run/'E4_correction_metrics.csv')
    if metrics:
        fig,ax=plt.subplots(figsize=(7.4,4.2),layout='constrained')
        x=list(range(len(metrics)))
        ax.plot(x,[float(r['paper_metric_percent']) for r in metrics],'o-',label='图内复算式3.30')
        ax.plot(x,[float(r['table3_6_percent']) for r in metrics],'s--',label='论文表3.6')
        ax.set_xticks(x,[r['group'] for r in metrics],rotation=25)
        ax.set(xlabel='粒径组 μm（分类坐标）',ylabel='式3.30指标（%）',title='论文图像数字化：图内校正效果复核')
        ax.legend()
        save(fig,'E4_accuracy')
    versions=read_rows(run/'E3_version_difference.csv')
    curves(versions,'concentration_mg_m3','delta_relative_index','论文参数复算：表3.5减表3.4','相对折射率差','E3_version_difference')
    coeff=read_rows(run/'E2_coefficients.csv')
    if coeff:
        fig,ax=plt.subplots(figsize=(7.4,4.3),layout='constrained')
        for key,label in [('paper_slope_per_mg_m3','论文表3.3'),('mie_slope_per_mg_m3','阶段1合成Mie')]:
            ax.plot([float(r['representative_diameter_um']) for r in coeff],[float(r[key]) for r in coeff],'o-',label=label)
        ax.set(xlabel='用于映射的代表直径（μm）',ylabel='β浓度斜率（m²/mg）',yscale='log',title='模型对照：质量消光响应斜率')
        ax.legend()
        save(fig,'E2_slopes')
    if residual:
        fig,axs=plt.subplots(2,1,figsize=(7.4,7),layout='constrained')
        for ax,model in zip(axs,['exponential','inverse_quadratic']):
            for group in params['groups']:
                data=[r for r in residual if r['group']==group and r['model']==model]
                ax.scatter([float(r['concentration_mg_m3']) for r in data],[float(r['residual_T']) for r in data],s=15,label=group)
            ax.axhline(0,color='gray',lw=.7)
            ax.set(xlabel='质量浓度（mg/m³）',ylabel='拟合值−图读值',title=model+'：拟合内残差')
        axs[0].legend(ncol=4,fontsize=7)
        save(fig,'E4_residuals')
    fits=read_rows(run/'E4_power_fits.csv')
    audit=json.loads((run/'audit.json').read_text())
    fit_by_group={g:{v['model']:v for v in fits if v['group']==g and v['status']=='FIT_IN_SAMPLE'} for g in params['groups']}
    exp_better=sum(float(v['exponential']['rmse'])<float(v['inverse_quadratic']['rmse']) for v in fit_by_group.values() if len(v)==2)
    text=['# 第三章模型复算与图表结果复核报告','',
          '本轮覆盖第三章3.1及3.2的相关理论、衰减回归和测距改正；不包含第五章、3.3 CFD或克里金应用。',
          '数据分为论文参数复算、论文图像数字化、合成参数模型计算。没有新增实测数据。',
          '## 完成状态','',
          table([{'实验':e,'状态':'已计算；实际输出文件见本运行目录'} for e in manifest['experiments']],['实验','状态']),
          'E4绝对测距改正仍缺少第三章实测距离及相对折射率唯一映射；完成的是图内观测与校正点复核，不是独立实测验证。',
          '## 参数、公式和适用条件','',
          f'表3.3来源PDF86/印刷74页：β=a₀+a₁C；式3.28为T=exp(−βL)，式3.29为L_cutoff=−ln(gamma0)/β。本轮gamma0={cfg["gamma0"]}，L={cfg["comparison_path_length_m"]} m仅为比较设置。参数完整原表在tables_snapshot/coefficients.json。',
          '图3.10纵轴虽然写作衰减比例，数值由1下降，对应T而非1−T。原图标记重叠处不补造观测，排除点保留在digitized_snapshot。',
          '表3.1的45–63/63–90与回归表45–60/60–90不一致；映射只用于对照，不称为相同实测粒径分布。',
          '图读区间是可辨认观测覆盖区间，不等于已确认模型适用域。各组取点和像素校准见digitized_snapshot/point_review.csv及calibration.json。',
          '## E1 衰减与截止长度','',
          '正斜率对应浓度增加、β增加和截止长度减小，与图3.14及3.15所示方向一致。零浓度负截距和非零截距按原表保留，不能解释为无尘真实吸收。β≤0不报告有效物理截止长度。',
          table(read_rows(run/'E1_zero_diagnostics.csv'),['group','beta','transmittance','physical_cutoff_m','status']),
          '## E3 相对折射率与单位距离改正','',
          '式3.26/3.27的δd=D−D′是加回改正量；本项目error=D′−D，corrected=D′+correction。r=n′/n时每米实测距离改正r−1；相反定义时为1/r−1。两种解释分别保留。',
          '表3.4的125–150组b₂=2.18649×10⁻⁶，表3.5为2.1845×10⁻⁶；212–250组b₁也有末位差异。125–150组在C=100时表3.4给出r=1.02094707，与图3.17约1.000量级的曲线存在明显不一致。未改变原系数。',
          '## E2 与Mie模型对照','',
          'Mie保留阶段1合成材料参数600 nm、1000 kg/m³、n=1.5、k=0.1、介质折射率1、光程1 m；这些不是煤样标定值。阶段1副本和哈希见stage1_snapshot及E2_source.json。',
          '表3.3斜率随粒径组增大；当前Mie合成设置的质量消光斜率总体相反。原因分析必须区分单粒子截面与固定质量浓度下的数密度，β=3CQext/(2ρd)，不能只凭截面变大推断总消光变大。两模型的差异不构成真实煤尘物理优劣判断。',
          'E2保留48行；可比行数及范围外原因见E2_checks.json。零浓度诊断见E1_zero_diagnostics.csv，不混入范围内模型比较。',
          table(read_rows(run/'E2_coefficients.csv'),['group','representative_diameter_um','paper_slope_per_mg_m3','mie_slope_per_mg_m3','range_lower_mg_m3','range_upper_mg_m3']),
          '## E4 功率拟合与图内效果','',
          '使用审核后的散点拟合T=y₀+Aexp(RC)与T=1/(a+bC+cC²)。约束、初值、迭代次数和所有尝试状态见config_snapshot/analysis.json及E4_fit_attempts.json。拟合内RMSE不代表泛化精度。本次最小二乘未建模横轴估读误差；低浓度点横轴相对不确定性较大，参数差异不宜作高精度物理解释。',
          table(fits,['group','model','n','rmse','paper_rmse','status']),
          f'本轮8组中指数模型在{exp_better}组的拟合内RMSE更小；不能概括为每组都优于倒二次模型。论文原参数与本次重新拟合分别比较，60–90组倒二次原参数异常未予改写。',
          '式3.30采用1−Σ|correction−required|/Σrequired，不是逐点比率平均。零误差点保留；表中的Bias采用原误差为需加回的正幅值这一解释，校正前error=−required，校正后error=correction−required。',
          table(metrics,['group','paired_points','before_rmse_mm','after_rmse_mm','paper_metric_percent','table3_6_percent','difference_percentage_points']),
          '读图误差传播界保存在E4_correction_metrics.csv，属于像素估读界而非统计置信区间。与表3.6不一致的结果原样保留，可能受图读分辨率、完整原始样本不可得及原文处理方式影响，未强行解释为某一原因。',
          '## 图表','']
    for name in images:
        text.extend([f'![{name}]({name})',''])
    text.extend(['## 复现与来源','',f'运行目录：{run.name}。报告仅读取本运行CSV与快照，已逐项校验manifest哈希。',
                 '主目录执行：`../.venv/bin/python main.py --experiment all`；重制图：`../.venv/bin/python main.py --report runs/本次运行目录`。',
                 '来源：李犇博士论文《煤矿智能化综采工作面设备精确定位关键技术与应用研究》第三章，原文路径与SHA256见paper_data/provenance/source.json；具体公式、表格与页面见docs/source_inventory.csv。',
                 '未解决证据：实际实验光程、实测距离、相对折射率定义的唯一映射、原始观测数据。缺口不影响公式原样复算，但影响完整实验复现。'])
    (out/'第三章复现报告.md').write_text('\n\n'.join(text),encoding='utf-8')
    (out/'report_manifest.json').write_text(json.dumps({'report_code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'input_run':run.name,'input_manifest_sha256':hashlib.sha256((run/'manifest.json').read_bytes()).hexdigest(),'verified_files':len(checked),'figures':images,'uses_current_configuration':False},ensure_ascii=False,indent=2))
    return out
