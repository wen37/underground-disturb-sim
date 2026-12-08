"""图读坐标、纳入规则及新增指标的回归检查。"""
import csv
import json
import math
import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiment_e4 import errors
from models import relative_index, paper_accuracy


class ReviewTests(unittest.TestCase):
    """核对图读转换与独立数值例。"""

    def test_pixel_calibration(self):
        """反查像素到物理坐标；无入参；返回无。"""
        calibration = json.loads((ROOT/'paper_data/digitized/calibration.json').read_text())
        for figure, value_key in [('3_10', 'transmittance'), ('3_18', 'correction_m')]:
            with (ROOT/f'paper_data/digitized/figure{figure}.csv').open() as stream:
                rows = list(csv.DictReader(stream))
            for row in rows:
                axes = calibration['figure'+figure]
                if isinstance(axes, dict):
                    axes = axes[row['group']]
                x0, x1, xmin, xmax, y0, y1, ymin, ymax = axes
                expected_x = xmin + (float(row['pixel_x'])-x0)*(xmax-xmin)/(x1-x0)
                expected_y = ymin + (float(row['pixel_y'])-y0)*(ymax-ymin)/(y1-y0)
                self.assertAlmostEqual(float(row['concentration_mg_m3']), expected_x, delta=.051)
                self.assertAlmostEqual(float(row[value_key]), expected_y, delta=.000501 if figure=='3_10' else .0000051)

    def test_exclusion_and_categories(self):
        """检查排除点保留及散点类别；无入参；返回无。"""
        with (ROOT/'paper_data/digitized/figure3_10.csv').open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([r['point_id'] for r in rows if r['status']!='REVIEWED'], ['P5-9'])
        self.assertTrue(all(r['category']=='digitized_measurement' for r in rows))
        self.assertEqual(len({r['point_id'] for r in rows}), len(rows))

    def test_version_difference_hand_point(self):
        """核对表间末位差异的量级；无入参；返回无。"""
        first = relative_index(100, [1.00001, -9.2783e-6, 2.18649e-6])
        second = relative_index(100, [1.00001, -9.2783e-6, 2.1845e-6])
        self.assertAlmostEqual(first, 1.02094707)
        self.assertAlmostEqual(second-first, -.0000199)

    def test_failed_fits_are_preserved(self):
        """强制优化失败检查记录；无入参；返回无。"""
        import shutil
        import tempfile
        from unittest.mock import patch
        from experiment_e4 import e4
        with tempfile.TemporaryDirectory(dir=ROOT/'tests') as directory:
            out = Path(directory)
            shutil.copytree(ROOT/'configs', out/'config_snapshot')
            shutil.copytree(ROOT/'paper_data/digitized', out/'digitized_snapshot')
            parameters = json.loads((ROOT/'paper_data/tables/coefficients.json').read_text())
            with patch('experiment_e4.least_squares', side_effect=RuntimeError('forced test failure')):
                e4(parameters, out)
            attempts = json.loads((out/'E4_fit_attempts.json').read_text())
            self.assertEqual(len(attempts), 64)
            self.assertTrue(all(not a['success'] for a in attempts))
            with (out/'E4_power_fits.csv').open() as stream:
                self.assertEqual(sum(row['status']=='FIT_FAILED' for row in csv.DictReader(stream)), 16)
            self.assertFalse((out/'E4_power_residuals.csv').exists())

    def test_metrics_with_zero_sample(self):
        """独立核对零样本纳入与毫米换算；无入参；返回无。"""
        result = errors([0, -.001, .002])
        self.assertAlmostEqual(result['bias_mm'], 1/3)
        self.assertAlmostEqual(result['mae_mm'], 1)
        self.assertAlmostEqual(result['rmse_mm'], math.sqrt(5/3))
        self.assertAlmostEqual(paper_accuracy([.001, .002], [0, .004]), 25)
