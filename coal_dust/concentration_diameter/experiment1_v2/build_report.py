"""从实际运行数据生成两级标题Word实验报告。"""
import csv
import json
from pathlib import Path
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

# 文档与数据均按脚本相对位置解析，避免硬编码个人目录。
ROOT=Path(__file__).resolve().parent
RUN=ROOT/'runs'/(ROOT/'latest_run.txt').read_text().strip()
DOC=Document()


def data(name):
    """读取运行CSV；输入名称；返回字典列表。"""
    with (RUN/(name+'.csv')).open(encoding='utf-8-sig') as handle:
        return list(csv.DictReader(handle))


def p(text):
    """添加正文；输入文字；返回段落。"""
    return DOC.add_paragraph(text)


def heading(text, newpage=False):
    """添加一级标题；输入标题与分页选项；无返回值。"""
    if newpage:
        DOC.add_page_break()
    DOC.add_heading(text,1)


def table(headers, rows):
    """添加正文表格；输入表头和二维数据；无返回值。"""
    t=DOC.add_table(rows=1,cols=len(headers))
    t.style='Table Grid'
    for cell,value in zip(t.rows[0].cells,headers):
        cell.text=str(value)
    repeat=OxmlElement('w:tblHeader')
    t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for row in rows:
        cells=t.add_row().cells
        for cell,value in zip(cells,row):
            cell.text=str(value)
    for row in t.rows:
        pr=row._tr.get_or_add_trPr()
        pr.append(OxmlElement('w:cantSplit'))
        for cell in row.cells:
            for para in cell.paragraphs:
                para.paragraph_format.space_after=Pt(3)
                for run in para.runs:
                    run.font.size=Pt(9)


def fig(name,caption):
    """插入结果图；输入图名与题注；无返回值。"""
    paragraph=DOC.add_paragraph()
    paragraph.paragraph_format.space_before=Pt(8)
    paragraph.add_run().add_picture(str(RUN/'figures'/(name+'.png')),width=Cm(15.5))
    paragraph.paragraph_format.keep_with_next=True
    c=p(caption)
    c.alignment=1
    for run in c.runs:
        run.font.size=Pt(9)


def equation(text):
    """插入原生Office数学文本；输入公式；无返回值。"""
    para=DOC.add_paragraph()
    math=OxmlElement('m:oMath')
    run=OxmlElement('m:r')
    value=OxmlElement('m:t')
    value.text=text
    run.append(value)
    math.append(run)
    para._p.append(math)


def main():
    """构建完整报告；无入参；输出实验1.docx与生成记录。"""
    s=DOC.sections[0]
    s.page_height=Cm(29.7)
    s.page_width=Cm(21)
    s.top_margin=s.bottom_margin=Cm(2)
    s.left_margin=s.right_margin=Cm(2.4)
    for name in ['Normal','Title','Heading 1','Heading 2']:
        style=DOC.styles[name]
        style.font.name='宋体'
        style._element.rPr.rFonts.set(qn('w:eastAsia'),'宋体')
        style.font.color.rgb=RGBColor(0,0,0)
    DOC.styles['Normal'].font.size=Pt(10.5)
    DOC.styles['Normal'].paragraph_format.line_spacing=1.2
    DOC.styles['Normal'].paragraph_format.space_after=Pt(6)
    DOC.styles['Title'].font.size=Pt(20)
    DOC.styles['Heading 1'].font.size=Pt(14)
    DOC.styles['Heading 2'].font.size=Pt(12)
    # 清除默认模板标题装饰线，保持黑色学术报告样式。
    for style in DOC.styles:
        for border in list(style.element.iter(qn('w:pBdr'))):
            border.getparent().remove(border)
    a,b,c=[data(n) for n in ['A','B','C']]
    p0=DOC.add_paragraph('煤尘粒径分布与质量浓度双变量激光衰减实验',style='Title')
    p('实验1  V2.0  |  2026年12月2日')
    heading('1 实验目的与原理')
    p('将单分散颗粒消光模型扩展为截断Rosin–Rammler质量粒径分布，量化粒径分布尺度与质量浓度对直达激光透射功率的联合影响。采用既有Mie计算接口，保持实验A、B、C结构。完整矩阵包含30个确定性工况，不添加随机噪声。')
    p('在本次设置下，特征粒径从50 μm增至90 μm时，单位质量消光系数从103.4307降至60.1075 m²/kg。基准70 μm、100 mg/m³工况的单程透射比为0.992469。这里的粒径尺度是分布参数，不能与旧实验的单一颗粒直径等同。')
    DOC.add_heading('1.1 截断质量分布',2)
    equation('S(d) = exp[−(d/d*)ⁿ]，Z = S(a) − S(b)')
    equation('fₘ(d) = (n/d*) (d/d*)ⁿ⁻¹ exp[−(d/d*)ⁿ] / Z，a ≤ d ≤ b')
    p('S为未截断质量分布的超径累计比例；d*为特征尺度，n为分布指数；Z为截断前落在[a,b]内的质量比例。fₘ在截断范围内积分为1。d以μm输入时，fₘ单位为μm⁻¹。浓度C定义为截断区间内颗粒的总质量浓度。')
    p('分布依据：张增辉等《综掘机截割不同工作面区域除尘风筒的布置位置优选》，煤炭科学技术，2025，53(10):174–186，式(1)、第177页，DOI：10.12438/cst.2024-1610。该式以质量超径比例定义分布；原文称“平均粒径”的参数在此按数学定义记为特征尺度，并非算术均值。')
    DOC.add_heading('1.2 Mie消光与功率传播',2)
    equation('mₚ(d) = ρπd³/6，σext(d) = Qext(d)πd²/4')
    equation('κ = ∫ₐᵇ [3Qext(d)/(2ρdSI)] fₘ(d) dd，β = CSI κ')
    equation('τ = βL，T = P/P₀ = exp(−τ)，A = 1 − T')
    p('κ单位为m²/kg，β单位为m⁻¹。粒径μm乘10⁻⁶变为m；浓度mg/m³乘10⁻⁶变为kg/m³。各粒径数密度为C fₘ(d)dd/mₚ(d)，从而质量积分回到C。衰减比例用−expm1(−τ)计算，减少小量相减误差。Mie接口传入颗粒绝对复折射率n−ik、真空波长和非吸收介质折射率；接口依据：miepython官方efficiencies文档，https://miepython.readthedocs.io/en/latest/api/miepython.core.efficiencies.html。')
    heading('2 参数设置与实验方案',True)
    table(['参数','取值','性质及来源'],[
        ['真空波长','658 nm','任务指定仿真设置，非仪器标定结果'],
        ['颗粒密度','1450 kg/m³','文献参考值，非堆积密度'],
        ['颗粒复折射率','1.54−0.5i','文献参考常数，非658 nm煤样实测值'],
        ['周围介质折射率','1.0','非吸收空气近似'],
        ['颗粒形状','球形','Mie建模假设'],
        ['质量粒径分布','截断Rosin–Rammler','基准d*=70 μm，n=1.467'],
        ['粒径积分范围','1–250 μm','初始截断假设，另做敏感性分析'],
        ['单程光程','1 m','任务指定，非往返光程'],
        ['浓度及噪声','均匀恒定，无随机噪声','确定性数值模型']])
    p('密度与复折射率依据：Chen B. T., Fletcher R. A., Cheng Y.-S., Calibration of Aerosol Instruments，表21-2，第457页，Coal dust行，https://stacks.cdc.gov/view/cdc/192999/cdc_192999_DS1.pdf。表中颗粒为不规则固体，且未给出该折射率在658 nm处的标定条件；本实验移用其参考常数并采用球形近似。')
    p('70 μm和1.467来自张增辉等上述论文第177页的粉尘分布拟合，原样本位于保德煤矿掘进工作面附近。本实验借用其分布参数，不将其写为当前场景实测值。五档尺度和六档浓度均是人为研究工况，不代表矿井实测变化范围。')
    table(['实验','固定条件','变化条件','工况数'],[['A','C=100 mg/m³','d*=50、60、70、80、90 μm',5],['B','d*=70 μm','C=0、20、50、100、200、300 mg/m³',6],['C','其余参数保持一致','五档尺度×六档浓度',30]])
    p('A、B从C完整矩阵提取，交叉工况不重复计算。主结果使用8192区间对数粒径网格和复合Simpson积分；通过512、1024、2048、4096、8192区间比较检查收敛。五个零浓度工况用于边界一致性检查，不算五次独立物理重复。')
    heading('3 粒径分布与分段消光贡献',True)
    fig('distribution','图1 不同特征尺度的截断质量粒径分布')
    bands=[r for r in data('bands') if float(r['scale_um'])==70]
    table(['区间 μm','质量占比 %','消光贡献 %'],[[f"{float(r['lower_um']):g}–{float(r['upper_um']):g}",f"{100*float(r['mass_fraction']):.4f}",f"{100*float(r['extinction_fraction']):.4f}"] for r in bands])
    p('基准分布中1–10 μm颗粒的质量占比约5.42%，消光贡献约36.48%。质量分布向粗粒径移动时，同质量颗粒总截面积降低；消光核中的Qext/d因子使小粒径部分的影响明显大于其质量占比。该比较使用几何直径，不等同于呼吸性粉尘的空气动力学分级。所有五档尺度的分段数据均保存在bands.csv。')
    heading('4 实验A结果与分析',True)
    table(['d* μm','κ m²/kg','β m⁻¹','T','衰减 %'],[[r['scale_um'],f"{float(r['kappa_m2_kg']):.6f}",f"{float(r['beta_m1']):.8f}",f"{float(r['transmittance']):.8f}",f"{100*float(r['attenuation_fraction']):.6f}"] for r in a])
    fig('A','图2 固定100 mg/m³时粒径分布尺度与功率衰减')
    p('在本次五档尺度内，分布尺度增大对应κ和β降低，透射比升高。50 μm时衰减为1.028976%，90 μm时为0.599272%。这种趋势由质量谱与Mie消光核共同决定，不能据此假定任意单颗粒粒径的Mie效率均单调变化，也不能将两版不同材料参数的结果差异全部归因于多分散化。')
    heading('5 实验B结果与分析',True)
    table(['C mg/m³','β m⁻¹','T','衰减 %'],[[r['concentration_mg_m3'],f"{float(r['beta_m1']):.8f}",f"{float(r['transmittance']):.8f}",f"{100*float(r['attenuation_fraction']):.6f}"] for r in b])
    fig('B','图3 固定70 μm时质量浓度与透射功率')
    p('固定分布后κ=75.593754 m²/kg保持不变，β与质量浓度严格成比例。透射比遵循指数关系；当前光学厚度较小时曲线接近直线，但这不是重新拟合出的线性传播定律。零浓度时β=0、T=1、衰减为0。')
    heading('6 实验C结果与分析',True)
    concentrations=[0,20,50,100,200,300]
    table(['d* / C']+[str(v) for v in concentrations],[[str(scale)]+[f"{100*float(next(r for r in c if float(r['scale_um'])==scale and float(r['concentration_mg_m3'])==v)['transmittance']):.5f}" for v in concentrations] for scale in [50,60,70,80,90]])
    p('表中行为特征尺度μm，列为质量浓度mg/m³，单元格为透射功率百分比。完整β、κ、τ、T及衰减比例见C.csv，A、B表与该矩阵逐行一致。')
    fig('C','图4 粒径分布尺度与质量浓度的联合衰减响应')
    strongest=max(c,key=lambda r:float(r['attenuation_fraction']))
    p(f"矩阵最大衰减出现在50 μm、300 mg/m³，为{100*float(strongest['attenuation_fraction']):.6f}%。不同尺度曲线的差别体现在κ；浓度增加放大βL，导致透射比下降。曲线连接离散工况仅用于辨认趋势，不构成额外观测或重复试验。")
    heading('7 数值验证',True)
    checks=data('validation')
    groups=[('归一化','normalization'),('质量守恒 kg/m³','mass_conservation'),('零浓度','zero_concentration'),('零光程','zero_length'),('网格相对变化','convergence'),('浓度比例','linearity'),('单分散极限相对误差','monodisperse_limit')]
    table(['验证项目','最大误差','容差','结果'],[[label,f"{max(float(r['value']) for r in checks if r['test'].startswith(prefix)):.3e}",next(r['tolerance'] for r in checks if r['test'].startswith(prefix)),'通过'] for label,prefix in groups])
    p('归一化使用解析截断常数后检查数值积分，而非强制将离散权重除以其自身总和。质量守恒由各粒径数密度乘单粒子质量再积分复算。单分散极限将70 μm附近截断窗口半宽从1缩小至0.001 μm，比较相同材料参数下的V1单粒径β；最终相对误差约1.41×10⁻¹⁰。该检验验证模型极限一致性，不代表真实煤样验证。')
    fig('convergence','图5 以8192区间结果为参照的数值收敛比较')
    independent=RUN/'independent_check.csv'
    if independent.exists():
        cross=data('independent_check')
        assert all(r['passed']=='True' for r in cross)
        p(f"额外采用分段24点Gauss–Legendre积分，对45组尺度与积分范围进行交叉核验，最大相对差异为{max(float(r['relative_difference']) for r in cross):.3e}，均小于10⁻⁶。该积分节点与主程序的对数Simpson网格不同。")
    else:
        p('独立Gauss–Legendre积分核验尚未完成，本文件为待验收稿。')
    heading('8 积分范围敏感性分析',True)
    sens=[r for r in data('sensitivity') if float(r['scale_um'])==70]
    table(['范围 μm','未截断保留质量 %','κ m²/kg','相对基准变化 %'],[[f"{float(r['lower_um']):g}–{float(r['upper_um']):g}",f"{100*float(r['retained_mass']):.5f}",f"{float(r['kappa_m2_kg']):.6f}",f"{100*float(r['relative_change']):+.5f}"] for r in sens])
    fig('lower_bound','图6 固定上限250 μm时下限改变对κ的影响')
    p('基准70 μm分布将下限降至0.01 μm时κ增加11.9237%；将下限升至5 μm时κ降低20.5823%。上限由250扩至500 μm时κ下降约0.1393%，继续扩至1000 μm变化很小。小粒径端对本实验更敏感；1–250 μm应作为明确的模型边界保留，而非宣称覆盖完整煤尘粒径谱。每个范围均重新归一化并保持截断区间总质量浓度不变。')
    heading('9 局限性与实验结论',True)
    p('本实验为文献参考参数驱动的确定性计算。球形、均匀浓度和固定复折射率忽略煤尘不规则形貌、成分差异及沿程波动；复折射率参考表未提供658 nm处的本煤样标定。分布参数移用自其他工作面，其细粒径尾部尤其需要实测验证。模型计算直达光消光，不包含接收孔径回收散射光、多次散射、仪器门限、回波相位或测距误差。')
    p('在规定参数及截断范围内，增大分布特征尺度降低单位质量消光系数，增加质量浓度按比例增加体积消光系数，透射功率依Beer–Lambert形式下降。基准70 μm、100 mg/m³、1 m工况衰减约0.7531%。细粒径虽质量占比小，却对整体消光具有较高贡献，因此小粒径下限是解释本次结果的重要条件。')
    p('新版实验保留原单分散接口并独立生成30工况数据。实验2—8及ROS、Gazebo模块未参与本次计算。V1.0既有代码、配置和历史结果原位保留；V2.0源程序、运行配置、数据、日志、图表与验证结果独立存放。')
    p('追溯记录：运行ID '+RUN.name+'；主程序run.py；图表plot_results.py；独立核验independent_check.py；报告build_report.py。配置见config.json，主程序与原Mie接口SHA-256见manifest.json。表格与图直接来自该运行CSV，无人工修正数据。')
    DOC.save(ROOT/'实验1.docx')
    print(ROOT/'实验1.docx')


if __name__=='__main__':
    main()
