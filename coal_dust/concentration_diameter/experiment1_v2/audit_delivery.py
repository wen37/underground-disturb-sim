"""核对实验矩阵、报告表格和嵌入图像，保存验收证据。"""
import csv
import hashlib
import json
import math
from pathlib import Path
from zipfile import ZipFile
from docx import Document

# 使用当前运行目录作为数值证据源。
ROOT=Path(__file__).resolve().parent
RUN=ROOT/'runs'/(ROOT/'latest_run.txt').read_text().strip()


def read(name):
    """读取CSV；输入表名；返回行字典列表。"""
    with (RUN/(name+'.csv')).open(encoding='utf-8-sig') as handle:
        return list(csv.DictReader(handle))


def main():
    """运行交付一致性检查；无入参；输出验收JSON。"""
    a,b,c=[read(n) for n in ['A','B','C']]
    assert len(c)==30 and len(a)==5 and len(b)==6
    assert {(int(r['scale_um']),int(r['concentration_mg_m3'])) for r in c}=={(d,v) for d in [50,60,70,80,90] for v in [0,20,50,100,200,300]}
    assert a==[r for r in c if r['concentration_mg_m3']=='100']
    assert b==[r for r in c if r['scale_um']=='70']
    for r in c:
        beta=float(r['beta_m1'])
        assert math.isclose(beta,float(r['kappa_m2_kg'])*float(r['concentration_mg_m3'])*1e-6,abs_tol=1e-16)
        assert abs(float(r['transmittance'])-math.exp(-beta))<1e-15
        assert abs(float(r['attenuation_fraction'])+math.expm1(-beta))<1e-15
    for scale in [50,60,70,80,90]:
        bands=[r for r in read('bands') if float(r['scale_um'])==scale]
        assert abs(sum(float(r['mass_fraction']) for r in bands)-1)<1e-12
        assert abs(sum(float(r['extinction_fraction']) for r in bands)-1)<1e-8
    validation=read('validation')
    cross=read('independent_check')
    assert len(cross)==45 and all(r['passed']=='True' for r in validation+cross)
    doc=Document(ROOT/'实验1.docx')
    text='\n'.join(p.text for p in doc.paragraphs)
    assert '待验收稿' not in text and '尚未完成' not in text
    assert all(p.style.name in ['Heading 1','Heading 2'] for p in doc.paragraphs if p.style.name.startswith('Heading'))
    # 对A/B逐单元格检查报告显示值，C表检查全部30个透射值。
    for rows,index in [(a,3),(b,4)]:
        for row,tr in zip(rows,doc.tables[index].rows[1:]):
            expected=([row['scale_um'],f"{float(row['kappa_m2_kg']):.6f}"] if index==3 else [row['concentration_mg_m3']])+[f"{float(row['beta_m1']):.8f}",f"{float(row['transmittance']):.8f}",f"{100*float(row['attenuation_fraction']):.6f}"]
            assert [cell.text for cell in tr.cells]==expected
    for i,scale in enumerate([50,60,70,80,90],1):
        for j,concentration in enumerate([0,20,50,100,200,300],1):
            r=next(r for r in c if float(r['scale_um'])==scale and float(r['concentration_mg_m3'])==concentration)
            assert doc.tables[5].cell(i,j).text==f"{100*float(r['transmittance']):.5f}"
    with ZipFile(ROOT/'实验1.docx') as z:
        images=[hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist() if n.startswith('word/media/')]
        expected=[hashlib.sha256((RUN/'figures'/(name+'.png')).read_bytes()).hexdigest() for name in ['distribution','A','B','C','convergence','lower_bound']]
        assert sorted(images)==sorted(expected)
    summary=dict(matrix_cases=30,a_rows=5,b_rows=6,validation_checks=len(validation),independent_ranges=45,independent_max_relative_error=max(float(r['relative_difference']) for r in cross),report_tables_checked=['A','B','C'],embedded_figures_match=True,headings_max_level=2,passed=True)
    (ROOT/'delivery_checks.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary))


if __name__=='__main__':
    main()
