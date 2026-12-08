"""将项目Markdown教程转换为可编辑Word，保留图表与代码。"""
import argparse
import re
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT

def math_text(parent,text):
    """功能：添加数学文本并构造均值横线；入参为父节点和文本；返回无。"""
    for part in re.split(r'([CD]̄|C_bg|ℓ_bg)',text):
        if not part:continue
        if part in ['C̄','D̄']:
            accent=OxmlElement('m:acc');properties=OxmlElement('m:accPr');char=OxmlElement('m:chr');char.set(qn('m:val'),'̅');properties.append(char);accent.append(properties)
            base=OxmlElement('m:e');math_text(base,part[0]);accent.append(base);parent.append(accent)
        elif part.endswith('_bg'):
            sub=OxmlElement('m:sSub');base=OxmlElement('m:e');math_text(base,part[0]);suffix=OxmlElement('m:sub');math_text(suffix,'bg');sub.extend([base,suffix]);parent.append(sub)
        else:
            run=OxmlElement('m:r');value=OxmlElement('m:t');value.text=part;run.append(value);parent.append(run)

def inline(paragraph,text):
    """功能：写入基础Markdown行内格式；入参为段落及文本；返回无。"""
    for part in re.split(r'(\*\*.*?\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|[CD]̄|C_bg|ℓ_bg)',text):
        if part in ['C̄','D̄','C_bg','ℓ_bg']:
            math=OxmlElement('m:oMath');math_text(math,part);paragraph._p.append(math);continue
        link=re.fullmatch(r'\[([^\]]+)\]\(([^)]+)\)',part)
        if link:
            element=OxmlElement('w:hyperlink');element.set(qn('r:id'),paragraph.part.relate_to(link.group(2),RT.HYPERLINK,is_external=True))
            run_element=OxmlElement('w:r');content=OxmlElement('w:t');content.text=link.group(1)
            run_element.append(content);element.append(run_element);paragraph._p.append(element)
            continue
        run=paragraph.add_run(part[2:-2] if part.startswith('**') else part[1:-1] if part.startswith('`') else part)
        if part.startswith('**'):run.bold=True
        if part.startswith('`'):
            run.font.name='Consolas'
            run.font.size=Pt(9)

def cell_style(cell,header=False):
    """功能：设置单元格边距和表头底色；入参为单元格及表头标记；返回无。"""
    properties=cell._tc.get_or_add_tcPr()
    borders=OxmlElement('w:tcBorders')
    for name in ['top','left','bottom','right']:
        edge=OxmlElement('w:'+name)
        for key,value in [('val','single'),('sz','4'),('color','D9D9D9')]:edge.set(qn('w:'+key),value)
        borders.append(edge)
    properties.append(borders)
    margins=OxmlElement('w:tcMar')
    for name in ['top','left','bottom','right']:
        item=OxmlElement('w:'+name);item.set(qn('w:w'),'85');item.set(qn('w:type'),'dxa');margins.append(item)
    properties.append(margins)
    if header:
        shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'E5EDF4');properties.append(shade)
    for paragraph in cell.paragraphs:
        paragraph.paragraph_format.space_after=Pt(3)
        if header:paragraph.paragraph_format.keep_with_next=True
        for run in paragraph.runs:run.font.size=Pt(9);run.bold=header

def build(source,destination):
    """功能：转换教程并保存DOCX；入参为源稿与目标路径；返回缺失图列表。"""
    doc=Document()
    section=doc.sections[0]
    section.page_width=Inches(8.5);section.page_height=Inches(11)
    section.top_margin=section.bottom_margin=Inches(.72)
    section.left_margin=section.right_margin=Inches(.8)
    # 黑色中文层级与可读正文；代码采用紧凑等宽字体。
    for name,size in [('Normal',10.5),('Title',23),('Heading 1',16),('Heading 2',13),('Heading 3',11)]:
        style=doc.styles[name];style.font.name='Microsoft YaHei';style.font.size=Pt(size);style.font.color.rgb=RGBColor(0,0,0)
        style.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Microsoft YaHei')
        style.paragraph_format.space_after=Pt(6)
        style.paragraph_format.line_spacing=1.2
    footer=section.footer.paragraphs[0];footer.alignment=2
    footer.add_run('掘进场景 LiDAR 研究原型  |  ')
    field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field)
    lines=source.read_text(encoding='utf-8').splitlines()
    index=0;code=False;missing=[]
    while index<len(lines):
        line=lines[index];index+=1
        if line.startswith('```'):code=not code;continue
        if line.strip()==r'\[':
            formula=[]
            while index<len(lines) and lines[index].strip()!=r'\]':formula.append(lines[index]);index+=1
            index+=1
            # 三个已核查公式用原生Word数学对象表达，不将LaTeX源码印入正文。
            latex=' '.join(formula)
            if r'\frac{I(C,r)}' in latex:
                equations=['Tᵣₑₗ(C,r) = I(C,r) / I(0,r)', '= exp[−(β(C)−β(0))r] = exp(−a₁Cr)']
            elif r'\sum_j' in latex:
                equations=['τ = k a₁ ∑ⱼ Cⱼ ℓⱼ', 'C̄ = (∑ⱼ Cⱼ ℓⱼ) / r']
            else:equations=['τ = k a₁ C r     Tᵣₑₗ = exp(−τ)']
            for equation in equations:
                paragraph=doc.add_paragraph();paragraph.alignment=1
                math=OxmlElement('m:oMath');math_text(math,equation);paragraph._p.append(math)
            continue
        if code:
            paragraph=doc.add_paragraph();paragraph.paragraph_format.space_after=Pt(0)
            paragraph.paragraph_format.keep_with_next=index<len(lines) and not lines[index].startswith('```')
            run=paragraph.add_run(line);run.font.name='Consolas';run.font.size=Pt(8)
            continue
        if not line.strip():continue
        if line.startswith('|'):
            rows=[line]
            while index<len(lines) and lines[index].startswith('|'):rows.append(lines[index]);index+=1
            rows=[row for row in rows if not re.fullmatch(r'[| :\-]+',row)]
            values=[[value.strip() for value in row.strip('|').split('|')] for row in rows]
            table=doc.add_table(rows=0,cols=max(map(len,values)))
            count=len(table.columns);table.autofit=False
            widths={3:[1.6,2.15,3.15],4:[1.4,1.65,1.85,2.0],6:[1.9,.65,1.15,.9,1.25,1.05],8:[1.85,.5,.7,.8,.7,.8,.8,.75]}.get(count,[6.9/count]*count)
            for column,width in zip(table.columns,widths):column.width=Inches(width)
            for number,values_row in enumerate(values):
                cells=table.add_row().cells
                no_split=OxmlElement('w:cantSplit');table.rows[-1]._tr.get_or_add_trPr().append(no_split)
                for cell,width in zip(cells,widths):cell.width=Inches(width)
                for cell,value in zip(cells,values_row):inline(cell.paragraphs[0],value);cell_style(cell,number==0)
                if number==0:
                    repeat=OxmlElement('w:tblHeader');table.rows[-1]._tr.get_or_add_trPr().append(repeat)
            doc.add_paragraph()
            continue
        picture=re.fullmatch(r'!\[(.*?)\]\((.*?)\)',line)
        if picture:
            path=source.parent/picture.group(2)
            if path.exists():
                paragraph=doc.add_paragraph();paragraph.alignment=1
                paragraph.add_run().add_picture(str(path),width=Inches(6.75))
                paragraph.paragraph_format.keep_with_next=True
            else:missing.append(str(path));doc.add_paragraph('图件待补齐 '+picture.group(1))
            continue
        heading=re.match(r'^(#{1,4})\s+(.*)',line)
        if heading:
            level=len(heading.group(1));title=heading.group(2)
            title=re.sub(r'[：:，、。]',' ',title)
            if level==1:doc.add_paragraph(title,'Title')
            else:doc.add_heading(title,level=level-1)
            continue
        paragraph=doc.add_paragraph()
        inline(paragraph,line)
    destination.parent.mkdir(parents=True,exist_ok=True)
    doc.save(destination)
    return missing

def main():
    """功能：解析CLI并生成Word；入参为源稿和目标文件；返回无。"""
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path);parser.add_argument('destination',type=Path)
    args=parser.parse_args()
    missing=build(args.source,args.destination)
    print('DOCX',args.destination,'MISSING_FIGURES',missing)

if __name__=='__main__':
    main()
