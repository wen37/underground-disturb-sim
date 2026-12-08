"""复用实验C原8组，只补齐20组模型输入测试并绘制扩展图。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

CONCENTRATIONS = [0, 100, 300, 500, 800, 1000, 1500]
CASES = ['calibration', 'scene_near', 'scene_middle', 'scene_far']
FIGURES = ['fig4a_distance_bias_heatmap', 'fig4b_bias_vs_distance',
           'fig4c_distance_ratio', 'fig4d_ratio_comparison']


def digest(path):
    """计算文件内容哈希；输入路径；返回SHA256。"""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    """读取已归档JSON；输入路径；返回对象。"""
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write_new(path, value):
    """只创建新原始记录，拒绝覆盖；输入路径和对象；返回无。"""
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def md(frame):
    """渲染数据表；输入数据框；返回Markdown。"""
    lines = ['|'+'|'.join(map(str,frame.columns))+'|','|'+'|'.join(['---']*len(frame.columns))+'|']
    for row in frame.itertuples(index=False, name=None):
        values = [('N/A' if pd.isna(v) else f'{v:.12g}' if isinstance(v,float) else str(v)) for v in row]
        lines.append('|'+'|'.join(values)+'|')
    return '\n'.join(lines)


def plot(frame, figures, tools):
    """绘制四张确定性模型图并导出；输入数据、图目录、审计工具；返回无。"""
    sys.path.insert(0,str(tools))
    from audit_panel_alignment import require_matplotlib_panel_alignment
    plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['DejaVu Sans'],
                         'font.size':9,'axes.labelsize':10,'axes.titlesize':10,
                         'legend.fontsize':8,'pdf.fonttype':42,'svg.fonttype':'none',
                         'axes.spines.top':False,'axes.spines.right':False,'legend.frameon':False})
    colors = ['#555555','#0072B2','#E69F00','#009E73','#CC79A7','#D55E00','#6B56A5']
    markers = ['o','s','^','D','v','P','X']
    distances = frame[frame.concentration_mg_m3==0].distance_m.to_numpy()
    bias = frame.pivot(index='case',columns='concentration_mg_m3',values='bias_mm').loc[CASES,CONCENTRATIONS]

    def save(fig, name, excluded=None):
        """执行布局检查后保存三种格式；输入图、名称和排除色条；返回无。"""
        fig.canvas.draw()
        require_matplotlib_panel_alignment(fig,json_out=figures/(name+'.alignment.json'),
                                           exclude_axes=excluded or [],strict=True)
        fig.savefig(figures/(name+'.png'),dpi=300)
        fig.savefig(figures/(name+'.pdf'))
        fig.savefig(figures/(name+'.svg'))
        plt.close(fig)

    # 热力图使用固定顺序，并按用户要求逐单元标出偏差。
    fig, ax = plt.subplots(figsize=(7.2,4.0))
    fig.subplots_adjust(left=.19,right=.86,bottom=.18,top=.86)
    image = ax.imshow(bias.to_numpy(),aspect='auto',cmap='Blues_r',vmin=bias.to_numpy().min(),vmax=0)
    colorbar = fig.colorbar(image,ax=ax,pad=.035,fraction=.05)
    colorbar.set_label('Model bias (mm)')
    ax.set_xticks(range(7)); ax.set_xticklabels(CONCENTRATIONS)
    ax.set_yticks(range(4)); ax.set_yticklabels([f'{d:.6f}' for d in distances])
    ax.set_xlabel('Dust concentration (mg/m³)'); ax.set_ylabel('Optical path length (m)')
    fig.suptitle('v3 model bias: 7 concentrations × 4 distances',y=.96,fontsize=10)
    for i in range(4):
        for j in range(7):
            value = bias.iloc[i,j]
            ax.text(j,i,'0' if value==0 else f'{value:.4f}',ha='center',va='center',fontsize=8,
                    color='white' if value < bias.to_numpy().min()*.55 else '#222222')
    save(fig,FIGURES[0],[colorbar.ax])

    # 各浓度曲线共用配色，零浓度保留为真实零值线。
    fig, ax = plt.subplots(figsize=(7.2,4.2))
    fig.subplots_adjust(left=.12,right=.98,bottom=.16,top=.75)
    for c,color,marker in zip(CONCENTRATIONS,colors,markers):
        own = frame[frame.concentration_mg_m3==c]
        ax.plot(own.distance_m,own.bias_mm,color=color,marker=marker,ms=7 if c==0 else 4,
                mfc='none' if c==0 else color,ls='--' if c==0 else '-',zorder=5 if c==0 else 3,
                lw=1.3,label=f'{c} mg/m³')
    ax.set_xlabel('Optical path length (m)'); ax.set_ylabel('Model bias (mm)')
    ax.set_xticks([8,12,16,20,24,28]); ax.grid(axis='y',alpha=.2)
    fig.legend(*ax.get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.54,.98),ncol=4)
    save(fig,FIGURES[1])

    # 相同比例曲线保持真实重合，嵌套空心标记提示六组均已绘制，不人为错位。
    fig, ax = plt.subplots(figsize=(7.2,4.2))
    fig.subplots_adjust(left=.12,right=.98,bottom=.17,top=.72)
    for k,c in enumerate(CONCENTRATIONS[1:]):
        own = frame[frame.concentration_mg_m3==c]
        ax.plot(own.distance_m,own.observed_ratio,color=colors[k+1],marker='o',
                ms=11-k*1.4,mfc='none',lw=.8,label=f'{c} mg/m³')
    ax.plot(distances,distances/8.149,'k--',lw=1.1,label='Theory: D / 8.149')
    ax.set_xlabel('Optical path length (m)'); ax.set_ylabel('Distance scaling ratio')
    ax.set_xticks([8,12,16,20,24,28]); ax.set_yticks([1,1.5,2,2.5,3,3.5]); ax.grid(alpha=.2)
    fig.legend(*ax.get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.54,.99),ncol=4)
    fig.text(.54,.79,'Six nonzero concentrations overlap; 0 mg/m³: ratio N/A',ha='center',fontsize=8)
    save(fig,FIGURES[2])

    # 对比图展示实际减理论比例，零浓度不参与除法或残差比例绘制。
    nonzero = frame[frame.concentration_mg_m3>0]
    delta = nonzero.pivot(index='concentration_mg_m3',columns='case',values='ratio_difference').loc[CONCENTRATIONS[1:],CASES]*1e16
    limit = max(1.0,float(np.abs(delta.to_numpy()).max()))
    fig, ax = plt.subplots(figsize=(7.2,4.5))
    fig.subplots_adjust(left=.14,right=.86,bottom=.19,top=.78)
    image = ax.imshow(delta.to_numpy(),aspect='auto',cmap='RdBu_r',vmin=-limit,vmax=limit)
    colorbar = fig.colorbar(image,ax=ax,pad=.035,fraction=.05)
    colorbar.set_label('Observed − theoretical ratio (×10⁻¹⁶)')
    ax.set_xticks(range(4)); ax.set_xticklabels([f'{d:.6f}' for d in distances])
    ax.set_yticks(range(6)); ax.set_yticklabels(CONCENTRATIONS[1:])
    ax.set_xlabel('Optical path length (m)'); ax.set_ylabel('Dust concentration (mg/m³)')
    for i in range(6):
        for j in range(4):
            value = delta.iloc[i,j]
            ax.text(j,i,f'{value:.3f}',ha='center',va='center',fontsize=8,
                    color='white' if abs(value)>limit*.6 else '#222222')
    max_residual = frame.scaling_residual_m.abs().max()
    fig.text(.5,.94,'Observed versus theoretical distance scaling',ha='center',fontsize=10)
    fig.text(.5,.87,f'Max |E_scale| = {max_residual:.6e} m; 0 mg/m³ excluded (0/0)',ha='center',fontsize=9)
    save(fig,FIGURES[3],[colorbar.ax])


def main():
    """审查复用旧8组、补充新20组并验收；输入输出目录和工具目录；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--tools',type=Path,required=True)
    parser.add_argument('--plot-only',action='store_true')
    args = parser.parse_args()
    ws = Path(__file__).resolve().parents[3]
    result = args.output/'results/experiment_c'
    reports = args.output/'reports'
    figures = args.output/'figures/formal'
    full_path = result/'distance_sensitivity_full.csv'
    if args.plot_only:
        plot(pd.read_csv(full_path,float_precision='round_trip'),figures,args.tools)
        return
    # 先记录旧结果及整个模型目录的内容哈希，禁止覆盖既有输入输出。
    original = {str(p):digest(p) for p in result.iterdir() if p.is_file() and p.name not in
                ['distance_sensitivity_full.csv','distance_bias_matrix.csv','distance_ratio_matrix.csv']}
    model_root = ws/'lidar_dist/lidar_v3'
    model_files = {str(p):digest(p) for p in model_root.rglob('*') if p.is_file() and '__pycache__' not in str(p)}
    old = pd.read_csv(result/'distance_sensitivity.csv',float_precision='round_trip')
    assert len(old)==8 and set(old.concentration_mg_m3)=={500,1000}
    distances = {case:float(old[(old.concentration_mg_m3==500)&(old.case==case)].iloc[0].distance_m) for case in CASES}
    requested = dict(zip(CASES,[8.149,22.282064559,24.773784551,27.267020391]))
    assert all(abs(distances[k]-requested[k])<=.5e-9 for k in CASES)
    # 读取旧8组输入输出验证一致性，此阶段不调用模型。
    for row in old.itertuples():
        config = read(result/f'config_c{row.concentration_mg_m3}_{row.case}.json')
        output = read(result/f'output_c{row.concentration_mg_m3}_{row.case}.json')
        assert config['raw_input']['ideal_range_m']==row.distance_m==distances[row.case]
        assert config['dust']['concentration_mg_m3']==row.concentration_mg_m3
        assert output['diagnostic']['bias_m']==row.bias_m and output['observation']['valid']
    missing = [(c,case) for c in CONCENTRATIONS if c not in [500,1000] for case in CASES]
    (reports/'experiment_c_extension_plan.json').write_text(json.dumps(dict(missing=missing,distances=distances,
        requested_rounded_distances=requested,original_sha256=original,model_sha256=model_files),ensure_ascii=False,indent=2))
    print('Missing combinations:',missing,flush=True)
    # 仅通过实际适配器补算缺失输入；禁止执行原批量Gazebo入口。
    sys.dont_write_bytecode = True
    sys.path.insert(0,str(model_root))
    from dust_model import DustAdapter
    calls = 0
    for c,case in missing:
        config_path = result/f'config_c{c}_{case}.json'
        output_path = result/f'output_c{c}_{case}.json'
        if config_path.exists() and output_path.exists():
            continue
        assert not config_path.exists() and not output_path.exists(), '发现不完整已有记录，停止而不覆盖'
        cfg = dict(enabled=True,concentration_mode='fixed',concentration_mg_m3=c,
                   policy=dict(allow_range_scaling=True,allow_device_transfer=True))
        raw = dict(stamp_ns=0,frame_id='station',target_id='prism_optical_center',units='m,rad',
                   valid=True,noise=False,reason='',hit='',range_m=distances[case],ideal_range_m=distances[case],
                   azimuth_rad=0,elevation_rad=0)
        observation, diagnostic = DustAdapter(cfg).measure(raw)
        calls += 1
        write_new(config_path,dict(dust=cfg,raw_input=raw,method='independent model input',noise=False,
                                  seed=None,duration_s=None,distance_source=case))
        write_new(output_path,dict(observation=observation,diagnostic=diagnostic))
    # 从保存的28组结果统一推导比例和残差，不重新求模型偏差。
    rows = []
    for c in CONCENTRATIONS:
        calibration = read(result/f'output_c{c}_calibration.json')['diagnostic']['bias_m']
        for case in CASES:
            output = read(result/f'output_c{c}_{case}.json')
            diag = output['diagnostic']; bias = diag['bias_m']; distance = distances[case]
            valid = bool(diag['valid'] and output['observation']['valid'])
            predicted = distance/8.149
            observed = bias/calibration if valid and calibration not in [None,0] else None
            residual = bias-calibration*predicted if valid and calibration is not None else None
            rows.append(dict(concentration_mg_m3=c,case=case,distance_m=distance,bias_m=bias,
                             bias_mm=bias*1000 if bias is not None else None,calibration_bias_m=calibration,
                             predicted_ratio=predicted,observed_ratio=observed,
                             ratio_difference=observed-predicted if observed is not None else None,
                             scaling_residual_m=residual,model_status=diag['status'],valid=valid,
                             out_of_domain=diag['reason']=='DUST_OUT_OF_DOMAIN',reason=diag['reason'],
                             low_concentration_extended='LOW_CONCENTRATION_EXTENDED' in diag['flags'],
                             flags=';'.join(diag['flags']),record_origin='original_8' if c in [500,1000] else 'extension_20',
                             config_file=f'config_c{c}_{case}.json',output_file=f'output_c{c}_{case}.json',
                             model_version=diag['model_version']))
    frame = pd.DataFrame(rows)
    assert len(frame)==28 and not frame.duplicated(['concentration_mg_m3','case']).any()
    frame.to_csv(full_path,index=False,float_format='%.17g',na_rep='N/A')
    matrices = []
    for field,name in [('bias_mm','distance_bias_matrix.csv'),('observed_ratio','distance_ratio_matrix.csv')]:
        matrix = frame.pivot(index='case',columns='concentration_mg_m3',values=field).loc[CASES,CONCENTRATIONS]
        matrix.insert(0,'distance_m',[distances[k] for k in CASES])
        matrix.to_csv(result/name,float_format='%.17g',na_rep='N/A')
        matrices.append(matrix.reset_index())
    zero = frame[frame.concentration_mg_m3==0]
    assert (zero.bias_m==0).all() and zero.observed_ratio.isna().all()
    nonzero = frame[frame.concentration_mg_m3>0]
    assert frame.valid.all() and not frame.out_of_domain.any()
    assert frame.scaling_residual_m.abs().max() <= 1e-10
    assert nonzero.ratio_difference.abs().max() <= 1e-12
    for c in CONCENTRATIONS[1:]:
        assert (np.diff(np.abs(frame[frame.concentration_mg_m3==c].bias_m))>0).all()
    for case in CASES:
        assert (np.diff(np.abs(frame[frame.case==case].bias_m))>0).all()
    assert all(digest(Path(p))==h for p,h in {**original,**model_files}.items())
    check = dict(total_cases=28,original_cases=8,extension_cases=20,model_calls_this_execution=calls,
                 max_scaling_residual_m=float(frame.scaling_residual_m.abs().max()),
                 max_ratio_difference=float(nonzero.ratio_difference.abs().max()),
                 low_concentration_extended=int(frame.low_concentration_extended.sum()),
                 out_of_domain=int(frame.out_of_domain.sum()),invalid=int((~frame.valid).sum()),
                 zero_ratio_na=int(zero.observed_ratio.isna().sum()),original_files_unchanged=True,
                 model_files_unchanged=True,passed=True)
    (reports/'experiment_c_extended_checks.json').write_text(json.dumps(check,ensure_ascii=False,indent=2))
    contract = ('# 实验C扩展图合同\n\nPython/Matplotlib；四张独立单面板图，热力图色条不属于比较面板。'
                '图4a展示全矩阵幅度，图4b展示距离响应，图4c展示相同比例，图4d展示实际减理论的浮点差异。'
                '7.2英寸宽；PNG300dpi、可编辑PDF和SVG；至少8pt正文。确定性单次模型输入，无随机重复，不画误差棒。'
                '28组全部用于偏差图；比例图明确排除4组零浓度0/0。重合曲线不人为偏移。')
    (reports/'experiment_c_figure_contract.md').write_text(contract)
    plot(frame,figures,args.tools)
    report = ['# 实验C扩展：粉尘测距误差距离缩放敏感性分析\n',
              '## 1. 执行范围与结果\n',
              '完整7浓度×4距离共28组已完成：保留500、1000 mg/m³的原8组，只为0、100、300、800、1500 mg/m³分别补充标定/近/中/远，共20组。新增输入使用现有DustAdapter.measure接口。没有启动Gazebo、修改公式、拟合参数或PSD，没有覆盖旧8组记录。\n',
              '## 2. 距离与版本一致性\n',
              '沿用旧记录的完整精度：'+json.dumps(distances,ensure_ascii=False)+'。用户列出的九位小数为对应舍入值，各差异小于0.5×10⁻⁹ m；28组使用完全相同的四个距离，避免新旧工况混用精度。场景距离来源为原B无噪声基线；本次为独立标量模型输入，非ROS实测。\n',
              '模型源码与原8组全部文件内容SHA256前后相同。输入noise=false，range_m=ideal_range_m=D，角度为0，stamp_ns=0；配置允许既有距离缩放和设备迁移假设。每组config/output保存完整输入与诊断，full.csv记录来源文件和original_8/extension_20。\n',
              '## 3. 评价定义\n',
              'D₀=8.149 m；R_pred=D/D₀；R_obs=b(C,D)/b(C,D₀)；E_scale=b(C,D)−b(C,D₀)×(D/D₀)。预测偏差取实际模型diagnostic.bias_m，不以缩放公式生成新的偏差替代调用。零浓度偏差为0，R_obs及比例差为N/A；R_pred仍是定义良好的几何比例，E_scale=0。\n',
              '旧CSV残差采用b−b₀×D/D₀的浮点运算顺序；本扩展统一用b−b₀×(D/D₀)，仅评价舍入差可能不同，旧记录不改动。\n',
              '## 4. 表1：模型偏差矩阵（mm）\n',md(matrices[0])+'\n',
              '## 5. 表2：实际距离缩放比例矩阵\n',md(matrices[1])+'\n',
              '## 6. 数值验收与状态\n','```json\n'+json.dumps(check,ensure_ascii=False,indent=2)+'\n```\n',
              '24组非零浓度均含LOW_CONCENTRATION_EXTENDED：至少一个粒径档低于其首个标定点，按原有过原点规则延拓。4组零浓度无此标志。28组status=ok，无DUST_OUT_OF_DOMAIN或无效输出。RANGE_SCALED、EMPIRICAL_MIXTURE、DEVICE_TRANSFER_UNVERIFIED、FIXED_LITERATURE_PSD及NO_INTENSITY_OR_LOCK_MODEL均保留在flags列；状态ok不等于所有假设经过真实设备验证。\n',
              '## 7. 结果解释\n',
              '（1）28组完整，8组复用、20组补充，零浓度4组实际比例均为N/A。\n\n（2）六个正浓度下，距离增加使负偏差绝对值严格增大；零浓度在所有距离均为0，不随距离增大。\n\n（3）四个固定距离下，当前七个浓度采样点的偏差绝对值随浓度增大，但浓度响应不是简单线性，应以矩阵实际值解释。\n\n（4）六个非零浓度的实际距离倍率与D/8.149一致至浮点舍入精度。\n\n（5）最大缩放残差为'+f'{check["max_scaling_residual_m"]:.17g}'+' m，最大比例差为'+f'{check["max_ratio_difference"]:.17g}'+'。\n\n（6）存在低浓度延拓标志，无越界或异常无效输出。\n',
              '## 8. 图表\n']
    captions = ['偏差热力图：28格均标注mm数值；显示值舍入至4位小数，CSV保留17位有效数字。',
                '距离—偏差：七种浓度全部展示，零浓度为零值线；无随机重复，不设误差棒。',
                '距离—比例：六条非零浓度线真实重合；嵌套空心标记辅助辨认，不改变数据位置；叠加理论虚线。',
                '实际比例减理论比例：颜色和格内值以10⁻¹⁶为单位，标题另标米单位最大缩放残差。']
    for name,caption in zip(FIGURES,captions):
        report.append(f'![{caption}](../figures/formal/{name}.png)\n\n{caption}\n')
    report += ['## 9. 全部28组明细\n',md(frame)+'\n',
               '## 10. 结论边界与复现\n',
               '这些结果验证v3正确执行既定距离线性缩放假设，不能证明真实煤矿环境粉尘测距误差必然随距离线性增长；亦不涉及失锁、回波强度或粉尘输运。原报告和原图4作为8组历史结果保留，新28组结论以本扩展报告为准。\n',
               '工作区新增scripts/extend_distance_sensitivity.py。使用--output指向本结果根目录、--tools指向科研图审计工具目录；再次执行会读取已保存28组输入输出，不重新调用已有模型工况。--plot-only只从full.csv重绘四张新增图，不调用模型。\n']
    (reports/'experiment_c_extended_report.md').write_text('\n'.join(report),encoding='utf-8')
    print(json.dumps(check,ensure_ascii=False,indent=2),flush=True)
    print(md(matrices[0]),flush=True)


if __name__=='__main__':
    main()
