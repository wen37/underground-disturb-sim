"""E4：核查后图读数据的拟合与图内校正效果，不生成测量数据。"""
import csv
import json
import warnings
import numpy as np
from scipy.optimize import least_squares
from models import exponential, inverse_quadratic, paper_accuracy


def read_rows(path):
    """读CSV；输入路径；返回记录列表。"""
    with path.open(encoding='utf-8-sig') as stream:
        return list(csv.DictReader(stream))


def write_rows(path, rows):
    """保存字典表；输入路径和非空记录；返回无。"""
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def errors(values):
    """计算米制误差指标；输入误差序列；返回毫米制指标。"""
    a = np.asarray(values, dtype=float) * 1000
    return dict(bias_mm=float(a.mean()), mae_mm=float(np.abs(a).mean()), rmse_mm=float(np.sqrt(np.mean(a*a))))


def e4(parameters, output):
    """复核两类图读数据；输入论文参数与运行目录；返回无。"""
    power = read_rows(output/'digitized_snapshot/figure3_10.csv')
    ranging = read_rows(output/'digitized_snapshot/figure3_18.csv')
    cfg = json.loads((output/'config_snapshot/analysis.json').read_text())
    fits, residuals, attempts, corrections = [], [], [], []
    for index, group in enumerate(parameters['groups']):
        points = [r for r in power if r['group'] == group and r['status'] == 'REVIEWED']
        x = np.array([float(r['concentration_mg_m3']) for r in points])
        y = np.array([float(r['transmittance']) for r in points])
        # 约束用于本次拟合稳定性，不更改论文原系数。保留每个初值的结果。
        for name, function, keys in [('exponential', exponential, ['y0','A','R']), ('inverse_quadratic', inverse_quadratic, ['a','b','c'])]:
            original = np.array([parameters['table3_2'][k][index] for k in keys])
            settings = cfg['fitting'][name]
            candidates = []
            for start_id, start in enumerate([original.tolist(), *settings['starts']]):
                item = dict(group=group, model=name, start_id=start_id, initial=start, bounds=settings['bounds'], method='scipy.optimize.least_squares/trf', sample_count=len(x))
                try:
                    if len(x) <= 3:
                        raise ValueError('可辨认点数不足以拟合3参数')
                    fit = least_squares(lambda p: function(x,*p)-y, start, bounds=settings['bounds'], x_scale='jac', max_nfev=cfg['max_nfev'], ftol=1e-12, xtol=1e-12, gtol=1e-12)
                    pred = function(x,*fit.x)
                    item.update(success=bool(fit.success), message=str(fit.message), nfev=int(fit.nfev), coefficients=fit.x.tolist(), rmse=float(np.sqrt(np.mean((pred-y)**2))), jacobian_condition=float(np.linalg.cond(fit.jac)), active_bounds=fit.active_mask.tolist())
                    if fit.success and np.isfinite(pred).all():
                        candidates.append((item['rmse'], fit.x, item))
                except Exception as exc:
                    item.update(success=False,message=str(exc))
                attempts.append(item)
            if not candidates:
                fits.append(dict(group=group, model=name, status='FIT_FAILED', n=len(x), fitted_coefficients='', paper_coefficients=json.dumps(original.tolist()), rmse='', paper_rmse='', delta_prediction_rmse='', multistart_rmse_spread='', uncertainty_T=max([float(r['value_uncertainty']) for r in points],default=None)))
                continue
            score, coefficients, chosen = min(candidates, key=lambda r:r[0])
            prediction, paper = function(x,*coefficients), function(x,*original)
            spread = max(a[0] for a in candidates)-min(a[0] for a in candidates)
            fits.append(dict(group=group, model=name, status='FIT_IN_SAMPLE', n=len(x), fitted_coefficients=json.dumps(coefficients.tolist()), paper_coefficients=json.dumps(original.tolist()), rmse=score, paper_rmse=float(np.sqrt(np.mean((paper-y)**2))), delta_prediction_rmse=float(np.sqrt(np.mean((paper-prediction)**2))), multistart_rmse_spread=spread, uncertainty_T=max(float(r['value_uncertainty']) for r in points)))
            for row, pred, prior in zip(points,prediction,paper):
                residuals.append(dict(group=group, model=name, point_id=row['point_id'], concentration_mg_m3=row['concentration_mg_m3'], observed_T=row['transmittance'], fitted_T=float(pred), paper_T=float(prior), residual_T=float(pred-float(row['transmittance'])), data_type='论文图像数字化的拟合内复核'))
        # 原误差的正数按论文所需改正幅值处理；不假定这是已知实测距离下的E3计算。
        pairs = {}
        for row in ranging:
            if row['group']==group and row['status']=='REVIEWED':
                pairs.setdefault(row['point_id'],{})[row['category']]=row
        valid = [p for p in pairs.values() if {'measured_required_correction','plotted_model_correction'} <= p.keys()]
        measured = np.array([float(p['measured_required_correction']['correction_m']) for p in valid])
        correction = np.array([float(p['plotted_model_correction']['correction_m']) for p in valid])
        before, after = errors(-measured), errors(correction-measured)
        value = paper_accuracy(correction, measured)
        uncertainty = np.array([float(p['measured_required_correction']['value_uncertainty_m']) for p in valid])
        uncertainty_c = np.array([float(p['plotted_model_correction']['value_uncertainty_m']) for p in valid])
        numerator = np.abs(correction-measured).sum()
        bound = (uncertainty+uncertainty_c).sum()
        denominator = measured.sum()
        denom_low, denom_high = denominator-uncertainty.sum(), denominator+uncertainty.sum()
        low = 100*(1-(numerator+bound)/denom_low) if denom_low>0 else None
        high = 100*(1-max(0,numerator-bound)/denom_high) if denom_high>0 else None
        corrections.append(dict(group=group, paired_points=len(valid), omitted_unpaired=len(pairs)-len(valid), zero_original_points=int(np.count_nonzero(measured==0)), before_bias_mm=before['bias_mm'], before_mae_mm=before['mae_mm'], before_rmse_mm=before['rmse_mm'], after_bias_mm=after['bias_mm'], after_mae_mm=after['mae_mm'], after_rmse_mm=after['rmse_mm'], paper_metric_percent=value, table3_6_percent=parameters['table3_6']['accuracy_percent'][index], difference_percentage_points=value-parameters['table3_6']['accuracy_percent'][index] if value is not None else None, reading_bound_low_percent=low, reading_bound_high_percent=high, status='GRAPH_INTERNAL_CHECK_NOT_E3_DISTANCE_VALIDATION', data_type='论文图像数字化'))
    write_rows(output/'E4_power_fits.csv',fits)
    if residuals:
        write_rows(output/'E4_power_residuals.csv',residuals)
    write_rows(output/'E4_correction_metrics.csv',corrections)
    (output/'E4_fit_attempts.json').write_text(json.dumps(attempts,ensure_ascii=False,indent=2))
    (output/'E4_status.json').write_text(json.dumps(dict(power='核查后的图读点拟合内评价', ranging='图内观测与校正点复核', absolute_e3='BLOCKED_MISSING_DISTANCE_AND_RATIO_DEFINITION', uncertainty='读图像素误差的保守传播界，不是统计置信区间', excluded_power_points=[r['point_id'] for r in power if r['status']!='REVIEWED']),ensure_ascii=False,indent=2))
