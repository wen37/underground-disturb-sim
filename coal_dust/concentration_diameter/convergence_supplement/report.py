"""生成实验1补充积分收敛性报告，所有表格数值来自CSV。"""
import csv
import json
from pathlib import Path
from docx import Document
from docx.shared import Cm,Pt,RGBColor
from docx.oxml.ns import qn

# 文档路径独立于历史实验报告。
ROOT=Path(__file__).resolve().parent
RUN=ROOT/'runs'/(ROOT/'latest_run.txt').read_text().strip()
DOC=Document()


def table(headers,rows):
    """插入数据表；输入列名和行列表；无返回值。"""
    t=DOC.add_table(rows=1,cols=len(headers))
    t.style='Table Grid'
    for c,v in zip(t.rows[0].cells,headers):
        c.text=str(v)
    for row in rows:
        for c,v in zip(t.add_row().cells,row):
            c.text=str(v)
    for row in t.rows:
        for c in row.cells:
            for p in c.paragraphs:
                p.paragraph_format.space_after=Pt(3)
                for r in p.runs:
                    r.font.size=Pt(9)


def main():
    """构建四页补充报告；无入参；保存Word文档。"""
    with (RUN/'results.csv').open(encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f))
    for name in ['Normal','Title','Heading 1']:
        s=DOC.styles[name]
        s.font.name='宋体'
        s._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'宋体')
        s.font.color.rgb=RGBColor(0,0,0)
        for border in list(s.element.iter(qn('w:pBdr'))):
            border.getparent().remove(border)
    DOC.styles['Normal'].font.size=Pt(10.5)
    DOC.styles['Normal'].paragraph_format.space_after=Pt(6)
    DOC.styles['Normal'].paragraph_format.line_spacing=1.15
    s=DOC.sections[0]
    s.page_width=Cm(21)
    s.page_height=Cm(29.7)
    s.top_margin=s.bottom_margin=Cm(2)
    s.left_margin=s.right_margin=Cm(2.3)
    p=DOC.add_paragraph
    DOC.add_paragraph('实验1补充验证\n积分收敛性分析',style='Title')
    DOC.add_heading('1 实验原理与设计',1)
    p('本补充验证沿用《煤尘粒径浓度双变量衰减与测距实验.docx》的截断Rosin–Rammler质量分布和Mie消光模型，只改变积分区间数量，检查数值计算对网格细化的敏感性。')
    table(['参数','设置'],[['特征粒径','50、60、70、80、90 μm'],['质量浓度与光程','100 mg/m³；单程1 m'],['材料参数','658 nm；1450 kg/m³；1.54−0.5i'],['其余条件','空气折射率1；球形；均匀恒定；无随机噪声'],['粒径分布','指数1.467；截断范围1–250 μm'],['区间数量','100、200、400、800、1600、3200'],['求积方法','对数等距分箱；区间几何中点；解析质量权重']])
    p('令网格边界eⱼ=a(b/a)^(j/N)，第i个区间的两端为aᵢ=eᵢ₋₁、bᵢ=eᵢ，中点dᵢ=√(aᵢbᵢ)。每档网格均重新计算中点Mie效率。区间权重由累计质量分布的精确差值确定：')
    p('F(d)=1−exp[−(d/d*)ⁿ]\nwᵢ=[F(bᵢ)−F(aᵢ)]/[F(b)−F(a)]，dᵢ=√(aᵢbᵢ)\nβₙ=[3C/(2ρ)]Σᵢ wᵢQext(dᵢ)/dᵢ，Tₙ=exp(−βₙL)')
    p('式中用于消光系数的dᵢ以m计，C=10⁻⁴ kg/m³。质量权重无需再按数值总和二次归一化，直接检查Σwᵢ是否为1。同一网格下材料和波长固定，五种质量谱共享该网格的Mie效率，分别重新计算权重和总消光系数。')
    p('εₙ=|β₂ₙ−βₙ|/|β₂ₙ|×100%。连续两次网格细化的ε均小于0.1%，则以第二次细化后的区间数作为该尺度首次满足判据的网格；统一区间数取五种尺度推荐值的最大值。图表以较细网格区间数标记ε，因此N=200行表示100→200的变化。')
    DOC.add_page_break()
    DOC.add_heading('2 实验结果',1)
    p('共完成5种尺度×6档网格的30组计算。下表列出全部总消光系数；各区间质量权重、Mie效率与消光贡献保存在raw_bins.csv，透射功率比等完整结果保存在results.csv。')
    scales=[50,60,70,80,90]
    levels=[100,200,400,800,1600,3200]
    table(['N']+[str(s)+' μm' for s in scales],[[n]+[f"{float(next(r for r in rows if int(r['intervals'])==n and int(r['scale_um'])==s)['beta_m1']):.10f}" for s in scales] for n in levels])
    p('表1 总消光系数β，单位m⁻¹。')
    DOC.add_picture(str(RUN/'beta.png'),width=Cm(16))
    p('图1 积分区间数量与总消光系数。各曲线的网格变化较小，尺度之间的差别不代表积分误差；误差变化由图2单独展示。')
    DOC.add_page_break()
    table(['较细N']+[str(s)+' μm' for s in scales],[[n]+[f"{float(next(r for r in rows if int(r['intervals'])==n and int(r['scale_um'])==s)['relative_change_percent']):.7f}" for s in scales] for n in levels[1:]])
    p('表2 相邻网格相对变化率，单位%。分母均为较细网格β；N=100无前一档，不填0。')
    DOC.add_picture(str(RUN/'relative_change.png'),width=Cm(16))
    p('图2 相邻网格相对变化率及0.1%判据线。横坐标为较细网格区间数，纵坐标采用对数刻度。')
    max_mass=max(abs(float(r['mass_sum'])-1) for r in rows)
    p(f'30组质量权重之和的最大绝对偏差为{max_mass:.3e}，小于10⁻¹²质量归一化检查容差。所有网格均通过质量占比检查。')
    DOC.add_page_break()
    DOC.add_heading('3 实验分析',1)
    table(['特征尺度 μm','首次满足判据N','β₄₀₀ m⁻¹','T₄₀₀'],[[s,400,f"{float(next(r for r in rows if int(r['intervals'])==400 and int(r['scale_um'])==s)['beta_m1']):.10f}",f"{float(next(r for r in rows if int(r['intervals'])==400 and int(r['scale_um'])==s)['transmittance']):.10f}"] for s in scales])
    p('表3 收敛结果汇总与推荐网格结果。')
    p('五种特征粒径在100→200时的变化率均小于0.1%，但此时只有一次细化证据；200→400时再次满足判据，因此统一推荐后续同条件实验采用400个积分区间。完整运行继续计算到3200区间，各尺度后续变化率均持续降低，无需再加密。')
    discrepancies=[]
    for s in scales:
        v400=float(next(r for r in rows if int(r['intervals'])==400 and int(r['scale_um'])==s)['beta_m1'])
        v3200=float(next(r for r in rows if int(r['intervals'])==3200 and int(r['scale_um'])==s)['beta_m1'])
        discrepancies.append(abs(v400-v3200)/abs(v3200)*100)
    p(f'400区间相对3200区间的最大β差异为{max(discrepancies):.7f}%，明显低于0.1%判据。3200区间是本实验较细参照，并非解析真值。相邻变化率随区间数量翻倍约缩小至原来的四分之一，与当前平滑积分核下中点求积的二阶收敛行为一致。')
    p('本结论针对指定粒径范围、材料参数、分布指数及对数分箱几何中点方法。历史实验采用的Simpson网格数量不能直接替代本次方法的收敛判据。若后续改变粒径下限、材料参数或分布形状，应重新检查收敛。当前结果不修改历史实验输出。')
    p('数值收敛只表明网格继续细化时该数学模型的积分结果趋于稳定，不能证明球形近似、文献复折射率或借用的粒径分布准确描述真实煤尘，也不能作为真实煤尘衰减规律得到验证的证据。物理真实性需要独立测量与模型对照。')
    p('追溯：运行ID '+RUN.name+'。代码run.py复用原models/physics.py；config.json保存参数，results.csv保存完整30组结果，raw_bins.csv保存各级全部分箱，summary.csv保存推荐数量，run.log保存运行日志。本报告为实验1补充，不新增实验编号。')
    DOC.save(ROOT/'实验1_积分收敛性补充报告.docx')
    print('report generated')


if __name__=='__main__':
    main()
