"""论文图3.10及3.18人工读图记录与坐标校准，保留像素证据。"""
from pathlib import Path
import csv
import json
import sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
GROUPS = ['<20','20-45','45-60','60-90','90-125','125-150','150-180','212-250']

# 坐标取自2倍渲染的原页；高分辨率核查图统一乘2，不改变数值。
POWER = [
    [(503,345),(543,399),(580,412),(612,449),(679,470),(755,494),(816,507)],
    [(466,268),(492,334),(511,384),(528,422),(548,440),(581,458),(630,478),(656,488),(696,495),(772,503)],
    [(462,286),(472,330),(485,372),(508,413),(526,434),(536,455),(570,480),(577,487)],
    [(457,282),(464,317),(480,385),(496,413),(511,447),(523,459),(536,478),(547,492),(570,499)],
    [(452,304),(460,328),(465,339),(464,387),(483,413),(489,423),(498,447),(506,481),(516,489)],
    [(450,307),(455,341),(462,397),(481,429),(489,455),(492,466),(505,480),(516,493),(529,499)],
    [(453,294),(457,341),(461,381),(471,422),(480,431)],
    [(446,266),(448,311),(448,350),(448,373),(449,387),(449,408),(452,457),(453,468),(457,475)],
]

# 图3.18逐组手工定位；每项为x像素、实测标记y、空心理论改正标记y。
RANGE_POINTS = [
    [(272,490,490),(290,490,486),(340,490,479),(386,453,444),(429,453,433),(467,415,414),(545,341,337)],
    [(698,494,494),(720,494,489),(749,494,483),(770,460,475),(789,460,467),(811,460,460),(848,427,435),(901,392,385),(931,358,365),(975,358,335)],
    [(271,718,718),(306,718,713),(329,672,707),(358,672,695),(410,672,672),(445,625,658),(468,625,641),(541,579,593),(557,579,571)],
    [(697,727,727),(721,727,722),(740,727,722),(777,690,713),(810,690,696),(840,653,680),(846,653,678),(867,653,653),(898,615,627),(921,615,615),(974,576,576)],
    [(267,956,956),(312,956,949),(333,956,940),(348,956,923),(372,882,935),(428,882,904),(458,882,887),(505,807,861),(553,807,807)],
    [(687,965,965),(715,965,959),(728,965,959),(758,965,949),(800,912,928),(821,912,916),(840,912,909),(854,858,890),(901,858,858),(944,805,840),(989,805,810)],
    [(286,1193,1193),(342,1193,1183),(365,1193,1172),(406,1119,1150),(422,1119,1133),(491,1044,1106),(562,1044,1055)],
    [(701,1197,1197),(721,1197,1189),(747,1197,1180),(776,1197,1161),(781,1197,1157),(795,1197,1150),(814,1130,1134),(874,1130,1103),(881,1130,1086),(989,1062,1047)],
]
CALIBRATIONS = [
    [272,586,0,600,490,341,0,.004],
    [698,995,0,600,494,325,0,.005],
    [271,563,0,300,718,579,0,.003],
    [697,995,0,300,727,576,0,.004],
    [267,586,0,160,956,807,0,.002],
    [687,1006,0,200,965,805,0,.003],
    [286,586,0,80,1193,1044,0,.002],
    [701,989,0,25,1197,1028,0,.0025],
]


def convert(x, y, calibration):
    """线性像素校准；输入像素及轴锚点；返回数值和两像素估读界。"""
    x0,x1,v0,v1,y0,y1,w0,w1 = calibration
    sx,sy = (v1-v0)/(x1-x0),(w1-w0)/(y1-y0)
    return (v0+(x-x0)*sx,w0+(y-y0)*sy,abs(sx)*2,abs(sy)*2)


def export(rows, filename):
    """保存逐点图读证据；输入行列表和文件名；返回无。"""
    target = ROOT/'paper_data/digitized'/filename
    with target.open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    """导出人工数字化及标注图；无输入；返回无。"""
    existing = ROOT/'paper_data/digitized/figure3_10.csv'
    if existing.exists() and 'REVIEWED' in existing.read_text():
        raise RuntimeError('已有人工作业版本，禁止用初始取点覆盖；请使用paper_data/history追溯')
    power_cal=[445.5,804.5,0,800,517.5,216,0,1]
    rows=[]
    for i,points in enumerate(POWER):
        for j,(x,y) in enumerate(points):
            c,t,uc,ut=convert(x,y,power_cal)
            rows.append(dict(point_id=f'P{i+1}-{j+1}',figure='3.10',pdf_page=83,printed_page=71,
                             group=GROUPS[i],pixel_x=x,pixel_y=y,concentration_mg_m3=round(c,1),
                             transmittance=round(t,3),concentration_uncertainty_mg_m3=round(uc,2),
                             value_uncertainty=round(ut,4),category='digitized_measurement',
                             method='manual_marker_center',status='PROVISIONAL_REVIEW_REQUIRED'))
    export(rows,'figure3_10.csv')
    ranges=[]
    for i,points in enumerate(RANGE_POINTS):
        for j,(x,ym,yc) in enumerate(points):
            for category,y in [('measured_required_correction',ym),('plotted_model_correction',yc)]:
                c,value,uc,uv=convert(x,y,CALIBRATIONS[i])
                ranges.append(dict(point_id=f'R{i+1}-{j+1}',figure='3.18',pdf_page=90,printed_page=78,
                                   group=GROUPS[i],pixel_x=x,pixel_y=y,concentration_mg_m3=round(c,1),
                                   correction_m=round(value,5),concentration_uncertainty_mg_m3=round(uc,2),
                                   value_uncertainty_m=round(uv,6),category=category,method='manual_marker_center',
                                   status='PROVISIONAL_REVIEW_REQUIRED'))
    export(ranges,'figure3_18.csv')
    calibration=dict(coordinate_system='PDF页2倍渲染像素；原点左上；估读界±2像素，不是统计置信区间',
                     figure3_10=power_cal,figure3_18=dict(zip(GROUPS,CALIBRATIONS)),
                     exclusions=['图3.10原点多组完全重叠，未伪造8个独立原点；黑灰组低浓度被棕色组遮挡，未强行分离',
                                 '图3.18部分原误差与改正标记接近，待高分辨率逐组复核；不从曲线补点'])
    (ROOT/'paper_data/digitized/calibration.json').write_text(json.dumps(calibration,ensure_ascii=False,indent=2))
    # 核查图叠加像素定位，图中数字只标识图读点，不构造新数据。
    for page, records in [(83,rows),(90,ranges)]:
        image=plt.imread(ROOT/f'paper_data/provenance/pages/pdf_{page}.png')
        fig,ax=plt.subplots(figsize=(12,17))
        ax.imshow(image)
        for record in records:
            ax.plot(record['pixel_x'],record['pixel_y'],'+',color='black',ms=5,mew=.6)
        ax.set_axis_off()
        fig.savefig(ROOT/f'paper_data/digitized/figure_{page}_overlay.png',dpi=220,bbox_inches='tight')
        plt.close(fig)
    print(f'图3.10: {len(rows)}点；图3.18: {len(ranges)//2}对，均待复核')


if __name__ == '__main__':
    main()
